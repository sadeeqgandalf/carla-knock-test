// cdm: command-line front end for the calibration drift monitor.

#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <exception>
#include <filesystem>
#include <fstream>
#include <functional>
#include <iomanip>
#include <iostream>
#include <map>
#include <optional>
#include <sstream>
#include <stdexcept>
#include <string>
#include <utility>
#include <vector>

#include "cdm/experiments.hpp"
#include "cdm/kitti.hpp"
#include "cdm/monitor.hpp"
#include "cdm/network.hpp"
#include "cdm/overlay.hpp"
#include "cdm/parallel.hpp"
#include "cdm/search.hpp"
#include "cdm/synthetic.hpp"

namespace {

using namespace cdm;

/// "--key value" options following the sub-command.
class Args {
 public:
  Args(int argc, char** argv) {
    for (int i = 2; i < argc; ++i) {
      const std::string token = argv[i];
      if (token.rfind("--", 0) != 0) throw std::runtime_error("unexpected argument: " + token);
      if (i + 1 >= argc) throw std::runtime_error("option " + token + " needs a value");
      values_[token.substr(2)] = argv[++i];
    }
  }

  bool has(const std::string& key) const { return values_.count(key) > 0; }

  std::string str(const std::string& key) const {
    const auto it = values_.find(key);
    if (it == values_.end()) throw std::runtime_error("missing required option --" + key);
    return it->second;
  }
  std::string str(const std::string& key, const std::string& fallback) const { return has(key) ? str(key) : fallback; }
  double number(const std::string& key, double fallback) const { return has(key) ? std::stod(str(key)) : fallback; }
  std::size_t count(const std::string& key, std::size_t fallback) const {
    return has(key) ? static_cast<std::size_t>(std::stoul(str(key))) : fallback;
  }

  std::vector<double> list(const std::string& key, const std::vector<double>& fallback) const {
    if (!has(key)) return fallback;
    std::vector<double> out;
    std::istringstream in(str(key));
    std::string item;
    while (std::getline(in, item, ',')) out.push_back(std::stod(item));
    return out;
  }

  /// Several offsets, with a slash between them.
  std::vector<Vec6> offsets(const std::string& key) const {
    std::vector<Vec6> out;
    if (!has(key)) return out;
    std::istringstream in(str(key));
    std::string item;
    while (std::getline(in, item, '/')) {
      Args one = *this;
      one.values_[key] = item;
      out.push_back(one.offset(key));
    }
    return out;
  }

  /// "rx,ry,rz[,tx,ty,tz]" in degrees and metres.
  Vec6 offset(const std::string& key) const {
    const std::vector<double> v = list(key, {});
    if (v.empty()) return Vec6::Zero();
    if (v.size() != 3 && v.size() != 6) throw std::runtime_error("--" + key + " takes 3 or 6 comma-separated numbers");
    return make_offset(v[0], v[1], v[2], v.size() == 6 ? v[3] : 0.0, v.size() == 6 ? v[4] : 0.0,
                       v.size() == 6 ? v[5] : 0.0);
  }

