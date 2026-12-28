// ROS 2 Jazzy, MoveIt 2 and Gazebo Harmonic. Recorded poses only.
#include "trajectory.hpp"
#include <ament_index_cpp/get_package_share_directory.hpp>
#include <moveit/planning_scene/planning_scene.hpp>
#include <rclcpp/rclcpp.hpp>
#include <sensor_msgs/msg/joint_state.hpp>
#include <urdf_parser/urdf_parser.h>
#if __has_include(<srdfdom/model.hpp>)
#include <srdfdom/model.hpp>
#else
#include <srdfdom/model.h>
#endif
#include <chrono>
#include <cstdlib>
#include <gz/msgs/boolean.pb.h>
#include <gz/msgs/pose_v.pb.h>
#include <gz/transport/Node.hh>
#include <iostream>
#include <thread>

std::string read_text(const std::string &path) {
  std::ifstream input(path);
  if (!input)
    throw std::runtime_error("Missing model");
  std::ostringstream out;
  out << input.rdbuf();
  return out.str();
}

void set_pose(gz::transport::Node &sim, const Frame &f) {
  gz::msgs::Pose_V poses;
  auto add = [&](const char *name, double x, double y, double z) {
    auto p = poses.add_pose();
    p->set_name(name);
    p->mutable_position()->set_x(x);
    p->mutable_position()->set_y(y);
    p->mutable_position()->set_z(z);
    p->mutable_orientation()->set_w(1.0);
  };
  add("slide", 0, f.y, 0);
  add("tool", 0, f.y, -f.z);
  add("carrier", f.px, f.py, f.pz);
  gz::msgs::Boolean reply;
  bool accepted = false;
  if (!sim.Request("/world/inspection/set_pose_vector", poses, 2000, reply,
                   accepted) ||
      !accepted || !reply.data())
    throw std::runtime_error("Gazebo rejected recorded poses");
}

int main(int argc, char **argv) {
  setenv("ROS_AUTOMATIC_DISCOVERY_RANGE", "LOCALHOST", 1);
  setenv("GZ_IP", "127.0.0.1", 1);
  setenv("GZ_PARTITION", "cellproof_replay", 1);
  rclcpp::init(argc, argv);
  int rc = 0;
  try {
    auto node = std::make_shared<rclcpp::Node>("cellproof_replay");
    const auto dir =
        ament_index_cpp::get_package_share_directory("cellproof_replay") +
        "/assets/";
    const auto trace = load_track(node->declare_parameter<std::string>(
        "trajectory", dir + "trajectory.csv"));
    auto robot = urdf::parseURDF(read_text(dir + "sorter.urdf"));
    auto semantics = std::make_shared<srdf::Model>();
    if (!robot ||
        !semantics->initString(*robot, read_text(dir + "sorter.srdf")))
      throw std::runtime_error("Robot description could not be loaded");
    planning_scene::PlanningScene scene(robot, semantics);
    auto state = scene.getCurrentState();
    state.setVariablePosition("y_travel", 0.25);
    state.update();
    if (state.satisfiesBounds())
      throw std::runtime_error("Travel limit negative control failed");
    for (const auto &f : trace) {
      state.setVariablePosition("y_travel", f.y);
      state.setVariablePosition("z_extension", f.z);
      state.update();
      if (!state.satisfiesBounds() || scene.isStateColliding(state, "", true))
        throw std::runtime_error("Invalid configuration at " +
                                 std::to_string(f.ms) + " ms");
    }
    const bool animate = node->declare_parameter<bool>("gazebo", false);
    std::unique_ptr<gz::transport::Node> sim;
    if (animate)
      sim = std::make_unique<gz::transport::Node>();
    auto pub = node->create_publisher<sensor_msgs::msg::JointState>(
        "/cellproof/recorded_joint_states", 10);
    const auto wall = std::chrono::steady_clock::now();
    const auto epoch = node->now();
    for (const Frame &f : trace) {
      if (!rclcpp::ok())
        throw std::runtime_error("Replay interrupted");
      std::this_thread::sleep_until(wall + std::chrono::milliseconds(f.ms));
      sensor_msgs::msg::JointState msg;
      msg.header.stamp = epoch + rclcpp::Duration::from_nanoseconds(
                                     static_cast<int64_t>(f.ms) * 1000000);
      msg.name = {"y_travel", "z_extension"};
      msg.position = {f.y, f.z};
      pub->publish(msg);
      if (sim)
        set_pose(*sim, f);
      rclcpp::spin_some(node);
    }
    std::cout
        << "Checked " << trace.size()
        << " sampled configurations and published recorded joint states.\n";
  } catch (const std::exception &e) {
    std::cerr << e.what() << '\n';
    rc = 1;
  }
  rclcpp::shutdown();
  return rc;
}
