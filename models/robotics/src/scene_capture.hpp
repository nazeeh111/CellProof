#pragma once
// Independent Pose_V stream from the running Gazebo scene. A service
// acknowledgement alone does not establish that a model reached a pose.
#include "trajectory.hpp"
#include <array>
#include <chrono>
#include <condition_variable>
#include <cstdint>
#include <functional>
#include <gz/msgs/pose_v.pb.h>
#include <gz/transport/Node.hh>
#include <iomanip>
#include <mutex>

class SceneCapture {
  using Vector = std::array<double, 9>;
  std::mutex mu;
  std::condition_variable changed;
  Vector seen{};
  int64_t stamp = -1;
  std::ofstream csv;
  std::function<void(const gz::msgs::Pose_V &)> receive;

  void sample(const gz::msgs::Pose_V &msg) {
    Vector p{};
    unsigned present = 0;
    for (const auto &pose : msg.pose()) {
      const int i = pose.name() == "slide" ? 0 : pose.name() == "tool" ? 1 :
                    pose.name() == "carrier" ? 2 : -1;
      if (i < 0) continue;
      const auto &q = pose.orientation();
      if (std::abs(q.w() - 1) + std::abs(q.x()) + std::abs(q.y()) + std::abs(q.z()) > 1e-9)
        return;
      p[i*3]=pose.position().x();
      p[i*3+1]=pose.position().y();
      p[i*3+2]=pose.position().z();
      present |= 1u << i;
    }
    if (present != 7) return;
    const auto &time = msg.header().stamp();
    const int64_t ns = static_cast<int64_t>(time.sec()) * 1000000000 + time.nsec();
    std::lock_guard<std::mutex> lock(mu);
    if (ns > stamp) {
      stamp = ns;
      seen = p;
      changed.notify_all();
    }
  }

public:
  explicit SceneCapture(const std::string &path) {
    if (!path.empty()) {
      csv.open(path);
      if (!csv) throw std::runtime_error("Cannot open scene observation file");
      csv << "ms,gazebo_ns,slide_x,slide_y,slide_z,tool_x,tool_y,tool_z,carrier_x,carrier_y,carrier_z\n"
          << std::setprecision(17);
    }
    receive = [this](const gz::msgs::Pose_V &p) { sample(p); };
  }

  void subscribe(gz::transport::Node &node) {
    if (!node.Subscribe("/world/inspection/pose/info", receive))
      throw std::runtime_error("Pose observation subscription failed");
    std::unique_lock<std::mutex> lock(mu);
    if (!changed.wait_for(lock, std::chrono::seconds(12), [&] { return stamp >= 0; }))
      throw std::runtime_error("No scene observations");
  }

  void check(const Frame &f) {
    const Vector want={0,f.y,0,0,f.y,-f.z,f.px,f.py,f.pz};
    std::unique_lock<std::mutex> lock(mu);
    const auto after=stamp;
    auto matches = [&] {
      if (stamp <= after) return false;
      for (size_t i=0; i<seen.size(); ++i)
        if (!std::isfinite(seen[i]) || std::abs(seen[i]-want[i]) > 1e-8) return false;
      return true;
    };
    if (!changed.wait_for(lock,std::chrono::seconds(6),matches))
      throw std::runtime_error("Pose readback mismatch at " + std::to_string(f.ms) + " ms");
    if (csv.is_open()) {
      csv << f.ms << ',' << stamp;
      for (const auto v : seen) csv << ',' << v;
      csv << '\n';
      if (!csv) throw std::runtime_error("Writing scene observation failed");
    }
  }
};
