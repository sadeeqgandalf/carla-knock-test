#include <gtest/gtest.h>

#include <atomic>
#include <cmath>
#include <random>
#include <set>
#include <stdexcept>
#include <vector>

#include "cdm/experiments.hpp"
#include "cdm/objective.hpp"
#include "cdm/parallel.hpp"
#include "cdm/search.hpp"
#include "support.hpp"

using namespace cdm;
using cdm::testing::synthetic_frames;

namespace {

class AlignmentTest : public ::testing::Test {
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
  static const std::vector<Frame>& frames() { return *frames_; }

 private:
  static SyntheticRig* rig_;
  static std::vector<Frame>* frames_;
};

SyntheticRig* AlignmentTest::rig_ = nullptr;
std::vector<Frame>* AlignmentTest::frames_ = nullptr;

}  // namespace

TEST_F(AlignmentTest, TruthBeatsAOneDegreeErrorOnEveryRotationAxis) {
  const double truth = alignment_score(frames(), rig().camera, rig().T_cam_lidar);
  ASSERT_GT(truth, 0.0);
  for (int axis = 0; axis < 3; ++axis) {
    for (const double sign : {-1.0, 1.0}) {
      Vec6 offset = Vec6::Zero();
      offset(axis) = sign * deg2rad(1.0);
      EXPECT_LT(alignment_score(frames(), rig().camera, apply_offset(rig().T_cam_lidar, offset)), truth)
          << "axis " << axis << " sign " << sign;
    }
  }
}

TEST_F(AlignmentTest, PointsBehindTheCameraScoreNothing) {
  // Turn the lidar to face backwards: every point ends up behind the camera.
  const Pose backwards = apply_offset(rig().T_cam_lidar, make_offset(0.0, 180.0, 0.0));
  const Alignment a = alignment(frames(), rig().camera, backwards);
  EXPECT_EQ(a.points_in_view, 0);
  EXPECT_DOUBLE_EQ(a.score, 0.0);
}

TEST_F(AlignmentTest, ScoreAddsUpOverFrames) {
  const double all = alignment_score(frames(), rig().camera, rig().T_cam_lidar);
  double sum = 0.0;
  for (const Frame& frame : frames()) sum += alignment_score(FrameSpan(&frame, 1), rig().camera, rig().T_cam_lidar);
  EXPECT_NEAR(all, sum, 1e-6 * all);
  EXPECT_DOUBLE_EQ(alignment_score(FrameSpan(), rig().camera, rig().T_cam_lidar), 0.0);
}

TEST_F(AlignmentTest, BusyTextureIsATrapUnlessSurroundingsAreSubtracted) {
  // Something like leaves above the horizon: sharp detail everywhere, none of it an outline the lidar sees.
  const SyntheticFrame scene = synthetic_frame(rig(), 1);
  auto leaves = [&](int first_row, int last_row) {
    RgbImage photo = scene.image;
    std::mt19937 random(7);
    for (int y = first_row; y < last_row; ++y) {
      for (int x = 0; x < photo.width; ++x) std::fill_n(photo.pixel(x, y), 3, static_cast<std::uint8_t>(random() % 256));
    }
    return photo;
  };
  ImageEdgeParams wary;
  wary.surroundings_px = 15;
  auto score = [&](const RgbImage& photo, const ImageEdgeParams& params, const Pose& T) {
    const Frame frame = make_frame(photo, scene.scan, {}, params);
    return alignment_score(FrameSpan(&frame, 1), rig().camera, T);
  };
  const Pose up_into_them = apply_offset(rig().T_cam_lidar, make_offset(12.0, 0.0, 0.0));

  const RgbImage above = leaves(0, scene.image.height / 2 - 8);
  EXPECT_GT(score(above, {}, up_into_them), score(above, {}, rig().T_cam_lidar)) << "the trap has to work, or this test shows nothing";
  EXPECT_LT(score(above, wary, up_into_them), 0.2 * score(above, wary, rig().T_cam_lidar));

  // Leaves all over: every point inside the picture is paid, so turning more of them into it pays.
  const RgbImage everywhere = leaves(0, scene.image.height);
  const double paid = score(everywhere, {}, rig().T_cam_lidar);
  EXPECT_GT(paid, 0.0);
  EXPECT_LT(std::abs(score(everywhere, wary, rig().T_cam_lidar)), 0.02 * paid) << "only chance is left";
}

