#include <gtest/gtest.h>

#include <cmath>

#include <Eigen/Geometry>

#include "cdm/camera.hpp"
#include "cdm/se3.hpp"

using namespace cdm;

TEST(So3, ExpThenLogReturnsTheRotationVector) {
  for (const Vec3& w : {Vec3(0.3, -0.2, 0.1), Vec3(0.0, 0.0, 1.5), Vec3(-1.0, 0.4, 2.0), Vec3(1e-6, 0.0, 0.0)}) {
    EXPECT_LT((so3_log(so3_exp(w)) - w).norm(), 1e-9) << "w = " << w.transpose();
  }
}

TEST(So3, ExpGivesAProperRotation) {
  const Mat3 R = so3_exp(Vec3(0.7, -1.1, 0.4));
  EXPECT_LT((R.transpose() * R - Mat3::Identity()).norm(), 1e-12);
  EXPECT_NEAR(R.determinant(), 1.0, 1e-12);
}

TEST(So3, QuarterTurnAboutZTakesXToY) {
  const Vec3 rotated = so3_exp(Vec3(0.0, 0.0, kPi / 2.0)) * Vec3::UnitX();
  EXPECT_LT((rotated - Vec3::UnitY()).norm(), 1e-12);
}

TEST(So3, AnglesTooSmallToNormaliseStillWork) {
  const Mat3 R = so3_exp(Vec3(1e-14, -2e-14, 0.0));
  EXPECT_LT((R - Mat3::Identity()).norm(), 1e-12);
  EXPECT_TRUE(R.allFinite());
}

TEST(Pose, InverseUndoesTheTransform) {
  const Pose T{so3_exp(Vec3(0.2, 0.5, -0.3)), Vec3(1.0, -2.0, 0.5)};
  const Vec3 p(3.0, 4.0, 5.0);
  EXPECT_LT((T.inverse() * (T * p) - p).norm(), 1e-12);
  const Pose identity = T * T.inverse();
  EXPECT_LT((identity.R - Mat3::Identity()).norm(), 1e-12);
  EXPECT_LT(identity.t.norm(), 1e-12);
}

TEST(Pose, CompositionAppliesTheRightHandSideFirst) {
  const Pose A{so3_exp(Vec3(0.0, 0.0, kPi / 2.0)), Vec3(1.0, 0.0, 0.0)};
  const Pose B{Mat3::Identity(), Vec3(0.0, 2.0, 0.0)};
  const Vec3 p(1.0, 0.0, 0.0);
  EXPECT_LT(((A * B) * p - A * (B * p)).norm(), 1e-12);
  // B first: (1,2,0); then the quarter turn gives (-2,1,0); then +x gives (-1,1,0).
  EXPECT_LT(((A * B) * p - Vec3(-1.0, 1.0, 0.0)).norm(), 1e-12);
}

TEST(Offset, BetweenRecoversWhatWasApplied) {
  const Pose T{so3_exp(Vec3(1.2, -1.2, 1.2)), Vec3(0.0, -0.08, -0.27)};
  const Vec6 offset = make_offset(0.4, -1.1, 0.25, 0.03, -0.02, 0.05);
  const Vec6 recovered = offset_between(T, apply_offset(T, offset));
  EXPECT_LT((recovered - offset).norm(), 1e-9);
}

TEST(Offset, ZeroLeavesThePoseUnchanged) {
  const Pose T{so3_exp(Vec3(0.1, 0.2, 0.3)), Vec3(1.0, 2.0, 3.0)};
  const Pose same = apply_offset(T, Vec6::Zero());
  EXPECT_LT((same.R - T.R).norm(), 1e-12);
  EXPECT_LT((same.t - T.t).norm(), 1e-12);
}

TEST(Offset, SizesAreReportedInDegreesAndMetres) {
  const Vec6 offset = make_offset(0.0, 0.6, 0.8, 0.3, 0.0, 0.4);
  EXPECT_NEAR(rotation_deg(offset), 1.0, 1e-12);
  EXPECT_NEAR(translation_m(offset), 0.5, 1e-12);
}

TEST(Camera, PointOnTheOpticalAxisLandsOnThePrincipalPoint) {
  const Camera cam = Camera::pinhole(700.0, 700.0, 600.0, 180.0, 1200, 360);
  const auto px = cam.project(Pose{}, Vec3(0.0, 0.0, 10.0));
  ASSERT_TRUE(px.has_value());
  EXPECT_NEAR(px->x(), 600.0, 1e-9);
  EXPECT_NEAR(px->y(), 180.0, 1e-9);
}

