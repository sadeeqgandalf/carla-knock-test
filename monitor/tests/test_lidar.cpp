#include <gtest/gtest.h>

#include <algorithm>
#include <cmath>
#include <fstream>
#include <stdexcept>

#include "cdm/lidar.hpp"
#include "support.hpp"

using namespace cdm;
using cdm::testing::board_scene;
using cdm::testing::ground_range;
using cdm::testing::sweep;

namespace {

int ring_count(const LidarScan& scan) {
  const std::vector<int> ring = split_rings(scan);
  return ring.empty() ? 0 : ring.back() + 1;
}

struct KindCounts {
  int along = 0;
  int across = 0;
};

KindCounts count_kinds(const LidarEdges& edges) {
  KindCounts counts;
  for (const std::uint8_t kind : edges.kinds) {
    if (kind & kAlongRing) ++counts.along;
    if (kind & kAcrossRings) ++counts.across;
  }
  return counts;
}

}  // namespace

TEST(SplitRings, OneRingPerLaserInKittiOrder) {
  // Three lasers, each stored from just past 0 round to 180, then -180 back to 0.
  LidarScan scan;
  for (int laser = 0; laser < 3; ++laser) {
    for (int k = 0; k < 360; ++k) {
      const double azimuth = deg2rad(0.5 + k);
      const double wrapped = azimuth > kPi ? azimuth - 2.0 * kPi : azimuth;
      scan.points.emplace_back(static_cast<float>(10.0 * std::cos(wrapped)), static_cast<float>(10.0 * std::sin(wrapped)),
                               static_cast<float>(-laser));
    }
  }
  const std::vector<int> ring = split_rings(scan);
  ASSERT_EQ(ring.size(), 3u * 360u);
  for (std::size_t i = 0; i < ring.size(); ++i) EXPECT_EQ(ring[i], static_cast<int>(i / 360)) << "point " << i;
}

TEST(SplitRings, TheWrapAtTheBackDoesNotStartARing) {
  LidarScan scan;
  for (const double deg : {170.0, 175.0, 179.5, -179.5, -175.0, -170.0}) {
    scan.points.emplace_back(static_cast<float>(std::cos(deg2rad(deg))), static_cast<float>(std::sin(deg2rad(deg))), 0.f);
  }
  const std::vector<int> ring = split_rings(scan);
  EXPECT_TRUE(std::all_of(ring.begin(), ring.end(), [](int r) { return r == 0; }));
}

TEST(SplitRings, SimulatedSweepHasSixtyFourRings) {
  EXPECT_EQ(ring_count(sweep(board_scene(8.0, 20.0))), 64);
  EXPECT_EQ(ring_count(synthetic_frame(synthetic_rig(), 3).scan), 64);
}

TEST(SplitRings, EmptyScanIsFine) { EXPECT_TRUE(split_rings(LidarScan{}).empty()); }

TEST(DepthEdges, FlatGroundHasNone) {
  const LidarEdges edges = depth_discontinuities(sweep(ground_range));
  EXPECT_EQ(edges.size(), 0);
}

TEST(DepthEdges, WithoutTheSmoothnessTestFlatGroundIsFullOfFalseEdges) {
  LidarEdgeParams params;
  params.smoothness_ratio = 0.f;
  const LidarEdges edges = depth_discontinuities(sweep(ground_range), params);
  // Neighbouring lasers hit the road at ranges that differ by more than the
  // edge threshold once the road is a few metres away.
  EXPECT_GT(count_kinds(edges).across, 1000);
}

TEST(DepthEdges, BoardInFrontOfAWallIsOutlinedOnItsNearSide) {
  const LidarEdges edges = depth_discontinuities(sweep(board_scene(8.0, 20.0)));
  ASSERT_GT(edges.size(), 0);
  const KindCounts counts = count_kinds(edges);
  EXPECT_GT(counts.along, 20) << "left and right sides";
  EXPECT_GT(counts.across, 20) << "top";

  // Every edge point is on the board, not on the wall behind it.
  for (Eigen::Index i = 0; i < edges.size(); ++i) {
    EXPECT_NEAR(edges.points(0, i), 8.f, 1e-3f) << "edge point " << i << " is not on the board";
  }

  float widest = 0.f, highest = -10.f;
  for (Eigen::Index i = 0; i < edges.size(); ++i) {
    const std::uint8_t kind = edges.kinds[static_cast<std::size_t>(i)];
    if (kind & kAlongRing) widest = std::max(widest, std::abs(edges.points(1, i)));
    if (kind & kAcrossRings) highest = std::max(highest, edges.points(2, i));
  }
  // One azimuth step at 8 m is 2.5 cm; one ring step is about 6 cm.
  EXPECT_GT(widest, 1.0f - 0.03f);
  EXPECT_LE(widest, 1.0f);
  EXPECT_GT(highest, -0.5f - 0.07f);
  EXPECT_LE(highest, -0.5f);
}

