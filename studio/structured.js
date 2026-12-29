/* Typed, bounded compiler for a cyclic IEC Structured Text block. The source
 * is data. Only these instructions can be emitted. No foreign code, arbitrary
 * addresses, timers on the host or source evaluation. Diagnostic builds
 * alone expose a scalar observer to a separate, recorded-input replay. */
(() => {
  "use strict";
  const scalars = new Set("BOOL SINT USINT INT UINT DINT UDINT BYTE WORD DWORD TIME".split(" "));
  const blocks = new Set("R_TRIG F_TRIG TON TOF TP SR RS CTU CTD".split(" "));
  const bool = "BOOL";
  const upper = (s) => s.toUpperCase();
  const unsigned = (n) => {
    const bytes = [];
    do {
      let a = n & 127;
      n >>>= 7;
      bytes.push(n ? a | 128 : a);
    } while (n);
    return bytes;
  };
  const signed = (n) => {
    const bytes = [];
    n |= 0;
    while (true) {
      const a = n & 127;
      n >>= 7;
      if ((n === 0 && !(a & 64)) || (n === -1 && a & 64)) return [...bytes, a];
      bytes.push(a | 128);
    }
  };
  const vec = (body) => [...unsigned(body.length), ...body];
  const section = (id, bytes) => [id, ...vec(bytes)];
  const str = (s) => vec(Array.from(new TextEncoder().encode(s)));
  const lit = (v) => [0x41, ...signed(v)];
  const read = (v) => [0x23, ...unsigned(v.id)];
  const set = (v) => [0x24, ...unsigned(v.id)];
  const empty = 0x40,
    i32 = 0x7f,
    end = 0x0b;
  const narrow = (type) => {
    switch (type) {
      case "BOOL":
        return [0x45, 0x45];
      case "SINT":
        return [0xc0];
      case "INT":
        return [0xc1];
      case "USINT":
      case "BYTE":
        return [...lit(255), 0x71];
      case "UINT":
      case "WORD":
        return [...lit(65535), 0x71];
      default:
        return [];
    }
  };
  const typed = (type, bytes) => ({ type, bytes });
  const test = (q, a, b) => [...q, 0x04, i32, ...a, 0x05, ...b, end];
  const store = (dest, code) => [...code, ...narrow(dest.type), ...set(dest)];
  const isUnsigned = (t) => ["UDINT", "DWORD", "UINT", "USINT", "BYTE", "WORD"].includes(t);
  // Keep the source coordinates even when skipping newlines in comments.
  function lex(source) {
    if (typeof source !== "string" || !source.trim() || source.length > 262144)
      throw Error("Choose a nonempty UTF-8 Structured Text file up to 256 KiB.");
    const s = source,
      out = [];
    const pattern =
      /(?:TIME|T)#(?:\d+(?:MS|H|M|S|D)_?)+|(?:2|8|16)#[a-f0-9_]+|[a-z_]\w*|\d[\d_]*|:=|=>|<=|>=|<>|\.\.|[;,:.()+*/=<>#\-]/iy;
    let i = 0;
    function location(p) {
      const part = s.slice(0, p);
      return "Line " + part.split("\n").length + ", column " + (p - part.lastIndexOf("\n"));
    }
    while (i < s.length) {
      if (/\s/.test(s[i])) {
        i++;
        continue;
      }
      if (s.startsWith("//", i)) {
        const j = s.indexOf("\n", i);
        i = j < 0 ? s.length : j;
        continue;
      }
      if (s.startsWith("(*", i)) {
        let depth = 1;
        const at = i;
        i += 2;
        while (i < s.length && depth) {
          if (s.startsWith("(*", i)) {
            i += 2;
            depth++;
          } else if (s.startsWith("*)", i)) {
            i += 2;
            depth--;
          } else i++;
        }
        if (depth) throw Error(location(at) + " · Unclosed comment.");
        continue;
      }
      pattern.lastIndex = i;
      const m = pattern.exec(s);
      if (!m)
        throw Error(location(i) + " · Unsupported character " + JSON.stringify(s[i]) + ". No code was run.");
      out.push({ raw: m[0], key: upper(m[0]), at: i });
      if (out.length > 24000) throw Error("This block exceeds the local compilation limit.");
      i = pattern.lastIndex;
    }
    out.push({ raw: "end of file", key: "", at: s.length });
    return { tokens: out, location };
  }

  function parse(source, trace = false) {
    const { tokens, location } = lex(source);
    let pos = 0,
      nesting = 0;
    const token = (delta = 0) => tokens[Math.min(pos + delta, tokens.length - 1)];
    const peek = () => token().key;
    const accept = (k) => {
      if (peek() === k) {
        pos++;
        return true;
      }
      return false;
    };
    const error = (msg, t = token()) => {
      throw Error(location(t.at) + " · " + msg);
    };
    const expect = (k) => {
      if (!accept(k)) error("Expected " + k + " near “" + token().raw + "”.");
    };
    function identifier() {
      const t = token();
      if (!/^[A-Z_]\w*$/.test(t.key)) error("Expected an IEC identifier.");
      pos++;
      return t;
    }
    const kind = peek();
    if (!accept("FUNCTION_BLOCK") && !accept("PROGRAM")) error("Use one FUNCTION_BLOCK or PROGRAM.");
    const name = identifier().raw;
    const symbols = new Map(),
      vars = [],
      blocksByName = new Map(),
      ports = [];
    // In the optional shadow build every *executed* read in an observed
    // expression is reported, including the selected arm of SEL. Branches
    // are linked by site number, so an intervening write cannot change the
    // predicate that actually selected a statement.
    const sites = [],
      guards = [];
    let recording = false;
    const tap = (id, bytes) => [...lit(id), ...bytes, 0x10, 0];
    function mark(kind, start, bytes, target = null, rhs = null) {
      if (!trace) return bytes;
      const last = tokens[pos - 1];
      const end = last.at + last.raw.length;
      const id = sites.length;
      sites.push({
        id,
        kind,
        target: target?.id,
        line: source.slice(0, start).split("\n").length,
        text: source.slice(start, end),
        guards: [...guards],
        start,
        rhs,
        end,
      });
      return tap(id, bytes);
    }
    function add(key, type, scope, initial = 0, raw = key) {
      if (symbols.has(key) || blocksByName.has(key)) error("Duplicate declaration of " + raw + ".");
      const v = { id: vars.length, raw, key, type, scope, initial, written: false, used: false };
      if (v.id >= 512) error("At most 512 scalar fields are supported.");
      symbols.set(key, v);
      vars.push(v);
      return v;
    }
    const clock = add("$TIME", "TIME", "internal");
    function literal() {
      const t = token(),
        value = t.key.replaceAll("_", "");
      if (accept("TRUE")) return { val: 1, type: bool };
      if (accept("FALSE")) return { val: 0, type: bool };
      if (/^(T|TIME)#/.test(value)) {
        pos++;
        const units = { D: 86400000, H: 3600000, M: 60000, S: 1000, MS: 1 };
        const v = Array.from(value.matchAll(/(\d+)(MS|D|H|M|S)/g)).reduce(
          (s, m) => s + Number(m[1]) * units[m[2]],
          0,
        );
        if (!Number.isSafeInteger(v) || v > 2147483647) error("Time literal outside the local range.", t);
        return { val: v, type: "TIME" };
      }
      if (scalars.has(t.key) && token(1).key === "#") {
        pos += 2;
        const minus = accept("-");
        const n = literal();
        return { val: minus ? -n.val : n.val, type: t.key };
      }
      if (!/^\d/.test(value)) error("Expected a scalar literal.", t);
      pos++;
      const chunks = value.split("#");
      const base = chunks.length > 1 ? Number(chunks[0]) : 10;
      const digits = chunks.at(-1);
      if (!digits || Array.from(digits).some((v) => !(parseInt(v, 16) < base))) error("Invalid literal.", t);
      const number = parseInt(digits, base);
      if (!Number.isSafeInteger(number) || number > 4294967295) error("Integer literal outside 32 bits.", t);
      return { val: number, type: number > 2147483647 ? "UDINT" : "DINT" };
    }
    const members = {
      R_TRIG: ["CLK", "Q", "M"],
      F_TRIG: ["CLK", "Q", "M"],
      TON: ["IN", "PT", "Q", "ET", "M", "START"],
      TOF: ["IN", "PT", "Q", "ET", "M", "START"],
      TP: ["IN", "PT", "Q", "ET", "M", "START"],
      SR: ["S1", "R", "Q1"],
      RS: ["S", "R1", "Q1"],
      CTU: ["CU", "R", "PV", "Q", "CV", "M"],
      CTD: ["CD", "LD", "PV", "Q", "CV", "M"],
    };
    while (["VAR_INPUT", "VAR_OUTPUT", "VAR", "VAR_TEMP"].includes(peek())) {
      const scope = tokens[pos++].key;
      const constant = accept("CONSTANT");
      if (!constant && !accept("RETAIN")) accept("NON_RETAIN");
      while (!accept("END_VAR")) {
        const group = [identifier()];
        while (accept(",")) group.push(identifier());
        if (accept("AT")) error("Addressed I/O is unavailable offline. Use symbolic ports.");
        expect(":");
        const type = identifier().key;
        if (!scalars.has(type) && !blocks.has(type))
          error("Unsupported type " + type + ". Use scalar ports or a supported standard block.");
        let init = 0;
        if (accept(":=")) {
          const minus = accept("-");
          const val = literal();
          init = val.val * (minus ? -1 : 1);
          if ((type === bool) !== (val.type === bool) || blocks.has(type))
            error("Initializer does not match " + type + ".");
        }
        expect(";");
        for (const t of group) {
          if (["TRUE", "FALSE"].includes(t.key)) error("Invalid identifier.", t);
          if (blocks.has(type)) {
            if (scope !== "VAR" || constant || symbols.has(t.key) || blocksByName.has(t.key))
              error("Standard blocks must be distinct local instances.", t);
            const map = {};
            for (const field of members[type]) {
              const dt = ["START", "PT", "ET"].includes(field)
                ? "TIME"
                : ["PV", "CV"].includes(field)
                  ? "INT"
                  : bool;
              map[field] = add(t.key + "." + field, dt, "internal");
              if (field === "M" && ["R_TRIG", "F_TRIG"].includes(type)) map[field].edgeMemory = true;
            }
            blocksByName.set(t.key, { type, map });
          } else {
            const v = add(t.key, type, constant ? "CONSTANT" : scope, init, t.raw);
            if (!constant && ["VAR_INPUT", "VAR_OUTPUT", "VAR"].includes(scope)) ports.push(v);
          }
        }
      }
      accept(";");
    }
    function variable(write = false) {
      const t = identifier();
      let key = t.key;
      if (accept(".")) {
        const member = identifier().key;
        if (!["Q", "Q1", "ET", "CV"].includes(member) || write)
          error("Only standard block outputs are readable.", t);
        key += "." + member;
      }
      const v = symbols.get(key);
      if (!v) error("Undeclared symbol " + t.raw + ".", t);
      if (write) {
        if (["CONSTANT", "VAR_INPUT"].includes(v.scope)) error(t.raw + " is read-only.", t);
        v.written = true;
      } else v.used = true;
      return v;
    }
    const prec = {
      OR: 1,
      XOR: 2,
      AND: 3,
      "=": 4,
      "<>": 4,
      ">": 4,
      "<": 4,
      "<=": 4,
      ">=": 4,
      "+": 5,
      "-": 5,
      "*": 6,
      "/": 6,
      MOD: 6,
    };
    const opcode = {
      OR: 0x72,
      XOR: 0x73,
      AND: 0x71,
      "=": 0x46,
      "<>": 0x47,
      "<": 0x48,
      ">": 0x4a,
      "<=": 0x4c,
      ">=": 0x4e,
      "+": 0x6a,
      "-": 0x6b,
      "*": 0x6c,
      "/": 0x6d,
      MOD: 0x6f,
    };
    function combine(a, op, b) {
      const t = a.type === bool,
        q = b.type === bool;
      if (t !== q || (t && !["=", "<>", "AND", "OR", "XOR"].includes(op)))
        error("Incompatible operands of " + op + ".");
      const isU = isUnsigned(a.type) && isUnsigned(b.type);
      const code = opcode[op] + Number(isU && ["<", ">", "<=", ">=", "/", "MOD"].includes(op));
      const result = prec[op] === 4 || t ? bool : isU ? "UDINT" : "DINT";
      return typed(result, [...a.bytes, ...b.bytes, code]);
    }
    // Pure expressions are evaluated once where a value is selected.
    function call(name, args, where) {
      const code = args.map((a) => a.bytes);
      const count = (n) => {
        if (n !== args.length) error(name + " needs " + n + " argument(s).", where);
      };
      const convert = name.split("_TO_");
      if (convert.length === 2 && convert.every((t) => scalars.has(t) && t !== "TIME")) {
        count(1);
        return typed(convert[1], [...code[0], ...narrow(convert[1])]);
      }
      if (name === "SEL") {
        count(3);
        if (args[0].type !== bool || (args[1].type === bool) !== (args[2].type === bool))
          error("Bad SEL types.", where);
        return typed(args[1].type, test(code[0], code[2], code[1]));
      }
      if (!["MIN", "MAX", "LIMIT", "ABS"].includes(name)) error("Unsupported function " + name + ".", where);
      if (args.some((a) => a.type === bool)) error("Numeric arguments required.", where);
      if (name === "ABS") {
        count(1);
        return typed(args[0].type, [
          ...code[0],
          0x22,
          4,
          ...lit(0),
          0x48,
          0x04,
          i32,
          ...lit(0),
          0x20,
          4,
          0x6b,
          0x05,
          0x20,
          4,
          end,
        ]);
      }
      const pick = (a, b, op) => [
        ...a,
        ...b,
        0x21,
        5,
        0x21,
        4,
        ...test([0x20, 4, 0x20, 5, op], [0x20, 4], [0x20, 5]),
      ];
      if (name === "LIMIT") {
        count(3);
        return typed(args[1].type, pick(pick(code[1], code[2], 0x48), code[0], 0x4a));
      }
      if (args.length < 2) error(name + " needs at least two arguments.", where);
      return typed(
        args[0].type,
        code.reduce((a, b) => pick(a, b, name === "MIN" ? 0x48 : 0x4a)),
      );
    }
    function expression(min = 1) {
      if (++nesting > 70) error("Expression is too deeply nested.");
      const t = token();
      let a;
      if (accept("(")) {
        a = expression();
        expect(")");
      } else if (accept("NOT")) {
        const arg = expression(7);
        a = typed(
          arg.type,
          arg.type === bool ? [...arg.bytes, 0x45] : [...arg.bytes, ...lit(-1), 0x73, ...narrow(arg.type)],
        );
      } else if (accept("-")) {
        const arg = expression(7);
        if (arg.type === bool) error("Cannot negate BOOL.");
        a = typed(arg.type, [...lit(0), ...arg.bytes, 0x6b]);
      } else if (accept("+")) a = expression(7);
      else if (
        /^\d/.test(t.key) ||
        ["TRUE", "FALSE"].includes(peek()) ||
        /^(TIME|T)#/.test(peek()) ||
        token(1).key === "#"
      ) {
        const { type, val } = literal();
        a = typed(type, [...lit(val), ...narrow(type)]);
      } else if (token(1).key === "(") {
        const fn = identifier();
        expect("(");
        const args = [];
        if (!accept(")")) {
          do {
            const start = token().at,
              value = expression();
            if (recording && fn.key === "SEL" && !args.length) value.bytes = mark("sel", start, value.bytes);
            args.push(value);
          } while (accept(","));
          expect(")");
        }
        a = call(fn.key, args, fn);
      } else {
        const v = variable();
        a = typed(v.type, recording ? tap(-v.id - 1, read(v)) : read(v));
      }
      while (Object.hasOwn(prec, peek()) && prec[peek()] >= min) {
        const op = tokens[pos++].key;
        a = combine(a, op, expression(prec[op] + 1));
      }
      nesting--;
      return a;
    }
    function predicate(kind = "if") {
      const start = token().at;
      recording = trace;
      const c = expression();
      recording = false;
      if (kind !== "case" && c.type !== bool) error("Expected a BOOL condition.");
      const bytes = mark(kind, start, c.bytes);
      if (trace) guards.push(sites.length - 1);
      return bytes;
    }
    function assign(dest, value) {
      if ((dest.type === bool) !== (value.type === bool))
        error("Assignment type does not match " + dest.raw + ".");
      return store(dest, value.bytes);
    }
    function invoke() {
      const ref = identifier(),
        { type, map: m } = blocksByName.get(ref.key);
      const formals = members[type].filter((k) => !["M", "Q", "Q1", "ET", "CV", "START"].includes(k));
      expect("(");
      const code = [],
        after = [],
        supplied = new Set();
      let n = 0;
      if (!accept(")")) {
        do {
          if (token(1).key === "=>") {
            const out = identifier().key;
            expect("=>");
            if (!["Q", "Q1", "ET", "CV"].includes(out) || !m[out]) error("Unknown output " + out, ref);
            after.push(...assign(variable(true), typed(m[out].type, read(m[out]))));
            continue;
          }
          let field = formals[n++];
          if (token(1).key === ":=") {
            field = identifier().key;
            expect(":=");
          }
          if (!formals.includes(field) || supplied.has(field)) error("Bad " + type + " argument.", ref);
          supplied.add(field);
          code.push(...assign(m[field], expression()));
        } while (accept(","));
        expect(")");
      }
      expect(";");
      const edge = (input) => [...read(input), ...read(m.M), 0x45, 0x71];
      if (type === "R_TRIG" || type === "F_TRIG") {
        const active = type === "R_TRIG" ? read(m.CLK) : [...read(m.CLK), 0x45];
        code.push(...store(m.Q, [...active, ...read(m.M), 0x45, 0x71]), ...store(m.M, active));
      } else if (type === "SR" || type === "RS") {
        code.push(
          ...store(
            m.Q1,
            type === "SR"
              ? [...read(m.S1), ...read(m.Q1), ...read(m.R), 0x45, 0x71, 0x72]
              : [...read(m.S), ...read(m.Q1), 0x72, ...read(m.R1), 0x45, 0x71],
          ),
        );
      } else if (type === "CTU" || type === "CTD") {
        const up = type === "CTU",
          input = up ? m.CU : m.CD;
        const step = [
          ...edge(input),
          ...read(m.CV),
          ...(up ? [...read(m.PV), 0x48] : [...lit(0), 0x4a]),
          0x71,
        ];
        code.push(
          ...store(
            m.CV,
            test(
              read(up ? m.R : m.LD),
              up ? lit(0) : read(m.PV),
              test(step, [...read(m.CV), ...lit(up ? 1 : -1), 0x6a], read(m.CV)),
            ),
          ),
          ...store(m.M, read(input)),
          ...store(m.Q, up ? [...read(m.CV), ...read(m.PV), 0x4e] : [...read(m.CV), ...lit(0), 0x4c]),
        );
      } else {
        const start = store(m.START, read(clock)),
          elapsed = [...read(clock), ...read(m.START), 0x6b];
        const reached = [...elapsed, ...read(m.PT), 0x4e];
        const dt = store(m.ET, test(reached, read(m.PT), elapsed));
        // Match the pinned MATIEC library: the triggering invocation
        // starts the timer. A zero preset is tested on the next call.
        // Once reached, elapsed time stays latched until reset.
        if (type === "TON") {
          code.push(
            ...read(m.IN),
            0x04,
            empty,
            ...read(m.M),
            0x45,
            0x04,
            empty,
            ...start,
            0x05,
            ...read(m.Q),
            0x45,
            0x04,
            empty,
            ...dt,
            ...store(m.Q, reached),
            end,
            end,
            0x05,
            ...store(m.ET, lit(0)),
            ...store(m.Q, lit(0)),
            end,
          );
        } else if (type === "TOF") {
          code.push(
            ...read(m.IN),
            0x04,
            empty,
            ...store(m.Q, lit(1)),
            ...store(m.ET, lit(0)),
            0x05,
            ...read(m.M),
            0x04,
            empty,
            ...start,
            0x05,
            ...read(m.Q),
            0x04,
            empty,
            ...dt,
            ...store(m.Q, [...reached, 0x45]),
            end,
            end,
            end,
          );
        } else {
          code.push(
            ...edge(m.IN),
            ...read(m.Q),
            0x45,
            0x71,
            0x04,
            empty,
            ...start,
            ...store(m.Q, lit(1)),
            0x05,
            ...read(m.Q),
            0x04,
            empty,
            ...dt,
            ...store(m.Q, [...reached, 0x45]),
            end,
            end,
            ...read(m.IN),
            ...read(m.Q),
            0x72,
            0x45,
            0x04,
            empty,
            ...store(m.ET, lit(0)),
            end,
          );
        }
        code.push(...store(m.M, read(m.IN)));
      }
      return [...code, ...after];
    }
    const fuel = [0x20, 3, 0x45, 0x04, empty, ...lit(-1), 0x0f, end, 0x20, 3, ...lit(1), 0x6b, 0x21, 3];
    function statementList(stop, depth = 0, caseBody = false) {
      if (depth > 64) error("Too many nested statements.");
      const code = [];
      while (
        !stop.includes(peek()) &&
        !(caseBody && (/^\d/.test(peek()) || peek() === "-" || token(1).key === ":"))
      ) {
        if (!peek()) error("Incomplete statement block.");
        if (accept(";")) continue;
        const parentCount = guards.length;
        if (accept("IF")) {
          let count = 0;
          do {
            if (++count + depth > 64) error("Too many branches.");
            if (count > 1) code.push(0x05);
            code.push(...predicate(), 0x04, empty);
            expect("THEN");
            code.push(...statementList(["ELSIF", "ELSE", "END_IF"], depth + count));
          } while (accept("ELSIF"));
          if (accept("ELSE")) code.push(0x05, ...statementList(["END_IF"], depth + count));
          expect("END_IF");
          expect(";");
          code.push(...Array(count).fill(end));
        } else if (accept("CASE")) {
          const choice = predicate("case");
          expect("OF");
          const selector = add("$CASE" + vars.length, "DINT", "internal");
          code.push(...store(selector, choice));
          let count = 0;
          while (!["ELSE", "END_CASE"].includes(peek())) {
            if (++count + depth > 128) error("Too many CASE branches.");
            const tests = [];
            const label = () => {
              const sign = accept("-") ? -1 : 1;
              const variable = symbols.get(peek());
              if (variable?.scope === "CONSTANT") {
                pos++;
                return sign * variable.initial;
              }
              return sign * literal().val;
            };
            do {
              const low = label();
              const check = accept("..")
                ? [...read(selector), ...lit(low), 0x4e, ...read(selector), ...lit(label()), 0x4c, 0x71]
                : [...read(selector), ...lit(low), 0x46];
              tests.push(...check, ...(tests.length ? [0x72] : []));
            } while (accept(","));
            expect(":");
            if (count > 1) code.push(0x05);
            code.push(...tests, 0x04, empty, ...statementList(["ELSE", "END_CASE"], depth + count, true));
          }
          if (!count) error("An empty CASE is unsupported.");
          if (accept("ELSE")) code.push(0x05, ...statementList(["END_CASE"], depth + count));
          expect("END_CASE");
          expect(";");
          code.push(...Array(count).fill(end));
        } else if (accept("RETURN")) {
          expect(";");
          code.push(0x0c, ...unsigned(depth));
        } else if (accept("WHILE")) {
          const guard = predicate("while");
          expect("DO");
          code.push(
            0x02,
            empty,
            0x03,
            empty,
            ...guard,
            0x45,
            0x0d,
            1,
            ...fuel,
            ...statementList(["END_WHILE"], depth + 2),
            0x0c,
            0,
            end,
            end,
          );
          expect("END_WHILE");
          expect(";");
        } else if (accept("FOR")) {
          const v = variable(true);
          expect(":=");
          const first = expression();
          expect("TO");
          const last = expression();
          const step = accept("BY") ? expression() : typed("DINT", lit(1));
          expect("DO");
          const guard = test(
            [...step.bytes, ...lit(0), 0x4a],
            [...read(v), ...last.bytes, 0x4c],
            [...read(v), ...last.bytes, 0x4e],
          );
          code.push(
            ...assign(v, first),
            0x02,
            empty,
            0x03,
            empty,
            ...guard,
            0x45,
            0x0d,
            1,
            ...fuel,
            ...statementList(["END_FOR"], depth + 2),
            ...store(v, [...read(v), ...step.bytes, 0x6a]),
            0x0c,
            0,
            end,
            end,
          );
          expect("END_FOR");
          expect(";");
        } else if (blocksByName.has(peek()) && token(1).key === "(") code.push(...invoke());
        else {
          const start = token().at,
            v = variable(true);
          expect(":=");
          const rhs = token().at;
          recording = trace;
          const value = expression();
          recording = false;
          if (trace) {
            if ((v.type === bool) !== (value.type === bool))
              error("Assignment type does not match " + v.raw + ".");
            code.push(...mark("write", start, [...value.bytes, ...narrow(v.type)], v, rhs), ...set(v));
          } else code.push(...assign(v, value));
          expect(";");
        }
        guards.length = parentCount;
        if (code.length > (trace ? 90000 : 60000)) error("Block is too large for this offline compiler.");
      }
      return code;
    }
    const body = statementList(["END_" + kind]);
    expect("END_" + kind);
    accept(";");
    if (peek()) error("Select a single source block without a task or second POU.");
    // A local written state variable may be observed explicitly (for
    // example a private credit cursor). It is never supplied as an FB input.
    return {
      name,
      kind,
      ports: ports.filter((v) => v.scope !== "VAR" || kind === "PROGRAM" || v.written),
      vars,
      body,
      source,
      clock,
      sites,
      trace,
    };
  }

  function compile(block, links, period, watches = []) {
    if (!Number.isInteger(period) || period < 4 || period > 25) throw Error("Bad task period.");
    const entry = [...lit(256), 0x21, 3];
    for (const v of block.vars) if (v.scope === "VAR_TEMP") entry.push(...store(v, lit(v.initial)));
    for (const { v, role, inverted, value } of links.inputs) {
      const code = role === null ? lit(value) : [0x20, 1, 0x28, 2, ...unsigned(4 * role)];
      entry.push(...store(v, [...code, ...(inverted ? [0x45] : [])]));
    }
    entry.push(0x02, empty, ...block.body, end);
    for (const { v, role, inverted, idle } of links.outputs) {
      const raw = inverted ? [...read(v), 0x45] : read(v);
      entry.push(0x20, 2, ...(idle ? test(raw, lit(5), lit(0)) : raw), 0x36, 2, ...unsigned(4 * role));
    }
    entry.push(...store(block.clock, [...read(block.clock), ...lit(period), 0x6a]), ...lit(0), end);
    const code = [1, 3, i32, ...entry];
    const globals = block.vars.flatMap((v) => [i32, 1, ...lit(v.initial), end]);
    const bytes = Uint8Array.from([
      0,
      97,
      115,
      109,
      1,
      0,
      0,
      0,
      ...section(1, [
        block.trace ? 2 : 1,
        0x60,
        3,
        i32,
        i32,
        i32,
        1,
        i32,
        ...(block.trace ? [0x60, 2, i32, i32, 1, i32] : []),
      ]),
      ...section(2, [
        block.trace ? 2 : 1,
        ...str("cell"),
        ...str("memory"),
        2,
        0,
        1,
        ...(block.trace ? [...str("cell"), ...str("observe"), 0, 1] : []),
      ]),
      ...section(3, [1, 0]),
      ...section(6, [...unsigned(block.vars.length), ...globals]),
      ...section(7, [
        ...unsigned(1 + watches.length),
        ...str("scan"),
        0,
        block.trace ? 1 : 0,
        ...watches.flatMap((v, i) => [...str("local" + i), 3, ...unsigned(v.id)]),
      ]),
      ...section(10, [1, ...vec(code)]),
    ]);
    return new WebAssembly.Module(bytes);
  }
  globalThis.CellST = Object.freeze({ parse, compile });
})();