TEST(Camera, OneMetreSidewaysAtTenMetresIsATenthOfTheFocalLength) {
  const Camera cam = Camera::pinhole(700.0, 700.0, 600.0, 180.0, 1200, 360);
  const auto px = cam.project(Pose{}, Vec3(1.0, -0.5, 10.0));
  ASSERT_TRUE(px.has_value());
  EXPECT_NEAR(px->x(), 600.0 + 70.0, 1e-9);
  EXPECT_NEAR(px->y(), 180.0 - 35.0, 1e-9);
}

TEST(Camera, RejectsPointsBehindTheCameraAndOutsideTheImage) {
  const Camera cam = Camera::pinhole(700.0, 700.0, 600.0, 180.0, 1200, 360);
  EXPECT_FALSE(cam.project(Pose{}, Vec3(0.0, 0.0, -5.0)).has_value());
  EXPECT_FALSE(cam.project(Pose{}, Vec3(0.0, 0.0, 0.1)).has_value()) << "closer than the minimum depth";
  EXPECT_FALSE(cam.project(Pose{}, Vec3(20.0, 0.0, 10.0)).has_value()) << "far off to the right";
  EXPECT_FALSE(cam.project(Pose{}, Vec3(0.0, 9.0, 10.0)).has_value()) << "far below";
}

TEST(Camera, LidarToPixelMatchesTheStepByStepProjection) {
  Camera cam;
  cam.P << 721.5, 0.0, 609.6, 44.9,
           0.0, 721.5, 172.9, 0.22,
           0.0, 0.0, 1.0, 0.0027;
  cam.R_rect = so3_exp(Vec3(0.004, -0.007, 0.01));
  cam.width = 1242;
  cam.height = 375;
  Pose T;
  T.R << 0.0, -1.0, 0.0,
         0.0, 0.0, -1.0,
         1.0, 0.0, 0.0;
  T.t = Vec3(-0.004, -0.076, -0.272);
  const Vec3 p_lidar(12.0, 1.5, -0.8);

  const Vec3 in_camera = T * p_lidar;
  const Vec3 rectified = cam.R_rect * in_camera;
  const Eigen::Vector3d uvw = cam.P * rectified.homogeneous();
  const auto px = cam.project(T, p_lidar);
  ASSERT_TRUE(px.has_value());
  EXPECT_NEAR(px->x(), uvw.x() / uvw.z(), 1e-9);
  EXPECT_NEAR(px->y(), uvw.y() / uvw.z(), 1e-9);
}

TEST(Camera, PositiveYawOffsetMovesPointsRightByFocalTimesTangent) {
  const Camera cam = Camera::pinhole(700.0, 700.0, 600.0, 180.0, 1200, 360);
  const Vec3 p(0.0, 0.0, 30.0);
  const auto px = cam.project(apply_offset(Pose{}, make_offset(0.0, 1.0, 0.0)), p);
  ASSERT_TRUE(px.has_value());
  EXPECT_NEAR(px->x() - 600.0, 700.0 * std::tan(deg2rad(1.0)), 1e-9);
  EXPECT_NEAR(px->y(), 180.0, 1e-9);
}

TEST(Camera, PositivePitchOffsetMovesPointsUp) {
  const Camera cam = Camera::pinhole(700.0, 700.0, 600.0, 180.0, 1200, 360);
  const auto px = cam.project(apply_offset(Pose{}, make_offset(1.0, 0.0, 0.0)), Vec3(0.0, 0.0, 30.0));
  ASSERT_TRUE(px.has_value());
  EXPECT_NEAR(px->y() - 180.0, -700.0 * std::tan(deg2rad(1.0)), 1e-9);
}

TEST(Camera, ATiltMovesTheDotsFarLessThanATurn) {
  const Camera kitti = Camera::pinhole(721.5, 721.5, 621.0, 187.5, 1242, 375);
  const double degree = deg2rad(1.0);
  EXPECT_NEAR(dots_off_px(kitti, Vec3(degree, 0.0, 0.0)), 12.9, 0.1);   // up or down
  EXPECT_NEAR(dots_off_px(kitti, Vec3(0.0, degree, 0.0)), 16.0, 0.1);   // sideways: more towards the edges of a wide photo
  EXPECT_NEAR(dots_off_px(kitti, Vec3(0.0, 0.0, degree)), 6.5, 0.1);    // tilt: nothing in the middle, most at the edges
  EXPECT_NEAR(dots_off_px(kitti, Vec3::Zero()), 0.0, 1e-9);
}
