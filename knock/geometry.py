"""Frames, poses and file order: everything the recorder needs that can be tested without CARLA.

CARLA is left-handed: x forward, y right, z up, angles in degrees, yaw positive clockwise from above.
KITTI's lidar frame is x forward, y left, z up. Its camera frame is x right, y down, z forward.
"""
import numpy as np

LIDAR_FROM_CARLA = np.diag([1.0, -1.0, 1.0])
CAMERA_FROM_CARLA = np.array([[0.0, 1.0, 0.0], [0.0, 0.0, -1.0], [1.0, 0.0, 0.0]])


def pose(x=0.0, y=0.0, z=0.0, pitch=0.0, yaw=0.0, roll=0.0):
    """4x4 matrix of a CARLA transform, the same one carla.Transform.get_matrix() returns."""
    (cp, cy, cr), (sp, sy, sr) = np.cos(np.radians([pitch, yaw, roll])), np.sin(np.radians([pitch, yaw, roll]))
    return np.array([[cp * cy, cy * sp * sr - sy * cr, -cy * sp * cr - sy * sr, x],
                     [cp * sy, sy * sp * sr + cy * cr, -sy * sp * cr + cy * sr, y],
                     [sp, -cp * sr, cp * cr, z],
                     [0.0, 0.0, 0.0, 1.0]])


def pitch_yaw_roll(m):
    """The angles, in degrees, that pose() turns into the rotation part of m."""
    return tuple(np.degrees([np.arcsin(np.clip(m[2, 0], -1, 1)), np.arctan2(m[1, 0], m[0, 0]), np.arctan2(-m[2, 1], m[2, 2])]))


def rotation(degrees):
    """Rotation matrix for a rotation vector given in degrees (axis times angle)."""
    v = np.radians(np.asarray(degrees, float))
    angle = np.linalg.norm(v)
    if angle < 1e-12:
        return np.eye(3)
    x, y, z = v / angle
    k = np.array([[0, -z, y], [z, 0, -x], [-y, x, 0]])
    return np.eye(3) + np.sin(angle) * k + (1 - np.cos(angle)) * k @ k


def knocked(camera_pose, degrees):
    """The camera pose after a knock of (pitch, yaw, roll) degrees, given in KITTI's camera frame.

    Same meaning as `cdm --knock`: a point at p in the old camera frame is at rotation(degrees) @ p in the new one.
    """
    turned = camera_pose.copy()
    turned[:3, :3] = camera_pose[:3, :3] @ CAMERA_FROM_CARLA.T @ rotation(degrees).T @ CAMERA_FROM_CARLA
    return turned


def camera_from_lidar(lidar_pose, camera_pose):
    """R and t that take a point from KITTI's lidar frame to KITTI's camera frame."""
    m = np.linalg.inv(camera_pose) @ lidar_pose
    return CAMERA_FROM_CARLA @ m[:3, :3] @ LIDAR_FROM_CARLA, CAMERA_FROM_CARLA @ m[:3, 3]


def intrinsics(width, height, fov_deg):
    """Pinhole matrix. Whole-number pixel coordinates are pixel centres, as in cdm, hence the half pixel."""
    f = width / (2 * np.tan(np.radians(fov_deg) / 2))
    return np.array([[f, 0, width / 2 - 0.5], [0, f, height / 2 - 0.5], [0, 0, 1]])


def fov_for_focal(width, focal_px):
    return float(np.degrees(2 * np.arctan(width / (2 * focal_px))))


def kitti_order(points, ring):
    """Row order of a KITTI scan: laser by laser from the top, each from straight ahead round the left and back."""
    azimuth = np.arctan2(points[:, 1], points[:, 0])
    return np.lexsort((np.where(azimuth < 0, azimuth + 2 * np.pi, azimuth), ring))


class Route:
    """A smooth line through a list of road points, addressed by distance travelled in metres."""

    GRID = 0.1  # metres between stored samples

    def __init__(self, points, smooth_m=3.0):
        points = np.asarray(points, float)
        along = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(points[:, :2], axis=0), axis=1))])
        s = np.arange(0, along[-1], self.GRID)
        line = np.stack([np.interp(s, along, points[:, k]) for k in range(3)], 1)
        half = int(round(4 * smooth_m / self.GRID))
        kernel = np.exp(-0.5 * (np.arange(-half, half + 1) * self.GRID / smooth_m) ** 2)
        kernel /= kernel.sum()
        for _ in range(2):  # twice, so that the direction is smooth as well as the position
            padded = np.concatenate([2 * line[0] - line[half:0:-1], line, 2 * line[-1] - line[-2:-half - 2:-1]])
            line = np.stack([np.convolve(padded[:, k], kernel, "valid") for k in range(3)], 1)
        self.xyz = line
        self.s = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(line, axis=0), axis=1))])
        step = np.gradient(line, self.s, axis=0)
        self.yaw = np.unwrap(np.arctan2(step[:, 1], step[:, 0]))
        self.pitch = np.arctan2(step[:, 2], np.hypot(step[:, 0], step[:, 1]))
        self.curvature = np.gradient(self.yaw, self.s)  # radians per metre, positive turning right

    @property
    def length(self):
        return self.s[-1]

    def pose(self, s, height=0.0):
        """Pose of a point `height` metres above the road, facing along it."""
        x, y, z = (np.interp(s, self.s, self.xyz[:, k]) for k in range(3))
        pitch, yaw = np.interp(s, self.s, self.pitch), np.interp(s, self.s, self.yaw)
        return pose(x, y, z, np.degrees(pitch), np.degrees(yaw)) @ pose(z=height)

    def speed(self, s, wanted, sideways=3.0):
        """`wanted` m/s, or less where a bend would push harder than `sideways` m/s2."""
        bend = np.max(np.abs(self.curvature[np.abs(self.s - s) < 5]))
        return min(wanted, np.sqrt(sideways / bend)) if bend > 1e-9 else wanted

    def yaw_rate(self, s, speed):
        """Radians per second in KITTI's sense: positive turning left."""
        return -float(np.interp(s, self.s, self.curvature)) * speed
