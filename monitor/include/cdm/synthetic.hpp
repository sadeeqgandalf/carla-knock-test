#pragma once
// A small ray-traced world seen by a simulated camera and a simulated lidar.
// It gives the tests and the `cdm demo` command frames whose true calibration
// is known exactly, with no dataset to download.

#include <cstdint>

#include "cdm/camera.hpp"
#include "cdm/image.hpp"
#include "cdm/lidar.hpp"
#include "cdm/se3.hpp"

namespace cdm {

struct SyntheticRig {
  Camera camera;
  Pose T_cam_lidar;   ///< the true extrinsic used to render every frame
};

/// A camera about half the size of KITTI's and a 64-ring lidar mounted a little
/// above and behind it, with the lidar's x forward, y left, z up.
SyntheticRig synthetic_rig();

struct SyntheticFrame {
  RgbImage image;
  LidarScan scan;   ///< stored ring by ring in KITTI's order
};

/// Render one scene: flat ground, a far wall, and a handful of upright boards
/// at random depths, each a different shade of grey. The seed picks the layout.
SyntheticFrame synthetic_frame(const SyntheticRig& rig, std::uint64_t seed);

}  // namespace cdm