TEST_F(AlignmentTest, RefineStillRecoversRotationsWithSurroundingsSubtracted) {
  ImageEdgeParams params;
  params.surroundings_px = 15;
  const std::vector<Frame> wary = synthetic_frames(rig(), 12, {}, params);
  for (const Vec6& offset : {make_offset(1.0, 0.0, 0.0), make_offset(0.0, -1.0, 0.0), make_offset(-0.6, 0.7, 0.4)}) {
    const Pose start = apply_offset(rig().T_cam_lidar, offset);
    const RefineResult result = refine(wary, rig().camera, start);
    EXPECT_LT(rotation_deg(offset_between(rig().T_cam_lidar, apply_offset(start, result.offset))), 0.35);
    const Agreement backed = agreement(wary, rig().camera, start, apply_offset(start, result.offset));
    EXPECT_GT(backed.t, 5.0) << "every scene should still back a real error";
    EXPECT_DOUBLE_EQ(backed.share_better, 1.0);
  }
}

TEST_F(AlignmentTest, TruthIsNearALocalOptimum) {
  const Vec6 step = make_offset(1.0, 1.0, 1.0);
  const NeighbourTest at_truth = neighbour_test(frames(), rig().camera, rig().T_cam_lidar, step);
  EXPECT_EQ(at_truth.total, 26);
  EXPECT_GT(at_truth.fraction_worse(), 0.95);

  const Pose wrong = apply_offset(rig().T_cam_lidar, make_offset(1.5, -1.5, 0.0));
  const NeighbourTest off = neighbour_test(frames(), rig().camera, wrong, step);
  EXPECT_LT(off.fraction_worse(), 0.8);
  EXPECT_GT(off.best_neighbour_score, off.centre_score);
}

TEST_F(AlignmentTest, RefineRecoversInjectedRotations) {
  const std::vector<Vec6> injected = {make_offset(1.0, 0.0, 0.0), make_offset(0.0, -1.0, 0.0),
                                      make_offset(0.0, 0.0, 0.8), make_offset(-0.6, 0.7, 0.4)};
  for (const Vec6& offset : injected) {
    const Pose start = apply_offset(rig().T_cam_lidar, offset);
    const RefineResult result = refine(frames(), rig().camera, start);
    const double left = rotation_deg(offset_between(rig().T_cam_lidar, apply_offset(start, result.offset)));
    EXPECT_LT(left, 0.35) << "injected " << (offset.head<3>() * 180.0 / kPi).transpose();
    EXPECT_GE(result.end_score, result.start_score);
    EXPECT_GT(result.evaluations, 26);
  }
}

TEST_F(AlignmentTest, RefineLeavesFrozenAxesAlone) {
  RefineOptions options;
  options.initial_step = make_offset(0.4, 0.4, 0.0);   // roll frozen
  const Pose start = apply_offset(rig().T_cam_lidar, make_offset(0.5, -0.5, 0.0));
  const RefineResult result = refine(frames(), rig().camera, start, options);
  EXPECT_DOUBLE_EQ(result.offset(2), 0.0);
  EXPECT_DOUBLE_EQ(result.offset.tail<3>().norm(), 0.0);
  EXPECT_GT(result.offset.head<2>().norm(), 0.0);
}

TEST_F(AlignmentTest, RefineWithNoActiveAxisReturnsTheStart) {
  RefineOptions options;
  options.initial_step = Vec6::Zero();
  const RefineResult result = refine(frames(), rig().camera, rig().T_cam_lidar, options);
  EXPECT_DOUBLE_EQ(result.offset.norm(), 0.0);
  EXPECT_DOUBLE_EQ(result.end_score, result.start_score);
}

TEST_F(AlignmentTest, AxisSearchAlsoConverges) {
  RefineOptions options;
  options.full_grid = false;
  const Pose start = apply_offset(rig().T_cam_lidar, make_offset(0.0, 1.0, 0.0));
  const RefineResult result = refine(frames(), rig().camera, start, options);
  EXPECT_LT(rotation_deg(offset_between(rig().T_cam_lidar, apply_offset(start, result.offset))), 0.35);
}

