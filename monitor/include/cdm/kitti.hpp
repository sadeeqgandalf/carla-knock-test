#pragma once
// Reading the KITTI raw dataset layout: calibration files and synced drives.

#include <string>
#include <vector>

#include "cdm/camera.hpp"
#include "cdm/objective.hpp"
#include "cdm/se3.hpp"

namespace cdm {

struct KittiCalibration {
  Pose T_cam0_velo;   ///< Velodyne to reference camera 0 (calib_velo_to_cam.txt)
  Camera camera;      ///< rectified camera the images come from (calib_cam_to_cam.txt)
};

/// Read the calibration for one recording date, e.g. ".../2011_09_26".
/// `camera_index` 2 is the left colour camera.
KittiCalibration load_kitti_calibration(const std::string& date_dir, int camera_index = 2);

struct KittiDrive {
  std::vector<std::string> image_paths;   ///< sorted, one per frame
  std::vector<std::string> scan_paths;    ///< sorted, same frames
  std::vector<std::string> motion_paths;  ///< GPS/IMU file per frame; an entry is empty if the drive has none
  std::size_t size() const { return image_paths.size(); }
};

/// List the frames of a synced drive, e.g. ".../2011_09_26/2011_09_26_drive_0005_sync".
/// Only frames that have both an image and a scan are returned.
KittiDrive list_kitti_drive(const std::string& drive_dir, int camera_index = 2);

/// Vehicle motion at one frame, from its GPS/IMU (oxts) file. Throws if the path is empty or unreadable.
SweepMotion read_kitti_motion(const std::string& oxts_path);

/// Whether, and in which direction, to correct each sweep for the vehicle's motion.
enum class SweepCorrection { kOff, kClockwise, kCounterClockwise };

/// Apply the correction to one frame. Does nothing when it is off.
void correct_frame(Frame& frame, const std::string& oxts_path, SweepCorrection correction);

/// Frames the monitor should look at: every stride-th frame, and, when
/// `min_travel_m` is above zero, only once the vehicle has moved at least that
/// far since the last one taken. A parked car then adds nothing.
std::vector<std::size_t> choose_frames(const KittiDrive& drive, std::size_t first, std::size_t stride,
                                       double min_travel_m, double rate_hz = 10.0);

struct FrameLoadOptions {
  double min_travel_m = 0.0;    ///< see choose_frames
  SweepCorrection sweep = SweepCorrection::kOff;
  std::size_t first = 0;        ///< index of the first frame to load
  std::size_t stride = 1;       ///< keep every stride-th frame
  std::size_t max_frames = 0;   ///< 0 loads to the end of the drive
  LidarEdgeParams lidar;
  ImageEdgeParams image;
};

/// Decode the selected frames and precompute their edge maps and lidar edge points.
std::vector<Frame> load_kitti_frames(const KittiDrive& drive, const FrameLoadOptions& options = {});

/// The recording-date folder that holds a drive's calibration files.
std::string kitti_date_dir(const std::string& drive_dir);

}  // namespace cdm
