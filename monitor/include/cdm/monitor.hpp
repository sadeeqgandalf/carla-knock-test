#pragma once
// The drift monitor: feed it frames as they arrive, and it reports whether the
// calibration in use still agrees with what the two sensors see.

#include <cstddef>
#include <deque>
#include <optional>

#include "cdm/camera.hpp"
#include "cdm/objective.hpp"
#include "cdm/search.hpp"
#include "cdm/se3.hpp"

namespace cdm {

/// What the alarm limit is held against: the angle by which the camera seems turned, or how far that moves the dots on
/// the photo. On KITTI's camera one degree sideways moves the average dot by 16 pixels, one degree of tilt (roll) by
/// 6.5. What hurts is a dot that lands beside the cyclist it came from, so the second is the better measure.
enum class Measure { kAngle, kDots };

struct MonitorOptions {
  /// Use every stride-th frame. Frames a tenth of a second apart show almost
  /// the same scene, and it is variety of scenes that makes the estimate
  /// reliable, so the window is spread over time instead.
  std::size_t frame_stride = 3;
  std::size_t window = 25;   ///< sampled frames scored together: 7.5 s at 10 Hz with stride 3
  std::size_t hop = 5;       ///< sampled frames between checks: 1.5 s

  EstimateOptions search;    ///< how the best nearby calibration is found

  double alarm_deg = 0.4;    ///< an estimated error at least this large counts against the calibration
  Measure measure = Measure::kAngle;   ///< with kDots the limit is alarm_deg at the middle of the photo: 5 pixels on KITTI
  int checks_to_alarm = 2;   ///< consecutive bad checks before the alarm is raised
  int checks_to_clear = 2;   ///< consecutive good checks before it is cleared

  /// How widely the frames must back an error before it counts: the smallest
  /// Agreement::t. A knocked camera is wrong in every scene, while a misleading
  /// scene is wrong in one. Zero turns the test off.
  ///
  /// With the surroundings subtracted from the edge maps it is also how clearly the
  /// calibration in use must beat chance. If it does not, that counts as an error,
  /// whether or not the search found the way back. Without this a large knock could
  /// pass unnoticed: from too far away the search ends anywhere, and no frame backs that.
  double min_agreement = 0.0;

  /// When to look further away for a better calibration, if the frames carry wide maps: only once something seems
  /// wrong, or at every check. A camera turned straight sideways keeps every level outline on its edge, so the
  /// calibration in use can still beat chance, and the search nearby ends on some small bump. Then nothing seems wrong.
  bool always_look_further = false;

  /// What the monitor reads on a calibration known to be good, taken when the
  /// sensors are set up. It is subtracted from every later estimate.
  Vec6 baseline = Vec6::Zero();
};

enum class Health { kOk, kDrifted };

struct Check {
  std::size_t index = 0;         ///< 0, 1, 2, ... one per completed check
  std::size_t first_frame = 0;   ///< oldest frame in the window, counted from the first push
  std::size_t last_frame = 0;    ///< newest frame in the window

  /// Estimated error of the calibration in use: the offset that takes the best
  /// nearby calibration to the one in use, with the baseline removed.
  Vec6 error = Vec6::Zero();
  double error_deg = 0.0;        ///< rotation size of `error`
  double dots_px = 0.0;          ///< how far `error` moves the average dot on the photo, see dots_off_px
  double score_gain = 0.0;       ///< relative score improvement the suggested calibration brings
  Pose suggested;                ///< the calibration the search prefers
  Estimate estimate;             ///< how it got there
  Agreement agreement;           ///< how widely the frames back the best calibration close by over the one in use
  bool exceeds = false;          ///< the error is over the limit and the frames back it, or the calibration is lost
  double beats_chance = 0.0;     ///< how clearly the calibration in use beats chance (infinite if the maps cannot tell)
  double upright_beats_chance = 0.0;   ///< the same, counting only upright outlines; to explain a verdict, not to make it
  double level_beats_chance = 0.0;     ///< and only level ones
  bool lost = false;             ///< it does not beat chance
  bool unsure = false;           ///< the error is over the limit, but too few frames back it: the alarm stays as it was.
                                 ///< The learned monitor says so when it knows too little to say anything, see give_or_take_px
  Health health = Health::kOk;   ///< state after this check
};

/// Is this check's error over the limit? Held against the angle or the dots, whichever the options say.
bool over_limit(const Check& check, const Camera& camera, const MonitorOptions& options);

/// When the light goes on and off: only after several checks in a row that agree.
struct AlarmState {
  int bad_streak = 0;
  int good_streak = 0;
  Health health = Health::kOk;

  /// Count one more check. An unsure one is no evidence either way.
  Health update(const Check& check, const MonitorOptions& options);
};

class DriftMonitor {
 public:
  DriftMonitor(const Camera& camera, const Pose& T_cam_lidar, const MonitorOptions& options = {});

  /// Feed the next frame, in time order. Returns a result whenever a check ran.
  std::optional<Check> push(Frame frame);

  /// False when the next frame would be dropped by the stride. Callers can then
  /// call skip() and save the cost of building a Frame for it.
  bool wants_next() const { return pushed_ % options_.frame_stride == 0; }

  /// Count a frame as seen without supplying it. Only valid when wants_next() is false.
  void skip();

  /// Replace the calibration in use, for example after recalibrating. Buffered
  /// frames are kept; the alarm state starts again from Ok.
  void set_calibration(const Pose& T_cam_lidar);

  Health health() const { return alarm_.health; }
  const Pose& calibration() const { return T_cam_lidar_; }
  const MonitorOptions& options() const { return options_; }

 private:
  struct Buffered {
    std::size_t frame_number;
    Frame frame;
  };

  Camera camera_;
  Pose T_cam_lidar_;
  MonitorOptions options_;
  std::deque<Buffered> buffer_;
  std::vector<Frame> scratch_;   ///< contiguous copy of the window for scoring
  std::size_t pushed_ = 0;
  std::size_t sampled_since_check_ = 0;
  std::size_t checks_ = 0;
  AlarmState alarm_;
};

/// One estimate on a fixed set of frames, without any state: the building block
/// of DriftMonitor::push, exposed for experiments.
///
/// If the frames come with a fair score (surroundings subtracted) and a wide map, it first decides from close
/// by whether something is wrong. Only then does it look further away for what would put it right. So a place
/// far off that happens to score well can never raise the alarm by itself. With always_look_further it can, if the
/// frames back it: that is the price for noticing a camera turned straight sideways.
Check check_calibration(FrameSpan frames, const Camera& camera, const Pose& T_cam_lidar, const MonitorOptions& options);

}  // namespace cdm
