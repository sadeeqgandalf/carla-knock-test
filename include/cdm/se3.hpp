#pragma once
// Rigid-body transforms and small calibration offsets.

#include <Eigen/Core>

namespace cdm {

using Vec3 = Eigen::Vector3d;
using Mat3 = Eigen::Matrix3d;
using Vec6 = Eigen::Matrix<double, 6, 1>;

/// Rigid transform from a source frame to a destination frame: p_dst = R * p_src + t.
struct Pose {
  Mat3 R = Mat3::Identity();
  Vec3 t = Vec3::Zero();

  Vec3 operator*(const Vec3& p) const { return R * p + t; }
  Pose operator*(const Pose& rhs) const { return {R * rhs.R, R * rhs.t + t}; }
  Pose inverse() const { return {R.transpose(), -(R.transpose() * t)}; }
};

/// Rotation vector (axis * angle, radians) to rotation matrix.
Mat3 so3_exp(const Vec3& w);

/// Rotation matrix to rotation vector (radians). Inverse of so3_exp for angles below pi.
Vec3 so3_log(const Mat3& R);

/// A calibration offset is [rx ry rz tx ty tz]: a rotation vector in radians and a
/// translation in metres, both expressed in the destination (camera) frame.
/// For a camera looking along +z with x right and y down: rx is pitch, ry is yaw, rz is roll.
Pose offset_pose(const Vec6& offset);

/// Apply an offset on the camera side: result = offset_pose(offset) * T.
Pose apply_offset(const Pose& T, const Vec6& offset);

/// The offset that turns T_ref into T: apply_offset(T_ref, offset_between(T_ref, T)) == T.
Vec6 offset_between(const Pose& T_ref, const Pose& T);

/// Rotation angle of an offset in degrees.
double rotation_deg(const Vec6& offset);

/// Translation length of an offset in metres.
double translation_m(const Vec6& offset);

constexpr double kPi = 3.14159265358979323846;
constexpr double deg2rad(double d) { return d * kPi / 180.0; }
constexpr double rad2deg(double r) { return r * 180.0 / kPi; }

/// Build an offset from degrees and metres.
Vec6 make_offset(double rx_deg, double ry_deg, double rz_deg, double tx_m = 0, double ty_m = 0, double tz_m = 0);

}  // namespace cdm
