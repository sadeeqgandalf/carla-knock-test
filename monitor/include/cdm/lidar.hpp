#pragma once
// Lidar scans and the depth-discontinuity ("edge") points taken from them.

#include <cstdint>
#include <string>
#include <vector>

#include <Eigen/Core>

namespace cdm {

/// One lidar sweep in the sensor frame, in the order the sensor reported it.
/// The order matters: consecutive points in a ring are neighbours in angle.
struct LidarScan {
  std::vector<Eigen::Vector3f> points;
  std::vector<float> shine;   ///< how much light came back, 0 to 1, for each point. May be empty: only the network uses it
};

/// Read a KITTI Velodyne file: little-endian float32 records of x, y, z, reflectance.
LidarScan read_velodyne_bin(const std::string& path);

/// Ring (laser) index for each point.
///
/// KITTI stores a sweep one laser after another. Within a laser the azimuth
/// atan2(y, x) increases, starting just past zero (straight ahead), running
/// round the left side to the back, and returning to zero from the right. A new
/// laser therefore starts wherever the azimuth crosses zero going upward. The
/// jump from +180 to -180 degrees at the back is the middle of a ring, not its end.
std::vector<int> split_rings(const LidarScan& scan);

/// Where one laser sits and where it points. While the head turns, its beam sweeps out a cone, so all of
/// its returns satisfy z = height + slope * (horizontal distance).
struct Laser {
  float height = 0.f;   ///< metres above the scan's origin
  float slope = 0.f;    ///< tangent of its angle above the horizon
  float leftover = 0.f; ///< metres between its returns and that cone, root mean square
  bool known = false;   ///< false if its returns do not lie on one cone
};

/// Measure every laser from its own returns, given the ring of each point.
///
/// A real lidar does not shine from a single point. In the HDL-64E that KITTI used, the upper 32 lasers sit
/// 20 cm above the origin and the lower 32 sit 12 cm above it. Seen from the origin, one laser therefore seems
/// to point at a different angle for every distance: 0.6 degrees between something at 9 metres and the road
/// 17 metres away, which is twice the gap between two rings.
///
/// A laser that sees only level ground has all its returns at one distance, where any height fits. It takes
/// the height of the nearest laser that could be measured, or zero if there is none.
std::vector<Laser> measure_lasers(const LidarScan& scan, const std::vector<int>& ring);

/// Which pair of neighbours produced an edge point.
enum EdgeKind : std::uint8_t {
  kAlongRing = 1,     ///< step between neighbours on the same laser ring: a vertical outline in the image
  kAcrossRings = 2,   ///< step between neighbouring lasers: a horizontal outline in the image
};

/// Where to put an edge point. An object's true outline lies somewhere between the last beam that hit it and
/// the first beam that missed.
enum class EdgePlace {
  kHit,        ///< on the last hit, which is always inside the object
  kBoundary,   ///< half-way to the neighbouring return as seen from the scan's origin. Right only if the lasers
               ///< sit there, as in a simulator. In a real lidar they do not, and it can move the point the wrong way
  kBeam,       ///< half-way to where the neighbouring beam passes, traced from its own laser
};

struct LidarEdgeParams {
  float min_jump_m = 0.30f;         ///< smallest range step that counts as an edge
  float max_jump_m = 20.0f;         ///< steps are clipped here before weighting
  float weight_exponent = 0.5f;     ///< weight = jump^exponent

  /// A flat surface seen at a shallow angle (a road, a long wall) also shows a
  /// range step between neighbours, but there the neighbour on the other side
  /// is closer by a similar amount. A step is kept only if the opposite
  /// neighbour exists and is not closer by more than jump / smoothness_ratio.
  /// Zero turns the test off and keeps every step, as in Levinson and Thrun.
  float smoothness_ratio = 3.0f;

  EdgePlace place = EdgePlace::kHit;

  bool along_ring = true;     ///< look for steps between azimuth neighbours
  bool across_rings = true;   ///< look for steps between neighbouring lasers

  float max_neighbour_gap_deg = 0.45f;   ///< along a ring: neighbours further apart in azimuth are ignored
  float max_column_offset_deg = 0.20f;   ///< across rings: largest azimuth mismatch between the two points
  float max_ring_gap_deg = 1.2f;         ///< across rings: largest elevation difference between the two points, or lasers with kBeam
  float min_range_m = 2.5f;              ///< drops returns from the vehicle itself
  float max_range_m = 80.0f;
};

/// Points that sit on the near side of a depth step, with a weight that grows
/// with the size of the step. These are where an object ends and the background
/// begins, so they should land on brightness edges in the camera image.
struct LidarEdges {
  Eigen::Matrix3Xf points;            ///< one column per edge point, lidar frame
  Eigen::VectorXf weights;
  std::vector<std::uint8_t> kinds;    ///< EdgeKind flags per point

  Eigen::Index size() const { return points.cols(); }
};

LidarEdges depth_discontinuities(const LidarScan& scan, const LidarEdgeParams& params = {});

/// How the vehicle moved while the lidar was turning, in the lidar frame.
struct SweepMotion {
  Eigen::Vector3f velocity = Eigen::Vector3f::Zero();   ///< metres per second: forward, left, up
  float yaw_rate = 0.f;                                 ///< radians per second, positive turning left
  float period_s = 0.1f;                                ///< time for one full turn
  bool clockwise = true;                                ///< seen from above; KITTI's Velodyne is clockwise
};

/// Where a point would have been measured had the lidar looked everywhere at the instant it faced straight ahead.
Eigen::Vector3f at_photo_time(const Eigen::Vector3f& point, const SweepMotion& motion);

/// Move every edge point to where it would have been measured had the whole
/// sweep been taken at the instant the lidar faced straight ahead, which is when
/// KITTI triggers the camera.
///
/// A clockwise lidar sees the left side before that instant and the right side
/// after it. While driving forward both sides then slide the same way in the
/// image, which looks like a camera turned sideways. The correction runs on the
/// edge points, after they are found, because neighbours along a ring are only
/// neighbours in the order the sensor measured them.
void correct_sweep(LidarEdges& edges, const SweepMotion& motion);

}  // namespace cdm
