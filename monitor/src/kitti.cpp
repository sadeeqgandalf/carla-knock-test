#include "cdm/kitti.hpp"

#include "cdm/parallel.hpp"

#include <algorithm>
#include <exception>
#include <filesystem>
#include <fstream>
#include <map>
#include <sstream>
#include <stdexcept>
#include <utility>

namespace cdm {

namespace {

namespace fs = std::filesystem;

/// Parse "key: v1 v2 ..." lines. Lines whose values are not all numeric are skipped.
std::map<std::string, std::vector<double>> read_key_values(const std::string& path) {
  std::ifstream in(path);
  if (!in) throw std::runtime_error("cannot open calibration file: " + path);
  std::map<std::string, std::vector<double>> out;
  std::string line;
  while (std::getline(in, line)) {
    const auto colon = line.find(':');
    if (colon == std::string::npos) continue;
    std::istringstream values(line.substr(colon + 1));
    std::vector<double> numbers;
    std::string token;
    bool numeric = true;
    while (values >> token) {
      try {
        std::size_t used = 0;
        numbers.push_back(std::stod(token, &used));
        if (used != token.size()) numeric = false;
      } catch (const std::exception&) {
        numeric = false;
      }
      if (!numeric) break;
    }
    if (numeric && !numbers.empty()) out[line.substr(0, colon)] = numbers;
  }
  return out;
}

std::vector<double> require(const std::map<std::string, std::vector<double>>& kv, const std::string& key,
                                   std::size_t count, const std::string& path) {
  const auto it = kv.find(key);
  if (it == kv.end() || it->second.size() != count) {
    throw std::runtime_error("calibration file " + path + " has no usable entry '" + key + "'");
  }
  return it->second;
}

std::string two_digits(int index) {
  std::ostringstream s;
  s << (index < 10 ? "0" : "") << index;
  return s.str();
}

}  // namespace

KittiCalibration load_kitti_calibration(const std::string& date_dir, int camera_index) {
  KittiCalibration calib;

  const std::string velo_path = (fs::path(date_dir) / "calib_velo_to_cam.txt").string();
  const auto velo = read_key_values(velo_path);
  const auto R = require(velo, "R", 9, velo_path);
  const auto T = require(velo, "T", 3, velo_path);
  calib.T_cam0_velo.R = Eigen::Map<const Eigen::Matrix<double, 3, 3, Eigen::RowMajor>>(R.data());
  calib.T_cam0_velo.t = Eigen::Map<const Eigen::Vector3d>(T.data());

  const std::string cam_path = (fs::path(date_dir) / "calib_cam_to_cam.txt").string();
  const auto cam = read_key_values(cam_path);
  const std::string id = two_digits(camera_index);
  const auto R_rect = require(cam, "R_rect_00", 9, cam_path);
  const auto P = require(cam, "P_rect_" + id, 12, cam_path);
  const auto S = require(cam, "S_rect_" + id, 2, cam_path);
  calib.camera.R_rect = Eigen::Map<const Eigen::Matrix<double, 3, 3, Eigen::RowMajor>>(R_rect.data());
  calib.camera.P = Eigen::Map<const Eigen::Matrix<double, 3, 4, Eigen::RowMajor>>(P.data());
  calib.camera.width = static_cast<int>(S[0]);
  calib.camera.height = static_cast<int>(S[1]);
  return calib;
}

KittiDrive list_kitti_drive(const std::string& drive_dir, int camera_index) {
  const fs::path image_dir = fs::path(drive_dir) / ("image_" + two_digits(camera_index)) / "data";
  const fs::path scan_dir = fs::path(drive_dir) / "velodyne_points" / "data";
  if (!fs::is_directory(image_dir)) throw std::runtime_error("no image folder: " + image_dir.string());
  if (!fs::is_directory(scan_dir)) throw std::runtime_error("no lidar folder: " + scan_dir.string());

  std::map<std::string, std::string> images;
  for (const auto& entry : fs::directory_iterator(image_dir)) {
    if (entry.path().extension() == ".png") images[entry.path().stem().string()] = entry.path().string();
  }
  KittiDrive drive;
  std::vector<std::pair<std::string, std::string>> pairs;
  for (const auto& entry : fs::directory_iterator(scan_dir)) {
    if (entry.path().extension() != ".bin") continue;
    const auto it = images.find(entry.path().stem().string());
    if (it != images.end()) pairs.emplace_back(it->second, entry.path().string());
  }
  std::sort(pairs.begin(), pairs.end());
  for (const auto& [image, scan] : pairs) {
    drive.image_paths.push_back(image);
    drive.scan_paths.push_back(scan);
    const fs::path oxts = fs::path(drive_dir) / "oxts" / "data" / (fs::path(scan).stem().string() + ".txt");
    drive.motion_paths.push_back(fs::exists(oxts) ? oxts.string() : std::string());
  }
  return drive;
}

SweepMotion read_kitti_motion(const std::string& oxts_path) {
  std::ifstream in(oxts_path);
  if (oxts_path.empty() || !in) throw std::runtime_error("sweep correction needs the drive's oxts files; cannot open: " + oxts_path);
  std::vector<double> v;
  for (double x; in >> x;) v.push_back(x);
  if (v.size() < 20) throw std::runtime_error("oxts file is too short: " + oxts_path);
  // Columns from oxts/dataformat.txt: 8 vf, 9 vl, 19 wz. Not 10, the speed upwards. A car goes where its nose points, so in
  // its own frame it doesn't rise. The unit measures that speed from the earth, and in narrow streets it can be 7 m/s wrong:
  // on 2011_09_26_drive_0093 the car would have fallen by 150 m. The points then look tilted. See knock/falling_car.md.
  SweepMotion motion;
  motion.velocity = Eigen::Vector3f(static_cast<float>(v[8]), static_cast<float>(v[9]), 0.f);
  motion.yaw_rate = static_cast<float>(v[19]);
  return motion;
}

void correct_frame(Frame& frame, const std::string& oxts_path, SweepCorrection correction) {
  if (correction == SweepCorrection::kOff) return;
  SweepMotion motion = read_kitti_motion(oxts_path);
  motion.clockwise = correction == SweepCorrection::kClockwise;
  correct_sweep(frame.lidar, motion);
}

std::vector<std::size_t> choose_frames(const KittiDrive& drive, std::size_t first, std::size_t stride,
                                       double min_travel_m, double rate_hz) {
  stride = std::max<std::size_t>(stride, 1);
  std::vector<std::size_t> chosen;
  double travelled = 0.0;
  for (std::size_t i = first; i < drive.size(); ++i) {
    if (min_travel_m > 0.0) travelled += static_cast<double>(read_kitti_motion(drive.motion_paths[i]).velocity.norm()) / rate_hz;
    if (!chosen.empty() && (i - chosen.back() < stride || travelled < min_travel_m)) continue;
    chosen.push_back(i);
    travelled = 0.0;
  }
  return chosen;
}

std::vector<Frame> load_kitti_frames(const KittiDrive& drive, const FrameLoadOptions& options) {
  std::vector<std::size_t> selected = choose_frames(drive, options.first, options.stride, options.min_travel_m);
  if (options.max_frames > 0 && selected.size() > options.max_frames) selected.resize(options.max_frames);
  std::vector<Frame> frames(selected.size());
  parallel_for(selected.size(), [&](std::size_t k) {
    const std::size_t i = selected[k];
    frames[k] = make_frame(read_rgb(drive.image_paths[i]), read_velodyne_bin(drive.scan_paths[i]), options.lidar,
                           options.image);
    correct_frame(frames[k], drive.motion_paths[i], options.sweep);
  });
  return frames;
}

std::string kitti_date_dir(const std::string& drive_dir) {
  fs::path path(drive_dir);
  if (!path.has_filename()) path = path.parent_path();  // tolerate a trailing slash
  return path.parent_path().string();
}

}  // namespace cdm
