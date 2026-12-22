#include <gtest/gtest.h>

#include <optional>
#include <stdexcept>
#include <utility>
#include <vector>

#include "cdm/experiments.hpp"
#include "cdm/monitor.hpp"
#include "support.hpp"

using namespace cdm;
using cdm::testing::synthetic_frames;

namespace {

/// A monitor small enough for the ray-traced scene: every frame, eight per window.
MonitorOptions small_options() {
  MonitorOptions options;
  options.frame_stride = 1;
  options.window = 8;
  options.hop = 2;
  options.alarm_deg = 0.4;
  return options;
}

class MonitorTest : public ::testing::Test {
 protected:
  static void SetUpTestSuite() {
    rig_ = new SyntheticRig(synthetic_rig());
    frames_ = new std::vector<Frame>(synthetic_frames(*rig_, 12));
  }
  static void TearDownTestSuite() {
    delete frames_;
    delete rig_;
    frames_ = nullptr;
    rig_ = nullptr;
  }
  static const SyntheticRig& rig() { return *rig_; }

  /// Frame i of an endless drive, with the camera knocked from `knock_at` onward.
  static Frame frame(std::size_t i, std::size_t knock_at, const Vec6& motion) {
    Frame f = (*frames_)[i % frames_->size()];
    if (i >= knock_at) f = with_sensor_knock(std::move(f), rig_->T_cam_lidar, motion);
    return f;
  }

  static constexpr std::size_t kNever = static_cast<std::size_t>(-1);

 private:
  static SyntheticRig* rig_;
  static std::vector<Frame>* frames_;
};

SyntheticRig* MonitorTest::rig_ = nullptr;
std::vector<Frame>* MonitorTest::frames_ = nullptr;

}  // namespace

TEST_F(MonitorTest, StaysOkOnAGoodCalibration) {
  DriftMonitor monitor(rig().camera, rig().T_cam_lidar, small_options());
  int checks = 0;
  for (std::size_t i = 0; i < 30; ++i) {
    const std::optional<Check> check = monitor.push(frame(i, kNever, Vec6::Zero()));
    if (!check) continue;
    ++checks;
    EXPECT_LT(check->error_deg, 0.4) << "check " << check->index;
    EXPECT_FALSE(check->exceeds);
    EXPECT_EQ(check->health, Health::kOk);
  }
  EXPECT_EQ(checks, 12);   // first at frame 7, then every second frame up to 29
  EXPECT_EQ(monitor.health(), Health::kOk);
}

TEST_F(MonitorTest, FirstCheckWaitsForAFullWindow) {
  DriftMonitor monitor(rig().camera, rig().T_cam_lidar, small_options());
  for (std::size_t i = 0; i < 7; ++i) EXPECT_FALSE(monitor.push(frame(i, kNever, Vec6::Zero())).has_value());
  const std::optional<Check> first = monitor.push(frame(7, kNever, Vec6::Zero()));
  ASSERT_TRUE(first.has_value());
  EXPECT_EQ(first->index, 0u);
  EXPECT_EQ(first->first_frame, 0u);
  EXPECT_EQ(first->last_frame, 7u);
}

TEST_F(MonitorTest, RaisesTheAlarmAfterAKnockAndNotBefore) {
  const Vec6 motion = make_offset(0.3, 0.7, -0.25);
  const std::size_t knock_at = 20;
  DriftMonitor monitor(rig().camera, rig().T_cam_lidar, small_options());
  long alarm_frame = -1;
  double last_error = 0.0;
  for (std::size_t i = 0; i < 44; ++i) {
    const std::optional<Check> check = monitor.push(frame(i, knock_at, motion));
    if (!check) continue;
    if (i < knock_at) {
      EXPECT_EQ(check->health, Health::kOk) << "false alarm at frame " << i;
    }
    if (check->health == Health::kDrifted && alarm_frame < 0) alarm_frame = static_cast<long>(i);
    last_error = check->error_deg;
  }
  ASSERT_GE(alarm_frame, static_cast<long>(knock_at));
  // The window has to fill with knocked frames first, so allow about one and a half windows.
  EXPECT_LE(alarm_frame, static_cast<long>(knock_at + 12));
  EXPECT_NEAR(last_error, rotation_deg(motion), 0.3) << "once the window is all knocked frames, the size is right";
}