 private:
  std::map<std::string, std::string> values_;
};

/// Lidar edge switches shared by every command, for ablations:
///   --edges both|ring|cross   which neighbour pairs to use
///   --smooth RATIO            smoothness ratio, 0 turns the test off
///   --place hit|boundary|beam leave the edge point on the last hit, or put it between the two beams: seen
///                             from the lidar's origin, or traced from each laser's own place
LidarEdgeParams lidar_params(const Args& args) {
  LidarEdgeParams params;
  const std::string which = args.str("edges", "both");
  if (which != "both" && which != "ring" && which != "cross") throw std::runtime_error("--edges takes both, ring or cross");
  params.along_ring = which != "cross";
  params.across_rings = which != "ring";
  params.smoothness_ratio = static_cast<float>(args.number("smooth", params.smoothness_ratio));
  params.min_jump_m = static_cast<float>(args.number("min-jump", params.min_jump_m));
  params.max_jump_m = static_cast<float>(args.number("max-jump", params.max_jump_m));
  params.weight_exponent = static_cast<float>(args.number("exponent", params.weight_exponent));
  const std::string place = args.str("place", "hit");
  if (place != "hit" && place != "boundary" && place != "beam") throw std::runtime_error("--place takes hit, boundary or beam");
  params.place = place == "beam" ? EdgePlace::kBeam : place == "boundary" ? EdgePlace::kBoundary : EdgePlace::kHit;
  return params;
}

/// Image edge switches shared by every command, for ablations:
///   --image-edges directional|plain   separate vertical and horizontal maps, or one map
///   --brightness linear|log
///   --gamma G                         reach of the sharp map (0.98 is the paper's value)
///   --wide-gamma G                    build a wide map too and use the two-step search
///   --surroundings PX                 count only what stands out from the average within PX pixels
ImageEdgeParams image_params(const Args& args) {
  ImageEdgeParams params;
  const std::string mode = args.str("image-edges", "directional");
  if (mode != "directional" && mode != "plain") throw std::runtime_error("--image-edges takes plain or directional");
  params.directional = mode == "directional";
  const std::string brightness = args.str("brightness", "linear");
  if (brightness != "log" && brightness != "linear") throw std::runtime_error("--brightness takes linear or log");
  params.log_intensity = brightness == "log";
  params.gamma = static_cast<float>(args.number("gamma", params.gamma));
  params.wide_gamma = static_cast<float>(args.number("wide-gamma", params.wide_gamma));
  params.surroundings_px = static_cast<int>(args.number("surroundings", params.surroundings_px));
  if (params.surroundings_px < 0) throw std::runtime_error("--surroundings takes a number of pixels, or 0 for off");
  return params;
}

/// Search switches: --search-step DEG, --min-step DEG, --search full|axes.
/// The two-step search runs only when the frames were given a wide map with
/// --wide-gamma; "--gamma 0.98" alone is the paper's single search.
EstimateOptions search_options(const Args& args) {
  EstimateOptions options;
  const double step = args.number("search-step", 0.4);
  const double min_step = args.number("min-step", 0.025);
  const std::string mode = args.str("search", "full");
  if (mode != "full" && mode != "axes") throw std::runtime_error("--search takes full or axes");
  for (RefineOptions* stage : {&options.sharp, &options.wide}) {
    stage->initial_step = make_offset(step, step, step);
    stage->full_grid = mode == "full";
  }
  if (args.number("surroundings", 0) > 0) options.wide = far_search_defaults();
  options.sharp.min_step = make_offset(min_step, min_step, min_step);
  return options;
}

/// --sweep off|cw|ccw: correct each lidar sweep for the vehicle's motion.
SweepCorrection sweep_correction(const Args& args) {
  const std::string which = args.str("sweep", "off");
  if (which == "off") return SweepCorrection::kOff;
  if (which == "cw") return SweepCorrection::kClockwise;
  if (which == "ccw") return SweepCorrection::kCounterClockwise;
  throw std::runtime_error("--sweep takes off, cw or ccw");
}

EdgeMap edge_map(const Args& args) {
  const std::string which = args.str("map", "sharp");
  if (which != "sharp" && which != "wide") throw std::runtime_error("--map takes sharp or wide");
  return which == "wide" ? EdgeMap::kWide : EdgeMap::kSharp;
}

/// --first N --until M: the frames to use, out of the drive's own numbering. Without --until it goes on to the end.
std::vector<std::size_t> chosen_frames(const Args& args, const KittiDrive& drive, std::size_t stride, double rate_hz) {
  std::vector<std::size_t> chosen = choose_frames(drive, args.count("first", 0), stride, args.number("min-travel", 0.0), rate_hz);
  if (const std::size_t until = args.count("until", 0); until > 0) {
    while (!chosen.empty() && chosen.back() >= until) chosen.pop_back();
  }
  return chosen;
}

struct Loaded {
  KittiCalibration calib;
  KittiDrive drive;
  std::vector<Frame> frames;
  std::vector<std::size_t> frame_numbers;   ///< where each loaded frame sits in the drive
};

Loaded load(const Args& args) {
  Loaded loaded;
  const std::string drive_dir = args.str("drive");
  loaded.calib = load_kitti_calibration(kitti_date_dir(drive_dir));
  loaded.drive = list_kitti_drive(drive_dir);
  FrameLoadOptions options;
  options.first = args.count("first", 0);
  options.stride = args.count("stride", MonitorOptions{}.frame_stride);
  options.max_frames = args.count("max-frames", 0);
  if (args.has("until")) {
    const std::size_t there = chosen_frames(args, loaded.drive, options.stride, 10.0).size();
    if (there == 0) return loaded;   // the car stood still, or the drive ends before
    options.max_frames = options.max_frames > 0 ? std::min(options.max_frames, there) : there;
  }
  options.lidar = lidar_params(args);
  options.image = image_params(args);
  options.sweep = sweep_correction(args);
  options.min_travel_m = args.number("min-travel", 0.0);
  loaded.frames = load_kitti_frames(loaded.drive, options);
  loaded.frame_numbers = choose_frames(loaded.drive, options.first, options.stride, options.min_travel_m);
  loaded.frame_numbers.resize(loaded.frames.size());
  return loaded;
}

std::ofstream open_csv(const std::string& path) {
  const auto parent = std::filesystem::path(path).parent_path();
  if (!parent.empty()) std::filesystem::create_directories(parent);
  std::ofstream out(path);
  if (!out) throw std::runtime_error("cannot write " + path);
  return out;
}

int cmd_overlay(const Args& args) {
  const std::string drive_dir = args.str("drive");
  const KittiCalibration calib = load_kitti_calibration(kitti_date_dir(drive_dir));
  const KittiDrive drive = list_kitti_drive(drive_dir);
  const std::size_t frame = args.count("frame", 0);
  if (frame >= drive.size()) throw std::runtime_error("--frame is past the end of the drive");

  const RgbImage image = read_rgb(drive.image_paths[frame]);
  const LidarScan scan = read_velodyne_bin(drive.scan_paths[frame]);
  const LidarEdges edges = depth_discontinuities(scan, lidar_params(args));
  const Pose T = apply_offset(calib.T_cam0_velo, args.offset("offset"));

  OverlayOptions options;
  const std::string points = args.str("points", "all");
  if (points != "all" && points != "edges" && points != "plain") throw std::runtime_error("--points takes all, edges or plain");
  options.draw_all_points = points != "edges";
  options.draw_edges = points != "plain";
  write_png(args.str("out"), draw_overlay(image, scan, edges, calib.camera, T, options));
  std::cout << "frame " << frame << ": " << scan.points.size() << " lidar points, " << edges.size()
            << " depth-edge points -> " << args.str("out") << "\n";
  return 0;
}

/// Score along each of the six axes in turn, holding the others at the reference.
int cmd_sweep(const Args& args) {
  const Loaded data = load(args);
  const std::size_t window = args.count("window", MonitorOptions{}.window);
  const std::size_t hop = args.count("hop", MonitorOptions{}.hop);
  const std::vector<double> rot_deg = args.list("rot", {-2, -1.5, -1, -0.75, -0.5, -0.35, -0.25, -0.15, -0.1, -0.05, 0,
                                                        0.05, 0.1, 0.15, 0.25, 0.35, 0.5, 0.75, 1, 1.5, 2});
  const std::vector<double> trans_m = args.list("trans", {-0.4, -0.3, -0.2, -0.15, -0.1, -0.075, -0.05, -0.025, 0,
                                                          0.025, 0.05, 0.075, 0.1, 0.15, 0.2, 0.3, 0.4});
  static const char* const names[6] = {"pitch", "yaw", "roll", "x", "y", "z"};
  const EdgeMap map = edge_map(args);

  std::ofstream out = open_csv(args.str("out"));
  out << "window,first_frame,axis,delta,score,points_in_view\n" << std::setprecision(10);
  std::size_t windows = 0;
  for (std::size_t start = 0; start + window <= data.frames.size(); start += hop, ++windows) {
    const FrameSpan span(&data.frames[start], window);
    auto score = [&](const char* name, double delta, const Vec6& offset) {
      const Alignment a = alignment(span, data.calib.camera, apply_offset(data.calib.T_cam0_velo, offset), map);
      out << windows << ',' << data.frame_numbers[start] << ',' << name << ',' << delta << ',' << a.score << ',' << a.points_in_view << '\n';
    };
    if (args.has("along")) {   // a straight line through one other calibration, from a tenth before the start to a tenth past it
      const Vec6 there = args.offset("along");
      for (int step = -20; step <= 220; ++step) score("along", 0.005 * step, 0.005 * step * there);
      continue;
    }
    for (int axis = 0; axis < 6; ++axis) {
      for (const double delta : axis < 3 ? rot_deg : trans_m) {
        Vec6 offset = Vec6::Zero();
        offset(axis) = axis < 3 ? deg2rad(delta) : delta;
        score(names[axis], delta, offset);
      }
    }
  }
  std::cout << "swept " << windows << " windows of " << window << " frames -> " << args.str("out") << "\n";
  return 0;
}

MonitorOptions monitor_options(const Args& args) {
  MonitorOptions options;
  options.frame_stride = args.count("stride", options.frame_stride);
  options.window = args.count("window", options.window);
  options.hop = args.count("hop", options.hop);
  options.alarm_deg = args.number("alarm", options.alarm_deg);
  options.checks_to_alarm = static_cast<int>(args.count("checks-to-alarm", static_cast<std::size_t>(options.checks_to_alarm)));
  options.checks_to_clear = static_cast<int>(args.count("checks-to-clear", static_cast<std::size_t>(options.checks_to_clear)));
  options.min_agreement = args.number("min-agreement", options.min_agreement);
  const std::string further = args.str("look-further", "suspicious");
  if (further != "suspicious" && further != "always") throw std::runtime_error("--look-further takes suspicious or always");
  options.always_look_further = further == "always";
  const std::string measure = args.str("measure", "angle");
  if (measure != "angle" && measure != "dots") throw std::runtime_error("--measure takes angle or dots");
  options.measure = measure == "dots" ? Measure::kDots : Measure::kAngle;
  options.search = search_options(args);
  options.baseline = args.offset("baseline");
  return options;
}

int inject_network(const Args& args, InjectionConfig config);

/// Add a known rotation error to the reference and see whether it is noticed and undone.
int cmd_inject(const Args& args) {
  InjectionConfig config;
  config.window = args.count("window", config.window);
  config.hop = args.count("hop", config.hop);
  config.rotation_deg = args.list("levels", config.rotation_deg);
  config.trials_per_level = static_cast<int>(args.count("trials", 3));
  config.exactly = args.offsets("exactly");
  config.seed = args.count("seed", 1);
  config.monitor = monitor_options(args);
  if (args.has("net")) return inject_network(args, config);
  const double test_step = args.number("test-step", 0.25);
  config.test_step = make_offset(test_step, test_step, test_step);

  const Loaded data = load(args);
  const std::vector<InjectionTrial> trials =
      run_injection_trials(data.frames, data.calib.camera, data.calib.T_cam0_velo, config);

  std::ofstream out = open_csv(args.str("out"));
  out << "window,first_frame,injected_deg,inj_rx,inj_ry,inj_rz,fraction_worse,cor_rx,cor_ry,cor_rz,estimate_deg,"
         "res_rx,res_ry,res_rz,residual_deg,pixels_before,pixels_after,start_score,end_score,evaluations,via_wide,"
         "share_better,agree_t,chance_t,exceeds\n"
      << std::setprecision(8);
  for (const InjectionTrial& t : trials) {
    out << t.window_index << ',' << data.frame_numbers[t.first_frame] << ',' << t.injected_deg;
    for (int i = 0; i < 3; ++i) out << ',' << rad2deg(t.injected(i));
    out << ',' << t.fraction_worse;
    for (int i = 0; i < 3; ++i) out << ',' << rad2deg(t.correction(i));
    out << ',' << rotation_deg(t.correction);
    for (int i = 0; i < 3; ++i) out << ',' << rad2deg(t.residual(i));
    out << ',' << rotation_deg(t.residual) << ',' << t.pixels_before << ',' << t.pixels_after << ',' << t.start_score
        << ',' << t.end_score << ',' << t.evaluations << ',' << (t.took_wide_proposal ? 1 : 0) << ','
        << t.agreement.share_better << ',' << t.agreement.t << ',' << t.beats_chance << ',' << (t.exceeds ? 1 : 0) << '\n';
  }
  std::cout << trials.size() << " trials -> " << args.str("out") << "\n";
  return 0;
}

/// Where every laser of the lidar sits and points, measured from one scan.
int cmd_lasers(const Args& args) {
  const KittiDrive drive = list_kitti_drive(args.str("drive"));
  const std::size_t frame = args.count("frame", 0);
  if (frame >= drive.size()) throw std::runtime_error("--frame is past the end of the drive");
  const LidarScan scan = read_velodyne_bin(drive.scan_paths[frame]);
  const std::vector<Laser> lasers = measure_lasers(scan, split_rings(scan));
  std::ofstream out = open_csv(args.str("out"));
  out << "laser,height_m,angle_deg,leftover_m,known\n" << std::setprecision(6);
  for (std::size_t k = 0; k < lasers.size(); ++k) {
    out << k << ',' << lasers[k].height << ',' << rad2deg(std::atan(static_cast<double>(lasers[k].slope))) << ',' << lasers[k].leftover << ','
        << (lasers[k].known ? 1 : 0) << '\n';
  }
  std::cout << lasers.size() << " lasers -> " << args.str("out") << "\n";
  return 0;
}

/// One window under the magnifying glass: what the monitor reads, and which frames back it.
int cmd_votes(const Args& args) {
  Loaded data = load(args);
  if (data.frames.empty()) throw std::runtime_error("no frames to look at");
  if (args.has("knock")) {
    for (Frame& frame : data.frames) frame = with_sensor_knock(std::move(frame), data.calib.T_cam0_velo, args.offset("knock"));
  }
  const Pose& current = data.calib.T_cam0_velo;
  const Estimate best = estimate_offset(data.frames, data.calib.camera, current, search_options(args));
  const Pose candidate = apply_offset(current, best.offset);
  const std::vector<double> gains = frame_gains(data.frames, data.calib.camera, current, candidate);
  std::ofstream out = open_csv(args.str("out"));
  out << "frame,gain\n" << std::setprecision(6);
  for (std::size_t i = 0; i < gains.size(); ++i) out << data.frame_numbers[i] << ',' << gains[i] << '\n';
  if (args.has("dots")) {   // the middle frame's outline points in the lidar's own frame, exactly as the score uses them
    std::ofstream dots = open_csv(args.str("dots"));
    dots << "x,y,z,weight,kind\n" << std::setprecision(6);
    const LidarEdges& edges = data.frames[data.frames.size() / 2].lidar;
    for (Eigen::Index i = 0; i < edges.size(); ++i) {
      dots << edges.points(0, i) << ',' << edges.points(1, i) << ',' << edges.points(2, i) << ',' << edges.weights(i) << ','
           << static_cast<int>(edges.kinds[static_cast<std::size_t>(i)]) << '\n';
    }
  }
  const Agreement vote = agreement(data.frames, data.calib.camera, current, candidate);
  std::cout << "reads " << rotation_deg(best.offset) << " deg (pitch " << rad2deg(best.offset(0)) << ", yaw "
            << rad2deg(best.offset(1)) << ", roll " << rad2deg(best.offset(2)) << "); " << 100.0 * vote.share_better
            << "% of frames gain, t = " << vote.t << "\n";
  return 0;
}

const char* health_name(Health h) { return h == Health::kOk ? "ok" : "drifted"; }

/// One frame of a replay: its number, and how far the camera has been knocked by then.
using Step = std::function<std::optional<Check>(std::size_t frame, const std::optional<Vec6>& knocked)>;

/// Replay a drive through a monitor, optionally knocking the camera part-way through, and write one line per check.
int replay(const Args& args, const KittiDrive& drive, const std::vector<std::size_t>& chosen, const Step& step) {
  // The knock is given either as an explicit offset (--knock rx,ry,rz) or as a
  // size about a random axis (--knock-deg D --seed N).
  const bool knock = args.has("knock") || args.has("knock-deg");
  Vec6 motion = args.offset("knock");
  if (args.has("knock-deg")) {
    Rng rng(args.count("seed", 1));
    motion = Vec6::Zero();
    motion.head<3>() = deg2rad(args.number("knock-deg", 1.0)) * rng.unit_vector();
  }
  const std::size_t knock_frame = args.count("knock-frame", drive.size() / 2);
  const double rate_hz = args.number("rate-hz", 10.0);

  std::ofstream out = open_csv(args.str("out"));
  out << "check,first_frame,last_frame,time_s,knocked,err_rx,err_ry,err_rz,error_deg,score_gain,exceeds,health,"
         "agree_t,share_better,unsure,chance_t,lost,chance_upright,chance_level,dots_px\n"
      << std::setprecision(6);

  long first_alarm_frame = -1;
  std::size_t checks = 0;
  std::size_t checks_before_knock = 0;
  std::size_t bad_checks_before_knock = 0;
  double settled_error_deg = 0.0;
  for (const std::size_t i : chosen) {
    const bool knocked = knock && i >= knock_frame;
    const std::optional<Check> check = step(i, knocked ? std::optional<Vec6>(motion) : std::nullopt);
    if (!check) continue;
    ++checks;
    if (!knocked) {
      ++checks_before_knock;
      if (check->exceeds) ++bad_checks_before_knock;
    }
    if (check->health == Health::kDrifted && first_alarm_frame < 0) first_alarm_frame = static_cast<long>(i);
    settled_error_deg = check->error_deg;
    out << check->index << ',' << chosen[check->first_frame] << ',' << chosen[check->last_frame] << ','
        << static_cast<double>(chosen[check->last_frame]) / rate_hz << ',' << (knocked ? 1 : 0);
    for (int k = 0; k < 3; ++k) out << ',' << rad2deg(check->error(k));
    out << ',' << check->error_deg << ',' << check->score_gain << ',' << (check->exceeds ? 1 : 0) << ','
        << health_name(check->health) << ',' << check->agreement.t << ',' << check->agreement.share_better << ','
        << (check->unsure ? 1 : 0) << ',' << check->beats_chance << ',' << (check->lost ? 1 : 0) << ','
        << check->upright_beats_chance << ',' << check->level_beats_chance << ',' << check->dots_px << '\n';
  }

  std::cout << drive.size() << " frames, " << checks << " checks -> " << args.str("out") << "\n";
  const bool false_alarm = first_alarm_frame >= 0 && (!knock || static_cast<std::size_t>(first_alarm_frame) < knock_frame);
  if (knock) {
    std::cout << "camera knocked by " << rotation_deg(motion) << " deg at frame " << knock_frame << "; ";
    if (first_alarm_frame < 0) {
      std::cout << "no alarm raised\n";
    } else if (false_alarm) {
      std::cout << "alarm raised at frame " << first_alarm_frame << ", before the knock (false alarm)\n";
    } else {
      std::cout << "alarm raised at frame " << first_alarm_frame << ", "
                << static_cast<double>(static_cast<std::size_t>(first_alarm_frame) - knock_frame) / rate_hz
                << " s after the knock\n";
    }
  } else {
    std::cout << (first_alarm_frame < 0 ? "no alarm raised\n" : "alarm raised with nothing injected (false alarm)\n");
  }
  // One line for scripts: name, frames, knock size, knock frame (-1 if none),
  // first alarm frame (-1 if none), checks before the knock, how many of those
  // exceeded the threshold, and the last estimate of the run.
  std::cout << "RESULT," << std::filesystem::path(args.str("drive")).filename().string() << ',' << drive.size() << ','
            << (knock ? rotation_deg(motion) : 0.0) << ',' << (knock ? static_cast<long>(knock_frame) : -1L) << ','
            << first_alarm_frame << ',' << checks_before_knock << ',' << bad_checks_before_knock << ','
            << settled_error_deg << "\n";
  return 0;
}

/// The monitor made of rules.
int cmd_monitor(const Args& args) {
  const KittiCalibration calib = load_kitti_calibration(kitti_date_dir(args.str("drive")));
  const KittiDrive drive = list_kitti_drive(args.str("drive"));
  const LidarEdgeParams lidar = lidar_params(args);
  const ImageEdgeParams image = image_params(args);
  const std::string frames_dir = args.str("frames-dir", "");
  if (!frames_dir.empty()) std::filesystem::create_directories(frames_dir);

  MonitorOptions options = monitor_options(args);
  const std::vector<std::size_t> chosen = chosen_frames(args, drive, options.frame_stride, args.number("rate-hz", 10.0));
  options.frame_stride = 1;   // the frames are already thinned out
  DriftMonitor monitor(calib.camera, calib.T_cam0_velo, options);
  return replay(args, drive, chosen, [&](std::size_t i, const std::optional<Vec6>& knocked) {
    const RgbImage rgb = read_rgb(drive.image_paths[i]);
    Frame frame = make_frame(rgb, read_velodyne_bin(drive.scan_paths[i]), lidar, image);
    correct_frame(frame, drive.motion_paths[i], sweep_correction(args));
    if (knocked) frame = with_sensor_knock(std::move(frame), calib.T_cam0_velo, *knocked);

    if (!frames_dir.empty()) {
      OverlayOptions overlay;
      overlay.draw_all_points = false;
      std::ostringstream name;
      name << frames_dir << "/" << std::setw(6) << std::setfill('0') << i << ".png";
      write_png(name.str(), draw_overlay(rgb, LidarScan{}, frame.lidar, calib.camera, calib.T_cam0_velo, overlay));
    }
    return monitor.push(std::move(frame));
  });
}

/// What the network needs of one frame.
struct Seen {
  HalfPhoto photo;
  std::vector<float> dots;
};

Seen see(const KittiCalibration& calib, const KittiDrive& drive, std::size_t i, SweepCorrection sweep) {
  std::optional<SweepMotion> motion;
  if (sweep != SweepCorrection::kOff) {
    motion = read_kitti_motion(drive.motion_paths[i]);
    motion->clockwise = sweep == SweepCorrection::kClockwise;
  }
  return {halve(read_rgb(drive.image_paths[i]), calib.camera),
          dots_in_window(read_velodyne_bin(drive.scan_paths[i]), motion, calib.camera, calib.T_cam0_velo, net_window())};
}

/// The learned monitor on the same replay, with the same file as the result.
int cmd_network(const Args& args) {
  const KittiCalibration calib = load_kitti_calibration(kitti_date_dir(args.str("drive")));
  const KittiDrive drive = list_kitti_drive(args.str("drive"));
  const TurnNetwork network(args.str("net"), default_threads());
  MonitorOptions options = monitor_options(args);
  const std::vector<std::size_t> chosen = chosen_frames(args, drive, options.frame_stride, args.number("rate-hz", 10.0));
  LearnedMonitor monitor(calib.camera, options);

  std::ofstream photos;
  if (args.has("photos")) {   // every single answer, before they are added up
    photos = open_csv(args.str("photos"));
    photos << "frame,rx,ry,rz,known_xx,known_yy,known_zz,known_xy,known_xz,known_yz\n" << std::setprecision(7);
  }
  std::vector<double> prepare_ms, network_ms;
  const auto ms_since = [](std::chrono::steady_clock::time_point start) {
    return std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - start).count();
  };
  const int code = replay(args, drive, chosen, [&](std::size_t i, const std::optional<Vec6>& knocked) {
    auto start = std::chrono::steady_clock::now();
    const Seen seen = see(calib, drive, i, sweep_correction(args));
    prepare_ms.push_back(ms_since(start));
    start = std::chrono::steady_clock::now();
    const TurnEstimate answer = network.look(seen.photo, seen.dots, knocked ? offset_pose(*knocked).R : Mat3::Identity());
    network_ms.push_back(ms_since(start));
    if (photos.is_open()) {
      photos << i << ',' << answer.turn_deg.x() << ',' << answer.turn_deg.y() << ',' << answer.turn_deg.z() << ',' << answer.known(0, 0) << ',' << answer.known(1, 1) << ','
             << answer.known(2, 2) << ',' << answer.known(0, 1) << ',' << answer.known(0, 2) << ',' << answer.known(1, 2) << '\n';
    }
    return monitor.push(answer);
  });
  for (auto [name, times] : {std::pair{"read and draw", &prepare_ms}, std::pair{"network", &network_ms}}) {
    if (times->empty()) continue;
    std::sort(times->begin(), times->end());
    std::cout << name << ": " << (*times)[times->size() / 2] << " ms, the slowest in a hundred " << (*times)[times->size() * 99 / 100] << " ms\n";
  }
  return code;
}

