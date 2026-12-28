# Executable Structured Text projects

The controller bundle contains eight independent examples of a simulated inspection line. Each directory contains original.st and repaired.st, a readable change.patch between those files and the job in scenario.json. Both sources are complete IEC projects. Each combines the SortCell function block with the Commissioning program, a 10 ms periodic task, a resource and the VirtualLine configuration. No located variables, device mappings, machine addresses or drivers are supplied.

For the matching twin, get the [source repository](https://github.com/nazeeh111/CellProof). Install the native build prerequisites in its README. Run these commands in the repository root.

~~~sh
make projects
out/iec/restart/original
out/iec/restart/repaired
out/iec/edge/original --trace
~~~

The build verifies each bundled file against the editable materials. It compiles both IEC configurations for each scenario with MATIEC. Each standalone executable contains a fixed work order, a virtual process image and a simulated millisecond clock. No Python or compiler is needed to run a built executable on the same platform. Each program begins from a newly initialized controller and runs through the entire work order and idle tail. A zero exit status indicates that the simulation completed. An original can still violate the commissioning requirements.

The default output shows scan and workpiece counts. With --trace, T records the generated task period in nanoseconds and the number of invocations. S records a full scan in the same order as the native JSON trace. E gives a plant event with its integer event type. The field order and event names are declared in cellproof/runtime.py.

The independent check on each executable compares every scan and event with the archived failure or repair, then evaluates the unmodified requirements. It also tests a deliberate task-period mismatch. The wider timing study varies the simulated scan directly around the same compiled function block. These separate executable projects verify the 10 ms archive. No result measures a hardware scheduler or a real-time deadline.

Edit the function blocks in controllers/ or examples/ in a working copy. Task.st is the shared task declaration. Use the commissioning command to propose changes and the separate checker to review them. Only compile trusted source. To regenerate a copy of the source package from the current examples, run python3 -m tools.controller_projects.
