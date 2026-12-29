# Supply an already provisioned local image as REPLAY_BASE for an offline build.
ARG REPLAY_BASE=dependencies
FROM ros:jazzy-ros-base-noble AS dependencies
SHELL ["/bin/bash", "-o", "pipefail", "-c"]
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential python3-colcon-common-extensions ros-jazzy-moveit-core \
    ros-jazzy-ros-gz-sim ros-jazzy-rosbag2-storage-mcap ros-jazzy-ros2bag \
    ros-jazzy-rosbag2-py ros-jazzy-tf2-ros-py ros-jazzy-tf2-msgs \
    ros-jazzy-sensor-msgs ros-jazzy-urdf ros-jazzy-srdfdom \
    && rm -rf /var/lib/apt/lists/*

FROM ${REPLAY_BASE}
SHELL ["/bin/bash", "-o", "pipefail", "-c"]
WORKDIR /ws
COPY CMakeLists.txt package.xml src/cellproof_replay/
COPY src/ src/cellproof_replay/src/
COPY assets/ src/cellproof_replay/assets/
RUN source /opt/ros/jazzy/setup.bash && colcon build --packages-select cellproof_replay --cmake-args -DCMAKE_BUILD_TYPE=Release
COPY run.bash audit.bash observer.py ./
ENV ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST ROS_DOMAIN_ID=81 GZ_IP=127.0.0.1 GZ_PARTITION=cellproof_replay
ENTRYPOINT ["bash", "/ws/run.bash"]
