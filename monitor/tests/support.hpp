#pragma once
// Helpers shared by the tests: hand-built lidar scans and temporary folders.

#include <cstdint>
#include <system_error>
#include <unistd.h>

#include <cmath>
#include <filesystem>
#include <fstream>
#include <functional>
#include <string>
#include <vector>

#include "cdm/lidar.hpp"
#include "cdm/objective.hpp"
#include "cdm/se3.hpp"
#include "cdm/synthetic.hpp"

namespace cdm::testing {

/// Range along a ray from the lidar origin, or a negative number for no return.
using RangeFunction = std::function<double(const Vec3& direction)>;

/// Sweep a 64-ring lidar over the forward sector and store the returns in
/// KITTI's order: each ring from straight ahead round to the left, then from
/// the right back to straight ahead.
inline LidarScan sweep(const RangeFunction& range_of, double sector_deg = 60.0, int rings = 64) {
  LidarScan scan;
  const double step_deg = 0.18;
  const int half_steps = static_cast<int>(sector_deg / step_deg);
  for (int ring = 0; ring < rings; ++ring) {
    const double elevation = deg2rad(2.0 - 26.8 * ring / (rings - 1));
    auto shoot = [&](double azimuth_deg) {
      const double azimuth = deg2rad(azimuth_deg);
      const Vec3 direction(std::cos(elevation) * std::cos(azimuth), std::cos(elevation) * std::sin(azimuth),
                           std::sin(elevation));
      const double range = range_of(direction);
      if (range > 0.0) scan.points.emplace_back((range * direction).cast<float>());
    };
    for (int k = 0; k <= half_steps; ++k) shoot(0.5 * step_deg + k * step_deg);
    for (int k = half_steps; k >= 0; --k) shoot(-0.5 * step_deg - k * step_deg);
  }
  return scan;
}

/// Flat ground 1.7 m below the sensor, out to 60 m.
inline double ground_range(const Vec3& d) {
  if (d.z() >= -1e-9) return -1.0;
  const double t = -1.7 / d.z();
  return t < 60.0 ? t : -1.0;
}

/// Ground, a wall across the road at `wall_x`, and an upright board at `board_x`
/// spanning y in [-1, 1] from the ground up to height `board_top` in the lidar
/// frame. The default top is 0.5 m below the sensor, low enough for the upper
/// lasers to see over it.
inline RangeFunction board_scene(double board_x, double wall_x, double board_top = -0.5) {
  return [=](const Vec3& d) -> double {
    double best = ground_range(d);
    if (d.x() > 1e-9) {
      const double t_wall = wall_x / d.x();
      const Vec3 on_wall = t_wall * d;
      if (on_wall.z() >= -1.7 && (best < 0.0 || t_wall < best)) best = t_wall;
      const double t_board = board_x / d.x();
      const Vec3 on_board = t_board * d;
      if (std::abs(on_board.y()) <= 1.0 && on_board.z() >= -1.7 && on_board.z() <= board_top &&
          (best < 0.0 || t_board < best)) {
        best = t_board;
      }
    }
    return best;
  };
}

inline void write_velodyne_bin(const std::string& path, const LidarScan& scan) {
  std::ofstream out(path, std::ios::binary);
  for (const Eigen::Vector3f& p : scan.points) {
    const float record[4] = {p.x(), p.y(), p.z(), 0.5f};
    out.write(reinterpret_cast<const char*>(record), sizeof(record));
  }
}

/// The first `count` ray-traced frames, with edges already extracted.
inline std::vector<Frame> synthetic_frames(const SyntheticRig& rig, std::size_t count,
                                           const LidarEdgeParams& lidar = {}, const ImageEdgeParams& image = {}) {
  std::vector<Frame> frames;
  for (std::size_t i = 0; i < count; ++i) {
    const SyntheticFrame s = synthetic_frame(rig, i + 1);
    frames.push_back(make_frame(s.image, s.scan, lidar, image));
  }
  return frames;
}

/// Image settings that also build the wide map, with the reach from the paper.
inline ImageEdgeParams with_wide_map() {
  ImageEdgeParams params;
  params.wide_gamma = 0.98f;
  return params;
}

/// A folder under the system temp directory that is removed when the object dies.
class TempDir {
 public:
  explicit TempDir(const std::string& name)
      : path_(std::filesystem::temp_directory_path() / ("cdm_" + name + "_" + std::to_string(::getpid()))) {
    std::filesystem::remove_all(path_);
    std::filesystem::create_directories(path_);
  }
  ~TempDir() {
    std::error_code ignored;
    std::filesystem::remove_all(path_, ignored);
  }
  TempDir(const TempDir&) = delete;
  TempDir& operator=(const TempDir&) = delete;

  const std::filesystem::path& path() const { return path_; }
  std::string file(const std::string& name) const { return (path_ / name).string(); }

 private:
  std::filesystem::path path_;
};

}  // namespace cdm::testing
