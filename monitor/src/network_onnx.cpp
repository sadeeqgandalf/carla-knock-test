// The only file that knows ONNX Runtime. Without CDM_NETWORK it compiles to a TurnNetwork that says so when asked for.

#include <stdexcept>

#include "cdm/network.hpp"

#ifdef CDM_NETWORK
#include <array>
#include <onnxruntime_cxx_api.h>
#endif

namespace cdm {

#ifdef CDM_NETWORK

struct TurnNetwork::Runtime {
  Ort::Env env{ORT_LOGGING_LEVEL_WARNING, "cdm"};
  Ort::Session session{nullptr};
  Ort::MemoryInfo memory = Ort::MemoryInfo::CreateCpu(OrtArenaAllocator, OrtMemTypeDefault);
};

TurnNetwork::TurnNetwork(const std::string& onnx_path, unsigned threads) : runtime_(std::make_unique<Runtime>()) {
  Ort::SessionOptions options;
  options.SetIntraOpNumThreads(static_cast<int>(threads));
  options.AddConfigEntry("session.intra_op.allow_spinning", "0");   // don't burn the processor between two photos
  runtime_->session = Ort::Session(runtime_->env, onnx_path.c_str(), options);
}

void TurnNetwork::vote(const std::vector<float>& photo, const std::vector<float>& dots, std::vector<float>& slide,
                       std::vector<float>& weight) const {
  constexpr std::size_t kPixels = static_cast<std::size_t>(kNetWidth * kNetHeight);
  if (photo.size() != kPixels || dots.size() != 6 * kPixels) throw std::invalid_argument("TurnNetwork::vote: wrong picture size");
  const std::array<std::int64_t, 4> photo_shape{1, 1, kNetHeight, kNetWidth}, dots_shape{1, 6, kNetHeight, kNetWidth};
  // ONNX Runtime wants a pointer it could write to, but it only reads its inputs.
  std::array<Ort::Value, 2> in{
      Ort::Value::CreateTensor<float>(runtime_->memory, const_cast<float*>(photo.data()), photo.size(), photo_shape.data(), photo_shape.size()),
      Ort::Value::CreateTensor<float>(runtime_->memory, const_cast<float*>(dots.data()), dots.size(), dots_shape.data(), dots_shape.size())};
  const std::array<const char*, 2> in_names{"photo", "dots"}, out_names{"slide", "weight"};
  const std::vector<Ort::Value> out = runtime_->session.Run(Ort::RunOptions{nullptr}, in_names.data(), in.data(), in.size(), out_names.data(), out_names.size());
  const auto copy = [](const Ort::Value& from, std::vector<float>& to) {
    const float* data = from.GetTensorData<float>();
    to.assign(data, data + from.GetTensorTypeAndShapeInfo().GetElementCount());
  };
  copy(out[0], slide);
  copy(out[1], weight);
}

bool TurnNetwork::available() { return true; }

#else

struct TurnNetwork::Runtime {};

TurnNetwork::TurnNetwork(const std::string&, unsigned) {
  throw std::runtime_error("this cdm was built without the network; configure with -DCDM_NETWORK=ON");
}

void TurnNetwork::vote(const std::vector<float>&, const std::vector<float>&, std::vector<float>&, std::vector<float>&) const {}

bool TurnNetwork::available() { return false; }

#endif

TurnNetwork::~TurnNetwork() = default;

TurnEstimate TurnNetwork::look(const HalfPhoto& photo, const std::vector<float>& dots, const Mat3& knocked) const {
  const Mat3 W = net_window();
  std::vector<float> slide, weight;
  vote(photo_in_window(photo, W * knocked), dots, slide, weight);
  const TurnEstimate seen = add_up_votes(slide, weight);
  // From the window back to the camera.
  return {rad2deg(1.0) * so3_log(W.transpose() * so3_exp(deg2rad(1.0) * seen.turn_deg) * W), W.transpose() * seen.known * W};
}

}  // namespace cdm
