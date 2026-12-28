#pragma once
#include <algorithm>
#include <cmath>
#include <fstream>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>

struct Frame {
  int ms;
  double y, z, px, py, pz;
  int id, good, rejects;
};
inline std::vector<Frame> load_track(const std::string &filename) {
  std::ifstream csv(filename);
  std::string row;
  if (!std::getline(csv, row) ||
      row != "ms,y_travel,z_extension,carrier_x,carrier_y,carrier_z,id,"
             "credited_good,credited_reject")
    throw std::runtime_error("Unexpected trajectory format");
  std::vector<Frame> track;
  while (std::getline(csv, row)) {
    if (std::count(row.begin(), row.end(), ',') != 8)
      throw std::runtime_error("Column count");
    std::replace(row.begin(), row.end(), ',', ' ');
    std::istringstream line(row);
    Frame r{};
    std::string extra;
    if (!(line >> r.ms >> r.y >> r.z >> r.px >> r.py >> r.pz >> r.id >>
          r.good >> r.rejects) ||
        (line >> extra) || r.ms < 0 || r.ms > 9450 ||
        (!track.empty() && r.ms <= track.back().ms) ||
        !std::isfinite(r.y + r.z + r.px + r.py + r.pz) ||
        std::abs(r.y) > .108 || r.z < 0 || r.z > .036 || r.px < 0 ||
        r.px > .24 || std::abs(r.py) > .108 || r.pz > 0.11 || r.pz < -1 ||
        r.id < 0 || r.id > 6 || r.good < 0 || r.rejects < 0)
      throw std::runtime_error("Invalid or out-of-bounds trajectory row");
    track.push_back(r);
  }
  if (track.empty() || track.front().ms != 0)
    throw std::runtime_error("Missing start");
  return track;
}