TEST_F(AlignmentTest, RefineStartsFromTheFirstGuessAndReportsTheTotalOffset) {
  const Vec6 injected = make_offset(0.0, 1.0, 0.0);
  const Pose start = apply_offset(rig().T_cam_lidar, injected);
  // offset_between(start, truth) is the correction that undoes the injection.
  const Vec6 correction = offset_between(start, rig().T_cam_lidar);

  RefineOptions frozen;
  frozen.initial_step = Vec6::Zero();
  frozen.first_guess = correction;
  const RefineResult stays = refine(frames(), rig().camera, start, frozen);
  EXPECT_EQ(stays.offset, correction) << "with nothing to search, the answer is the first guess";
  EXPECT_NEAR(stays.start_score, alignment_score(frames(), rig().camera, rig().T_cam_lidar), 1e-6 * stays.start_score);

  RefineOptions options;
  options.first_guess = correction;
  const RefineResult result = refine(frames(), rig().camera, start, options);
  EXPECT_LT(rotation_deg(offset_between(rig().T_cam_lidar, apply_offset(start, result.offset))), 0.35);
  EXPECT_GE(result.end_score, result.start_score);
}

TEST_F(AlignmentTest, WithoutAWideMapTheEstimateIsTheSharpSearch) {
  ASSERT_FALSE(all_have_wide_maps(frames())) << "the default settings build no wide map";
  const Pose start = apply_offset(rig().T_cam_lidar, make_offset(0.5, -0.5, 0.2));
  const RefineResult sharp = refine(frames(), rig().camera, start);
  const Estimate estimate = estimate_offset(frames(), rig().camera, start);
  EXPECT_EQ(estimate.offset, sharp.offset);
  EXPECT_DOUBLE_EQ(estimate.end_score, sharp.end_score);
  EXPECT_EQ(estimate.evaluations, sharp.evaluations);
  EXPECT_FALSE(estimate.took_wide_proposal);

  // Asking for the wide map on frames that have none reads the sharp one.
  EXPECT_DOUBLE_EQ(alignment_score(frames(), rig().camera, start, EdgeMap::kWide),
                   alignment_score(frames(), rig().camera, start, EdgeMap::kSharp));
  EXPECT_TRUE(all_have_wide_maps(FrameSpan())) << "vacuously true for no frames";
}

TEST_F(AlignmentTest, TwoStepEstimateRecoversInjectedRotations) {
  const std::vector<Frame> both = synthetic_frames(rig(), 12, {}, cdm::testing::with_wide_map());
  ASSERT_TRUE(all_have_wide_maps(both));
  EXPECT_GT(alignment_score(both, rig().camera, rig().T_cam_lidar, EdgeMap::kWide),
            alignment_score(both, rig().camera, rig().T_cam_lidar, EdgeMap::kSharp));

  for (const Vec6& injected : {make_offset(1.0, 0.0, 0.0), make_offset(-0.6, 0.7, 0.4), make_offset(0.0, -1.5, 0.0)}) {
    const Pose start = apply_offset(rig().T_cam_lidar, injected);
    const Estimate estimate = estimate_offset(both, rig().camera, start);
    EXPECT_LT(rotation_deg(offset_between(rig().T_cam_lidar, apply_offset(start, estimate.offset))), 0.35)
        << "injected " << (injected.head<3>() * 180.0 / kPi).transpose();
    EXPECT_GE(estimate.end_score, estimate.start_score);
  }

  // use_wide = false ignores the wide maps even though they are there.
  EstimateOptions sharp_only;
  sharp_only.use_wide = false;
  const Pose start = apply_offset(rig().T_cam_lidar, make_offset(0.3, 0.3, 0.0));
  const Estimate one_step = estimate_offset(both, rig().camera, start, sharp_only);
  EXPECT_EQ(one_step.offset, refine(both, rig().camera, start).offset);
  EXPECT_FALSE(one_step.took_wide_proposal);
}

TEST_F(AlignmentTest, WithSurroundingsSubtractedALargeKnockNeedsTheFarSearch) {
  ImageEdgeParams fair;
  fair.surroundings_px = 10;
  fair.wide_gamma = 0.9f;
  const std::vector<Frame> seen = synthetic_frames(rig(), 12, {}, fair);
  EstimateOptions far;
  far.wide = far_search_defaults();
  EstimateOptions near;
  near.use_wide = false;
  const Pose start = apply_offset(rig().T_cam_lidar, make_offset(2.0, -4.0, 1.0));
  auto left_over = [&](const EstimateOptions& options) {
    const Estimate estimate = estimate_offset(seen, rig().camera, start, options);
    return rotation_deg(offset_between(rig().T_cam_lidar, apply_offset(start, estimate.offset)));
  };
  EXPECT_GT(left_over(near), 1.0) << "the sharp score is flat this far out";
  EXPECT_LT(left_over(far), 0.35);
}

