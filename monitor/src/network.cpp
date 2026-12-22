#include "cdm/network.hpp"

#include <algorithm>
#include <cmath>
#include <limits>
#include <stdexcept>

#include <Eigen/Eigenvalues>
#include <Eigen/LU>

namespace cdm {

namespace {

constexpr double kFarthestM = 80.0;
constexpr int kDotPictures = 6;

/// Where a pixel of the window looks, with the third number 1.
Vec3 ray(double u, double v) {
  return {(u - (kNetWidth - 1) / 2.0) / kNetFocalPx, (v - (kNetHeight - 1) / 2.0) / kNetFocalPx, 1.0};
}

/// Shrink one row or column to half by averaging, exactly as Pillow's BOX filter does, which made the training photos.
/// KITTI's 375 rows become 187, so now and then three rows go into one.
std::vector<std::pair<int, int>> spans(int from, int to) {
  const double scale = static_cast<double>(from) / to, support = 0.5 * scale;
  std::vector<std::pair<int, int>> out;
  for (int i = 0; i < to; ++i) {
    const double centre = (i + 0.5) * scale;
    int first = std::max(0, static_cast<int>(centre - support + 0.5));
    int last = std::min(from, static_cast<int>(centre + support + 0.5));
    while (first < last && (first - centre + 0.5) / scale <= -0.5) ++first;
    while (first < last && (last - 1 - centre + 0.5) / scale > 0.5) --last;
    out.emplace_back(first, last);
  }
  return out;
}

}  // namespace

Mat3 net_window() { return so3_exp(Vec3(deg2rad(kNetDownDeg), 0.0, 0.0)); }

HalfPhoto halve(const RgbImage& photo, const Camera& camera) {
  const int w = photo.width / 2, h = photo.height / 2;
  if (w < 1 || h < 1) throw std::invalid_argument("halve: the photo is too small");
  const auto columns = spans(photo.width, w), rows = spans(photo.height, h);
  FloatImage narrow(w, photo.height);
  for (int y = 0; y < photo.height; ++y) {
    for (int x = 0; x < w; ++x) {
      const auto [first, last] = columns[static_cast<std::size_t>(x)];
      float total = 0.f;
      for (int k = first; k < last; ++k) {
        const std::uint8_t* p = photo.pixel(k, y);
        total += static_cast<float>((p[0] * 19595 + p[1] * 38470 + p[2] * 7471 + 0x8000) >> 16);   // Pillow's grey
      }
      narrow.at(x, y) = std::floor(total / static_cast<float>(last - first) + 0.5f);
    }
  }
  HalfPhoto half;
  half.grey = FloatImage(w, h);
  for (int y = 0; y < h; ++y) {
    const auto [first, last] = rows[static_cast<std::size_t>(y)];
    for (int x = 0; x < w; ++x) {
      float total = 0.f;
      for (int k = first; k < last; ++k) total += narrow.at(x, k);
      half.grey.at(x, y) = std::floor(total / static_cast<float>(last - first) + 0.5f);
    }
  }
  const double sx = static_cast<double>(w) / photo.width, sy = static_cast<double>(h) / photo.height;
  half.fx = camera.P(0, 0) * sx;
  half.fy = camera.P(1, 1) * sy;
  half.cx = camera.P(0, 2) * sx - 0.25;   // the middle of pixel 0 of the big photo is at -0.25 in the small one
  half.cy = camera.P(1, 2) * sy - 0.25;
  return half;
}

std::vector<float> photo_in_window(const HalfPhoto& photo, const Mat3& view) {
  std::vector<float> out(static_cast<std::size_t>(kNetWidth * kNetHeight));
  const Mat3 back = view.transpose();
  const int w = photo.grey.width, h = photo.grey.height;
  std::size_t i = 0;
  for (int v = 0; v < kNetHeight; ++v) {
    for (int u = 0; u < kNetWidth; ++u, ++i) {
      const Vec3 d = back * ray(u, v);
      const double x = std::clamp(photo.fx * d.x() / d.z() + photo.cx, 0.0, w - 1.0);
      const double y = std::clamp(photo.fy * d.y() / d.z() + photo.cy, 0.0, h - 1.0);
      const int x0 = static_cast<int>(x), y0 = static_cast<int>(y), x1 = std::min(x0 + 1, w - 1), y1 = std::min(y0 + 1, h - 1);
      const float a = static_cast<float>(x - x0), b = static_cast<float>(y - y0);
      const float top = photo.grey.at(x0, y0) * (1.f - a) + photo.grey.at(x1, y0) * a;
      const float bottom = photo.grey.at(x0, y1) * (1.f - a) + photo.grey.at(x1, y1) * a;
      out[i] = (top * (1.f - b) + bottom * b) / 255.f;
    }
  }
  return out;
}

std::vector<float> dots_in_window(const LidarScan& scan, const std::optional<SweepMotion>& motion, const Camera& camera,
                                  const Pose& T_cam_lidar, const Mat3& view) {
  if (scan.shine.size() != scan.points.size()) throw std::invalid_argument("dots_in_window: the scan has no reflectance");
  // The camera's own frame: the left colour camera sits a few centimetres beside the reference camera.
  const Mat3 K = camera.P.leftCols<3>();
  const Mat3 turned = view * camera.R_rect * T_cam_lidar.R;
  const Vec3 shift = view * (camera.R_rect * T_cam_lidar.t + K.inverse() * camera.P.col(3));

  constexpr std::size_t kPixels = static_cast<std::size_t>(kNetWidth * kNetHeight);
  std::vector<float> flat(kPixels, 0.f);   // nearness in steps of 1/10000, times 256, plus the shine: so the two travel together
  for (std::size_t i = 0; i < scan.points.size(); ++i) {
    const Eigen::Vector3f& at = scan.points[i];
    const float far = at.norm();
    if (at.x() <= 1.f || far <= 2.5f || far >= static_cast<float>(kFarthestM)) continue;
    const Eigen::Vector3f then = motion ? at_photo_time(at, *motion) : at;
    const Vec3 p = turned * then.cast<double>() + shift;
    if (p.z() <= 1.5) continue;
    const long u = std::lrint(kNetFocalPx * p.x() / p.z() + (kNetWidth - 1) / 2.0);
    const long v = std::lrint(kNetFocalPx * p.y() / p.z() + (kNetHeight - 1) / 2.0);
    if (u < 0 || v < 0 || u >= kNetWidth || v >= kNetHeight) continue;
    const double near = std::clamp(1.0 - std::log(p.z()) / std::log(kFarthestM), 0.001, 1.0);
    const float both = static_cast<float>(std::nearbyint(near * 10000.0) * 256.0 + std::nearbyint(scan.shine[i] * 255.f));
    float& here = flat[static_cast<std::size_t>(v * kNetWidth + u)];
    here = std::max(here, both);
  }

  std::vector<float> full(kPixels, 0.f);   // the rings are some 3 pixels apart: spread every dot by 2 up and down, 1 sideways
  for (int v = 0; v < kNetHeight; ++v) {
    for (int u = 0; u < kNetWidth; ++u) {
      const float value = flat[static_cast<std::size_t>(v * kNetWidth + u)];
      if (value == 0.f) continue;
      for (int b = std::max(0, v - 2); b <= std::min(kNetHeight - 1, v + 2); ++b) {
        for (int a = std::max(0, u - 1); a <= std::min(kNetWidth - 1, u + 1); ++a) {
          float& there = full[static_cast<std::size_t>(b * kNetWidth + a)];
          there = std::max(there, value);
        }
      }
    }
  }

  std::vector<float> out(kDotPictures * kPixels);
  for (std::size_t k = 0; k < 2; ++k) {
    const std::vector<float>& from = k == 0 ? flat : full;
    for (std::size_t i = 0; i < kPixels; ++i) {
      const float near = std::floor(from[i] / 256.f);
      out[(3 * k) * kPixels + i] = near / 10000.f;
      out[(3 * k + 1) * kPixels + i] = (from[i] - 256.f * near) / 255.f;
      out[(3 * k + 2) * kPixels + i] = from[i] > 0.f ? 1.f : 0.f;
    }
  }
  return out;
}

TurnEstimate add_up_votes(const std::vector<float>& slide, const std::vector<float>& weight) {
  constexpr std::size_t kVotes = static_cast<std::size_t>(kNetVotes);
  if (slide.size() != 2 * kVotes || weight.size() != 2 * kVotes) throw std::invalid_argument("add_up_votes: expected two votes for every patch");
  constexpr int kAcross = kNetWidth / kNetPatch;
  Mat3 R = Mat3::Identity(), known = Mat3::Zero();
  for (int round = 0; round < 3; ++round) {
    known = 1e-4 * Mat3::Identity();
    Vec3 pull = Vec3::Zero();
    for (int i = 0; i < kNetVotes; ++i) {
      const Vec3 cell = ray((i % kAcross + 0.5) * kNetPatch - 0.5, (i / kAcross + 0.5) * kNetPatch - 0.5);
      const Vec3 q = R * cell;
      const double x = q.x() / q.z(), y = q.y() / q.z();
      const Vec3 across(-x * y, 1.0 + x * x, -y), down(-(1.0 + y * y), x * y, x);   // what a small turn about each axis does to a patch
      const std::size_t s = static_cast<std::size_t>(i), d = s + kVotes;
      const double miss_across = rad2deg(cell.x() - x) + slide[s], miss_down = rad2deg(cell.y() - y) + slide[d];
      known += weight[s] * across * across.transpose() + weight[d] * down * down.transpose();
      pull += weight[s] * miss_across * across + weight[d] * miss_down * down;
    }
    R = so3_exp(deg2rad(1.0) * (known.inverse() * pull)) * R;
  }
  return {rad2deg(1.0) * so3_log(R), known};
}

TurnEstimate combine(const std::deque<TurnEstimate>& answers) {
  TurnEstimate sum;
  Vec3 pull = Vec3::Zero();
  for (const TurnEstimate& one : answers) {
    sum.known += one.known;
    pull += one.known * one.turn_deg;
  }
  if (!answers.empty()) sum.turn_deg = sum.known.inverse() * pull;
  return sum;
}

double give_or_take_px(const TurnEstimate& answer, const Camera& camera) {
  // The covariance's own axes are independent of each other, so their shares of the squared shift add up.
  const Eigen::SelfAdjointEigenSolver<Mat3> axes(answer.known);
  double total = 0.0;
  for (int k = 0; k < 3; ++k) {
    if (axes.eigenvalues()(k) <= 0.0) return std::numeric_limits<double>::infinity();
    const double sigma_deg = std::min(90.0, 1.0 / std::sqrt(axes.eigenvalues()(k)));
    // Small enough to be far from the horizon, then scaled up: the shift grows in step with the angle.
    total += std::pow(sigma_deg / 0.1 * dots_off_px(camera, deg2rad(0.1) * axes.eigenvectors().col(k)), 2);
  }
  return std::sqrt(total);
}

LearnedMonitor::LearnedMonitor(const Camera& camera, const MonitorOptions& options) : camera_(camera), options_(options) {
  if (options_.window == 0 || options_.hop == 0) throw std::invalid_argument("LearnedMonitor: window and hop must be positive");
  if (options_.checks_to_alarm < 1 || options_.checks_to_clear < 1) throw std::invalid_argument("LearnedMonitor: checks_to_alarm and checks_to_clear must be at least 1");
}

std::optional<Check> LearnedMonitor::push(const TurnEstimate& answer) {
  ++pushed_;
  buffer_.push_back(answer);
  if (buffer_.size() > options_.window) buffer_.pop_front();
  ++since_check_;
  if (buffer_.size() < options_.window || since_check_ < options_.hop) return std::nullopt;
  since_check_ = 0;

  sum_ = combine(buffer_);
  Check check;
  check.index = checks_++;
  check.first_frame = pushed_ - buffer_.size();
  check.last_frame = pushed_ - 1;
  check.error.head<3>() = -deg2rad(1.0) * sum_.turn_deg;
  check.error -= options_.baseline;
  check.error_deg = rotation_deg(check.error);
  check.dots_px = dots_off_px(camera_, check.error.head<3>());
  check.unsure = kSharedMistakes * give_or_take_px(sum_, camera_) >= deg2rad(options_.alarm_deg) * camera_.focal_px();
  check.exceeds = !check.unsure && over_limit(check, camera_, options_);
  check.health = alarm_.update(check, options_);
  return check;
}

}  // namespace cdm
