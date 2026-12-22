// Does the program in the car say the same as PyTorch in the office? One real photo and scan, seven knocks. The answers
// it has to match were written down by net/live.py, and the page uses the same files: docs/data/live.*
// Only built with CDM_NETWORK, because it needs the network.
#include <gtest/gtest.h>

#include <algorithm>
#include <cstdint>
#include <cstdlib>
#include <fstream>
#include <iterator>
#include <stdexcept>
#include <string>
#include <vector>

#include <Eigen/LU>

#include "cdm/network.hpp"

using namespace cdm;

namespace {

const std::string kRepo = CDM_REPO;

/// The network in this repository, or another export of the same one: KNOCK_NET=deploy/net.int8.onnx ctest ...
std::string network_file() {
  const char* other = std::getenv("KNOCK_NET");
  return other ? other : kRepo + "/net/knock.int8.onnx";
}

std::string read(const std::string& path) {
  std::ifstream in(path, std::ios::binary);
  if (!in) throw std::runtime_error("cannot open " + path);
  return {std::istreambuf_iterator<char>(in), {}};
}

/// All numbers that follow "key": in this JSON text, from `at` on, up to the bracket that closes the list. Moves `at` behind it.
std::vector<double> numbers(const std::string& json, const std::string& key, std::size_t& at) {
  at = json.find('"' + key + "\":", at);
  if (at == std::string::npos) throw std::runtime_error("no " + key + " in the file");
  at += key.size() + 3;
  std::vector<double> out;
  for (int deep = 0; at < json.size(); ++at) {
    const char c = json[at];
    if (c == '[') ++deep;
    if (c == ']' && --deep == 0) break;
    if (c == '-' || (c >= '0' && c <= '9')) {
      std::size_t used = 0;
      out.push_back(std::stod(json.substr(at, 24), &used));
      at += used - 1;
      if (deep == 0) break;   // a single number
    }
  }
  return out;
}

struct Knock { Vec3 turn, says, give_or_take; };

/// The photo, the dots and PyTorch's answers.
struct Office {
  HalfPhoto photo;
  LidarScan scan;
  Camera camera;
  Pose lidar_in_camera;
  std::vector<Knock> knocks;

  Office() {
    const std::string json = read(kRepo + "/docs/data/live.json"), bytes = read(kRepo + "/docs/data/live.bin");
    const auto one = [&](const std::string& key) { std::size_t at = 0; return numbers(json, key, at); };
    const std::vector<double> small = one("small"), large = one("large"), small_lens = one("small_lens"), large_lens = one("large_lens");
    const auto dots = static_cast<std::size_t>(one("dots").front());
    const double unit = one("unit").front();
    const int w = static_cast<int>(small[0]), h = static_cast<int>(small[1]);

    camera = Camera::pinhole(large_lens[0], large_lens[4], large_lens[2], large_lens[5], static_cast<int>(large[0]), static_cast<int>(large[1]));
    photo.grey = FloatImage(w, h);
    photo.fx = small_lens[0], photo.fy = small_lens[4], photo.cx = small_lens[2], photo.cy = small_lens[5];
    const std::size_t grey = 7 * dots;   // three numbers of 2 bytes and one of 1 byte for every dot, then the photo
    if (bytes.size() != grey + static_cast<std::size_t>(w * h)) throw std::runtime_error("live.bin has the wrong size");
    for (int y = 0; y < h; ++y) for (int x = 0; x < w; ++x) photo.grey.at(x, y) = static_cast<std::uint8_t>(bytes[grey + static_cast<std::size_t>(y * w + x)]);

    // The file has the dots as the camera sees them: right, down, ahead. A lidar says ahead, left, up.
    lidar_in_camera.R << 0.0, -1.0, 0.0,
                         0.0, 0.0, -1.0,
                         1.0, 0.0, 0.0;
    for (std::size_t i = 0; i < dots; ++i) {
      const auto metres = [&](std::size_t k) {
        const std::size_t b = 2 * (3 * i + k);
        return static_cast<float>(unit * static_cast<std::int16_t>(static_cast<std::uint8_t>(bytes[b]) | static_cast<std::uint8_t>(bytes[b + 1]) << 8));
      };
      scan.points.emplace_back(metres(2), -metres(0), -metres(1));
      scan.shine.push_back(static_cast<std::uint8_t>(bytes[6 * dots + i]) / 255.f);
    }

    std::size_t at = json.find("\"office\"");
    while (json.find("\"knock\"", at) != std::string::npos) {
      const auto next = [&](const std::string& key) { const std::vector<double> x = numbers(json, key, at); return Vec3(x.at(0), x.at(1), x.at(2)); };
      const Vec3 turn = next("knock"), says = next("says"), give_or_take = next("give_or_take");
      knocks.push_back({turn, says, give_or_take});
    }
  }
};

}  // namespace

TEST(SameAnswers, AsPyTorchForSevenKnocks) {
  const Office office;
  ASSERT_EQ(office.knocks.size(), 7u);
  const TurnNetwork network(network_file(), 2);
  const std::vector<float> dots = dots_in_window(office.scan, std::nullopt, office.camera, office.lidar_in_camera, net_window());
  for (const Knock& knock : office.knocks) {
    const TurnEstimate car = network.look(office.photo, dots, so3_exp(deg2rad(1.0) * knock.turn));
    const Vec3 sure = car.known.inverse().diagonal().cwiseSqrt();
    SCOPED_TRACE(::testing::Message() << "knocked by " << knock.turn.transpose() << ". PyTorch says " << knock.says.transpose() << " give or take " << knock.give_or_take.transpose()
                                      << ", the car " << car.turn_deg.transpose() << " give or take " << sure.transpose());
    const Vec3 wider = sure.cwiseQuotient(knock.give_or_take);
    const std::string which = std::to_string(&knock - office.knocks.data());   // for net/processors.py
    RecordProperty("apart_" + which, std::to_string((car.turn_deg - knock.says).norm()));
    RecordProperty("wider_" + which, std::to_string((wider.array() - 1.0).abs().maxCoeff() + 1.0));
    EXPECT_LT((car.turn_deg - knock.says).norm(), 0.05);                       // 8 bits instead of 32 cost a few hundredths of a degree
    for (int axis = 0; axis < 3; ++axis) EXPECT_NEAR(wider(axis), 1.0, 0.1);
  }
}

TEST(SameAnswers, WithTheLensCoveredItSaysThatItCantTell) {
  Office office;
  std::fill(office.photo.grey.data.begin(), office.photo.grey.data.end(), 0.f);
  const TurnNetwork network(network_file(), 2);
  const TurnEstimate car = network.look(office.photo, dots_in_window(office.scan, std::nullopt, office.camera, office.lidar_in_camera, net_window()));
  EXPECT_GT(give_or_take_px(car, office.camera), 5.0) << "from there on a check counts as unsure";
}