TEST(DepthEdges, RingOnlyAndCrossOnlySwitchesSelectTheKind) {
  const LidarScan scan = sweep(board_scene(8.0, 20.0));
  LidarEdgeParams ring_only;
  ring_only.across_rings = false;
  LidarEdgeParams cross_only;
  cross_only.along_ring = false;
  const KindCounts ring = count_kinds(depth_discontinuities(scan, ring_only));
  const KindCounts cross = count_kinds(depth_discontinuities(scan, cross_only));
  EXPECT_GT(ring.along, 0);
  EXPECT_EQ(ring.across, 0);
  EXPECT_GT(cross.across, 0);
  EXPECT_EQ(cross.along, 0);
}

TEST(DepthEdges, WeightIsTheSquareRootOfTheRangeStep) {
  LidarEdgeParams ring_only;
  ring_only.across_rings = false;
  // Board 12 m in front of the wall; beams near the centre of the board's side see a step close to 12 m.
  const LidarEdges edges = depth_discontinuities(sweep(board_scene(8.0, 20.0)), ring_only);
  ASSERT_GT(edges.size(), 0);
  const float heaviest = edges.weights.maxCoeff();
  EXPECT_GT(heaviest, std::sqrt(11.5f));
  EXPECT_LT(heaviest, std::sqrt(13.5f));
}

TEST(DepthEdges, StepsAreClippedBeforeWeighting) {
  LidarEdgeParams params;
  params.max_jump_m = 4.f;
  const LidarEdges edges = depth_discontinuities(sweep(board_scene(8.0, 20.0)), params);
  ASSERT_GT(edges.size(), 0);
  EXPECT_LE(edges.weights.maxCoeff(), 2.f + 1e-5f);
}

TEST(DepthEdges, PlacingOnTheBoundaryMovesSidePointsOutward) {
  const LidarScan scan = sweep(board_scene(8.0, 20.0));
  LidarEdgeParams on_hit;
  on_hit.across_rings = false;
  LidarEdgeParams on_boundary = on_hit;
  on_boundary.place = EdgePlace::kBoundary;
  auto mean_half_width = [](const LidarEdges& e) {
    return e.points.row(1).cwiseAbs().mean();
  };
  const float hit = mean_half_width(depth_discontinuities(scan, on_hit));
  const float boundary = mean_half_width(depth_discontinuities(scan, on_boundary));
  // Half an azimuth step at 8 m is about 1.3 cm. The last hit lies inside the
  // board's edge at y = 1 and the halfway point lies within half a step of it.
  EXPECT_NEAR(boundary - hit, 0.0126f, 0.004f);
  EXPECT_LT(hit, 1.0f);
  EXPECT_NEAR(boundary, 1.0f, 0.014f);
}

namespace {

/// The board scene swept by lasers that sit above the scan's origin, like those of KITTI's lidar: the upper
/// half higher than the lower half, on ground that is not quite level. The returns are stored as they are in
/// a real scan, seen from the origin.
LidarScan sweep_from_two_heights(double upper, double lower, double board_x, double wall_x, double board_top) {
  LidarScan scan;
  for (int ring = 0; ring < 64; ++ring) {
    const double height = ring < 32 ? upper : lower;
    const double slope = std::tan(deg2rad(2.0 - 26.8 * ring / 63.0));
    auto shoot = [&](double azimuth_deg) {
      const double c = std::cos(deg2rad(azimuth_deg)), s = std::sin(deg2rad(azimuth_deg));
      double flat = slope < 0.0 ? (-1.7 + 0.1 * std::sin(deg2rad(5.0 * azimuth_deg)) - height) / slope : 1e9;   // the ground
      const auto hits = [&](double x, double top, double half_width) {
        const double d = x / c;
        return d < flat && height + slope * d <= top && std::abs(d * s) <= half_width ? d : flat;
      };
      flat = hits(wall_x, 1e9, 1e9);
      flat = hits(board_x, board_top, 1.0);
      if (flat < 60.0) scan.points.emplace_back(Vec3(flat * c, flat * s, height + slope * flat).cast<float>());
    };
    for (int k = 0; k <= 333; ++k) shoot(0.09 + 0.18 * k);
    for (int k = 333; k >= 0; --k) shoot(-0.09 - 0.18 * k);
  }
  return scan;
}

/// Average height of the points along the board's top edge, away from its corners.
float mean_top(const LidarScan& scan, EdgePlace place) {
  LidarEdgeParams params;
  params.along_ring = false;
  params.place = place;
  const LidarEdges edges = depth_discontinuities(scan, params);
  float sum = 0.f;
  int count = 0;
  for (Eigen::Index i = 0; i < edges.size(); ++i) {
    if (std::abs(edges.points(1, i)) < 0.9f && edges.points(2, i) > -1.f) sum += edges.points(2, i), ++count;
  }
  EXPECT_GT(count, 20) << "the top of the board should be outlined";
  return sum / static_cast<float>(count);
}

}  // namespace

