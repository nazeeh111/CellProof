# Recorded robot replay

This optional package consumes a completed simulation trace. It publishes observations only on the recorded joint-state topic. There is no robot driver, controller manager, actuator command topic or trajectory-execution client. Run the integration in a separate network namespace. The primary benchmark does not depend on ROS or Gazebo.

## Verified files and offline checks

- [The fixed trace](../../evidence/incidents/restart/repaired.json) provides 496 scans. The [trajectory](assets/trajectory.csv) contains the inferred slide, extension and carrier positions. Smooth lift, translation and return interpolate the service progress. This display interpolates positions without a force model. The carrier is hidden below the scene after the last return.
- [The ROS 2 recording](../../evidence/ros2/recorded.mcap) contains 4,464 CDR messages on nine observation topics. The synthetic epoch starts at one second. The two transform relationships are base to slide and slide to tool. A third transform tracks the carrier. Both PLC count series and the measured counts share the same physical trajectory.
- Install mcap 1.7.0 and mcap-ros2-support 0.7.0 for `make bag`. The [exporter](../bag.py) reopens the file, checks CRCs, every topic, sample, timestamp, sequence, count and transform, and independently decodes JointState and Int32 payloads. Compare with the [record](../../evidence/ros2/recorded.json).
- `make models` compiles the trajectory parser with a plain C++17 compiler. `python3 -m checks.clearance` uses the URDF to compare swept axis-aligned tool envelopes with the base between consecutive recorded poses. It also tests an inserted obstruction. Adjacent joint geometry is excluded. This geometric check does not test contact dynamics or certify clearances.

The [continuous speed check](../../docs/motion.md) uses the full programmed stroke law and URDF limits. It can detect a velocity peak hidden by sampling. The service profile is a kinematic approximation. Command latency, pause timing and rounded scan positions can affect the finite differences in a recording.

## Reconstruct the incident from the recording

Run `make recording` with Python 3.10 or later. The [independent reader](../../checks/recording.py) uses only the Python standard library. It consumes the uncompressed MCAP data section, the URDF, SRDF and SDF. It does not load the controller, the exporter, the trajectory CSV or the incident JSON. It checks each message time and sequence, signed link displacement, joint limits, finite differences of joint positions and the workpiece position over each receiving tray at the first sample showing the deposit. The negative controls reverse an axis, swap the tray, shift a timestamp, alter a count and corrupt the chunk.

The [result](../../evidence/ros2/reconciliation.json) shows that at 1,070 ms the original count changes to two good pieces with receipt 1 still displayed and one good piece deposited. The corrected count remains one. The first observations of the three deposits occur at 560, 1,290 and 1,960 ms. These times are on the 10 ms sampling grid. The underlying events at 554, 1,287 and 1,954 ms come from the separate simulation trace. The recording by itself cannot identify a hidden controller assignment or certify the operating sequence.

This reader targets just the three message types and the uncompressed data layout in this fixture. Use `make bag` with the MCAP libraries to regenerate the file and read its indexed contents. Both checks use recorded observations.

## ROS 2 Jazzy, MoveIt 2 and Gazebo Harmonic

Two isolated Linux arm64 runs exercised the ROS graph, MoveIt planning scene and Gazebo world service. The [runtime summary](../../evidence/ros2/live/live.json), [distribution packages](../../evidence/ros2/live/versions.tsv) and [Gazebo version](../../evidence/ros2/live/gazebo-version.txt) accompany the [readbacks](../../evidence/ros2/live). One observer subscribed before playback and verified all 496 joint messages. MoveIt checked bounds, detected an inserted obstruction, passed after its removal and reported the signed tool transform at every sample. The Gazebo subscriber matched the slide, tool and carrier against world observations after each pose command. A separate rosbag2 reader decoded 4,464 messages and made 1,488 tf2 lookups in each run.

The [first scene](../../evidence/ros2/live/scene.csv) and [repeat](../../evidence/ros2/live/scene-repeat.csv) preserve the two scene clocks. The other observation files matched byte for byte. The [console excerpt](../../evidence/ros2/live/audit.txt) omits two runtime log lines with variable process and clock labels. Run `make robot-readback` to check both captures with the independent Python decoder, including the extra credit at 1,070 ms. The decoder also tests the signed axes and carrier positions against the MCAP. It cannot authenticate the origin of the files.

The active container used a locally provisioned Jazzy and Gazebo dependency image with MoveIt 2.12.4. Its final build ran offline. The default Docker Hub base pull returned HTTP 403 on this host. Rebuilding the dependency stage from the moving public tags remains unverified. With access to the repositories, use the default build below or supply a corresponding local dependency image as `--build-arg REPLAY_BASE=your-image`.

~~~sh
docker build -t cellproof-replay models/robotics
mkdir -p out
dest=$(mktemp -d "$PWD/out/robot-run.XXXXXX")
docker run --rm --network none --cap-drop ALL --security-opt no-new-privileges \
  --mount "type=bind,src=$PWD/evidence/ros2/recorded.mcap,dst=/recorded.mcap,readonly" \
  --mount "type=bind,src=$dest,dst=/results" cellproof-replay audit
python3 -m checks.live --single "$dest"
~~~

Each scene timestamp is the simulator's local observation time. Comparisons use ordered observations and the recording's synthetic time. The robot and carrier are kinematic display models. No Gazebo state feeds the controller. No hardware, measured bus jitter, real-time deadline, trajectory execution or physical safety conclusion follows from this test.

Upstream references include [MoveIt planning scenes](https://moveit.picknik.ai/main/doc/examples/planning_scene/planning_scene_tutorial.html), [Gazebo world commands](https://github.com/gazebosim/gz-sim/blob/gz-sim8/src/systems/user_commands/UserCommands.cc) and [MCAP](https://github.com/foxglove/mcap).
