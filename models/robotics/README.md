# Recorded robot replay

This optional package consumes a completed simulation trace. It publishes observations only on the recorded joint-state topic. There is no robot driver, controller manager, actuator command topic or trajectory-execution client. Run the integration in a separate network namespace. The primary benchmark does not depend on ROS or Gazebo.

## Verified files and offline checks

- [The fixed trace](../../evidence/incidents/restart/repaired.json) provides 496 scans. The [trajectory](assets/trajectory.csv) contains the inferred slide, extension and carrier positions. Smooth lift, translation and return interpolate the service progress. This is a kinematic display, not a force model. The carrier is hidden below the scene after the last return.
- [The ROS 2 recording](../../evidence/ros2/recorded.mcap) contains 4,464 CDR messages on nine observation topics. The synthetic epoch starts at one second. The two transform relationships are base to slide and slide to tool. A third transform tracks the carrier. Both PLC count series and the measured counts share the same physical trajectory.
- Install mcap 1.7.0 and mcap-ros2-support 0.7.0 for `make bag`. The [exporter](../bag.py) reopens the file, checks CRCs, every topic, sample, timestamp, sequence, count and transform, and independently decodes JointState and Int32 payloads. Compare with the [record](../../evidence/ros2/recorded.json).
- `make models` compiles the trajectory parser with a plain C++17 compiler. `python3 -m checks.clearance` uses the URDF to compare swept axis-aligned tool envelopes with the base between consecutive recorded poses. It also tests an inserted obstruction. Adjacent joint geometry is excluded. This geometric check does not test contact dynamics or certify clearances.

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
