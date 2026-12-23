#include <gtest/gtest.h>

#include <filesystem>
#include <fstream>
#include <stdexcept>
#include <string>

#include "cdm/kitti.hpp"
#include "support.hpp"

using namespace cdm;
namespace fs = std::filesystem;

namespace {

void write_text(const fs::path& path, const std::string& text) {
  fs::create_directories(path.parent_path());
  std::ofstream(path) << text;
}

/// Calibration files in KITTI's layout for the ray-traced rig, plus a few
/// lines the parser has to skip.
void write_calibration(const fs::path& date_dir) {
  write_text(date_dir / "calib_velo_to_cam.txt",
             "calib_time: 15-Mar-2012 11:37:16\n"
             "R: 0 -1 0 0 0 -1 1 0 0\n"
             "T: 0.0 -0.08 -0.27\n"
             "delta_f: 0.000000e+00 0.000000e+00\n");
  write_text(date_dir / "calib_cam_to_cam.txt",
             "calib_time: 09-Jan-2012 13:57:47\n"
             "corner_dist: 9.950000e-02\n"
             "R_rect_00: 1 0 0 0 1 0 0 0 1\n"
             "S_rect_02: 6.200000e+02 1.880000e+02\n"
             "P_rect_02: 3.600000e+02 0 3.100000e+02 0 0 3.600000e+02 9.400000e+01 0 0 0 1 0\n"
             "P_rect_03: 1 0 0 0 0 1 0 0 0 0 1 0\n");
}

/// Five ray-traced frames written the way a synced KITTI drive is laid out.
fs::path write_drive(const fs::path& root, const SyntheticRig& rig, int frames = 5) {
  const fs::path date_dir = root / "2011_01_01";
  const fs::path drive = date_dir / "2011_01_01_drive_0001_sync";
  write_calibration(date_dir);
  fs::create_directories(drive / "image_02" / "data");
  fs::create_directories(drive / "velodyne_points" / "data");
  for (int i = 0; i < frames; ++i) {
    const SyntheticFrame frame = synthetic_frame(rig, static_cast<std::uint64_t>(i + 1));
    const std::string stem = "000000000" + std::to_string(i);
    write_png((drive / "image_02" / "data" / (stem + ".png")).string(), frame.image);
    cdm::testing::write_velodyne_bin((drive / "velodyne_points" / "data" / (stem + ".bin")).string(), frame.scan);
  }
  return drive;
}

}  // namespace

TEST(KittiCalibration, ParsesBothFiles) {
  const cdm::testing::TempDir dir("calib");
  write_calibration(dir.path() / "2011_01_01");
  const KittiCalibration calib = load_kitti_calibration((dir.path() / "2011_01_01").string());
  const SyntheticRig rig = synthetic_rig();
  EXPECT_LT((calib.T_cam0_velo.R - rig.T_cam_lidar.R).norm(), 1e-12);
  EXPECT_LT((calib.T_cam0_velo.t - rig.T_cam_lidar.t).norm(), 1e-12);
  EXPECT_LT((calib.camera.P - rig.camera.P).norm(), 1e-9);
  EXPECT_LT((calib.camera.R_rect - Mat3::Identity()).norm(), 1e-12);
  EXPECT_EQ(calib.camera.width, 620);
  EXPECT_EQ(calib.camera.height, 188);
}

TEST(KittiCalibration, RowMajorMatricesAreNotTransposed) {
  const cdm::testing::TempDir dir("calib_order");
  const fs::path date_dir = dir.path() / "d";
  write_calibration(date_dir);
  write_text(date_dir / "calib_velo_to_cam.txt", "R: 1 2 3 4 5 6 7 8 9\nT: 10 11 12\n");
  const KittiCalibration calib = load_kitti_calibration(date_dir.string());
  EXPECT_DOUBLE_EQ(calib.T_cam0_velo.R(0, 1), 2.0);
  EXPECT_DOUBLE_EQ(calib.T_cam0_velo.R(1, 0), 4.0);
  EXPECT_DOUBLE_EQ(calib.T_cam0_velo.R(2, 2), 9.0);
  EXPECT_DOUBLE_EQ(calib.T_cam0_velo.t(2), 12.0);
}