/// cdm inject for the network: the same windows and the same errors, as knocks of the camera.
int inject_network(const Args& args, InjectionConfig config) {
  const KittiCalibration calib = load_kitti_calibration(kitti_date_dir(args.str("drive")));
  const KittiDrive drive = list_kitti_drive(args.str("drive"));
  const TurnNetwork network(args.str("net"), default_threads());
  const std::vector<std::size_t> chosen = chosen_frames(args, drive, config.monitor.frame_stride, 10.0);
  config.monitor.window = config.window;
  config.monitor.hop = config.window;

  std::ofstream out = open_csv(args.str("out"));
  out << "window,first_frame,injected_deg,inj_rx,inj_ry,inj_rz,cor_rx,cor_ry,cor_rz,estimate_deg,res_rx,res_ry,res_rz,residual_deg,exceeds\n"
      << std::setprecision(8);
  Rng rng(config.seed);
  std::map<std::size_t, Seen> seen;   // the frames of the current window
  std::size_t windows = 0, trials = 0;
  for (std::size_t first = 0; first + config.window <= chosen.size(); first += config.hop, ++windows) {
    seen.erase(seen.begin(), seen.lower_bound(chosen[first]));
    for (std::size_t k = first; k < first + config.window; ++k) {
      if (seen.count(chosen[k]) == 0) seen.emplace(chosen[k], see(calib, drive, chosen[k], sweep_correction(args)));
    }
    for (const auto& [size_deg, error] : injection_errors(config, rng)) {
      LearnedMonitor monitor(calib.camera, config.monitor);
      std::optional<Check> check;
      const Mat3 knocked = offset_pose(error).R.transpose();   // a calibration wrong by E is a camera turned by E's inverse
      for (std::size_t k = first; k < first + config.window; ++k) {
        const Seen& one = seen.at(chosen[k]);
        check = monitor.push(network.look(one.photo, one.dots, knocked));
      }
      const Vec6 correction = -check->error;
      const Vec6 residual = offset_between(calib.T_cam0_velo, apply_offset(apply_offset(calib.T_cam0_velo, error), correction));
      out << windows << ',' << chosen[first] << ',' << size_deg;
      for (const Vec6* v : {&error, &correction}) for (int i = 0; i < 3; ++i) out << ',' << rad2deg((*v)(i));
      out << ',' << rotation_deg(correction);
      for (int i = 0; i < 3; ++i) out << ',' << rad2deg(residual(i));
      out << ',' << rotation_deg(residual) << ',' << (check->exceeds ? 1 : 0) << '\n';
      ++trials;
    }
  }
  std::cout << trials << " trials -> " << args.str("out") << "\n";
  return 0;
}

