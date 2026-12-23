import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from knock.geometry import (CAMERA_FROM_CARLA, LIDAR_FROM_CARLA, Route, camera_from_lidar, fov_for_focal, intrinsics, kitti_order,  # noqa: E402
                            knocked, pitch_yaw_roll, pose, rotation)

TILTED = dict(x=12.0, y=-7.0, z=1.7, pitch=4.0, yaw=130.0, roll=-3.0)


def test_pose_matches_carla():
    carla = pytest.importorskip("carla")
    theirs = carla.Transform(carla.Location(12, -7, 1.7), carla.Rotation(pitch=4, yaw=130, roll=-3)).get_matrix()
    np.testing.assert_allclose(pose(**TILTED), theirs, atol=1e-5)


def test_angles_survive_a_round_trip():
    np.testing.assert_allclose(pitch_yaw_roll(pose(**TILTED)), (4, 130, -3), atol=1e-9)


def test_axes():
    right, up = pose(yaw=90)[:3, 0], pose(pitch=90)[:3, 0]
    np.testing.assert_allclose(right, [0, 1, 0], atol=1e-12)  # yaw is clockwise from above
    np.testing.assert_allclose(up, [0, 0, 1], atol=1e-12)  # pitch lifts the nose


def test_camera_from_lidar_puts_points_where_they_belong():
    lidar, camera = pose(z=1.73), pose(x=0.27, y=-0.06, z=1.65)  # the camera is ahead, a little left and lower
    R, t = camera_from_lidar(lidar, camera)
    ahead_left_up = R @ [10, 2, 1] + t  # KITTI lidar frame: 10 m ahead, 2 m left, 1 m up
    np.testing.assert_allclose(ahead_left_up, [-2 + 0.06, -1 - 0.08, 10 - 0.27], atol=1e-12)
    assert np.linalg.det(R) == pytest.approx(1)


def test_camera_from_lidar_agrees_with_going_through_the_world():
    lidar, camera = pose(**TILTED), pose(**TILTED) @ pose(0.3, -0.1, -0.1, 1, 2, 3)
    R, t = camera_from_lidar(lidar, camera)
    seen_by_lidar = np.array([8.0, -3.0, 0.5])
    world = lidar @ np.append(LIDAR_FROM_CARLA @ seen_by_lidar, 1)
    seen_by_camera = CAMERA_FROM_CARLA @ (np.linalg.inv(camera) @ world)[:3]
    np.testing.assert_allclose(R @ seen_by_lidar + t, seen_by_camera, atol=1e-9)


def test_knock_turns_the_calibration_by_exactly_that_much():
    lidar, camera = pose(**TILTED), pose(**TILTED) @ pose(0.27, -0.06, -0.08)
    R, t = camera_from_lidar(lidar, camera)
    R2, t2 = camera_from_lidar(lidar, knocked(camera, (0.3, -0.7, 0.4)))
    np.testing.assert_allclose(R2, rotation((0.3, -0.7, 0.4)) @ R, atol=1e-9)
    np.testing.assert_allclose(t2, rotation((0.3, -0.7, 0.4)) @ t, atol=1e-9)


def test_knock_to_the_right_moves_the_picture_left():
    # Turning about the downward axis by a positive angle moves points to the right in the image,
    # which is what a camera turned to the LEFT sees.
    camera = knocked(pose(), (0, 1, 0))
    assert pitch_yaw_roll(camera)[1] == pytest.approx(-1)


def test_intrinsics_match_kitti():
    fov = fov_for_focal(1242, 721.5377)
    K = intrinsics(1242, 375, fov)
    assert K[0, 0] == pytest.approx(721.5377)
    assert (K[0, 2], K[1, 2]) == (620.5, 187.0)


def test_the_sweep_correction_never_lifts_a_point():
    """The GPS unit once said that the car falls at 6 m/s. See knock/falling_car.md."""
    pytest.importorskip("PIL")
    from net.prepare import at_photo_time
    motion = np.zeros(30)
    motion[8:11], motion[19] = (4, 0.1, -6.2), 0.05
    points = np.array([[10.0, 8.0, -1.0], [10.0, -8.0, 0.5]])
    moved = at_photo_time(points, motion)
    assert np.array_equal(moved[:, 2], points[:, 2])                    # as high as before
    assert abs(moved[:, :2] - points[:, :2]).min() > 0.001              # but moved along with the car


def test_scan_order_starts_ahead_and_goes_round_the_left():
    az = np.radians([-90, 10, 170, -1, 90, -170])
    points = np.stack([np.cos(az), np.sin(az), 0 * az], 1)
    order = kitti_order(np.concatenate([points, points]), np.repeat([1, 0], 6))
    expected = [1, 4, 2, 5, 0, 3]
    assert order.tolist() == [i + 6 for i in expected] + expected


def circle(radius, clockwise):
    a = np.linspace(0, np.pi, 400)
    return np.stack([radius * np.sin(a), (1 if clockwise else -1) * radius * (1 - np.cos(a)), 0 * a], 1)


@pytest.mark.parametrize("clockwise", [True, False])
def test_route_on_a_circle(clockwise):
    route = Route(circle(50, clockwise))
    middle = route.length / 2
    assert np.interp(middle, route.s, route.curvature) == pytest.approx((1 if clockwise else -1) / 50, rel=0.02)
    assert route.yaw_rate(middle, 10) == pytest.approx((-1 if clockwise else 1) * 0.2, rel=0.02)  # KITTI: left is positive
    assert route.speed(middle, 36) == pytest.approx(np.sqrt(3.0 * 50), rel=0.02)
    assert route.speed(middle, 5) == 5


def test_route_moves_as_far_as_asked():
    route = Route(circle(80, True))
    a, b = route.pose(100)[:3, 3], route.pose(101)[:3, 3]
    assert np.linalg.norm(b - a) == pytest.approx(1, abs=1e-3)
    heading = (b - a) / np.linalg.norm(b - a)
    np.testing.assert_allclose(route.pose(100.5)[:3, 0], heading, atol=1e-3)
