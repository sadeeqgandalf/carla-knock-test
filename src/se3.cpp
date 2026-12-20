#include "cdm/se3.hpp"

#include <Eigen/Geometry>

namespace cdm {

Mat3 so3_exp(const Vec3& w) {
  const double angle = w.norm();
  if (angle < 1e-12) {
    // First-order expansion: I + [w]x. Exact enough below a picoradian.
    Mat3 R;
    R << 1.0, -w.z(), w.y(),
         w.z(), 1.0, -w.x(),
         -w.y(), w.x(), 1.0;
    return R;
  }
  return Eigen::AngleAxisd(angle, w / angle).toRotationMatrix();
}

Vec3 so3_log(const Mat3& R) {
  const Eigen::AngleAxisd aa(R);
  return aa.angle() * aa.axis();
}

Pose offset_pose(const Vec6& offset) {
  return {so3_exp(offset.head<3>()), offset.tail<3>()};
}

Pose apply_offset(const Pose& T, const Vec6& offset) {
  return offset_pose(offset) * T;
}

Vec6 offset_between(const Pose& T_ref, const Pose& T) {
  const Pose delta = T * T_ref.inverse();
  Vec6 offset;
  offset.head<3>() = so3_log(delta.R);
  offset.tail<3>() = delta.t;
  return offset;
}

double rotation_deg(const Vec6& offset) { return rad2deg(offset.head<3>().norm()); }

double translation_m(const Vec6& offset) { return offset.tail<3>().norm(); }

Vec6 make_offset(double rx_deg, double ry_deg, double rz_deg, double tx_m, double ty_m, double tz_m) {
  Vec6 o;
  o << deg2rad(rx_deg), deg2rad(ry_deg), deg2rad(rz_deg), tx_m, ty_m, tz_m;
  return o;
}

}  // namespace cdm
