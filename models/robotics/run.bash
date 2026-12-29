#!/usr/bin/env bash
set -eo pipefail
source /opt/ros/jazzy/setup.bash
source /ws/install/setup.bash
# The recording is simulation data. Never publish it on a plant network.
if [[ "$1" = "audit" ]]; then
    exec bash /ws/audit.bash /results
fi
if [[ "$1" = "bag" ]]; then
    exec ros2 bag info --storage mcap /recorded.mcap
fi
if [[ "$1" = "scene" ]]; then
    gz sim -s -r /ws/install/cellproof_replay/share/cellproof_replay/assets/cell.sdf &
    server=$!
    trap 'kill "$server" 2>/dev/null || true; wait "$server" 2>/dev/null || true' EXIT
    for n in {1..30}; do
        if gz service -l | grep -Fxq '/world/inspection/set_pose_vector'; then
            ros2 run cellproof_replay inspect_trace --ros-args -p gazebo:=true
            exit 0
        fi
        sleep 1
    done
    echo "Gazebo pose service did not appear" >&2
    exit 1
fi
exec ros2 run cellproof_replay inspect_trace
