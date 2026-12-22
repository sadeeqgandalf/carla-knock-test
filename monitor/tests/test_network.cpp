#include <gtest/gtest.h>

#include <algorithm>
#include <cmath>
#include <deque>
#include <optional>
#include <vector>

#include <Eigen/LU>

#include "cdm/network.hpp"

using namespace cdm;

namespace {

constexpr int kAcross = kNetWidth / kNetPatch;

/// The votes that a camera turned by `turn_deg` causes if every patch gets it exactly right.
std::vector<float> perfect_votes(const Vec3& turn_deg) {
  const Mat3 R = so3_exp(deg2rad(1.0) * turn_deg);
  std::vector<float> slide(2 * kNetVotes);
  for (int i = 0; i < kNetVotes; ++i) {
    const double x = ((i % kAcross + 0.5) * kNetPatch - 0.5 - (kNetWidth - 1) / 2.0) / kNetFocalPx;
    const double y = ((i / kAcross + 0.5) * kNetPatch - 0.5 - (kNetHeight - 1) / 2.0) / kNetFocalPx;
    const Vec3 moved = R * Vec3(x, y, 1.0);
    slide[static_cast<std::size_t>(i)] = static_cast<float>(rad2deg(moved.x() / moved.z() - x));
    slide[static_cast<std::size_t>(i + kNetVotes)] = static_cast<float>(rad2deg(moved.y() / moved.z() - y));
  }
  return slide;
}

/// A camera like KITTI's, with the lidar at the same place and the usual axes: ahead, left, up.
Camera camera() { return Camera::pinhole(720.0, 720.0, 620.0, 187.0, 1240, 374); }
Pose lidar_in_camera() {
  Pose T;
  T.R << 0.0, -1.0, 0.0,
         0.0, 0.0, -1.0,
         1.0, 0.0, 0.0;
  return T;
}

/// How near a point seen by the camera is drawn: 0 at 80 m, 1 at one metre, measured along the window's own axis.
double nearness(const Vec3& in_camera) { return 1.0 - std::log((net_window() * in_camera).z()) / std::log(80.0); }

struct Pixel { int u, v; };
std::vector<Pixel> dots_in(const std::vector<float>& picture) {   // the third picture: is there a dot, as measured
  std::vector<Pixel> out;
  for (int i = 0; i < kNetWidth * kNetHeight; ++i) {
    if (picture[static_cast<std::size_t>(2 * kNetWidth * kNetHeight + i)] > 0.f) out.push_back({i % kNetWidth, i / kNetWidth});
  }
  return out;
}

}  // namespace

TEST(Votes, PerfectVotesGiveBackTheTurn) {
  const std::vector<float> all(2 * kNetVotes, 1.f);
  for (const Vec3& turn : {Vec3(0.0, 0.0, 0.0), Vec3(1.0, 0.0, 0.0), Vec3(0.0, -2.0, 0.0), Vec3(0.5, 3.0, -1.5)}) {
    EXPECT_LT((add_up_votes(perfect_votes(turn), all).turn_deg - turn).norm(), 1e-3);
  }
}

TEST(Votes, AWrongVoteWithNoWeightChangesNothing) {
  const Vec3 turn(0.3, 1.0, 0.2);
  std::vector<float> slide = perfect_votes(turn), weight(2 * kNetVotes, 1.f);
  for (std::size_t i = 0; i < slide.size(); i += 3) {
    slide[i] = 50.f;
    weight[i] = 0.f;
  }
  EXPECT_LT((add_up_votes(slide, weight).turn_deg - turn).norm(), 1e-3);
}

TEST(Votes, SidewaysVotesAloneSayLittleAboutUpAndDown) {
  std::vector<float> weight(2 * kNetVotes, 0.f);
  std::fill(weight.begin(), weight.begin() + kNetVotes, 1.f);
  const Mat3 unsure = add_up_votes(perfect_votes(Vec3::Zero()), weight).known.inverse();
  EXPECT_LT(100.0 * unsure(1, 1), unsure(0, 0)) << "a kerb that runs away from you cannot say everything";
}

