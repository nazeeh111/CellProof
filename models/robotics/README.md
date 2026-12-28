# Recorded robot replay

This optional package consumes a completed simulation trace. It publishes observations only on the recorded joint-state topic. There is no robot driver, controller manager, actuator command topic or trajectory-execution client. Run the integration in a separate network namespace. The primary benchmark does not depend on ROS or Gazebo.

## Verified files and offline checks

- [The fixed trace](../../evidence/incidents/restart/repaired.json) provides 496 scans. The [trajectory](assets/trajectory.csv) contains the inferred slide, extension and carrier positions. Smooth lift, translation and return interpolate the service progress. This is a kinematic display, not a force model. The carrier is hidden below the scene after the last return.
- [The ROS 2 recording](../../evidence/ros2/recorded.mcap) contains 4,464 CDR messages on nine observation topics. The synthetic epoch starts at one second. The two transform relationships are base to slide and slide to tool. A third transform tracks the carrier. Both PLC count series and the measured counts share the same physical trajectory.
- Install mcap 1.7.0 and mcap-ros2-support 0.7.0 for `make bag`. The [exporter](../bag.py) reopens the file, checks CRCs, every topic, sample, timestamp, sequence, count and transform, and independently decodes JointState and Int32 payloads. Compare with the [record](../../evidence/ros2/recorded.json).
- `make models` compiles the trajectory parser with a plain C++17 compiler. `python3 -m checks.clearance` uses the URDF to compare swept axis-aligned tool envelopes with the base between consecutive recorded poses. It also tests an inserted obstruction. Adjacent joint geometry is excluded. This geometric check does not test contact dynamics or certify clearances.

The [continuous speed check](../../docs/motion.md) uses the full programmed stroke law and URDF limits. It can detect a velocity peak hidden by sampling. The service profile is a kinematic approximation. Command latency, pause timing and rounded scan positions can affect the finite differences in a recording.

## Reconstruct the incident from the recording

Run `make recording` with Python 3.10 or later. The [independent reader](../../checks/recording.py) uses only the Python standard library. It consumes the uncompressed MCAP data section, the URDF, SRDF and SDF. It does not load the controller, the exporter, the trajectory CSV or the incident JSON. It checks each message time and sequence, signed link displacement, joint limits, finite differences of joint positions and the workpiece position over each receiving tray at the first sample showing the deposit. The negative controls reverse an axis, swap the tray, shift a timestamp, alter a count and corrupt the chunk.

The [result](../../evidence/ros2/reconciliation.json) shows that at 1,070 ms the original count changes to two good pieces with receipt 1 still displayed and one good piece deposited. The corrected count remains one. The first observations of the three deposits occur at 560, 1,290 and 1,960 ms. These times are on the 10 ms sampling grid. The underlying events at 554, 1,287 and 1,954 ms come from the separate simulation trace. The recording by itself cannot identify a hidden controller assignment or certify the operating sequence.

This reader targets just the three message types and the uncompressed data layout in this fixture. Use `make bag` with the MCAP libraries to regenerate the file and read its indexed contents. Both checks use recorded observations.

## ROS 2 Jazzy, MoveIt 2 and Gazebo Harmonic

The following is an integration recipe. The ROS graph, planning scene and Gazebo service were **not run** on the build host. The C++ node first tests an out-of-range configuration, then asks MoveIt to check every sampled configuration against its bounds and planning scene. Only then does it replay recorded states. The SRDF excludes adjacent link pairs. Gazebo receives poses of static display models through its world service. An acknowledgement confirms the service call only. Playback does not feed the controller.

From the repository root on a machine with a Linux container engine, build the optional dependencies and use isolated runs.

~~~sh
docker build -t cellproof-replay models/robotics
docker run --rm --network none cellproof-replay
docker run --rm --network none cellproof-replay scene
docker run --rm --network none -v "$PWD/evidence/ros2/recorded.mcap:/recorded.mcap:ro" cellproof-replay bag
~~~

The image recipe uses the Jazzy base tag and distribution packages, so its dependencies may change. No container image or test log is presented as verified runtime evidence. Upstream interface references are [MoveIt planning scenes](https://moveit.picknik.ai/main/doc/examples/planning_scene/planning_scene_tutorial.html), [the Harmonic pose service](https://github.com/gazebosim/gz-sim/blob/gz-sim8/src/systems/user_commands/UserCommands.cc) and [MCAP](https://github.com/foxglove/mcap).
