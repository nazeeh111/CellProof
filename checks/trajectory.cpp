#include "../models/robotics/src/trajectory.hpp"
#include <iostream>
int main(int argc, char **argv) {
  if (argc != 2)
    return 2;
  try {
    const auto rows = load_track(argv[1]);
    std::cout << rows.size() << " recorded poses, final counts "
              << rows.back().good << ", " << rows.back().rejects << "\n";
    return 0;
  } catch (const std::exception &e) {
    std::cerr << e.what() << "\n";
    return 1;
  }
}
