FROM ros:jazzy-ros-base-noble
SHELL ["/bin/bash", "-o", "pipefail", "-c"]
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential python3-colcon-common-extensions ros-jazzy-moveit-core \
    ros-jazzy-ros-gz-sim ros-jazzy-rosbag2-storage-mcap ros-jazzy-ros2bag \
    ros-jazzy-sensor-msgs ros-jazzy-urdf ros-jazzy-srdfdom \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /ws
COPY CMakeLists.txt package.xml src/cellproof_replay/
COPY src/ src/cellproof_replay/src/
COPY assets/ src/cellproof_replay/assets/
RUN source /opt/ros/jazzy/setup.bash && colcon build --packages-select cellproof_replay
COPY run.bash /ws/run.bash
ENV ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST ROS_DOMAIN_ID=81 GZ_IP=127.0.0.1 GZ_PARTITION=cellproof_replay
ENTRYPOINT ["bash", "/ws/run.bash"]