TEST(KittiCalibration, MissingFilesAndEntriesThrow) {
  const cdm::testing::TempDir dir("calib_bad");
  EXPECT_THROW(load_kitti_calibration((dir.path() / "nowhere").string()), std::runtime_error);

  const fs::path date_dir = dir.path() / "d";
  write_calibration(date_dir);
  EXPECT_THROW(load_kitti_calibration(date_dir.string(), 7), std::runtime_error) << "no camera 7 in the file";

  write_text(date_dir / "calib_velo_to_cam.txt", "R: 1 0 0 0 1 0 0 0 1\n");   // no T line
  EXPECT_THROW(load_kitti_calibration(date_dir.string()), std::runtime_error);

  write_text(date_dir / "calib_velo_to_cam.txt", "R: 1 0 0 0 1 0 0 0\nT: 0 0 0\n");   // R one number short
  EXPECT_THROW(load_kitti_calibration(date_dir.string()), std::runtime_error);
}

TEST(KittiDrive, ListsOnlyFramesThatHaveBothAnImageAndAScan) {
  const cdm::testing::TempDir dir("drive_pairs");
  const fs::path drive = dir.path() / "drive";
  for (const char* stem : {"0000000000", "0000000001", "0000000002"}) {
    write_text(drive / "image_02" / "data" / (std::string(stem) + ".png"), "x");
  }
  for (const char* stem : {"0000000002", "0000000001", "0000000003"}) {
    write_text(drive / "velodyne_points" / "data" / (std::string(stem) + ".bin"), "x");
  }
  write_text(drive / "velodyne_points" / "data" / "notes.txt", "ignored");
  const KittiDrive listed = list_kitti_drive(drive.string());
  ASSERT_EQ(listed.size(), 2u);
  EXPECT_EQ(fs::path(listed.image_paths[0]).stem(), "0000000001");
  EXPECT_EQ(fs::path(listed.scan_paths[0]).stem(), "0000000001");
  EXPECT_EQ(fs::path(listed.image_paths[1]).stem(), "0000000002");
  EXPECT_EQ(fs::path(listed.scan_paths[1]).stem(), "0000000002");
}

TEST(KittiDrive, MissingFoldersThrow) {
  const cdm::testing::TempDir dir("drive_missing");
  EXPECT_THROW(list_kitti_drive((dir.path() / "nope").string()), std::runtime_error);
  fs::create_directories(dir.path() / "half" / "image_02" / "data");
  EXPECT_THROW(list_kitti_drive((dir.path() / "half").string()), std::runtime_error);
}

TEST(KittiDrive, DateFolderIsTheParentWithOrWithoutATrailingSlash) {
  EXPECT_EQ(kitti_date_dir("/data/2011_09_26/2011_09_26_drive_0005_sync"), "/data/2011_09_26");
  EXPECT_EQ(kitti_date_dir("/data/2011_09_26/2011_09_26_drive_0005_sync/"), "/data/2011_09_26");
}

TEST(KittiDrive, LoadsFramesFromDiskWithStrideAndLimit) {
  const cdm::testing::TempDir dir("drive_load");
  const SyntheticRig rig = synthetic_rig();
  const fs::path drive_dir = write_drive(dir.path(), rig);
  const KittiDrive drive = list_kitti_drive(drive_dir.string());
  ASSERT_EQ(drive.size(), 5u);

  EXPECT_EQ(load_kitti_frames(drive).size(), 5u);
  FrameLoadOptions every_other;
  every_other.stride = 2;
  EXPECT_EQ(load_kitti_frames(drive, every_other).size(), 3u);   // frames 0, 2, 4
  FrameLoadOptions limited;
  limited.first = 1;
  limited.max_frames = 2;
  EXPECT_EQ(load_kitti_frames(drive, limited).size(), 2u);
  FrameLoadOptions past_the_end;
  past_the_end.first = 9;
  EXPECT_TRUE(load_kitti_frames(drive, past_the_end).empty());
}