TEST_F(MonitorTest, AlarmNeedsTheConfiguredNumberOfBadChecksInARow) {
  MonitorOptions options = small_options();
  options.checks_to_alarm = 3;
  DriftMonitor monitor(rig().camera, rig().T_cam_lidar, options);
  int streak = 0;
  bool alarmed = false;
  for (std::size_t i = 0; i < 44 && !alarmed; ++i) {
    const std::optional<Check> check = monitor.push(frame(i, 10, make_offset(0.0, 1.0, 0.0)));
    if (!check) continue;
    streak = check->exceeds ? streak + 1 : 0;
    if (streak < 3) {
      EXPECT_EQ(check->health, Health::kOk) << "alarm after only " << streak << " bad checks";
    }
    if (check->health == Health::kDrifted) {
      EXPECT_EQ(streak, 3);
      alarmed = true;
    }
  }
  EXPECT_TRUE(alarmed);
}

TEST_F(MonitorTest, ClearsAfterLoadingTheSuggestedCalibration) {
  const Vec6 motion = make_offset(0.0, 0.9, 0.0);
  DriftMonitor monitor(rig().camera, rig().T_cam_lidar, small_options());
  std::optional<Check> last;
  std::size_t i = 0;
  for (; i < 40 && monitor.health() == Health::kOk; ++i) {
    if (auto check = monitor.push(frame(i, 0, motion))) last = check;
  }
  ASSERT_EQ(monitor.health(), Health::kDrifted);
  ASSERT_TRUE(last.has_value());

  monitor.set_calibration(last->suggested);
  EXPECT_EQ(monitor.health(), Health::kOk);
  for (std::size_t end = i + 20; i < end; ++i) {
    const std::optional<Check> check = monitor.push(frame(i, 0, motion));
    if (!check) continue;
    EXPECT_LT(check->error_deg, 0.4);
    EXPECT_EQ(check->health, Health::kOk);
  }
  // The calibration now in use matches the knocked rig.
  const Pose knocked_truth = apply_offset(rig().T_cam_lidar, motion);
  EXPECT_LT(rotation_deg(offset_between(knocked_truth, monitor.calibration())), 0.35);
}

TEST_F(MonitorTest, BaselineIsSubtractedFromTheEstimate) {
  std::vector<Frame> window;
  for (std::size_t i = 0; i < 8; ++i) window.push_back(frame(i, kNever, Vec6::Zero()));
  MonitorOptions options = small_options();
  const Check raw = check_calibration(window, rig().camera, rig().T_cam_lidar, options);
  ASSERT_GT(raw.error_deg, 0.0) << "the ray-traced scene has a small known bias";

  options.baseline = raw.error;
  const Check corrected = check_calibration(window, rig().camera, rig().T_cam_lidar, options);
  EXPECT_NEAR(corrected.error_deg, 0.0, 1e-9);
  EXPECT_FALSE(corrected.exceeds);
}

TEST_F(MonitorTest, StrideDropsFramesAndReportsOriginalFrameNumbers) {
  MonitorOptions options = small_options();
  options.frame_stride = 3;
  options.window = 4;
  options.hop = 1;
  DriftMonitor monitor(rig().camera, rig().T_cam_lidar, options);
  std::optional<Check> first;
  std::size_t built = 0;
  for (std::size_t i = 0; i < 10 && !first; ++i) {
    if (!monitor.wants_next()) {
      monitor.skip();
      continue;
    }
    ++built;
    first = monitor.push(frame(i, kNever, Vec6::Zero()));
  }
  ASSERT_TRUE(first.has_value());
  EXPECT_EQ(built, 4u) << "frames 0, 3, 6 and 9";
  EXPECT_EQ(first->first_frame, 0u);
  EXPECT_EQ(first->last_frame, 9u);
}

