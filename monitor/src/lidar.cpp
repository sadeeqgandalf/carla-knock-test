#include "cdm/lidar.hpp"

#include <algorithm>
#include <cmath>
#include <cstddef>
#include <fstream>
#include <stdexcept>
#include <utility>
#include <vector>

namespace cdm {

namespace {
constexpr float kPiF = 3.14159265358979323846f;
}

LidarScan read_velodyne_bin(const std::string& path) {
  std::ifstream in(path, std::ios::binary | std::ios::ate);
  if (!in) throw std::runtime_error("cannot open lidar scan: " + path);
  const std::streamsize bytes = in.tellg();
  if (bytes < 0 || bytes % static_cast<std::streamsize>(4 * sizeof(float)) != 0) {
    throw std::runtime_error("lidar scan is not a whole number of x,y,z,r records: " + path);
  }
  in.seekg(0);
  std::vector<float> raw(static_cast<std::size_t>(bytes) / sizeof(float));
  in.read(reinterpret_cast<char*>(raw.data()), bytes);
  if (!in) throw std::runtime_error("short read on lidar scan: " + path);

  LidarScan scan;
  scan.points.reserve(raw.size() / 4);
  for (std::size_t i = 0; i + 3 < raw.size(); i += 4) {
    scan.points.emplace_back(raw[i], raw[i + 1], raw[i + 2]);
  }
  return scan;
}

std::vector<int> split_rings(const LidarScan& scan) {
  std::vector<int> ring(scan.points.size(), 0);
  int current = 0;
  float previous = 0.f;
  for (std::size_t i = 0; i < scan.points.size(); ++i) {
    const float azimuth = std::atan2(scan.points[i].y(), scan.points[i].x());
    // Upward zero crossing. The size check excludes the -180/+180 wrap, which
    // also changes sign but by nearly a full turn.
    if (i > 0 && previous < 0.f && azimuth >= 0.f && azimuth - previous < kPiF) ++current;
    ring[i] = current;
    previous = azimuth;
  }
  return ring;
}

LidarEdges depth_discontinuities(const LidarScan& scan, const LidarEdgeParams& params) {
  const std::size_t n = scan.points.size();
  constexpr int kNone = -1;
  constexpr int kColumns = 2000;   // 0.18 degrees per column, the sensor's azimuth step at 10 Hz
  constexpr float kColumnWidth = 2.f * kPiF / kColumns;

  std::vector<float> range(n), azimuth(n), elevation(n);
  for (std::size_t i = 0; i < n; ++i) {
    const Eigen::Vector3f& p = scan.points[i];
    range[i] = p.norm();
    azimuth[i] = std::atan2(p.y(), p.x());
    elevation[i] = range[i] > 0.f ? std::asin(std::clamp(p.z() / range[i], -1.f, 1.f)) : 0.f;
  }
  const std::vector<int> ring = split_rings(scan);
  const int rings = n > 0 ? ring.back() + 1 : 0;

  auto column_of = [&](std::size_t i) {
    const int c = static_cast<int>((azimuth[i] + kPiF) / kColumnWidth);
    return std::clamp(c, 0, kColumns - 1);
  };

  // Range image index: which point, if any, each laser returned in each azimuth column.
  std::vector<int> grid;
  if (params.across_rings) {
    grid.assign(static_cast<std::size_t>(rings) * kColumns, kNone);
    for (std::size_t i = 0; i < n; ++i) {
      if (range[i] < params.min_range_m) continue;
      grid[static_cast<std::size_t>(ring[i]) * kColumns + static_cast<std::size_t>(column_of(i))] = static_cast<int>(i);
    }
  }

  const float max_gap = params.max_neighbour_gap_deg * kPiF / 180.f;
  const float max_column_offset = params.max_column_offset_deg * kPiF / 180.f;
  const float max_ring_gap = params.max_ring_gap_deg * kPiF / 180.f;

  // Neighbour of i along its own ring, one step back (-1) or forward (+1).
  auto ring_neighbour = [&](std::size_t i, int direction) -> int {
    if (direction < 0 ? i == 0 : i + 1 >= n) return kNone;
    const std::size_t j = direction < 0 ? i - 1 : i + 1;
    if (ring[j] != ring[i] || range[j] < params.min_range_m) return kNone;
    float gap = std::abs(azimuth[j] - azimuth[i]);
    if (gap > kPiF) gap = 2.f * kPiF - gap;   // neighbours either side of the +-180 degree line
    if (gap > max_gap) return kNone;
    return static_cast<int>(j);
  };

  // Neighbour of i on the next laser up (-1) or down (+1), at the closest azimuth.
  auto laser_neighbour = [&](std::size_t i, int direction) -> int {
    const int r = ring[i] + direction;
    if (r < 0 || r >= rings) return kNone;
    const int c = column_of(i);
    int best = kNone;
    float best_offset = max_column_offset;
    for (int dc = -1; dc <= 1; ++dc) {
      const int cc = c + dc;
      if (cc < 0 || cc >= kColumns) continue;
      const int j = grid[static_cast<std::size_t>(r) * kColumns + static_cast<std::size_t>(cc)];
      if (j == kNone) continue;
      const float offset = std::abs(azimuth[static_cast<std::size_t>(j)] - azimuth[i]);
      if (offset <= best_offset) {
        best_offset = offset;
        best = j;
      }
    }
    if (best == kNone) return kNone;
    if (std::abs(elevation[static_cast<std::size_t>(best)] - elevation[i]) > max_ring_gap) return kNone;
    return best;
  };

  struct Step {
    float jump = 0.f;   ///< usable range step, 0 if none
    int toward = kNone; ///< the farther neighbour if the step is on one side only
  };

  // The usable range step at i given its two neighbours a and b on opposite sides.
  auto step_between = [&](std::size_t i, int a, int b) -> Step {
    auto one_sided = [&](int far, int other) -> float {
      if (far == kNone) return 0.f;
      const float jump = range[static_cast<std::size_t>(far)] - range[i];
      if (jump < params.min_jump_m) return 0.f;
      if (params.smoothness_ratio > 0.f) {
        if (other == kNone) return 0.f;
        const float other_jump = range[static_cast<std::size_t>(other)] - range[i];
        if (other_jump < -jump / params.smoothness_ratio) return 0.f;
      }
      return jump;
    };
    const float jump_a = one_sided(a, b);
    const float jump_b = one_sided(b, a);
    Step step;
    step.jump = std::max(jump_a, jump_b);
    // A thin object stands clear of the background on both sides; its point is
    // already centred and should not be moved.
    if (jump_a > 0.f && jump_b <= 0.f) step.toward = a;
    if (jump_b > 0.f && jump_a <= 0.f) step.toward = b;
    return step;
  };

  auto direction_of = [&](std::size_t i) -> Eigen::Vector3f { return scan.points[i] / range[i]; };

  std::vector<Eigen::Vector3f> kept;
  std::vector<float> weight;
  std::vector<std::uint8_t> kinds;
  for (std::size_t i = 0; i < n; ++i) {
    if (range[i] < params.min_range_m || range[i] > params.max_range_m) continue;
    float jump = 0.f;
    std::uint8_t kind = 0;
    Eigen::Vector3f direction = direction_of(i);
    Eigen::Vector3f shift = Eigen::Vector3f::Zero();
    auto absorb = [&](const Step& step, EdgeKind flag) {
      if (step.jump <= 0.f) return;
      kind |= flag;
      jump = std::max(jump, step.jump);
      if (step.toward != kNone) shift += 0.5f * (direction_of(static_cast<std::size_t>(step.toward)) - direction);
    };
    if (params.along_ring) absorb(step_between(i, ring_neighbour(i, -1), ring_neighbour(i, +1)), kAlongRing);
    if (params.across_rings) absorb(step_between(i, laser_neighbour(i, -1), laser_neighbour(i, +1)), kAcrossRings);
    if (kind == 0) continue;

    if (params.place_on_boundary) direction = (direction + shift).normalized();
    kept.push_back(range[i] * direction);
    weight.push_back(std::pow(std::min(jump, params.max_jump_m), params.weight_exponent));
    kinds.push_back(kind);
  }

  LidarEdges edges;
  edges.points.resize(3, static_cast<Eigen::Index>(kept.size()));
  edges.weights.resize(static_cast<Eigen::Index>(kept.size()));
  edges.kinds = std::move(kinds);
  for (std::size_t k = 0; k < kept.size(); ++k) {
    edges.points.col(static_cast<Eigen::Index>(k)) = kept[k];
    edges.weights(static_cast<Eigen::Index>(k)) = weight[k];
  }
  return edges;
}

void correct_sweep(LidarEdges& edges, const SweepMotion& motion) {
  const float seconds_per_radian = (motion.clockwise ? -1.f : 1.f) * motion.period_s / (2.f * kPiF);
  for (Eigen::Index i = 0; i < edges.points.cols(); ++i) {
    const Eigen::Vector3f p = edges.points.col(i);
    const float t = std::atan2(p.y(), p.x()) * seconds_per_radian;   // zero straight ahead
    const float turn = motion.yaw_rate * t;
    const float c = std::cos(turn);
    const float s = std::sin(turn);
    edges.points.col(i) = Eigen::Vector3f(c * p.x() - s * p.y(), s * p.x() + c * p.y(), p.z()) + motion.velocity * t;
  }
}

}  // namespace cdm
