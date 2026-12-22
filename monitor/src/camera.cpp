#include "cdm/camera.hpp"

#include <cmath>

#include <Eigen/Geometry>

namespace cdm {

Camera Camera::pinhole(double fx, double fy, double cx, double cy, int width, int height) {
  Camera cam;
  cam.P << fx, 0.0, cx, 0.0,
           0.0, fy, cy, 0.0,
           0.0, 0.0, 1.0, 0.0;
  cam.width = width;
  cam.height = height;
  return cam;
}

Mat34 Camera::lidar_to_pixel(const Pose& T_cam_lidar) const {
  Eigen::Matrix4d T = Eigen::Matrix4d::Identity();
  T.topLeftCorner<3, 3>() = R_rect * T_cam_lidar.R;
  T.topRightCorner<3, 1>() = R_rect * T_cam_lidar.t;
  return P * T;
}

std::optional<Eigen::Vector2d> Camera::project(const Pose& T_cam_lidar, const Vec3& p_lidar) const {
  const Eigen::Vector3d uvw = lidar_to_pixel(T_cam_lidar) * p_lidar.homogeneous();
  if (uvw.z() < kMinDepthM) return std::nullopt;
  const Eigen::Vector2d px(uvw.x() / uvw.z(), uvw.y() / uvw.z());
  if (px.x() < 0.0 || px.y() < 0.0 || px.x() > width - 1.0 || px.y() > height - 1.0) return std::nullopt;
  return px;
}

double dots_off_px(const Camera& camera, const Vec3& turn) {
  constexpr int kAcross = 24, kDown = 8;
  const double fx = camera.P(0, 0), fy = camera.P(1, 1), cx = camera.P(0, 2), cy = camera.P(1, 2);
  const Mat3 R = so3_exp(turn);
  double total = 0.0;
  for (int i = 0; i < kAcross; ++i) {
    for (int j = 0; j < kDown; ++j) {
      const double u = (i + 0.5) / kAcross * camera.width, v = (j + 0.5) / kDown * camera.height;
      const Vec3 moved = R * Vec3((u - cx) / fx, (v - cy) / fy, 1.0);
      const double du = fx * moved.x() / moved.z() + cx - u, dv = fy * moved.y() / moved.z() + cy - v;
      total += du * du + dv * dv;
    }
  }
  return std::sqrt(total / (kAcross * kDown));
}

}  // namespace cdm
