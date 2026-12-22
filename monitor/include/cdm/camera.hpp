#pragma once
// Pinhole camera model for a rectified image, and the lidar-to-pixel projection.

#include <optional>

#include <Eigen/Core>

#include "cdm/se3.hpp"

namespace cdm {

using Mat34 = Eigen::Matrix<double, 3, 4>;

/// A rectified pinhole camera in the layout KITTI publishes.
///
/// A point in the reference camera frame becomes a pixel in two steps: rotate it
/// into the rectified frame (R_rect), then apply the 3x4 projection matrix P.
/// P carries the focal length, the principal point and, for cameras other than
/// the reference one, the stereo baseline.
struct Camera {
  Mat34 P = Mat34::Zero();
  Mat3 R_rect = Mat3::Identity();
  int width = 0;
  int height = 0;

  /// Convenience constructor for a plain pinhole camera with no rectification.
  static Camera pinhole(double fx, double fy, double cx, double cy, int width, int height);

  /// The 3x4 matrix that takes a homogeneous lidar point [x y z 1] straight to
  /// homogeneous pixels [u*w v*w w], given the lidar-to-camera extrinsic.
  Mat34 lidar_to_pixel(const Pose& T_cam_lidar) const;

  /// Project one lidar point. Empty if it is behind the camera or outside the image.
  std::optional<Eigen::Vector2d> project(const Pose& T_cam_lidar, const Vec3& p_lidar) const;

  double focal_px() const { return P(0, 0); }
};

/// How far a small turn of the camera moves the dots on its photo, in pixels: the root mean square over the whole photo.
/// `turn` is a rotation vector in radians. Dots are taken to be far away, so the camera's position does not matter.
double dots_off_px(const Camera& camera, const Vec3& turn);

/// Closest depth, in metres, at which a point is still projected.
constexpr double kMinDepthM = 0.5;

}  // namespace cdm
