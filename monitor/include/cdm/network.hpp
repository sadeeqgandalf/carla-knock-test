#pragma once
// The learned monitor. A small network looks at one photo and at the lidar's dots drawn as a picture. For every patch of
// 8 x 8 pixels it says how far the dots there have to slide to sit right, and how much that vote weighs. Turning 784 votes
// into one answer is geometry, so it happens here and is tested here, without any network.
//
// Every step repeats what the network was trained with: net/prepare.py, net/pairs.py, net/model.py and net/check.py.

#include <cstddef>
#include <deque>
#include <memory>
#include <optional>
#include <string>
#include <vector>

#include "cdm/camera.hpp"
#include "cdm/image.hpp"
#include "cdm/lidar.hpp"
#include "cdm/monitor.hpp"
#include "cdm/se3.hpp"

namespace cdm {

/// The window the network looks through: 64 by 18 degrees, looking a little down because the lidar has no beams above
/// the horizon. The same for every camera, so the network never sees which camera it is.
constexpr int kNetWidth = 448;
constexpr int kNetHeight = 112;
constexpr int kNetPatch = 8;
constexpr int kNetVotes = (kNetWidth / kNetPatch) * (kNetHeight / kNetPatch);
constexpr double kNetFocalPx = 360.0;
constexpr double kNetDownDeg = 3.0;

/// From the camera's directions to the window's.
Mat3 net_window();

/// The photo in grey at half its size, and the lens that goes with it.
struct HalfPhoto {
  FloatImage grey;   ///< 0 to 255
  double fx = 0.0, fy = 0.0, cx = 0.0, cy = 0.0;
};
HalfPhoto halve(const RgbImage& photo, const Camera& camera);

/// The photo through the window, 0 to 1. `view` takes the camera's directions to the window's: net_window(), or
/// net_window() * K for the photo that a camera knocked by the rotation K would have taken.
std::vector<float> photo_in_window(const HalfPhoto& photo, const Mat3& view);

/// The dots through the window: six pictures one after the other. How near, how shiny, and is there a dot at all; first
/// as measured, then with the gaps between the rings filled. Where two dots meet, the nearer one wins. With `motion`,
/// every dot is first moved to where it was when the photo was taken.
std::vector<float> dots_in_window(const LidarScan& scan, const std::optional<SweepMotion>& motion, const Camera& camera,
                                  const Pose& T_cam_lidar, const Mat3& view);

/// One answer: how far the camera itself has turned, and how much is known about that.
struct TurnEstimate {
  Vec3 turn_deg = Vec3::Zero();   ///< a rotation vector, in the camera's axes: right, down, ahead
  Mat3 known = Mat3::Zero();      ///< the inverse of its covariance, in 1 / degrees^2
};

/// The one turn that agrees best with every patch's vote: weighted least squares, three rounds. If each vote is a bell
/// curve, this is also the most likely turn. `slide` holds all sideways votes, then all up-down votes, in degrees.
TurnEstimate add_up_votes(const std::vector<float>& slide, const std::vector<float>& weight);

/// Several answers about the same turn, each counting for as much as it knows.
TurnEstimate combine(const std::deque<TurnEstimate>& answers);

/// How far off the average dot could be by the answer's own account, in pixels: one standard deviation. With mud on the
/// lens the network answers "not turned, give or take many degrees", and that must not pass for "all is well".
double give_or_take_px(const TurnEstimate& answer, const Camera& camera);

/// A check adds up 25 photos as if each made its own mistakes. But neighbours show almost the same street and share
/// theirs, so the margin of a check has to be this many times as wide. Found on ten roads, before the 19 of the third
/// blind test were opened, and there it held: 71 of 100 checks lay inside, where 68 should. See net/README.md.
constexpr double kSharedMistakes = 3.42;

/// The network itself, in ONNX Runtime. Only there if the library was built with CDM_NETWORK.
class TurnNetwork {
 public:
  explicit TurnNetwork(const std::string& onnx_path, unsigned threads);
  ~TurnNetwork();
  TurnNetwork(const TurnNetwork&) = delete;
  TurnNetwork& operator=(const TurnNetwork&) = delete;

  /// From the two pictures to the votes.
  void vote(const std::vector<float>& photo, const std::vector<float>& dots, std::vector<float>& slide,
            std::vector<float>& weight) const;

  /// All of it for one photo and one scan. `knocked` is the turn of the camera since the photo's calibration was made,
  /// for replaying a knock on a recorded drive; leave it alone in a car.
  TurnEstimate look(const HalfPhoto& photo, const std::vector<float>& dots, const Mat3& knocked = Mat3::Identity()) const;

  static bool available();

 private:
  struct Runtime;
  std::unique_ptr<Runtime> runtime_;
};

/// DriftMonitor's counterpart: feed it one answer per photo. The window, the hop, the limit and the rule for the alarm
/// come from the same options, so the two monitors can be compared check by check.
class LearnedMonitor {
 public:
  LearnedMonitor(const Camera& camera, const MonitorOptions& options);

  /// Returns a result whenever a check ran. As with DriftMonitor, `error` is the error of the calibration in use, so it
  /// points the opposite way from the camera's own turn.
  std::optional<Check> push(const TurnEstimate& answer);

  /// What the latest check knew about its answer.
  const TurnEstimate& sum() const { return sum_; }

 private:
  Camera camera_;
  MonitorOptions options_;
  std::deque<TurnEstimate> buffer_;
  std::size_t pushed_ = 0, since_check_ = 0, checks_ = 0;
  TurnEstimate sum_;
  AlarmState alarm_;
};

}  // namespace cdm