TEST_F(AlignmentTest, OnlyTheRightCalibrationBeatsChance) {
  ImageEdgeParams fair;
  fair.surroundings_px = 10;
  const std::vector<Frame> seen = synthetic_frames(rig(), 12, {}, fair);
  const double right = beats_chance(seen, rig().camera, rig().T_cam_lidar);
  EXPECT_GT(right, 8.0);
  for (const Vec6& knock : {make_offset(0.0, 6.0, 0.0), make_offset(-5.0, 0.0, 3.0), make_offset(3.0, -9.0, -2.0)}) {
    // Not quite zero: this small world is all straight boards, and some always line up by accident.
    EXPECT_LT(beats_chance(seen, rig().camera, apply_offset(rig().T_cam_lidar, knock)), 0.5 * right) << rad2deg(knock.head<3>().norm()) << " degrees off";
  }
  EXPECT_TRUE(std::isinf(beats_chance(frames(), rig().camera, rig().T_cam_lidar))) << "a plain sum cannot tell";
}

TEST_F(AlignmentTest, LookingAtEveryFourthPointGivesAboutAQuarterOfTheScore) {
  const Alignment all = alignment(frames(), rig().camera, rig().T_cam_lidar);
  const Alignment some = alignment(frames(), rig().camera, rig().T_cam_lidar, EdgeMap::kSharp, 4);
  EXPECT_NEAR(static_cast<double>(some.points_in_view), 0.25 * static_cast<double>(all.points_in_view), 0.05 * static_cast<double>(all.points_in_view));
  EXPECT_NEAR(some.score, 0.25 * all.score, 0.05 * all.score);
}

TEST_F(AlignmentTest, AMisleadingWideMapCannotOverruleTheSharpOne) {
  // Give every frame a wide map that belongs to a picture shifted 12 pixels to
  // the right, about 1.9 degrees of yaw at this focal length. A search on the
  // wide map alone follows it; the two-step estimate must not.
  std::vector<Frame> tampered = synthetic_frames(rig(), 12, {}, cdm::testing::with_wide_map());
  const int shift = 12;
  for (Frame& frame : tampered) {
    for (FloatImage* wide : {&frame.wide_edges.vertical, &frame.wide_edges.horizontal}) {
      for (int y = 0; y < wide->height; ++y) {
        for (int x = wide->width - 1; x >= 0; --x) wide->at(x, y) = x >= shift ? wide->at(x - shift, y) : 0.f;
      }
    }
  }
  const RefineResult misled = refine(tampered, rig().camera, rig().T_cam_lidar, wide_search_defaults());
  EXPECT_GT(rotation_deg(misled.offset), 1.0) << "the wide search should have followed the shifted map";

  const Estimate estimate = estimate_offset(tampered, rig().camera, rig().T_cam_lidar);
  EXPECT_LT(rotation_deg(estimate.offset), 0.3);
}

TEST_F(AlignmentTest, PixelShiftOfAYawErrorIsAboutFocalTimesAngle) {
  const Pose wrong = apply_offset(rig().T_cam_lidar, make_offset(0.0, 0.5, 0.0));
  const double shift = mean_pixel_shift(frames(), rig().camera, rig().T_cam_lidar, wrong);
  // 360 px focal length: 3.14 px on the optical axis, a little more toward the image sides.
  EXPECT_GT(shift, 3.1);
  EXPECT_LT(shift, 4.3);
  EXPECT_DOUBLE_EQ(mean_pixel_shift(frames(), rig().camera, rig().T_cam_lidar, rig().T_cam_lidar), 0.0);
}