TEST(KittiDrive, FramesReadFromDiskScoreTheSameAsFramesBuiltInMemory) {
  const cdm::testing::TempDir dir("drive_same");
  const SyntheticRig rig = synthetic_rig();
  const fs::path drive_dir = write_drive(dir.path(), rig, 3);
  const KittiCalibration calib = load_kitti_calibration(kitti_date_dir(drive_dir.string()));
  const std::vector<Frame> from_disk = load_kitti_frames(list_kitti_drive(drive_dir.string()));
  const std::vector<Frame> in_memory = cdm::testing::synthetic_frames(rig, 3);

  const double disk = alignment_score(from_disk, calib.camera, calib.T_cam0_velo);
  const double memory = alignment_score(in_memory, rig.camera, rig.T_cam_lidar);
  ASSERT_GT(memory, 0.0);
  EXPECT_NEAR(disk, memory, 1e-9 * memory);
}

// ---- choosing frames by distance travelled

namespace {

/// A drive that is only motion files: speed in m/s for each frame, ten a second. The GPS unit may claim that the car climbs or falls as well.
KittiDrive drive_with_speeds(const cdm::testing::TempDir& dir, const std::vector<double>& speeds, double upwards = 0.0) {
  KittiDrive drive;
  for (std::size_t i = 0; i < speeds.size(); ++i) {
    const std::string path = dir.file(std::to_string(i) + ".txt");
    std::ofstream out(path);
    for (int column = 0; column < 30; ++column) out << (column == 8 ? speeds[i] : column == 10 ? upwards : 0.0) << ' ';
    drive.image_paths.push_back("unused");
    drive.scan_paths.push_back("unused");
    drive.motion_paths.push_back(path);
  }
  return drive;
}

}  // namespace

TEST(ChooseFrames, WithoutAGateTakesEveryNthFrame) {
  KittiDrive drive;
  drive.image_paths.assign(10, "unused");
  EXPECT_EQ(choose_frames(drive, 1, 3, 0.0), (std::vector<std::size_t>{1, 4, 7}));
}

TEST(ChooseFrames, AParkedCarAddsNothing) {
  const cdm::testing::TempDir dir("gate");
  std::vector<double> speeds(6, 10.0);        // a metre per frame
  speeds.insert(speeds.end(), 50, 0.0);       // then parked
  speeds.insert(speeds.end(), 6, 10.0);       // then off again
  EXPECT_EQ(choose_frames(drive_with_speeds(dir, speeds), 0, 3, 2.0), (std::vector<std::size_t>{0, 3, 6, 57, 60}))
      << "frame 6 is where the car came to rest, two metres on from frame 3";
}

TEST(ChooseFrames, SlowDrivingWaitsUntilTheCarHasMoved) {
  const cdm::testing::TempDir dir("gate_slow");
  EXPECT_EQ(choose_frames(drive_with_speeds(dir, std::vector<double>(21, 2.5)), 0, 1, 1.0),
            (std::vector<std::size_t>{0, 4, 8, 12, 16, 20}));
}

TEST(ChooseFrames, AParkedCarThatSeemsToFallIsStillParked) {
  const cdm::testing::TempDir dir("gate_fall");
  EXPECT_EQ(choose_frames(drive_with_speeds(dir, std::vector<double>(50, 0.0), -6.2), 0, 1, 1.0), (std::vector<std::size_t>{0}));
}

TEST(KittiMotion, ACarDoesNotFallWhateverTheGpsSays) {
  // In a narrow street KITTI's unit said for half a minute that the car goes down at 6 m/s. The sweep correction believed it,
  // and every healthy check read as tilted: knock/falling_car.md.
  const cdm::testing::TempDir dir("fall");
  const KittiDrive drive = drive_with_speeds(dir, {4.0}, -6.2);
  EXPECT_EQ(read_kitti_motion(drive.motion_paths[0]).velocity, Eigen::Vector3f(4.f, 0.f, 0.f));
}

TEST(ChooseFrames, TheGateNeedsMotionFiles) {
  KittiDrive drive;
  drive.image_paths.assign(3, "unused");
  drive.motion_paths.assign(3, "");
  EXPECT_THROW(choose_frames(drive, 0, 1, 1.0), std::runtime_error);
}
