#include "cdm/overlay.hpp"

#include <algorithm>
#include <array>
#include <cmath>

namespace cdm {

namespace {

/// Warm (near) to cool (far), a five-stop ramp.
std::array<std::uint8_t, 3> range_colour(float t) {
  static const float stops[5][3] = {
      {255, 60, 40}, {255, 190, 30}, {120, 230, 80}, {40, 190, 230}, {70, 80, 240}};
  t = std::clamp(t, 0.f, 1.f) * 4.f;
  const int i = std::min(static_cast<int>(t), 3);
  const float f = t - static_cast<float>(i);
  std::array<std::uint8_t, 3> c{};
  for (std::size_t k = 0; k < 3; ++k) {
    c[k] = static_cast<std::uint8_t>(std::lround(stops[i][k] + f * (stops[i + 1][k] - stops[i][k])));
  }
  return c;
}

void fill_square(RgbImage& img, int cx, int cy, int radius, const std::array<std::uint8_t, 3>& colour) {
  for (int y = std::max(cy - radius, 0); y <= std::min(cy + radius, img.height - 1); ++y) {
    for (int x = std::max(cx - radius, 0); x <= std::min(cx + radius, img.width - 1); ++x) {
      std::copy(colour.begin(), colour.end(), img.pixel(x, y));
    }
  }
}

}  // namespace

RgbImage draw_overlay(const RgbImage& image, const LidarScan& scan, const LidarEdges& edges, const Camera& camera,
                      const Pose& T_cam_lidar, const OverlayOptions& options) {
  RgbImage out = image;
  if (options.draw_all_points) {
    for (const Eigen::Vector3f& p : scan.points) {
      const auto px = camera.project(T_cam_lidar, p.cast<double>());
      if (!px) continue;
      const float t = (p.norm() - options.near_m) / (options.far_m - options.near_m);
      fill_square(out, static_cast<int>(std::lround(px->x())), static_cast<int>(std::lround(px->y())),
                  options.point_radius, range_colour(t));
    }
  }
  if (options.draw_edges) {
    for (Eigen::Index i = 0; i < edges.size(); ++i) {
      const auto px = camera.project(T_cam_lidar, edges.points.col(i).cast<double>());
      if (!px) continue;
      const int x = static_cast<int>(std::lround(px->x()));
      const int y = static_cast<int>(std::lround(px->y()));
      const bool across = (edges.kinds[static_cast<std::size_t>(i)] & kAcrossRings) != 0;
      const bool along = (edges.kinds[static_cast<std::size_t>(i)] & kAlongRing) != 0;
      std::array<std::uint8_t, 3> colour = {255, 255, 255};   // along a ring: vertical outline
      if (across) colour = along ? std::array<std::uint8_t, 3>{255, 120, 255} : std::array<std::uint8_t, 3>{60, 255, 255};
      fill_square(out, x, y, options.edge_radius, {0, 0, 0});
      fill_square(out, x, y, options.edge_radius - 1, colour);
    }
  }
  return out;
}

}  // namespace cdm