TEST_F(AlignmentTest, ASensorKnockMakesTheOldCalibrationWrongByTheSameAmount) {
  const Vec6 motion = make_offset(0.4, -0.9, 0.3);
  std::vector<Frame> knocked;
  for (const Frame& frame : frames()) knocked.push_back(with_sensor_knock(frame, rig().T_cam_lidar, motion));

  // The calibration that matches the knocked rig scores the same on the knocked
  // frames as the true calibration did on the originals.
  const double before = alignment_score(frames(), rig().camera, rig().T_cam_lidar);
  const double after = alignment_score(knocked, rig().camera, apply_offset(rig().T_cam_lidar, motion));
  EXPECT_NEAR(after, before, 1e-3 * before);
  EXPECT_LT(alignment_score(knocked, rig().camera, rig().T_cam_lidar), before);
}

TEST_F(AlignmentTest, InjectionTrialsCoverEveryWindowAndLevel) {
  InjectionConfig config;
  config.window = 6;
  config.hop = 6;
  config.rotation_deg = {0.0, 1.0};
  config.trials_per_level = 2;
  const std::vector<InjectionTrial> trials = run_injection_trials(frames(), rig().camera, rig().T_cam_lidar, config);
  ASSERT_EQ(trials.size(), 2u * (1u + 2u));   // two windows: one clean trial and two injected trials each
  for (const InjectionTrial& trial : trials) {
    EXPECT_NEAR(rotation_deg(trial.injected), trial.injected_deg, 1e-9);
    EXPECT_DOUBLE_EQ(trial.injected.tail<3>().norm(), 0.0) << "only rotation is injected";
    EXPECT_GE(trial.end_score, trial.start_score);
    EXPECT_GE(trial.fraction_worse, 0.0);
    EXPECT_LE(trial.fraction_worse, 1.0);
    if (trial.injected_deg > 0.0) {
      EXPECT_GT(trial.pixels_before, 3.0) << "a 1 deg error is several pixels at this focal length";
    } else {
      EXPECT_DOUBLE_EQ(trial.pixels_before, 0.0);
    }
  }
  EXPECT_EQ(trials[0].window_index, 0u);
  EXPECT_EQ(trials[3].window_index, 1u);
  EXPECT_EQ(trials[3].first_frame, 6u);

  // The same seed gives the same experiment; another seed gives another.
  const std::vector<InjectionTrial> again = run_injection_trials(frames(), rig().camera, rig().T_cam_lidar, config);
  for (std::size_t i = 0; i < trials.size(); ++i) EXPECT_EQ(trials[i].injected, again[i].injected);
  config.seed = 2;
  const std::vector<InjectionTrial> other = run_injection_trials(frames(), rig().camera, rig().T_cam_lidar, config);
  EXPECT_NE(trials[1].injected, other[1].injected);
}

TEST_F(AlignmentTest, ExactErrorsComeAfterTheRandomOnesAndLeaveThemAsTheyWere) {
  InjectionConfig config;
  config.window = 6;
  config.hop = 6;
  config.rotation_deg = {1.0};
  config.trials_per_level = 1;
  const std::vector<InjectionTrial> random = run_injection_trials(frames(), rig().camera, rig().T_cam_lidar, config);
  config.exactly = {make_offset(0.0, 2.0, 0.0), make_offset(0.0, 0.0, -2.0)};
  const std::vector<InjectionTrial> both = run_injection_trials(frames(), rig().camera, rig().T_cam_lidar, config);
  ASSERT_EQ(random.size(), 2u);
  ASSERT_EQ(both.size(), 6u);
  for (std::size_t window = 0; window < 2; ++window) {
    EXPECT_EQ(both[3 * window].injected, random[window].injected);
    EXPECT_EQ(both[3 * window + 1].injected, config.exactly[0]);
    EXPECT_EQ(both[3 * window + 2].injected, config.exactly[1]);
    EXPECT_NEAR(both[3 * window + 2].injected_deg, 2.0, 1e-9);
  }
}

TEST_F(AlignmentTest, InjectionTrialsWithNoRoomForAWindowAreEmpty) {
  InjectionConfig config;
  config.window = frames().size() + 1;
  EXPECT_TRUE(run_injection_trials(frames(), rig().camera, rig().T_cam_lidar, config).empty());
}

TEST(GridNeighbours, CountsAreThreeToTheAxesMinusOne) {
  EXPECT_EQ(grid_neighbours(make_offset(0.1, 0.0, 0.0)).size(), 2u);
  EXPECT_EQ(grid_neighbours(make_offset(0.1, 0.1, 0.1)).size(), 26u);
  EXPECT_EQ(grid_neighbours(make_offset(0.1, 0.1, 0.1, 0.01, 0.01, 0.01)).size(), 728u);
  EXPECT_TRUE(grid_neighbours(Vec6::Zero()).empty());
}

