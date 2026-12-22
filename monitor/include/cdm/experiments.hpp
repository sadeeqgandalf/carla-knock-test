#pragma once
// Controlled experiments: inject a known calibration error and see what the
// neighbour test and the refinement make of it.

#include <cstdint>
#include <utility>
#include <random>
#include <vector>

#include "cdm/camera.hpp"
#include "cdm/monitor.hpp"
#include "cdm/objective.hpp"
#include "cdm/search.hpp"
#include "cdm/se3.hpp"

namespace cdm {

/// Seeded random numbers that give the same sequence on every platform.
/// The standard distributions are not required to, so the conversions are
/// written out here.
class Rng {
 public:
  explicit Rng(std::uint64_t seed) : engine_(seed) {}

  /// Uniform in [0, 1).
  double uniform() { return static_cast<double>(engine_() >> 11) * (1.0 / 9007199254740992.0); }
  double uniform(double low, double high) { return low + (high - low) * uniform(); }

  /// Uniformly distributed direction.
  Vec3 unit_vector();

 private:
  std::mt19937_64 engine_;
};

struct InjectionConfig {
  std::size_t window = 25;                ///< frames scored together
  std::size_t hop = 5;                    ///< frames between window starts
  std::vector<double> rotation_deg = {0.0, 0.1, 0.2, 0.3, 0.5, 0.75, 1.0, 1.5, 2.0};
  int trials_per_level = 3;               ///< random rotation axes tried per window and level
  std::vector<Vec6> exactly;              ///< further errors, the same in every window: random directions can hide a weak spot
  std::uint64_t seed = 1;
  MonitorOptions monitor;                 ///< its window, hop and stride are not used: see above
  Vec6 test_step = make_offset(0.25, 0.25, 0.25);
};

struct InjectionTrial {
  std::size_t window_index = 0;
  std::size_t first_frame = 0;
  double injected_deg = 0.0;
  Vec6 injected = Vec6::Zero();     ///< error added to the reference calibration
  double fraction_worse = 0.0;      ///< neighbour test at the disturbed calibration
  Vec6 correction = Vec6::Zero();   ///< what the search changed, starting from the disturbed calibration
  Vec6 residual = Vec6::Zero();     ///< what is still wrong after refining, relative to the reference
  double pixels_before = 0.0;       ///< mean pixel error of the disturbed calibration against the reference
  double pixels_after = 0.0;        ///< the same after refining
  double start_score = 0.0;
  double end_score = 0.0;
  int evaluations = 0;
  bool took_wide_proposal = false;  ///< the answer came by way of the wide map
  Agreement agreement;              ///< how widely the frames back the correction
  double beats_chance = 0.0;        ///< how clearly the disturbed calibration beats chance
  bool exceeds = false;             ///< the monitor's verdict on this window
};

/// The errors to add in the next window, each with its size in degrees: random directions for every level first, then
/// the exact ones. Called once per window with the same generator, so two monitors that look at the same windows get
/// the same errors.
std::vector<std::pair<double, Vec6>> injection_errors(const InjectionConfig& config, Rng& rng);

/// For every window and every error level: disturb the reference calibration by
/// a rotation of that size about a random axis, then run the neighbour test and
/// the monitor's own check on the disturbed calibration.
std::vector<InjectionTrial> run_injection_trials(FrameSpan frames, const Camera& camera, const Pose& T_reference,
                                                 const InjectionConfig& config = {});

/// Rewrite a frame's lidar points as if the camera had been knocked by `motion`
/// (an offset in the camera frame) after the calibration T_reference was made.
/// Scoring the result with T_reference then behaves like real data from a rig
/// whose true extrinsic has become apply_offset(T_reference, motion). This lets
/// a recorded drive stand in for one where a sensor moved part-way through.
Frame with_sensor_knock(Frame frame, const Pose& T_reference, const Vec6& motion);

/// Mean distance in pixels between where two calibrations put the same lidar
/// edge points. This is the error as the rest of the perception stack feels it.
double mean_pixel_shift(FrameSpan frames, const Camera& camera, const Pose& T_a, const Pose& T_b);

}  // namespace cdm
