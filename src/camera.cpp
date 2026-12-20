#include "cdm/camera.hpp"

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

}  // namespace cdm
