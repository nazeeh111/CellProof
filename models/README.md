# Engineering models

## Mechanical

![Recorded gantry with camera, conveyor and trays](../docs/cell.png)

Edit [design.py](design.py) to change the common solids. Dimensions are in millimetres. The carrier center starts at x = 0 and seats at x = 240. The conveyor surface is at z = 60. The gantry moves along y between the good tray at +108 and reject tray at −108. The vertical slide extends 36 mm downward. These are illustrative commissioning dimensions. The files have no manufacturing tolerances or validated load ratings.

- [OpenSCAD](mechanical/sorter.scad) exposes the lateral and vertical poses and the carrier position. It includes the optional workpiece.
- [STEP](mechanical/sorter.step) is a multi-solid AP203 exchange view at home position. Rollers use closed 32-sided sections. [Parts](mechanical/parts.csv) records primitive type, center, dimensions and group for each of 69 solids.
- [Robot assets](robotics/assets) convert those coordinates to metres. [The renderer](../studio/scene.js) projects the same geometry and positions a single displayed carrier on the recorded service path.

Regenerate with `make models`. The common geometry generator overwrites generated model files. Keep personal OpenSCAD edits in another file or edit the generator itself. A station change also requires an explicit change to the native plant and its reviewed contract. Those are deliberately separate.

`node checks/cad.cjs` reopens the STEP file using [occt-import-js](https://github.com/kovacsv/occt-import-js/tree/41e470890ae0f9dc69ac50ffd5fc73e03576f4eb). Point OCCT_JS at its dist/occt-import-js.js. The check compares solid bounds, positive signed mesh volume, edge multiplicity and analytical volume against the source list. The [import record](../evidence/step-import.json) reports 69 solids and 1,500 triangles. Summed solid volume is not a union volume or a mass estimate.

## Between scans

The [motion study](../docs/motion.md) compares the cubic transfer path with the axis speeds in the URDF. A slow sequence of scans can hide a peak beyond the speed limit. Run `make motion` for the 5,148 matched comparisons and `make motion-parity` to check the renderer. The speed check is distinct from the PLC acceptance contract and the collision check.

## Electrical

![Signal testbench](electrical/signals.svg)

[Editable netlist](electrical/signals.cir) · [Register mapping](electrical/io.csv) · [ngspice measurements](../evidence/electrical/measurements.json)

The ngspice fixture has two loaded sensor nodes and two ideal voltage-driven inductive loads. To repeat, run `make electrical` with ngspice on PATH or set NGSPICE to its executable. The fixture needs only built-in primitives. The check predicts ten values independently using the parallel-resistance RC time constant and the winding L/R time constant. The optical glitch peaks at about 0.424 V, below the 2 V modeled threshold. The belt-load current reaches 10% roughly 11.51 ms after switch-off.

The [sensitivity case](../evidence/electrical/sensitivity.json) rounds that decay time up to 12 ms and replays the interrupted lot with this alternate coast parameter. The two good pieces and one reject still reconcile. This is a parameter sensitivity test. Electrical current decay does not determine mechanical stopping time on its own. There is no coupled motor identification, wiring recommendation, physical protection design or hardware measurement here.