TEST_F(MonitorTest, SkipIsRefusedForAFrameTheMonitorNeeds) {
  DriftMonitor monitor(rig().camera, rig().T_cam_lidar, small_options());
  EXPECT_TRUE(monitor.wants_next());
  EXPECT_THROW(monitor.skip(), std::logic_error);
}

TEST_F(MonitorTest, PushedFramesAreDroppedByTheStrideToo) {
  MonitorOptions options = small_options();
  options.frame_stride = 2;
  options.window = 2;
  options.hop = 1;
  DriftMonitor monitor(rig().camera, rig().T_cam_lidar, options);
  EXPECT_FALSE(monitor.push(frame(0, kNever, Vec6::Zero())).has_value());   // kept, window not full
  EXPECT_FALSE(monitor.push(frame(1, kNever, Vec6::Zero())).has_value());   // dropped by the stride
  EXPECT_TRUE(monitor.push(frame(2, kNever, Vec6::Zero())).has_value());    // kept, window full
}

TEST_F(MonitorTest, AKnockTooLargeToUndoStillRaisesTheAlarm) {
  ImageEdgeParams fair;
  fair.surroundings_px = 10;
  const std::vector<Frame> seen = synthetic_frames(rig(), 12, {}, fair);
  MonitorOptions options = small_options();
  options.min_agreement = 4.0;
  options.search.use_wide = false;   // it will not find the way back from here
  DriftMonitor monitor(rig().camera, rig().T_cam_lidar, options);
  std::optional<Check> last;
  for (std::size_t i = 0; i < 40; ++i) {
    Frame f = seen[i % seen.size()];
    if (i >= 12) f = with_sensor_knock(std::move(f), rig().T_cam_lidar, make_offset(-5.0, 8.0, 3.0));
    if (const std::optional<Check> check = monitor.push(std::move(f))) {
      last = check;
      if (i < 12) {
        EXPECT_FALSE(check->lost);
        EXPECT_EQ(check->health, Health::kOk);
      }
    }
  }
  ASSERT_TRUE(last);
  EXPECT_TRUE(last->lost);
  EXPECT_TRUE(last->exceeds);
  EXPECT_FALSE(last->unsure);
  EXPECT_EQ(monitor.health(), Health::kDrifted);
}

TEST_F(MonitorTest, ADeadCameraIsNotAHealthyOne) {
  ImageEdgeParams fair;
  fair.surroundings_px = 10;
  MonitorOptions options = small_options();
  options.min_agreement = 4.0;
  options.search.use_wide = false;
  DriftMonitor monitor(rig().camera, rig().T_cam_lidar, options);
  std::optional<Check> last;
  for (std::size_t i = 0; i < 40; ++i) {
    SyntheticFrame s = synthetic_frame(rig(), 1 + i % 12);
    if (i >= 12) std::fill(s.image.data.begin(), s.image.data.end(), std::uint8_t{0});   // the scans go on, the photos turn black
    if (const std::optional<Check> check = monitor.push(make_frame(s.image, s.scan, {}, fair))) {
      last = check;
      if (i < 12) { EXPECT_EQ(check->health, Health::kOk); }
    }
  }
  ASSERT_TRUE(last);
  EXPECT_TRUE(last->lost) << "nothing fits, so nothing speaks for this calibration";
  EXPECT_EQ(monitor.health(), Health::kDrifted);
}