TEST(Answers, TheOneThatKnowsMoreCountsMore) {
  TurnEstimate vague{Vec3(3.0, 0.0, 0.0), Mat3::Identity()}, sure{Vec3(0.0, 0.0, 0.0), 9.0 * Mat3::Identity()};
  const TurnEstimate both = combine({vague, sure});
  EXPECT_NEAR(both.turn_deg.x(), 0.3, 1e-9);
  EXPECT_NEAR(both.known(0, 0), 10.0, 1e-9);
}

TEST(Window, HalvingAveragesAndKeepsTheLensInPlace) {
  RgbImage photo(8, 4);
  for (int y = 0; y < 4; ++y) {
    for (int x = 0; x < 8; ++x) {
      for (int c = 0; c < 3; ++c) photo.pixel(x, y)[c] = static_cast<std::uint8_t>(10 * x);
    }
  }
  const HalfPhoto half = halve(photo, Camera::pinhole(8.0, 8.0, 3.5, 1.5, 8, 4));
  ASSERT_EQ(half.grey.width, 4);
  ASSERT_EQ(half.grey.height, 2);
  EXPECT_FLOAT_EQ(half.grey.at(0, 0), 5.f);
  EXPECT_FLOAT_EQ(half.grey.at(3, 1), 65.f);
  EXPECT_DOUBLE_EQ(half.fx, 4.0);
  EXPECT_DOUBLE_EQ(half.cx, 1.5) << "the middle of a photo stays its middle";
}

TEST(Window, ADotAndTheThingItHitLandOnTheSamePixel) {
  // One white spot in a black photo, straight on the ray to a point 20 m ahead.
  const Vec3 point(1.7, 0.9, 20.0);
  RgbImage photo(1240, 374);
  const int u = static_cast<int>(std::lround(720.0 * point.x() / point.z() + 620.0)), v = static_cast<int>(std::lround(720.0 * point.y() / point.z() + 187.0));
  for (int y = v - 2; y <= v + 2; ++y) for (int x = u - 2; x <= u + 2; ++x) for (int c = 0; c < 3; ++c) photo.pixel(x, y)[c] = 255;
  LidarScan scan;
  scan.points.emplace_back(20.f, -1.7f, -0.9f);
  scan.shine.push_back(0.5f);

  const std::vector<float> seen = photo_in_window(halve(photo, camera()), net_window());
  const std::vector<float> dots = dots_in_window(scan, std::nullopt, camera(), lidar_in_camera(), net_window());
  const auto brightest = static_cast<int>(std::max_element(seen.begin(), seen.end()) - seen.begin());
  const std::vector<Pixel> drawn = dots_in(dots);
  ASSERT_EQ(drawn.size(), 1u);
  EXPECT_NEAR(brightest % kNetWidth, drawn[0].u, 1);
  EXPECT_NEAR(brightest / kNetWidth, drawn[0].v, 1);
  const std::size_t at = static_cast<std::size_t>(drawn[0].v * kNetWidth + drawn[0].u);
  EXPECT_NEAR(dots[at], nearness(point), 1e-4);
  EXPECT_NEAR(dots[kNetWidth * kNetHeight + at], 0.5, 0.01);
}

TEST(Window, AKnockedCameraMovesThePhotoAndLeavesTheDots) {
  RgbImage photo(1240, 374);
  for (int y = 180; y < 184; ++y) for (int x = 618; x < 622; ++x) for (int c = 0; c < 3; ++c) photo.pixel(x, y)[c] = 255;
  const HalfPhoto half = halve(photo, camera());
  const auto column = [&](double yaw) {
    const std::vector<float> seen = photo_in_window(half, net_window() * so3_exp(Vec3(0.0, deg2rad(yaw), 0.0)));
    return static_cast<int>(std::max_element(seen.begin(), seen.end()) - seen.begin()) % kNetWidth;
  };
  EXPECT_NEAR(column(2.0) - column(0.0), kNetFocalPx * std::tan(deg2rad(2.0)), 1.5) << "+2 about the downward axis: the scene moves to the right";
}

TEST(Window, TheNearerDotWins) {
  LidarScan scan;
  scan.points = {{40.f, 0.f, -2.f}, {10.f, 0.f, -0.5f}};
  scan.shine = {1.f, 0.f};
  const std::vector<float> dots = dots_in_window(scan, std::nullopt, camera(), lidar_in_camera(), net_window());
  const std::vector<Pixel> drawn = dots_in(dots);
  ASSERT_EQ(drawn.size(), 1u);
  EXPECT_NEAR(dots[static_cast<std::size_t>(drawn[0].v * kNetWidth + drawn[0].u)], nearness(Vec3(0.0, 0.5, 10.0)), 1e-4);
}

