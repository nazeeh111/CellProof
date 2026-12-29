/* Declarative plant binding. Positions below belong to the twin, never to
 * the order in which the engineer happened to declare the ports. */
(() => {
  "use strict";
  const rows = [
    [
      "permit",
      "Run permitted",
      "Permit RunEnable RunAllowed Enable Enabled Permission Running Run CycleEnable AutoEnable RunPermit",
    ],
    [
      "valid",
      "Fresh bus image",
      "FrameOK LinkHealthy Valid DataValid BusValid FrameValid Fresh IOReady CommsOK FreshData",
    ],
    ["beam", "Photoeye", "Beam Photoeye PhotoCell LightBarrier PhotoSensor Present BeamBlocked EntrySensor"],
    [
      "seated",
      "Seated at stop",
      "Seated NestFull AtStop InNest Located NestOccupied AtStation InPosition PartAtStop",
    ],
    ["moving", "Belt moving", "Moving ConveyorMoving InMotion RollersMoving BeltMoving IsMoving"],
    [
      "image",
      "Inspection ready",
      "ImageOK ResultReady InspectionReady InspectionDone VisionDone CameraDone ResultValid ImageValid Image CameraReady",
    ],
    [
      "reject",
      "Inspection rejects",
      "ImageReject IsBad Defect Reject RejectFlag VisionReject BadPart BadQuality InspectionReject",
    ],
    ["drive_ok", "Drive ready", "DriveOK DriveReady MotorOK ConveyorReady BeltReady"],
    ["jammed", "Jam detected", "Jammed Jam Blockage Blocked Obstruction"],
    ["arm_ok", "Robot ready", "ArmOK ArmReady AxisReady RobotReady RobotOK ServoReady"],
    ["busy", "Robot busy", "Busy Carrying RobotBusy ArmBusy InTransfer Transferring"],
    [
      "receipt_reject",
      "Delivered to reject",
      "ReceiptReject ReleasedToReject AckReject DropReject LastRejected ReceiptIsReject DepositedReject",
    ],
    [
      "part",
      "Current ticket",
      "PartID CarrierNo WorkpieceID Part PieceID PartNumber CarrierID CurrentID CurrentTicket",
    ],
    [
      "receipt",
      "Receipt ID",
      "Receipt ReleaseNo LastDelivered AckID ReceiptID LastReceipt DepositedID DeliveryID CompletedID",
    ],
    [
      "conveyor",
      "Run conveyor",
      "Conveyor BeltRun Drive Motor MotorOn BeltOn RunBelt RunConveyor ConveyorRun ConveyorOn",
    ],
    ["servo", "Enable robot", "Servo AxisEnable ServoOn ServoEnable RobotEnable EnableArm RobotOn"],
    ["pick", "Request grip", "Pick GripRequest PickRequest PickCmd RobotPick TakePart Grip"],
    ["divert", "Send to reject", "Divert RejectLane ToReject RejectBin RouteReject RejectCmd SortReject"],
    [
      "ticket",
      "Requested ticket",
      "Ticket RequestNo PickID PickTicket TargetID RequestID TransferID RobotTicket",
    ],
    [
      "good",
      "Good count",
      "Good Accepted GoodParts GoodCount PassCount CountGood TotalGood AcceptedCount OKCount",
    ],
    [
      "scrap",
      "Reject count",
      "Scrap Rejected RejectCount ScrapCount FailCount CountBad CountReject TotalReject Rejects BadCount RejectedCount",
    ],
    [
      "booked",
      "Credited ticket",
      "Booked LastPosted LastCredited LastCreditedID BookedID LastBooked LastCounted LastCountedID CreditID PostedID LastProcessedID",
    ],
    ["phase", "Phase or idle flag", "Phase Status State Step Stage MachineState Idle Done AtHome JobDone"],
  ];
  const normalize = (s) => s.toUpperCase().replaceAll("_", "");
  const roles = rows.map(([key, label, suggestions], i) => ({
    key,
    label,
    aliases: suggestions.split(" ").map(normalize),
    out: i >= 14,
    index: i >= 14 ? i - 14 : i,
    logical: i < 12 || (i >= 14 && i < 18),
  }));
  const numeric = ["INT", "UINT", "DINT", "UDINT", "SINT", "USINT", "BYTE", "WORD", "DWORD"];
  const direction = (v) => v.scope === "VAR_OUTPUT" || (v.scope === "VAR" && v.written);
  const canBind = (v, r) =>
    direction(v) === r.out &&
    (v.type === "BOOL" ? r.logical || r.key === "phase" : !r.logical && numeric.includes(v.type));
  function empty(block) {
    return {
      format: "cellproof.signals.v1",
      pou: block.name,
      kind: block.kind,
      signals: {},
      constants: Object.create(null),
    };
  }
  function connect(mapping, role, port, invert = false) {
    if (!port) {
      delete mapping.signals[role.key];
      return;
    }
    if (!canBind(port, role)) throw Error("Incompatible port for " + role.label + ".");
    mapping.signals[role.key] = { name: port.raw, type: port.type, invert: Boolean(invert) };
    delete mapping.constants[port.raw];
  }
  function propose(block) {
    const map = empty(block),
      used = new Set();
    const ports = block.ports.filter(
      (v) =>
        v.scope !== "VAR" || (block.kind === "PROGRAM" && !block.ports.some((p) => p.scope === "VAR_OUTPUT")),
    );
    for (const role of roles) {
      const choices = ports.filter(
        (v) => !used.has(v.key) && canBind(v, role) && role.aliases.includes(normalize(v.key)),
      );
      const direct = ports.filter(
        (v) =>
          !used.has(v.key) &&
          canBind(v, role) &&
          role.aliases.includes(
            normalize(v.raw.replace(/^(?:IN_|OUT_|[diqboxnu]{1,2}_|(?:di|do|ui|i|o|q|x|n|b)(?=[A-Z]))/, "")),
          ),
      );
      const match = choices.length ? choices : direct;
      if (match.length === 1) {
        connect(map, role, match[0]);
        used.add(match[0].key);
      }
    }
    return map;
  }
  function bind(block, map) {
    const record = (x) => x && typeof x === "object" && !Array.isArray(x);
    if (
      !record(map) ||
      Object.keys(map).length !== 5 ||
      map.format !== "cellproof.signals.v1" ||
      map.kind !== block.kind ||
      typeof map.pou !== "string" ||
      !/^[_a-z]\w*$/i.test(map.pou) ||
      !record(map.signals) ||
      !record(map.constants)
    )
      throw Error("A matching CellProof signal map is required.");
    const ports = new Map(block.ports.map((v) => [v.key, v]));
    const inputs = [],
      outputs = [],
      used = new Set();
    const take = (name) => {
      const v = typeof name === "string" && ports.get(name.toUpperCase());
      if (!v) throw Error("The mapped port " + String(name) + " is missing. Check the declarations.");
      if (used.has(v.key)) throw Error("Port " + v.raw + " is mapped twice.");
      used.add(v.key);
      return v;
    };
    for (const k of Object.keys(map.signals))
      if (!roles.some((r) => r.key === k)) throw Error("Unknown signal " + k + ".");
    for (const r of roles) {
      const link = map.signals[r.key];
      if (link === undefined) {
        if (r.out) throw Error("Map “" + r.label + "” to a declared output.");
        continue;
      }
      if (!record(link) || Object.keys(link).length !== 3)
        throw Error("Invalid mapping for " + r.label + ".");
      const v = take(link.name);
      if (
        v.type !== link.type ||
        !canBind(v, r) ||
        typeof link.invert !== "boolean" ||
        (link.invert && v.type !== "BOOL")
      )
        throw Error(v.raw + " no longer matches " + r.label + ". Check type and direction.");
      if (r.out && !v.written) throw Error(v.raw + " is never assigned by this controller.");
      (r.out ? outputs : inputs).push({
        v,
        role: r.index,
        inverted: link.invert,
        idle: r.key === "phase" && v.type === "BOOL",
      });
    }
    for (const [name, value] of Object.entries(map.constants).sort(([a], [b]) =>
      a < b ? -1 : a > b ? 1 : 0,
    )) {
      const v = take(name);
      if (direction(v) || v.type === "TIME" || ![0, 1].includes(value))
        throw Error("Use 0 or 1 for an unused input.");
      inputs.push({ v, role: null, value });
    }
    for (const v of block.ports)
      if (v.scope === "VAR_INPUT" && !used.has(v.key))
        throw Error("Map the input " + v.raw + " or choose an explicit constant.");
    return { inputs, outputs };
  }
  function setup(text, mapping) {
    const block = CellST.parse(text);
    const map = mapping || propose(block);
    const links = bind(block, map);
    const cache = new Map();
    function executable(period) {
      if (!cache.has(period)) cache.set(period, CellST.compile(block, links, period));
      return cache.get(period);
    }
    return {
      block,
      map,
      links,
      executable,
      run: (job) => CellSim.custom(executable(job.scan), job),
      tape: (job, rows) =>
        CellSim.scanTape(
          executable(job.scan),
          rows.map((r) => r.slice(10, 24)),
        ),
    };
  }
  function adapter(block, map) {
    const { inputs, outputs } = bind(block, map);
    const id = block.name.toUpperCase(),
      wrap = "CP_ADAPTED_" + id;
    const time =
      "    __CURRENT_TIME.tv_sec = a->ms / 1000;\n    __CURRENT_TIME.tv_nsec = (a->ms % 1000) * 1000000;";
    const load = inputs
      .map(
        ({ v, role, inverted, value }) =>
          "    p->" +
          v.key +
          ".value = " +
          (inverted ? "!" : "") +
          (role === null ? String(value) : "x[" + role + "]") +
          ";",
      )
      .join("\n");
    const read = outputs
      .map(
        ({ v, role, inverted, idle }) =>
          "    y[" +
          role +
          "] = " +
          (inverted ? "!" : "") +
          "p->" +
          v.key +
          ".value" +
          (idle ? " ? 5 : 0" : "") +
          ";",
      )
      .join("\n");
    return [
      "// MATIEC process-image adapter. Compile with -DCP_SCAN_MS=<period in ms>.",
      "// The original Structured Text is compiled separately and never rewritten.",
      "#include <stdlib.h>",
      '#include "iec_std_lib.h"',
      '#include "accessor.h"',
      '#include "POUS.h"',
      '#include "POUS.c"',
      "TIME __CURRENT_TIME;",
      "typedef struct { " + id + "_data__ plc; int ms; } " + wrap + ";",
      "void *cp_create(void) {",
      "    " + wrap + " *a = calloc(1, sizeof *a);",
      "    if (a) " + id + "_init__(&a->plc, 0);",
      "    return a;",
      "}",
      "void cp_destroy(void *a) { free(a); }",
      "void cp_scan(void *state, const int *x, int *y) {",
      "    " + wrap + " *a = state;",
      "    " + id + "_data__ *p = &a->plc;",
      time,
      load,
      "    " + id + "_body__(p);",
      read,
      "    a->ms += CP_SCAN_MS;",
      "}",
      "",
    ].join("\n");
  }
  globalThis.CellAdapter = Object.freeze({
    roles,
    canBind,
    propose,
    connect,
    bind,
    setup,
    adapter,
    empty,
    direction,
  });
})();
