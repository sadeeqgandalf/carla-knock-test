#pragma once
// Searching the neighbourhood of a calibration: the local-optimum test and a
// derivative-free refinement.

#include <vector>

#include "cdm/camera.hpp"
#include "cdm/objective.hpp"
#include "cdm/se3.hpp"

namespace cdm {

/// Every offset on the grid around zero where each axis with a non-zero step
/// takes -step, 0 or +step, leaving out the all-zero centre. Three active axes
/// give 26 neighbours, six give 728.
std::vector<Vec6> grid_neighbours(const Vec6& step);

/// The 2k offsets that move along one active axis at a time.
std::vector<Vec6> axis_neighbours(const Vec6& step);

struct NeighbourTest {
  double centre_score = 0.0;
  double best_neighbour_score = 0.0;
  int worse = 0;   ///< neighbours that score below the centre
  int total = 0;

  /// Share of neighbours that score below the centre. Close to 1 when the
  /// calibration under test is a local optimum, lower when it is not.
  double fraction_worse() const { return total > 0 ? static_cast<double>(worse) / total : 1.0; }
};

/// Score the calibration and all its grid neighbours on the same frames.
NeighbourTest neighbour_test(FrameSpan frames, const Camera& camera, const Pose& T_cam_lidar, const Vec6& step);

struct RefineOptions {
  Vec6 initial_step = make_offset(0.4, 0.4, 0.4);    ///< zero entries freeze that axis
  Vec6 min_step = make_offset(0.025, 0.025, 0.025);  ///< search stops once every active step is below this
  int max_iterations = 60;
  bool full_grid = true;   ///< true: 3^k - 1 neighbours per step; false: 2k axis moves
  EdgeMap map = EdgeMap::kSharp;       ///< which edge map the score reads
  int every = 1;                       ///< look at every n-th point only
  Vec6 first_guess = Vec6::Zero();     ///< where the search begins, as an offset from T_start
};

struct RefineResult {
  Vec6 offset = Vec6::Zero();   ///< correction relative to T_start (it includes the first guess)
  double start_score = 0.0;     ///< score at the first guess
  double end_score = 0.0;
  int iterations = 0;
  int evaluations = 0;
};

/// Pattern search for a nearby calibration with a higher alignment score. Move
/// to the best neighbour while one improves the score, otherwise halve the step.
/// The score is not smooth, so no gradients are used.
RefineResult refine(FrameSpan frames, const Camera& camera, const Pose& T_start, const RefineOptions& options = {});

/// Search settings for the wide map: same first step, but it stops at a tenth
/// of a degree because the sharp map finishes the job.
inline RefineOptions wide_search_defaults() {
  RefineOptions options;
  options.map = EdgeMap::kWide;
  options.min_step = make_offset(0.1, 0.1, 0.1);
  return options;
}

/// Search settings for the wide map when the sharp one has its surroundings subtracted. That sharp map is flat
/// away from its peak, so after a large knock the search on it has nothing to climb. This one only has to
/// bring it within reach: long strides, one axis at a time, on a quarter of the points.
inline RefineOptions far_search_defaults() {
  RefineOptions options = wide_search_defaults();
  options.initial_step = make_offset(1.6, 1.6, 1.6);
  options.full_grid = false;
  options.every = 4;
  return options;
}

struct EstimateOptions {
  RefineOptions sharp;                           ///< searches on the sharp map
  RefineOptions wide = wide_search_defaults();   ///< the proposal search on the wide map
  bool use_wide = true;                          ///< false: ignore wide maps even if the frames have them
};

struct Estimate {
  Vec6 offset = Vec6::Zero();   ///< correction relative to T_start
  double start_score = 0.0;     ///< sharp score at T_start
  double end_score = 0.0;       ///< sharp score at the chosen calibration
  int evaluations = 0;
  bool took_wide_proposal = false;   ///< the answer came by way of the wide map
};

/// Best nearby calibration.
///
/// By default this is one search on the sharp map from T_start. If the frames
/// were built with a wide map as well (ImageEdgeParams::wide_gamma > 0) it
/// becomes a two-step search:
///
///   1. search the sharp map from T_start;
///   2. search the wide map from T_start, then the sharp map from where that ends;
///   3. keep whichever of the two ends with the higher sharp score.
///
/// The idea was that the wide map reaches errors the sharp one cannot see while
/// the sharp score keeps the final say. On the development drives it did not
/// pay: the sharp search alone already recovered errors of 2 degrees, and on
/// one drive the wide step wandered tens of degrees away to a pose where
/// different points are in view and the sharp score is no longer comparable.
/// It is kept as an option so that result can be reproduced.
///
/// With the surroundings subtracted from the sharp map (ImageEdgeParams::surroundings_px) the wide map earns
/// its keep: see far_search_defaults(), and check_calibration() for when it is used.
Estimate estimate_offset(FrameSpan frames, const Camera& camera, const Pose& T_start,
                         const EstimateOptions& options = {});

/// Steps 2 and 3 of the above, given the result of step 1.
Estimate look_further(FrameSpan frames, const Camera& camera, const Pose& T_start, const EstimateOptions& options,
                      const Estimate& so_far);

/// How widely a window agrees that one calibration beats another.
///
/// A knocked camera is wrong everywhere, so nearly every frame gains from the
/// right correction. A quirk of one scene (a shadow beside a kerb, say) can
/// outweigh the rest of the window in the total score, but it does not carry
/// over to the other frames. Each frame's gain is taken as a share of its own
/// score, so that a busy scene counts no more than a sparse one. If the maps have
/// had their surroundings subtracted, that score can be near zero, and the share
/// is of what the frame's points would earn on average ground.
struct Agreement {
  double share_better = 0.0;   ///< share of frames that score higher under the candidate
  double t = 0.0;              ///< mean gain divided by its standard error
};

/// What each frame gains from the candidate, as such a share. A frame with no
/// outline in view gains nothing.
std::vector<double> frame_gains(FrameSpan frames, const Camera& camera, const Pose& current, const Pose& candidate);

Agreement agreement(FrameSpan frames, const Camera& camera, const Pose& current, const Pose& candidate);

/// How clearly a calibration beats chance: the mean over the frames of its score, divided by the standard error.
///
/// This needs edge maps with their surroundings subtracted (ImageEdgeParams::surroundings_px). There, points
/// dropped at random earn nothing on average, so near zero means the points do not land on the picture's
/// outlines at all. For other maps there is no telling, and it returns infinity.
double beats_chance(FrameSpan frames, const Camera& camera, const Pose& T_cam_lidar, Outlines outlines = Outlines::kAll);

}  // namespace cdm