/// End-to-end run on the ray-traced scene. Needs no data and returns non-zero
/// if the result is not what the true calibration implies, so it doubles as a
/// smoke test.
int cmd_demo(const Args&) {
  const SyntheticRig rig = synthetic_rig();
  std::vector<Frame> frames;
  for (std::uint64_t seed = 1; seed <= 12; ++seed) {
    const SyntheticFrame s = synthetic_frame(rig, seed);
    frames.push_back(make_frame(s.image, s.scan));
  }
  bool ok = true;
  auto expect = [&](bool condition, const std::string& what) {
    std::cout << (condition ? "  pass  " : "  FAIL  ") << what << "\n";
    ok = ok && condition;
  };
  std::cout << std::fixed << std::setprecision(3);

  std::cout << "Synthetic scene: 12 frames, true calibration known.\n\n1. Alignment score relative to the true calibration\n";
  const double truth = alignment_score(frames, rig.camera, rig.T_cam_lidar);
  static const char* const names[3] = {"pitch", "yaw  ", "roll "};
  for (int axis = 0; axis < 3; ++axis) {
    std::cout << "  " << names[axis] << ":";
    double worst_at_one_degree = 0.0;
    for (const double deg : {-1.0, -0.5, 0.5, 1.0}) {
      Vec6 offset = Vec6::Zero();
      offset(axis) = deg2rad(deg);
      const double ratio = alignment_score(frames, rig.camera, apply_offset(rig.T_cam_lidar, offset)) / truth;
      if (std::abs(deg) == 1.0) worst_at_one_degree = std::max(worst_at_one_degree, ratio);
      std::cout << "  " << std::showpos << deg << std::noshowpos << " deg -> " << ratio;
    }
    std::cout << "\n";
    expect(worst_at_one_degree < 1.0, std::string("a 1 deg ") + names[axis] + " error scores below the truth");
  }

  // The simulated lidar has a 0.18 deg azimuth step and 0.43 deg between rings,
  // and an edge point sits up to one step inside the outline it marks. That
  // sets the accuracy to expect here at a few tenths of a degree.
  MonitorOptions options;
  std::cout << "\n2. One check on the true calibration\n";
  const Check good = check_calibration(frames, rig.camera, rig.T_cam_lidar, options);
  std::cout << "  estimated error " << good.error_deg << " deg\n";
  expect(good.error_deg < 0.3, "estimate is below 0.3 deg");

  std::cout << "\n3. One check on a calibration that is 1 deg off in yaw\n";
  const Pose wrong = apply_offset(rig.T_cam_lidar, make_offset(0.0, 1.0, 0.0));
  const Check bad = check_calibration(frames, rig.camera, wrong, options);
  const double left_over = rotation_deg(offset_between(rig.T_cam_lidar, bad.suggested));
  std::cout << "  estimated error " << bad.error_deg << " deg, " << left_over << " deg left after correcting\n";
  expect(std::abs(bad.error_deg - 1.0) < 0.3, "estimate is within 0.3 deg of the 1 deg injected");
  expect(left_over < 0.3, "suggested calibration is within 0.3 deg of the truth");

  std::cout << "\n4. Streaming: camera knocked by 0.8 deg after frame 24\n";
  options.frame_stride = 1;
  options.window = 8;
  options.hop = 2;
  DriftMonitor monitor(rig.camera, rig.T_cam_lidar, options);
  long alarm_frame = -1;
  bool false_alarm = false;
  for (std::size_t i = 0; i < 48; ++i) {
    Frame frame = frames[i % frames.size()];
    const bool knocked = i >= 24;
    if (knocked) frame = with_sensor_knock(std::move(frame), rig.T_cam_lidar, make_offset(0.3, 0.7, -0.25));
    const std::optional<Check> check = monitor.push(std::move(frame));
    if (!check) continue;
    std::cout << "  frame " << std::setw(2) << i << "  estimated error " << check->error_deg << " deg  "
              << health_name(check->health) << "\n";
    if (check->health == Health::kDrifted) {
      if (!knocked) false_alarm = true;
      if (alarm_frame < 0) alarm_frame = static_cast<long>(i);
    }
  }
  expect(!false_alarm, "no alarm before the knock");
  expect(alarm_frame >= 24, "alarm raised after the knock");

  std::cout << "\n" << (ok ? "demo passed" : "demo FAILED") << "\n";
  return ok ? 0 : 1;
}