TEST_F(MonitorTest, LooksFurtherOnlyOnceSomethingIsWrong) {
  ImageEdgeParams fair;
  fair.surroundings_px = 10;
  fair.wide_gamma = 0.9f;
  const std::vector<Frame> seen = synthetic_frames(rig(), 12, {}, fair);
  MonitorOptions options = small_options();
  options.min_agreement = 4.0;
  options.search.wide = far_search_defaults();
  MonitorOptions stay_close = options;
  stay_close.search.use_wide = false;

  const Check good = check_calibration(seen, rig().camera, rig().T_cam_lidar, options);
  EXPECT_FALSE(good.exceeds);
  EXPECT_EQ(good.estimate.evaluations, check_calibration(seen, rig().camera, rig().T_cam_lidar, stay_close).estimate.evaluations);

  const Pose knocked = apply_offset(rig().T_cam_lidar, make_offset(2.0, -4.0, 1.0));
  const Check bad = check_calibration(seen, rig().camera, knocked, options);
  EXPECT_TRUE(bad.exceeds);
  EXPECT_LT(rotation_deg(offset_between(rig().T_cam_lidar, bad.suggested)), 0.35) << "it finds the way back";
  const Check shy = check_calibration(seen, rig().camera, knocked, stay_close);
  EXPECT_TRUE(shy.exceeds) << "the verdict does not depend on it";
  EXPECT_GT(rotation_deg(offset_between(rig().T_cam_lidar, shy.suggested)), 1.0);
}

TEST_F(MonitorTest, ATurnStraightSidewaysNeedsASecondLookEveryTime) {
  ImageEdgeParams fair;
  fair.surroundings_px = 10;
  fair.wide_gamma = 0.9f;
  const std::vector<Frame> seen = synthetic_frames(rig(), 12, {}, fair);
  MonitorOptions suspicious = small_options();
  suspicious.min_agreement = 4.0;
  suspicious.search.wide = far_search_defaults();
  MonitorOptions always = suspicious;
  always.always_look_further = true;

  EXPECT_FALSE(check_calibration(seen, rig().camera, rig().T_cam_lidar, always).exceeds) << "nothing is wrong here";
  for (const double yaw : {2.0, 2.5, 3.0}) {
    const Pose turned = apply_offset(rig().T_cam_lidar, make_offset(0.0, yaw, 0.0));
    const Check slipped = check_calibration(seen, rig().camera, turned, suspicious);
    EXPECT_FALSE(slipped.exceeds) << "this is how it got past us";
    EXPECT_LT(slipped.upright_beats_chance, 0.0) << "no upright outline sits on its edge any more";
    EXPECT_GT(slipped.level_beats_chance, suspicious.min_agreement) << "but the level ones slid along theirs";
    const Check caught = check_calibration(seen, rig().camera, turned, always);
    EXPECT_TRUE(caught.exceeds);
    EXPECT_NEAR(caught.error_deg, yaw, 0.1);
  }
}

TEST_F(MonitorTest, CountingDotsForgivesASmallTiltAndNothingElse) {
  std::vector<Frame> window;
  for (std::size_t i = 0; i < 8; ++i) window.push_back(frame(i, kNever, Vec6::Zero()));
  MonitorOptions angle = small_options();
  angle.baseline = check_calibration(window, rig().camera, rig().T_cam_lidar, angle).error;   // the scene's own small bias
  MonitorOptions dots = angle;
  dots.measure = Measure::kDots;
  const auto verdict = [&](const Vec6& off, const MonitorOptions& options) {
    return check_calibration(window, rig().camera, apply_offset(rig().T_cam_lidar, off), options);
  };
  const Vec6 tilt = make_offset(0.0, 0.0, 0.6), sideways = make_offset(0.0, 0.6, 0.0), up = make_offset(0.6, 0.0, 0.0);
  EXPECT_TRUE(verdict(tilt, angle).exceeds);
  EXPECT_FALSE(verdict(tilt, dots).exceeds) << "the average dot is still close to its place";
  for (const Vec6& turned : {sideways, up, make_offset(0.0, 0.0, 2.0)}) {
    EXPECT_TRUE(verdict(turned, angle).exceeds);
    EXPECT_TRUE(verdict(turned, dots).exceeds);
  }
}

TEST(MonitorOptionsCheck, RejectsSettingsThatCanNeverProduceACheck) {
  const SyntheticRig rig = synthetic_rig();
  for (const int which : {0, 1, 2, 3, 4}) {
    MonitorOptions options;
    if (which == 0) options.window = 0;
    if (which == 1) options.hop = 0;
    if (which == 2) options.frame_stride = 0;
    if (which == 3) options.checks_to_alarm = 0;
    if (which == 4) options.checks_to_clear = 0;
    EXPECT_THROW(DriftMonitor(rig.camera, rig.T_cam_lidar, options), std::invalid_argument) << "case " << which;
  }
}

