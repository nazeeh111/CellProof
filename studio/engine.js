/* No host functions, network, real-time scheduler or output device. */
(() => {
  "use strict";
  const data = globalThis.CellData;
  const binary = Uint8Array.from(atob(data.image), (c) => c.charCodeAt(0));
  const module = new WebAssembly.Module(binary);
  if (WebAssembly.Module.imports(module).length) throw new Error("Expected isolated module");
  const native = new WebAssembly.Instance(module, {}).exports;
  const keys = ["scan", "bus", "rx", "tx", "speed", "brake", "dwell", "cycle", "mismatch"];
  const params = (c) => [
    ...keys.map((k) => c[k]),
    c.lot.length,
    [...c.lot].reduce((word, q, i) => (q === "R" ? word | (1 << i) : word), 0),
    c.offset,
    1500 * c.lot.length + 450,
    ...c.faults.flatMap((f) => [data.kinds.indexOf(f.kind), f.at, f.span]),
  ];
  function replay(program, c) {
    const words = params(c);
    if (
      !Number.isInteger(program) ||
      !/^[GR]{1,6}$/.test(c.lot) ||
      c.faults.length > 8 ||
      words.some((v) => !Number.isInteger(v) || v < 0 || v > 10000)
    )
      throw new RangeError("Invalid job parameters");
    new Int32Array(native.memory.buffer, native.args(), 37).set(words);
    const count = native.replay(program, c.faults.length);
    if (count < 1) throw new RangeError("Scenario outside the simulation limits (" + count + ")");
    function read(ptr, n, width) {
      const a = new Int32Array(native.memory.buffer, ptr, n * width);
      return Array.from({ length: n }, (_, i) => Array.from(a.subarray(i * width, i * width + width)));
    }
    const events = read(native.events(), native.event_count(), 4);
    for (const e of events) e[1] = data.events[e[1]];
    return { case: c, fields: data.fields, rows: read(native.rows(), count, data.fields.length), events };
  }
  globalThis.CellSim = { replay };
})();
