#include "cdm/monitor.hpp"

#include <cmath>
#include <stdexcept>
#include <utility>

namespace cdm {

Check check_calibration(FrameSpan frames, const Camera& camera, const Pose& T_cam_lidar,
                        const MonitorOptions& options) {
  Check check;
  check.beats_chance = beats_chance(frames, camera, T_cam_lidar);
  check.upright_beats_chance = beats_chance(frames, camera, T_cam_lidar, Outlines::kUpright);
  check.level_beats_chance = beats_chance(frames, camera, T_cam_lidar, Outlines::kLevel);
  const bool look_later = options.search.use_wide && !options.always_look_further && std::isfinite(check.beats_chance) &&
                          all_have_wide_maps(frames);

  auto settle = [&](const Estimate& estimate) {
    check.estimate = estimate;
    check.suggested = apply_offset(T_cam_lidar, estimate.offset);
    check.error = offset_between(check.suggested, T_cam_lidar) - options.baseline;
    check.error_deg = rotation_deg(check.error);
    check.dots_px = dots_off_px(camera, check.error.head<3>());
    check.score_gain = estimate.start_score > 0.0 ? estimate.end_score / estimate.start_score - 1.0 : 0.0;
  };

  EstimateOptions search = options.search;
  if (look_later) search.use_wide = false;
  settle(estimate_offset(frames, camera, T_cam_lidar, search));
  check.agreement = agreement(frames, camera, T_cam_lidar, check.suggested);

  const bool wary = options.min_agreement > 0.0;
  const bool large = over_limit(check, camera, options);
  const bool backed = !wary || check.agreement.t >= options.min_agreement;
  check.lost = wary && check.beats_chance < options.min_agreement;
  check.exceeds = (large && backed) || check.lost;
  check.unsure = large && !check.exceeds;

  if (look_later && check.exceeds) settle(look_further(frames, camera, T_cam_lidar, options.search, check.estimate));
  return check;
}

bool over_limit(const Check& check, const Camera& camera, const MonitorOptions& options) {
  if (options.measure == Measure::kDots) return check.dots_px >= deg2rad(options.alarm_deg) * camera.focal_px();
  return check.error_deg >= options.alarm_deg;
}

Health AlarmState::update(const Check& check, const MonitorOptions& options) {
  if (check.unsure) {
    // No evidence either way.
  } else if (check.exceeds) {
    ++bad_streak;
    good_streak = 0;
    if (bad_streak >= options.checks_to_alarm) health = Health::kDrifted;
  } else {
    ++good_streak;
    bad_streak = 0;
    if (good_streak >= options.checks_to_clear) health = Health::kOk;
  }
  return health;
}

DriftMonitor::DriftMonitor(const Camera& camera, const Pose& T_cam_lidar, const MonitorOptions& options)
    : camera_(camera), T_cam_lidar_(T_cam_lidar), options_(options) {
  if (options_.window == 0 || options_.hop == 0 || options_.frame_stride == 0) {
    throw std::invalid_argument("DriftMonitor: window, hop and frame_stride must be positive");
  }
  if (options_.checks_to_alarm < 1 || options_.checks_to_clear < 1) {
    throw std::invalid_argument("DriftMonitor: checks_to_alarm and checks_to_clear must be at least 1");
  }
}

void DriftMonitor::set_calibration(const Pose& T_cam_lidar) {
  T_cam_lidar_ = T_cam_lidar;
  alarm_ = AlarmState{};
}

void DriftMonitor::skip() {
  if (wants_next()) throw std::logic_error("DriftMonitor::skip called on a frame the monitor needs");
  ++pushed_;
}

std::optional<Check> DriftMonitor::push(Frame frame) {
  const std::size_t frame_number = pushed_++;
  if (frame_number % options_.frame_stride != 0) return std::nullopt;

  buffer_.push_back({frame_number, std::move(frame)});
  if (buffer_.size() > options_.window) buffer_.pop_front();
  ++sampled_since_check_;
  if (buffer_.size() < options_.window || sampled_since_check_ < options_.hop) return std::nullopt;
  sampled_since_check_ = 0;

  // The scorer wants contiguous frames; a deque is not. Moving the frames out
  // and back avoids copying the edge maps.
  scratch_.clear();
  scratch_.reserve(buffer_.size());
  for (Buffered& b : buffer_) scratch_.push_back(std::move(b.frame));
  Check check = check_calibration(scratch_, camera_, T_cam_lidar_, options_);
  for (std::size_t i = 0; i < buffer_.size(); ++i) buffer_[i].frame = std::move(scratch_[i]);

  check.index = checks_++;
  check.first_frame = buffer_.front().frame_number;
  check.last_frame = buffer_.back().frame_number;

  check.health = alarm_.update(check, options_);
  return check;
}

}  // namespace cdm
