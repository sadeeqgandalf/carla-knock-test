#include "cdm/objective.hpp"

#include <algorithm>
#include <cstdint>
#include <utility>

namespace cdm {

Frame make_frame(const RgbImage& image, const LidarScan& scan, const LidarEdgeParams& lidar_params,
                 const ImageEdgeParams& image_params) {
  Frame frame;
  EdgeMapPair maps = camera_edge_map_pair(image, image_params);
  frame.edges = std::move(maps.sharp);
  frame.wide_edges = std::move(maps.wide);
  frame.lidar = depth_discontinuities(scan, lidar_params);
  return frame;
}

bool all_have_wide_maps(FrameSpan frames) {
  return std::all_of(frames.begin(), frames.end(), [](const Frame& frame) { return frame.has_wide_map(); });
}

Alignment alignment(FrameSpan frames, const Camera& camera, const Pose& T_cam_lidar, EdgeMap map, int every,
                    Outlines outlines) {
  const Eigen::Matrix<float, 3, 4> M = camera.lidar_to_pixel(T_cam_lidar).cast<float>();
  const float min_depth = static_cast<float>(kMinDepthM);

  Alignment total;
  for (const Frame& frame : frames) {
    const CameraEdgeMaps& maps = map == EdgeMap::kWide && frame.has_wide_map() ? frame.wide_edges : frame.edges;
    const FloatImage& vertical = maps.for_ring_steps();
    const FloatImage& horizontal = maps.for_cross_steps();
    const bool one_map = &vertical == &horizontal;
    const bool fair = maps.level > 0.f;   // surroundings subtracted: rewards go both ways and average out to nothing
    if (vertical.width < 2 || vertical.height < 2) continue;
    const float max_x = static_cast<float>(vertical.width - 1);
    const float max_y = static_cast<float>(vertical.height - 1);
    const Eigen::Index n = frame.lidar.size();
    double score = 0.0;
    long in_view = 0;
    for (Eigen::Index i = 0; i < n; i += every) {
      const float x = frame.lidar.points(0, i);
      const float y = frame.lidar.points(1, i);
      const float z = frame.lidar.points(2, i);
      const float depth = M(2, 0) * x + M(2, 1) * y + M(2, 2) * z + M(2, 3);
      if (depth < min_depth) continue;
      const float u = (M(0, 0) * x + M(0, 1) * y + M(0, 2) * z + M(0, 3)) / depth;
      const float v = (M(1, 0) * x + M(1, 1) * y + M(1, 2) * z + M(1, 3)) / depth;
      if (u < 0.f || v < 0.f || u > max_x || v > max_y) continue;
      const std::uint8_t kind = frame.lidar.kinds[static_cast<std::size_t>(i)];
      const bool along = (kind & kAlongRing) != 0 && outlines != Outlines::kLevel;
      const bool across = (kind & kAcrossRings) != 0 && outlines != Outlines::kUpright;
      if (outlines != Outlines::kAll && !along && !across) continue;
      float reward = 0.f;
      if (one_map) {
        reward = sample_bilinear(vertical, u, v);
      } else {
        if (along) reward = sample_bilinear(vertical, u, v);
        if (across) {
          const float level_edge = sample_bilinear(horizontal, u, v);
          // Taking the larger, or cutting off at zero, would pay a point for landing on nothing in particular.
          reward = !fair ? std::max(reward, level_edge) : along ? 0.5f * (reward + level_edge) : level_edge;
        }
      }
      score += static_cast<double>(frame.lidar.weights(i) * reward);
      ++in_view;
    }
    total.score += score;
    total.points_in_view += in_view;
  }
  return total;
}

}  // namespace cdm