TEST(GridNeighbours, AreDistinctNonZeroAndOnTheGrid) {
  const Vec6 step = make_offset(0.2, 0.3, 0.4);
  const std::vector<Vec6> neighbours = grid_neighbours(step);
  std::set<std::vector<int>> seen;
  for (const Vec6& n : neighbours) {
    EXPECT_GT(n.norm(), 0.0);
    EXPECT_DOUBLE_EQ(n.tail<3>().norm(), 0.0) << "translation axes have no step";
    std::vector<int> code;
    for (int axis = 0; axis < 3; ++axis) {
      const double units = n(axis) / step(axis);
      EXPECT_NEAR(std::abs(units) * (1.0 - std::abs(units)), 0.0, 1e-12) << "each entry is -step, 0 or +step";
      code.push_back(static_cast<int>(std::lround(units)));
    }
    EXPECT_TRUE(seen.insert(code).second) << "duplicate neighbour";
  }
}

TEST(AxisNeighbours, TwoPerActiveAxis) {
  const std::vector<Vec6> neighbours = axis_neighbours(make_offset(0.2, 0.0, 0.4));
  ASSERT_EQ(neighbours.size(), 4u);
  for (const Vec6& n : neighbours) {
    EXPECT_EQ((n.array() != 0.0).count(), 1) << "moves along exactly one axis";
  }
}

TEST(ParallelFor, VisitsEveryIndexExactlyOnce) {
  for (const unsigned threads : {1u, 2u, 4u, 9u}) {
    std::vector<std::atomic<int>> visits(1000);
    parallel_for(visits.size(), [&](std::size_t i) { ++visits[i]; }, threads);
    for (std::size_t i = 0; i < visits.size(); ++i) EXPECT_EQ(visits[i].load(), 1) << "index " << i;
  }
}

TEST(ParallelFor, HandlesZeroItemsAndMoreThreadsThanItems) {
  int calls = 0;
  parallel_for(0, [&](std::size_t) { ++calls; }, 4);
  EXPECT_EQ(calls, 0);
  std::atomic<int> counted{0};
  parallel_for(3, [&](std::size_t) { ++counted; }, 16);
  EXPECT_EQ(counted.load(), 3);
}

TEST(ParallelFor, RethrowsAnExceptionFromAWorker) {
  for (const unsigned threads : {1u, 4u}) {
    EXPECT_THROW(parallel_for(100, [](std::size_t i) {
      if (i == 37) throw std::runtime_error("boom");
    }, threads), std::runtime_error);
  }
}

TEST(ParallelFor, ResultsDoNotDependOnTheThreadCount) {
  const SyntheticRig rig = synthetic_rig();
  const std::vector<Frame> frames = synthetic_frames(rig, 3);
  const std::vector<Vec6> offsets = grid_neighbours(make_offset(0.5, 0.5, 0.5));
  auto scores_with = [&](unsigned threads) {
    std::vector<double> scores(offsets.size());
    parallel_for(offsets.size(), [&](std::size_t i) {
      scores[i] = alignment_score(frames, rig.camera, apply_offset(rig.T_cam_lidar, offsets[i]));
    }, threads);
    return scores;
  };
  EXPECT_EQ(scores_with(1), scores_with(4));
}

TEST(Rng, SameSeedGivesTheSameSequence) {
  Rng a(42), b(42), c(43);
  bool differs = false;
  for (int i = 0; i < 100; ++i) {
    const double x = a.uniform();
    EXPECT_DOUBLE_EQ(x, b.uniform());
    EXPECT_GE(x, 0.0);
    EXPECT_LT(x, 1.0);
    if (x != c.uniform()) differs = true;
  }
  EXPECT_TRUE(differs);
}

TEST(Rng, UnitVectorsHaveLengthOneAndPointEverywhere) {
  Rng rng(5);
  Vec3 mean = Vec3::Zero();
  const int n = 4000;
  for (int i = 0; i < n; ++i) {
    const Vec3 v = rng.unit_vector();
    EXPECT_NEAR(v.norm(), 1.0, 1e-12);
    mean += v / n;
  }
  EXPECT_LT(mean.norm(), 0.05) << "directions should average out";
}
