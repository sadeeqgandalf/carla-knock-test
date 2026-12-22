#pragma once
// The alignment score: how well lidar depth edges land on camera brightness edges.

#include <cstddef>
#include <vector>

#include "cdm/camera.hpp"
#include "cdm/image.hpp"
#include "cdm/lidar.hpp"
#include "cdm/se3.hpp"

namespace cdm {

/// Everything the score needs from one camera image and one lidar sweep.
/// Both halves are computed once per frame and reused for every candidate
/// calibration, which is what makes testing hundreds of candidates cheap.
struct Frame {
  CameraEdgeMaps edges;        ///< sharp maps: short reach, the ones the monitor reads
  CameraEdgeMaps wide_edges;   ///< wide maps for the optional two-step search; empty by default
  LidarEdges lidar;

  bool has_wide_map() const { return !wide_edges.vertical.empty(); }
};

/// Which of a frame's edge maps a score reads.
enum class EdgeMap { kSharp, kWide };

/// Which lidar outlines a score counts. An outline only feels a slide across itself: a pole notices a camera
/// turned sideways, a kerb one tilted up or down.
enum class Outlines { kAll, kUpright, kLevel };

Frame make_frame(const RgbImage& image, const LidarScan& scan, const LidarEdgeParams& lidar_params = {},
                 const ImageEdgeParams& image_params = {});

/// Non-owning view of consecutive frames.
class FrameSpan {
 public:
  FrameSpan() = default;
  FrameSpan(const Frame* first, std::size_t count) : first_(first), count_(count) {}
  FrameSpan(const std::vector<Frame>& frames) : first_(frames.data()), count_(frames.size()) {}  // NOLINT: implicit on purpose

  const Frame* begin() const { return first_; }
  const Frame* end() const { return first_ + count_; }
  std::size_t size() const { return count_; }
  bool empty() const { return count_ == 0; }
  const Frame& operator[](std::size_t i) const { return first_[i]; }

 private:
  const Frame* first_ = nullptr;
  std::size_t count_ = 0;
};

struct Alignment {
  double score = 0.0;         ///< sum over edge points of weight * edge map value
  long points_in_view = 0;    ///< edge points that landed inside the image
};

/// Project every lidar edge point with the candidate extrinsic and add up the
/// camera edge strength found underneath, weighted by the size of the depth step.
/// A step along a ring is a vertical outline and reads the vertical edge map; a
/// step across rings reads the horizontal one; a point that is both takes the
/// larger, or their average if the maps have had their surroundings subtracted.
/// Higher means the two sensors agree better. A frame built without a wide map
/// answers a request for it with its sharp map.
/// `every` = 4 looks at every fourth point only, for a quarter of the work.
Alignment alignment(FrameSpan frames, const Camera& camera, const Pose& T_cam_lidar, EdgeMap map = EdgeMap::kSharp,
                    int every = 1, Outlines outlines = Outlines::kAll);

inline double alignment_score(FrameSpan frames, const Camera& camera, const Pose& T_cam_lidar,
                              EdgeMap map = EdgeMap::kSharp, int every = 1) {
  return alignment(frames, camera, T_cam_lidar, map, every).score;
}

/// True when every frame carries a wide map.
bool all_have_wide_maps(FrameSpan frames);

}  // namespace cdm