TEST(MeasureLasers, FindsHeightAndAngleFromTheReturnsAlone) {
  const LidarScan scan = sweep_from_two_heights(0.20, 0.12, 6.0, 20.0, -0.5);
  const std::vector<Laser> lasers = measure_lasers(scan, split_rings(scan));
  ASSERT_EQ(lasers.size(), 64u);
  for (std::size_t k = 0; k < lasers.size(); ++k) {
    ASSERT_TRUE(lasers[k].known) << "laser " << k;
    EXPECT_NEAR(lasers[k].height, k < 32 ? 0.20f : 0.12f, 1e-3f) << "laser " << k;
    EXPECT_LT(lasers[k].leftover, 1e-3f) << "laser " << k;
    EXPECT_NEAR(lasers[k].slope, std::tan(deg2rad(2.0 - 26.8 * static_cast<double>(k) / 63.0)), 1e-3) << "laser " << k;
  }
}

TEST(MeasureLasers, OnLevelGroundALaserBorrowsTheHeightOfItsNeighbour) {
  // Lasers that see the board or the wall as well as the ground can be measured. The others only see a circle on the ground.
  const LidarScan scan = sweep(board_scene(8.0, 20.0));
  const std::vector<int> ring = split_rings(scan);
  const std::vector<Laser> lasers = measure_lasers(scan, ring);
  for (std::size_t i = 0; i < scan.points.size(); ++i) {
    const Laser& laser = lasers[static_cast<std::size_t>(ring[i])];
    ASSERT_TRUE(laser.known);
    EXPECT_NEAR(laser.height, 0.f, 1e-3f);
    EXPECT_NEAR(laser.height + laser.slope * std::hypot(scan.points[i].x(), scan.points[i].y()), scan.points[i].z(), 2e-3f);
  }
}

TEST(MeasureLasers, AdmitsWhenReturnsDoNotFitOneLaser) {
  const LidarScan scan = sweep_from_two_heights(0.20, 0.12, 6.0, 20.0, -0.5);
  std::vector<int> ring = split_rings(scan);
  for (int& r : ring) r /= 4;   // four lasers taken for one
  const std::vector<Laser> lasers = measure_lasers(scan, ring);
  EXPECT_TRUE(std::none_of(lasers.begin(), lasers.end(), [](const Laser& l) { return l.known; }));
  EXPECT_TRUE(measure_lasers(LidarScan{}, {}).empty());
}

TEST(DepthEdges, TracingTheBeamFindsTheEdgeWhereverTheLasersSit) {
  // Averaged over boards of several heights the outline should be right. On the last hit it is too low by
  // half the gap between two rings, 2.2 cm at 6 m.
  auto mean_error = [](double upper, double lower, EdgePlace place) {
    float sum = 0.f;
    for (int i = 0; i < 20; ++i) {
      const double top = -0.6 + 0.01 * i;
      sum += mean_top(sweep_from_two_heights(upper, lower, 6.0, 20.0, top), place) - static_cast<float>(top);
    }
    return sum / 20.f;
  };
  // Every laser at the origin, as in a simulator: both ways of going half-way work.
  EXPECT_NEAR(mean_error(0.0, 0.0, EdgePlace::kHit), -0.022f, 0.006f);
  EXPECT_NEAR(mean_error(0.0, 0.0, EdgePlace::kBoundary), 0.f, 0.006f);
  EXPECT_NEAR(mean_error(0.0, 0.0, EdgePlace::kBeam), 0.f, 0.006f);
  // Lasers 20 and 12 cm up, as in KITTI's lidar: going half-way as seen from the origin makes it worse than not moving.
  EXPECT_NEAR(mean_error(0.20, 0.12, EdgePlace::kHit), -0.022f, 0.006f);
  EXPECT_LT(mean_error(0.20, 0.12, EdgePlace::kBoundary), -0.04f);
  EXPECT_NEAR(mean_error(0.20, 0.12, EdgePlace::kBeam), 0.f, 0.006f);
}

TEST(DepthEdges, PointsOutsideTheRangeLimitsAreDropped) {
  const LidarScan scan = sweep(board_scene(8.0, 20.0));
  LidarEdgeParams near_only;
  near_only.max_range_m = 5.f;
  EXPECT_EQ(depth_discontinuities(scan, near_only).size(), 0);
  LidarEdgeParams far_only;
  far_only.min_range_m = 12.f;
  EXPECT_EQ(depth_discontinuities(scan, far_only).size(), 0) << "the board is nearer than the limit";
}

