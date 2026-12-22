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
  std::size_t size() const { return image_paths.size(); }
};

/// List the frames of a synced drive, e.g. ".../2011_09_26/2011_09_26_drive_0005_sync".
/// Only frames that have both an image and a scan are returned.
KittiDrive list_kitti_drive(const std::string& drive_dir, int camera_index = 2);

struct FrameLoadOptions {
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
