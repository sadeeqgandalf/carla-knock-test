#pragma once
// Drawing lidar points onto the camera image, for looking at a calibration.

#include "cdm/camera.hpp"
#include "cdm/image.hpp"
#include "cdm/lidar.hpp"
#include "cdm/se3.hpp"

namespace cdm {

struct OverlayOptions {
  float near_m = 4.0f;    ///< range drawn in the warmest colour
  float far_m = 45.0f;    ///< range drawn in the coolest colour
  int point_radius = 1;   ///< every lidar point is a (2r+1) square
  int edge_radius = 2;    ///< depth-edge points are drawn larger
  bool draw_all_points = true;
  bool draw_edges = true;
};

/// Camera image with the lidar sweep drawn on top. Colour shows range. The
/// depth-edge points the alignment score uses are drawn larger: white for steps
/// along a ring (vertical outlines), cyan for steps across rings (horizontal
/// outlines), pink where both apply.
RgbImage draw_overlay(const RgbImage& image, const LidarScan& scan, const LidarEdges& edges, const Camera& camera,
                      const Pose& T_cam_lidar, const OverlayOptions& options = {});

}  // namespace cdm
