#!/usr/bin/env bash
# Use only in a standalone container with --network none.
set -eo pipefail
source /opt/ros/jazzy/setup.bash
source /ws/install/setup.bash
export ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST ROS_DOMAIN_ID=81
export GZ_IP=127.0.0.1 GZ_PARTITION=cellproof_replay
export OMP_NUM_THREADS=1
observer="$(cd "$(dirname "$0")" && pwd)/observer.py"
dest="${1:-/results}"
assets=/ws/install/cellproof_replay/share/cellproof_replay/assets
mkdir -p "$dest"
if [[ ! -f /recorded.mcap || -e "$dest/ready" || -e "$dest/scene.csv" ]]; then
    echo 'Use the recorded bag and a new output directory.' >&2
    exit 2
fi
# Docker can expose inert tunnel devices even under --network none.
# Refuse any non-loopback interface with IFF_UP or a routable IPv4 entry.
test -e /sys/class/net/lo/flags
for flags in /sys/class/net/*/flags; do
    if [[ "$flags" != /sys/class/net/lo/flags ]] && (( $(cat "$flags") & 1 )); then
        echo 'Recorded replay requires a network-isolated container.' >&2
        exit 2
    fi
done
test "$(wc -l </proc/net/route)" -eq 1
gz sim -s -r "$assets/cell.sdf" > /tmp/cellproof-gazebo.log 2>&1 &
server_pid=$!
cleanup() {
    if [[ -n "${reader_pid:-}" ]]; then
        kill "$reader_pid" 2>/dev/null || true
        wait "$reader_pid" 2>/dev/null || true
    fi
    kill "$server_pid" 2>/dev/null || true
    wait "$server_pid" 2>/dev/null || true
}
trap cleanup EXIT
found=0
for n in {1..30}; do
    if gz service -l | grep -Fx '/world/inspection/set_pose_vector/blocking' >/dev/null; then
        found=1
        break
    fi
    sleep 1
done
if [[ "$found" != 1 ]]; then
    cat /tmp/cellproof-gazebo.log >&2
    echo "Gazebo scene service unavailable" >&2
    exit 1
fi
python3 "$observer" listen "$assets/trajectory.csv" "$dest" &
reader_pid=$!
for n in {1..30}; do
    if [[ -f "$dest/ready" ]]; then break; fi
    sleep 1
done
test -f "$dest/ready"
ros2 run cellproof_replay inspect_trace --ros-args -p gazebo:=true -p observer:=true -p "capture:=$dest/scene.csv" -p "move_capture:=$dest/moveit.csv"
wait "$reader_pid"
reader_pid=
python3 "$observer" verify "$assets/trajectory.csv" "$dest"
gz sim --versions > "$dest/gazebo-version.txt"
dpkg-query -W ros-jazzy-moveit-core ros-jazzy-gz-sim-vendor ros-jazzy-rosbag2-storage-mcap ros-jazzy-rclcpp ros-jazzy-tf2-ros > "$dest/versions.tsv"