TEST(Answers, HowUnsureTheyAreInPixels) {
  // One degree of give or take about a single axis is worth what one degree about it moves the dots.
  const Camera c = camera();
  for (int axis = 0; axis < 3; ++axis) {
    TurnEstimate answer;
    answer.known = 1e8 * Mat3::Identity();
    answer.known(axis, axis) = 1.0;
    EXPECT_NEAR(give_or_take_px(answer, c), dots_off_px(c, deg2rad(1.0) * Vec3::Unit(axis)), 0.05);
  }
  EXPECT_TRUE(std::isinf(give_or_take_px(TurnEstimate{}, c))) << "an answer that knows nothing";
}

TEST(LearnedMonitorTest, MudOnTheLensIsNotAllIsWell) {
  MonitorOptions options;
  options.window = 4;
  options.hop = 1;
  LearnedMonitor monitor(camera(), options);
  const TurnEstimate knocked{Vec3(0.0, 1.0, 0.0), 100.0 * Mat3::Identity()}, blind{Vec3::Zero(), 0.02 * Mat3::Identity()};   // give or take 7 degrees
  std::optional<Check> check;
  for (int i = 0; i < 6; ++i) check = monitor.push(knocked);
  ASSERT_EQ(check->health, Health::kDrifted);
  for (int i = 0; i < 12; ++i) check = monitor.push(blind);
  EXPECT_TRUE(check->unsure);
  EXPECT_FALSE(check->exceeds);
  EXPECT_EQ(check->health, Health::kDrifted) << "seeing nothing is no reason to switch the light off";
}

TEST(LearnedMonitorTest, NeighbouringPhotosShareTheirMistakes) {
  // Added up, these photos claim to know the turn to within 2 pixels. That would be enough to clear the camera.
  // But they all show the same street, so it's rather 7, and then the only honest answer is "I can't tell".
  MonitorOptions options;
  options.window = 25;
  options.hop = 5;
  const Camera c = camera();
  const double one_deg_px = give_or_take_px({Vec3::Zero(), Mat3::Identity()}, c), limit_px = deg2rad(options.alarm_deg) * c.focal_px();
  for (const double claimed : {0.1, 0.4}) {   // of what counts as knocked
    const double each_deg = claimed * limit_px / one_deg_px * 5.0;   // 25 photos: five times as exact as one, by their own account
    LearnedMonitor monitor(c, options);
    std::optional<Check> check;
    for (int i = 0; i < 25; ++i) check = monitor.push({Vec3::Zero(), Mat3::Identity() / (each_deg * each_deg)});
    ASSERT_TRUE(check);
    EXPECT_EQ(check->unsure, claimed * kSharedMistakes >= 1.0) << "claimed " << claimed * limit_px << " pixels";
  }
}

TEST(LearnedMonitorTest, TheLightNeedsTwoBadChecksInARow) {
  MonitorOptions options;
  options.window = 4;
  options.hop = 2;
  LearnedMonitor monitor(camera(), options);
  const TurnEstimate fine{Vec3(0.05, 0.0, 0.0), 100.0 * Mat3::Identity()}, knocked{Vec3(0.0, 1.0, 0.0), 100.0 * Mat3::Identity()};
  std::vector<Check> checks;
  for (int i = 0; i < 12; ++i) {
    if (const auto check = monitor.push(i < 6 ? fine : knocked)) checks.push_back(*check);
  }
  ASSERT_EQ(checks.size(), 5u);
  EXPECT_EQ(checks[0].last_frame, 3u);
  EXPECT_FALSE(checks[1].exceeds);
  EXPECT_NEAR(checks[2].error_deg, 0.5, 0.03) << "half of the window is from after the knock";
  EXPECT_NEAR(rad2deg(checks[4].error(1)), -1.0, 1e-6) << "the calibration is wrong the other way round";
  EXPECT_EQ(checks[2].health, Health::kOk);
  EXPECT_EQ(checks[3].health, Health::kDrifted);
}
