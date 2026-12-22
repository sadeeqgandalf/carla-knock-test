#include "cdm/experiments.hpp"

#include <cmath>

#include <Eigen/Geometry>

namespace cdm {

Vec3 Rng::unit_vector() {
  // Rejection-sample the unit ball, then normalise.
  for (;;) {
    const Vec3 v(uniform(-1.0, 1.0), uniform(-1.0, 1.0), uniform(-1.0, 1.0));
    const double norm = v.norm();
    if (norm > 1e-3 && norm <= 1.0) return v / norm;
  }
}

std::vector<std::pair<double, Vec6>> injection_errors(const InjectionConfig& config, Rng& rng) {
  std::vector<std::pair<double, Vec6>> errors;
  for (const double level : config.rotation_deg) {
    // With nothing injected every trial would be identical, so one is enough.
    const int repeats = level == 0.0 ? 1 : config.trials_per_level;
    for (int repeat = 0; repeat < repeats; ++repeat) {
      Vec6 error = Vec6::Zero();
      error.head<3>() = deg2rad(level) * rng.unit_vector();
      errors.emplace_back(level, error);
    }
  }
  for (const Vec6& error : config.exactly) errors.emplace_back(rotation_deg(error), error);
  return errors;
}

std::vector<InjectionTrial> run_injection_trials(FrameSpan frames, const Camera& camera, const Pose& T_reference,
                                                 const InjectionConfig& config) {
  std::vector<InjectionTrial> trials;
  if (config.window == 0 || config.hop == 0) return trials;
  Rng rng(config.seed);

  std::size_t window_index = 0;
  for (std::size_t first = 0; first + config.window <= frames.size(); first += config.hop, ++window_index) {
    const FrameSpan window(&frames[first], config.window);
    for (const auto& [size_deg, error] : injection_errors(config, rng)) {
      InjectionTrial trial;
      trial.window_index = window_index;
      trial.first_frame = first;
      trial.injected_deg = size_deg;
      trial.injected = error;

      const Pose T_disturbed = apply_offset(T_reference, trial.injected);
      trial.fraction_worse = neighbour_test(window, camera, T_disturbed, config.test_step).fraction_worse();

      const Check check = check_calibration(window, camera, T_disturbed, config.monitor);
      const Estimate& refined = check.estimate;
      trial.correction = refined.offset;
      trial.agreement = check.agreement;
      trial.beats_chance = check.beats_chance;
      trial.exceeds = check.exceeds;
      trial.residual = offset_between(T_reference, apply_offset(T_disturbed, refined.offset));
      trial.pixels_before = mean_pixel_shift(window, camera, T_reference, T_disturbed);
      trial.pixels_after = mean_pixel_shift(window, camera, T_reference, apply_offset(T_disturbed, refined.offset));
      trial.start_score = refined.start_score;
      trial.end_score = refined.end_score;
      trial.evaluations = refined.evaluations;
      trial.took_wide_proposal = refined.took_wide_proposal;
      trials.push_back(trial);
    }
  }
  return trials;
}

Frame with_sensor_knock(Frame frame, const Pose& T_reference, const Vec6& motion) {
  // True extrinsic after the knock: K * T_reference, with K = offset_pose(motion).
  // Moving every point by X = T_reference^-1 * K^-1 * T_reference makes the old
  // calibration wrong by exactly that amount: T_reference * X^-1 = K * T_reference.
  const Pose X = T_reference.inverse() * offset_pose(motion).inverse() * T_reference;
  const Eigen::Matrix3f R = X.R.cast<float>();
  const Eigen::Vector3f t = X.t.cast<float>();
  for (Eigen::Index i = 0; i < frame.lidar.size(); ++i) {
    frame.lidar.points.col(i) = R * frame.lidar.points.col(i) + t;
  }
  return frame;
}

double mean_pixel_shift(FrameSpan frames, const Camera& camera, const Pose& T_a, const Pose& T_b) {
  const Mat34 Ma = camera.lidar_to_pixel(T_a);
  const Mat34 Mb = camera.lidar_to_pixel(T_b);
  double total = 0.0;
  long count = 0;
  for (const Frame& frame : frames) {
    for (Eigen::Index i = 0; i < frame.lidar.size(); ++i) {
      const Eigen::Vector4d p = frame.lidar.points.col(i).cast<double>().homogeneous();
      const Eigen::Vector3d a = Ma * p;
      const Eigen::Vector3d b = Mb * p;
      if (a.z() < kMinDepthM || b.z() < kMinDepthM) continue;
      const Eigen::Vector2d pa(a.x() / a.z(), a.y() / a.z());
      if (pa.x() < 0.0 || pa.y() < 0.0 || pa.x() > camera.width - 1.0 || pa.y() > camera.height - 1.0) continue;
      const Eigen::Vector2d pb(b.x() / b.z(), b.y() / b.z());
      total += (pa - pb).norm();
      ++count;
    }
  }
  return count > 0 ? total / static_cast<double>(count) : 0.0;
}

}  // namespace cdm