// ---- agreement between frames

namespace {

/// Eight frames of which one is loud and misleading: its outlines weigh far more
/// than the others' and sit where a camera turned by `turn` would put them.
std::vector<Frame> one_loud_scene(const std::vector<Frame>& frames, const Pose& T, const Vec6& turn) {
  std::vector<Frame> window(frames.begin(), frames.begin() + 8);
  window[3] = with_sensor_knock(std::move(window[3]), T, turn);
  window[3].lidar.weights *= 60.f;
  return window;
}

}  // namespace

TEST_F(MonitorTest, EveryFrameBacksARealKnock) {
  const Vec6 motion = make_offset(0.2, 0.7, 0.0);
  std::vector<Frame> window;
  for (std::size_t i = 0; i < 8; ++i) window.push_back(frame(i, 0, motion));
  const Check check = check_calibration(window, rig().camera, rig().T_cam_lidar, small_options());
  EXPECT_NEAR(check.error_deg, rotation_deg(motion), 0.3);
  EXPECT_DOUBLE_EQ(check.agreement.share_better, 1.0);
  EXPECT_GT(check.agreement.t, 5.0);
}

TEST_F(MonitorTest, OneMisleadingSceneIsNotEvidence) {
  std::vector<Frame> all;
  for (std::size_t i = 0; i < 8; ++i) all.push_back(frame(i, kNever, Vec6::Zero()));
  const std::vector<Frame> window = one_loud_scene(all, rig().T_cam_lidar, make_offset(0.0, 1.0, 0.0));

  MonitorOptions options = small_options();
  const Check fooled = check_calibration(window, rig().camera, rig().T_cam_lidar, options);
  EXPECT_GT(fooled.error_deg, 0.4) << "the loud scene has to win the total, or this test shows nothing";
  EXPECT_TRUE(fooled.exceeds) << "with the test off, the reading counts";
  EXPECT_LT(fooled.agreement.share_better, 0.5);

  options.min_agreement = 5.0;
  const Check wary = check_calibration(window, rig().camera, rig().T_cam_lidar, options);
  EXPECT_DOUBLE_EQ(wary.error_deg, fooled.error_deg) << "the reading itself is still reported";
  EXPECT_FALSE(wary.exceeds);
  EXPECT_TRUE(wary.unsure);
}

TEST_F(MonitorTest, AnUnsureCheckNeitherRaisesNorClearsTheAlarm) {
  MonitorOptions options = small_options();
  options.min_agreement = 5.0;
  options.hop = 8;   // every check sees eight new frames
  DriftMonitor monitor(rig().camera, rig().T_cam_lidar, options);
  const Vec6 knock = make_offset(0.0, 1.0, 0.0);
  std::vector<Frame> good, knocked;
  for (std::size_t i = 0; i < 8; ++i) {
    good.push_back(frame(i, kNever, Vec6::Zero()));
    knocked.push_back(frame(i, 0, knock));
  }
  const std::vector<Frame> misleading = one_loud_scene(good, rig().T_cam_lidar, knock);
  auto feed = [&](const std::vector<Frame>& window) {
    std::optional<Check> last;
    for (const Frame& f : window) last = monitor.push(f);
    return *last;
  };
  EXPECT_TRUE(feed(misleading).unsure);
  EXPECT_TRUE(feed(misleading).unsure);
  EXPECT_EQ(monitor.health(), Health::kOk) << "two unsure checks must not raise it";
  feed(knocked);
  EXPECT_EQ(feed(knocked).health, Health::kDrifted) << "two real ones must";
  EXPECT_TRUE(feed(misleading).unsure);
  EXPECT_TRUE(feed(misleading).unsure);
  EXPECT_EQ(monitor.health(), Health::kDrifted) << "and two unsure ones must not clear it";
}
