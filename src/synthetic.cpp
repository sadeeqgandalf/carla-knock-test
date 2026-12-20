#include "cdm/synthetic.hpp"

#include <cmath>
#include <limits>
#include <vector>

#include "cdm/experiments.hpp"

namespace cdm {

namespace {

/// An upright rectangle facing the sensors, in the lidar frame (x forward, y left, z up).
struct Board {
  double x;             // distance ahead
  double y_min, y_max;  // left-right extent
  double z_min, z_max;  // bottom and top
  double shade;         // brightness 0..255
};

struct World {
  std::vector<Board> boards;
  double ground_z = -1.7;
  double wall_x = 32.0;
  double ground_shade = 70.0;
  double wall_shade = 150.0;
  double sky_shade = 215.0;
};

struct Hit {
  double range = std::numeric_limits<double>::infinity();
  double shade = 0.0;
  bool any = false;
};

/// Nearest surface along a ray, everything expressed in the lidar frame.
Hit trace(const World& world, const Vec3& origin, const Vec3& direction) {
  Hit hit;
  auto consider = [&](double t, double shade) {
    if (t > 1e-6 && t < hit.range) {
      hit.range = t;
      hit.shade = shade;
      hit.any = true;
    }
  };
  if (direction.z() < -1e-9) {
    const double t = (world.ground_z - origin.z()) / direction.z();
    const Vec3 p = origin + t * direction;
    if (p.x() < world.wall_x) consider(t, world.ground_shade);
  }
  if (direction.x() > 1e-9) {
    const double t = (world.wall_x - origin.x()) / direction.x();
    const Vec3 p = origin + t * direction;
    if (p.z() >= world.ground_z && p.z() < 12.0) consider(t, world.wall_shade);
    for (const Board& board : world.boards) {
      const double tb = (board.x - origin.x()) / direction.x();
      const Vec3 q = origin + tb * direction;
      if (q.y() >= board.y_min && q.y() <= board.y_max && q.z() >= board.z_min && q.z() <= board.z_max) {
        consider(tb, board.shade);
      }
    }
  }
  return hit;
}

World make_world(std::uint64_t seed) {
  Rng rng(seed * 2654435761ULL + 12345ULL);
  World world;
  const int count = 6;
  for (int i = 0; i < count; ++i) {
    Board board;
    board.x = rng.uniform(6.0, 22.0);
    const double centre = rng.uniform(-0.55, 0.55) * board.x;   // keeps it inside the field of view
    const double half_width = rng.uniform(0.35, 1.3);
    board.y_min = centre - half_width;
    board.y_max = centre + half_width;
    board.z_min = world.ground_z;
    board.z_max = world.ground_z + rng.uniform(1.1, 2.2);
    board.shade = (i % 2 == 0) ? rng.uniform(15.0, 45.0) : rng.uniform(225.0, 250.0);
    world.boards.push_back(board);
  }
  return world;
}

}  // namespace

SyntheticRig synthetic_rig() {
  SyntheticRig rig;
  rig.camera = Camera::pinhole(360.0, 360.0, 310.0, 94.0, 620, 188);
  // Lidar axes (x forward, y left, z up) to camera axes (x right, y down, z forward).
  rig.T_cam_lidar.R << 0.0, -1.0, 0.0,
                       0.0, 0.0, -1.0,
                       1.0, 0.0, 0.0;
  rig.T_cam_lidar.t = Vec3(0.0, -0.08, -0.27);
  return rig;
}

SyntheticFrame synthetic_frame(const SyntheticRig& rig, std::uint64_t seed) {
  const World world = make_world(seed);
  SyntheticFrame frame;

  // Camera: one ray per pixel, traced in the lidar frame.
  const Pose T_lidar_cam = rig.T_cam_lidar.inverse();
  const Camera& cam = rig.camera;
  frame.image = RgbImage(cam.width, cam.height);
  const double fx = cam.P(0, 0), fy = cam.P(1, 1), cx = cam.P(0, 2), cy = cam.P(1, 2);
  for (int v = 0; v < cam.height; ++v) {
    for (int u = 0; u < cam.width; ++u) {
      const Vec3 ray_cam((u - cx) / fx, (v - cy) / fy, 1.0);
      const Hit hit = trace(world, T_lidar_cam.t, T_lidar_cam.R * ray_cam);
      const auto shade = static_cast<std::uint8_t>(std::lround(hit.any ? hit.shade : world.sky_shade));
      std::uint8_t* px = frame.image.pixel(u, v);
      px[0] = px[1] = px[2] = shade;
    }
  }

  // Lidar: 64 lasers, 0.18 degree azimuth step, forward sector only. Each ring
  // is written the way KITTI stores it: from straight ahead round to the left,
  // then from the right back to straight ahead.
  const int rings = 64;
  const double top_deg = 2.0, bottom_deg = -24.8;
  const double step_deg = 0.18, sector_deg = 50.0;
  const int half_steps = static_cast<int>(sector_deg / step_deg);
  for (int ring = 0; ring < rings; ++ring) {
    const double elevation = deg2rad(top_deg + (bottom_deg - top_deg) * ring / (rings - 1));
    auto shoot = [&](double azimuth_deg) {
      const double azimuth = deg2rad(azimuth_deg);
      const Vec3 direction(std::cos(elevation) * std::cos(azimuth), std::cos(elevation) * std::sin(azimuth),
                           std::sin(elevation));
      const Hit hit = trace(world, Vec3::Zero(), direction);
      if (hit.any && hit.range < 80.0) frame.scan.points.emplace_back((hit.range * direction).cast<float>());
    };
    for (int k = 0; k <= half_steps; ++k) shoot(0.5 * step_deg + k * step_deg);
    for (int k = half_steps; k >= 0; --k) shoot(-0.5 * step_deg - k * step_deg);
  }
  return frame;
}

}  // namespace cdm