void usage() {
  std::cout <<
      "cdm: lidar-camera calibration drift monitor\n\n"
      "  cdm demo\n"
      "      End-to-end run on a built-in ray-traced scene. Needs no data.\n\n"
      "  cdm monitor --drive DIR --out FILE.csv [--knock rx,ry,rz | --knock-deg D --seed N]\n"
      "              [--knock-frame N] [--alarm 0.4] [--frames-dir DIR]\n"
      "      Replay a KITTI drive through the monitor, optionally moving the camera part-way.\n\n"
      "  cdm network --drive DIR --net FILE.onnx --out FILE.csv [the same options as monitor] [--photos FILE.csv]\n"
      "      The learned monitor on the same replay. --photos keeps every single answer, before they are added up.\n"
      "      Needs a build with -DCDM_NETWORK=ON.\n\n"
      "  cdm inject  --drive DIR --out FILE.csv [--levels 0,0.5,1] [--trials 3] [--seed 1] [--exactly 0,2,0/0,0,2]\n"
      "      Add known rotation errors to the reference calibration, in random directions or exactly these; record what\n"
      "      is estimated. With --net FILE.onnx the learned monitor gets the same errors.\n\n"
      "  cdm sweep   --drive DIR --out FILE.csv [--rot -2,-1,0,1,2] [--trans -0.2,0,0.2] [--along rx,ry,rz]\n"
      "      Score along each of the six axes, or straight to one other calibration: how sharply each can be seen.\n\n"
      "  cdm votes   --drive DIR --first N --max-frames 25 --out FILE.csv [--knock rx,ry,rz] [--dots FILE.csv]\n"
      "      Look at one window: what the monitor reads, and how much each frame gains from the correction.\n\n"
      "  cdm lasers  --drive DIR --out FILE.csv [--frame 0]\n"
      "      Measure from one scan where every laser of the lidar sits and points.\n\n"
      "  cdm overlay --drive DIR --frame N --out FILE.png [--offset rx,ry,rz[,tx,ty,tz]]\n"
      "              [--points all|edges|plain]\n"
      "      Draw the lidar sweep on the camera image.\n\n"
      "Shared options\n"
      "  --first 0 --until 0                 use only this part of the drive (monitor, inject)\n"
      "  --window 25 --stride 3 --hop 5      frames per window, frame subsampling, frames between windows\n"
      "  --edges both|ring|cross             lidar neighbour pairs used to find depth edges\n"
      "  --smooth 3                          smoothness ratio; 0 keeps every range step\n"
      "  --place hit|boundary|beam           edge point on the last hit, or between the two beams (beam: traced from each laser)\n"
      "  --image-edges directional|plain     one camera edge map per direction, or a single one\n"
      "  --gamma 0.8                         reach of the camera edge map; 0.98 is the paper's value\n"
      "  --wide-gamma 0                      above 0: also search on a map that reaches further, and keep the better result.\n"
      "                                      With --surroundings this only improves the correction, never the verdict\n"
      "  --look-further suspicious|always    with both: search further away only once something seems wrong, or at every\n"
      "                                      check. A camera turned straight sideways needs always\n"
      "  --measure angle|dots                hold --alarm against the angle, or against how far that moves the dots on the\n"
      "                                      photo: a tilt hardly moves them, a turn sideways moves them all\n"
      "  --surroundings 0                    above 0: an edge counts only for how far it stands out within this many pixels\n"
      "  --brightness linear|log\n"
      "  --min-agreement 0                   ignore an error unless the frames back it this widely (see Agreement); with\n"
      "                                      --surroundings also how clearly the calibration in use must beat chance\n"
      "  --min-travel 0                      metres the car must move before another frame is used (needs oxts files)\n"
      "  --sweep off|cw|ccw                  correct each sweep for the vehicle's motion (needs oxts files)\n"
      "  --search-step 0.4 --min-step 0.025  search step sizes in degrees\n\n"
      "The paper's method is: --edges ring --smooth 0 --gamma 0.98 --image-edges plain\n\n"
      "DIR is a synced KITTI raw drive such as .../2011_09_26/2011_09_26_drive_0005_sync.\n"
      "Offsets are degrees and metres in the camera frame: rx pitch, ry yaw, rz roll.\n";
}

}  // namespace

int main(int argc, char** argv) {
  if (argc < 2) {
    usage();
    return 2;
  }
  const std::string command = argv[1];
  try {
    const Args args(argc, argv);
    if (command == "demo") return cmd_demo(args);
    if (command == "monitor") return cmd_monitor(args);
    if (command == "network") return cmd_network(args);
    if (command == "inject") return cmd_inject(args);
    if (command == "votes") return cmd_votes(args);
    if (command == "lasers") return cmd_lasers(args);
    if (command == "sweep") return cmd_sweep(args);
    if (command == "overlay") return cmd_overlay(args);
    usage();
    return command == "help" || command == "--help" || command == "-h" ? 0 : 2;
  } catch (const std::exception& e) {
    std::cerr << "cdm: " << e.what() << "\n";
    return 1;
  }
}