TEST(DepthEdges, EmptyScanGivesNoEdges) { EXPECT_EQ(depth_discontinuities(LidarScan{}).size(), 0); }

TEST(VelodyneFile, WriteThenReadGivesTheSamePoints) {
  const cdm::testing::TempDir dir("velodyne");
  const LidarScan scan = sweep(board_scene(8.0, 20.0), 10.0, 4);
  cdm::testing::write_velodyne_bin(dir.file("scan.bin"), scan);
  const LidarScan back = read_velodyne_bin(dir.file("scan.bin"));
  ASSERT_EQ(back.points.size(), scan.points.size());
  for (std::size_t i = 0; i < scan.points.size(); ++i) EXPECT_EQ(back.points[i], scan.points[i]);
}

TEST(VelodyneFile, BadFilesThrow) {
  const cdm::testing::TempDir dir("velodyne_bad");
  EXPECT_THROW(read_velodyne_bin(dir.file("missing.bin")), std::runtime_error);
  {
    std::ofstream out(dir.file("short.bin"), std::ios::binary);
    const float partial[3] = {1.f, 2.f, 3.f};   // three floats: not a whole x,y,z,r record
    out.write(reinterpret_cast<const char*>(partial), sizeof(partial));
  }
  EXPECT_THROW(read_velodyne_bin(dir.file("short.bin")), std::runtime_error);
}

// ---- motion during a sweep

namespace {

/// What a lidar riding on a moving vehicle reports for a fixed point, in its own
/// frame at the instant its beam passes the point. Azimuth and time depend on
/// each other, so they are found together by iteration.
Eigen::Vector3f measured_while_moving(const Eigen::Vector3f& point, const SweepMotion& motion) {
  const float turn = 2.f * static_cast<float>(kPi) / motion.period_s * (motion.clockwise ? -1.f : 1.f);
  Eigen::Vector3f seen = point;
  for (int i = 0; i < 20; ++i) {
    const float t = std::atan2(seen.y(), seen.x()) / turn;
    const float a = -motion.yaw_rate * t;
    const Eigen::Vector3f d = point - motion.velocity * t;
    seen = Eigen::Vector3f(std::cos(a) * d.x() - std::sin(a) * d.y(), std::sin(a) * d.x() + std::cos(a) * d.y(), d.z());
  }
  return seen;
}

LidarEdges points_around() {
  LidarEdges edges;
  edges.points.resize(3, 5);
  edges.points << 12.f, 20.f, 9.f, 3.f, 40.f,   //
      8.f, -11.f, 0.f, -9.f, 2.f,               //
      -0.5f, 0.3f, -1.2f, 0.f, 1.f;
  edges.weights = Eigen::VectorXf::Ones(5);
  edges.kinds.assign(5, kAlongRing);
  return edges;
}

}  // namespace

TEST(SweepMotionTest, UndoesTheMotionInEitherTurningDirection) {
  for (const bool clockwise : {true, false}) {
    SweepMotion motion;
    motion.velocity = Eigen::Vector3f(25.f, 0.3f, -0.1f);
    motion.yaw_rate = 0.2f;
    motion.clockwise = clockwise;
    const LidarEdges truth = points_around();
    LidarEdges edges = truth;
    for (Eigen::Index i = 0; i < edges.size(); ++i) edges.points.col(i) = measured_while_moving(truth.points.col(i), motion);
    EXPECT_GT((edges.points - truth.points).cwiseAbs().maxCoeff(), 0.1f) << "the sweep has to be distorted to begin with";
    correct_sweep(edges, motion);
    EXPECT_LT((edges.points - truth.points).cwiseAbs().maxCoeff(), 0.01f);
  }
}

TEST(SweepMotionTest, DrivingForwardLooksLikeATurnedCameraUntilItIsCorrected) {
  // Two posts, left and right. A clockwise lidar passes the left one early, when
  // the car is still further back, and the right one late: both shift to the right.
  SweepMotion motion;
  motion.velocity = Eigen::Vector3f(30.f, 0.f, 0.f);
  const Eigen::Vector3f left = measured_while_moving({15.f, 8.f, 0.f}, motion);
  const Eigen::Vector3f right = measured_while_moving({15.f, -8.f, 0.f}, motion);
  EXPECT_LT(left.y() / left.x(), 8.f / 15.f);
  EXPECT_LT(right.y() / right.x(), -8.f / 15.f);
}

TEST(SweepMotionTest, StandingStillChangesNothing) {
  LidarEdges edges = points_around();
  correct_sweep(edges, SweepMotion{});
  EXPECT_EQ(edges.points, points_around().points);
}
