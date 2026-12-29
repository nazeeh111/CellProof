// ROS 2 Jazzy, MoveIt 2 and Gazebo Harmonic. Recorded poses only.
#include "trajectory.hpp"
#include "scene_capture.hpp"
#include <moveit_msgs/msg/collision_object.hpp>
#include <shape_msgs/msg/solid_primitive.hpp>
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
  if (!sim.Request("/world/inspection/set_pose_vector/blocking", poses, 5000, reply,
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
    state.setToDefaultValues();
    state.update();
    // An obstacle through the pickup pad must collide. Remove it and
    // require the original planning scene to pass before any publication.
    moveit_msgs::msg::CollisionObject box;
    box.header.frame_id = robot->getRoot()->name;
    box.id = "injected_obstruction";
    box.operation = box.ADD;
    shape_msgs::msg::SolidPrimitive shape;
    shape.type = shape.BOX;
    shape.dimensions = {0.012,0.012,0.010};
    geometry_msgs::msg::Pose pose;
    pose.orientation.w = 1;
    pose.position.x = 0.24;
    pose.position.z = 0.1115;
    box.primitives.push_back(shape);
    box.primitive_poses.push_back(pose);
    if (scene.isStateColliding(state) || !scene.processCollisionObjectMsg(box) ||
        !scene.isStateColliding(state))
      throw std::runtime_error("Planning scene did not detect the test obstacle");
    box.operation = box.REMOVE;
    if (!scene.processCollisionObjectMsg(box) || scene.isStateColliding(state))
      throw std::runtime_error("Test obstacle could not be removed");
    const auto measured = node->declare_parameter<std::string>("move_capture", "");
    std::ofstream poses;
    if (!measured.empty()) {
      poses.open(measured);
      if (!poses) throw std::runtime_error("Cannot write MoveIt observations");
      poses << "ms,tool_x,tool_y,tool_z,bounds,collision\n" << std::setprecision(17);
    }
    for (const auto &f : trace) {
      state.setVariablePosition("y_travel", f.y);
      state.setVariablePosition("z_extension", f.z);
      state.update();
      const Eigen::Vector3d xyz = state.getGlobalLinkTransform("tool").translation();
      if (std::abs(xyz.x()) > 1e-9 || std::abs(xyz.y()-f.y) > 1e-9 ||
          std::abs(xyz.z()+f.z) > 1e-9)
        throw std::runtime_error("Signed MoveIt tool transform mismatch");
      const auto bounded = state.satisfiesBounds();
      const auto collision = scene.isStateColliding(state, "", true);
      if (!bounded || collision)
        throw std::runtime_error("Invalid configuration at " +
                                 std::to_string(f.ms) + " ms");
      if (poses.is_open()) {
        poses << f.ms << ',' << xyz.x() << ',' << xyz.y() << ',' << xyz.z()
              << ',' << bounded << ',' << collision << '\n';
        if (!poses) throw std::runtime_error("MoveIt recording failed");
      }
    }
    if (poses.is_open()) poses.close();
    const bool animate = node->declare_parameter<bool>("gazebo", false);
    const auto path = node->declare_parameter<std::string>("capture", "");
    SceneCapture feedback(path);
    std::unique_ptr<gz::transport::Node> sim;
    if (animate) {
      sim = std::make_unique<gz::transport::Node>();
      feedback.subscribe(*sim);
    }
    auto pub = node->create_publisher<sensor_msgs::msg::JointState>(
        "/cellproof/recorded_joint_states", 10);
    if (node->declare_parameter<bool>("observer", false)) {
      for (int i=0; i<200 && !pub->get_subscription_count(); ++i)
        std::this_thread::sleep_for(std::chrono::milliseconds(50));
      if (pub->get_subscription_count()!=1)
        throw std::runtime_error("Expected one isolated ROS subscriber");
    }
    const auto wall = std::chrono::steady_clock::now();
    // Use the synthetic recording clock. These are not measurements of jitter.
    const rclcpp::Time epoch(1, 0, RCL_ROS_TIME);
    for (const Frame &f : trace) {
      if (!rclcpp::ok())
        throw std::runtime_error("Replay interrupted");
      std::this_thread::sleep_until(wall + std::chrono::milliseconds(f.ms));
      sensor_msgs::msg::JointState msg;
      msg.header.stamp = epoch + rclcpp::Duration::from_nanoseconds(
                                     static_cast<int64_t>(f.ms) * 1000000);
      msg.header.frame_id = "base";
      msg.name = {"y_travel", "z_extension"};
      msg.position = {f.y, f.z};
      pub->publish(msg);
      if (sim) {
        set_pose(*sim, f);
        feedback.check(f);
      }
      rclcpp::spin_some(node);
    }
    if (!pub->wait_for_all_acked(std::chrono::seconds(5)))
      throw std::runtime_error("Unacknowledged joint states");
    std::cout << "MoveIt bounds, collision obstacle and signed tool controls passed.\n";
    if (sim)
      std::cout << "Gazebo observed all " << trace.size() << " commanded pose triples.\n";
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
