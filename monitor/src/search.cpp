#include "cdm/search.hpp"

#include <algorithm>
#include <cmath>
#include <cstddef>
#include <limits>

#include "cdm/parallel.hpp"

namespace cdm {

namespace {

std::vector<int> active_axes(const Vec6& step) {
  std::vector<int> axes;
  for (int i = 0; i < 6; ++i) {
    if (step(i) != 0.0) axes.push_back(i);
  }
  return axes;
}

std::vector<double> score_offsets(FrameSpan frames, const Camera& camera, const Pose& T, const Vec6& centre,
                                  const std::vector<Vec6>& offsets, EdgeMap map = EdgeMap::kSharp, int every = 1) {
  std::vector<Pose> poses;
  poses.reserve(offsets.size());
  for (const Vec6& offset : offsets) poses.push_back(apply_offset(T, centre + offset));

  // Every offset on one frame before the next frame. The offsets all read the same few pixels around each
  // point, so a frame's maps are fetched from memory once instead of once per offset.
  std::vector<std::vector<double>> by_frame(frames.size(), std::vector<double>(poses.size(), 0.0));
  parallel_for(frames.size(), [&](std::size_t f) {
    for (std::size_t i = 0; i < poses.size(); ++i) {
      by_frame[f][i] = alignment_score(FrameSpan(&frames[f], 1), camera, poses[i], map, every);
    }
  });
  std::vector<double> scores(offsets.size(), 0.0);
  for (const std::vector<double>& one : by_frame) {
    for (std::size_t i = 0; i < scores.size(); ++i) scores[i] += one[i];
  }
  return scores;
}

/// The mean divided by its standard error. The floor only avoids dividing by zero. Identical frames, as from a
/// parked car, agree perfectly and prove nothing: thin them out by distance travelled first.
double mean_over_error(const std::vector<double>& values) {
  const double n = static_cast<double>(values.size());
  double mean = 0.0;
  for (const double v : values) mean += v / n;
  double variance = 0.0;
  for (const double v : values) variance += (v - mean) * (v - mean) / (n - 1.0);
  return mean / std::sqrt(std::max(variance, 1e-8) / n);
}

}  // namespace

std::vector<Vec6> grid_neighbours(const Vec6& step) {
  const std::vector<int> axes = active_axes(step);
  std::size_t combos = 1;
  for (std::size_t k = 0; k < axes.size(); ++k) combos *= 3;

  std::vector<Vec6> neighbours;
  neighbours.reserve(combos > 0 ? combos - 1 : 0);
  for (std::size_t code = 0; code < combos; ++code) {
    Vec6 offset = Vec6::Zero();
    std::size_t rest = code;
    bool centre = true;
    for (const int axis : axes) {
      const int digit = static_cast<int>(rest % 3) - 1;  // -1, 0, +1
      rest /= 3;
      offset(axis) = digit * step(axis);
      if (digit != 0) centre = false;
    }
    if (!centre) neighbours.push_back(offset);
  }
  return neighbours;
}

std::vector<Vec6> axis_neighbours(const Vec6& step) {
  std::vector<Vec6> neighbours;
  for (const int axis : active_axes(step)) {
    for (const double sign : {-1.0, 1.0}) {
      Vec6 offset = Vec6::Zero();
      offset(axis) = sign * step(axis);
      neighbours.push_back(offset);
    }
  }
  return neighbours;
}

NeighbourTest neighbour_test(FrameSpan frames, const Camera& camera, const Pose& T_cam_lidar, const Vec6& step) {
  const std::vector<Vec6> neighbours = grid_neighbours(step);
  const std::vector<double> scores = score_offsets(frames, camera, T_cam_lidar, Vec6::Zero(), neighbours);

  NeighbourTest result;
  result.centre_score = alignment_score(frames, camera, T_cam_lidar);
  result.total = static_cast<int>(neighbours.size());
  result.best_neighbour_score = scores.empty() ? result.centre_score : *std::max_element(scores.begin(), scores.end());
  result.worse = static_cast<int>(std::count_if(scores.begin(), scores.end(),
                                                [&](double s) { return s < result.centre_score; }));
  return result;
}

RefineResult refine(FrameSpan frames, const Camera& camera, const Pose& T_start, const RefineOptions& options) {
  RefineResult result;
  result.offset = options.first_guess;
  result.start_score = alignment_score(frames, camera, apply_offset(T_start, result.offset), options.map, options.every);
  result.evaluations = 1;

  Vec6 step = options.initial_step;
  double best = result.start_score;
  const std::vector<int> axes = active_axes(step);
  if (axes.empty()) {
    result.end_score = best;
    return result;
  }

  auto converged = [&]() {
    return std::all_of(axes.begin(), axes.end(),
                       [&](int axis) { return std::abs(step(axis)) < std::abs(options.min_step(axis)); });
  };

  while (result.iterations < options.max_iterations && !converged()) {
    ++result.iterations;
    const std::vector<Vec6> moves = options.full_grid ? grid_neighbours(step) : axis_neighbours(step);
    const std::vector<double> scores = score_offsets(frames, camera, T_start, result.offset, moves, options.map, options.every);
    result.evaluations += static_cast<int>(moves.size());

    const auto top = std::max_element(scores.begin(), scores.end());
    if (*top > best) {
      best = *top;
      result.offset += moves[static_cast<std::size_t>(top - scores.begin())];
    } else {
      step *= 0.5;
    }
  }
  result.end_score = best;
  return result;
}

Estimate estimate_offset(FrameSpan frames, const Camera& camera, const Pose& T_start, const EstimateOptions& options) {
  // Every search below reports sharp scores, whatever the caller left in `map`.
  RefineOptions sharp = options.sharp;
  sharp.map = EdgeMap::kSharp;
  sharp.first_guess = Vec6::Zero();

  const RefineResult direct = refine(frames, camera, T_start, sharp);
  Estimate estimate;
  estimate.offset = direct.offset;
  estimate.start_score = direct.start_score;
  estimate.end_score = direct.end_score;
  estimate.evaluations = direct.evaluations;
  if (!options.use_wide || frames.empty() || !all_have_wide_maps(frames)) return estimate;
  return look_further(frames, camera, T_start, options, estimate);
}

Estimate look_further(FrameSpan frames, const Camera& camera, const Pose& T_start, const EstimateOptions& options,
                      const Estimate& so_far) {
  RefineOptions wide = options.wide;
  wide.map = EdgeMap::kWide;
  wide.first_guess = Vec6::Zero();
  const RefineResult proposal = refine(frames, camera, T_start, wide);

  RefineOptions sharp = options.sharp;
  sharp.map = EdgeMap::kSharp;
  sharp.first_guess = proposal.offset;
  const RefineResult via_wide = refine(frames, camera, T_start, sharp);

  Estimate estimate = so_far;
  estimate.evaluations += proposal.evaluations + via_wide.evaluations;
  if (via_wide.end_score > so_far.end_score) {
    estimate.offset = via_wide.offset;
    estimate.end_score = via_wide.end_score;
    estimate.took_wide_proposal = true;
  }
  return estimate;
}

std::vector<double> frame_gains(FrameSpan frames, const Camera& camera, const Pose& current, const Pose& candidate) {
  std::vector<double> gains(frames.size(), 0.0);
  for (std::size_t i = 0; i < frames.size(); ++i) {
    const FrameSpan one(&frames[i], 1);
    const double before = alignment_score(one, camera, current);
    const double after = alignment_score(one, camera, candidate);
    // A score with its surroundings taken out can be near zero. Its scale is then what the frame's
    // points would earn on average ground.
    const double level = static_cast<double>(frames[i].edges.level);
    const double scale = level > 0.0 ? 2.0 * level * static_cast<double>(frames[i].lidar.weights.sum()) : before + after;
    if (scale > 0.0) gains[i] = (after - before) / scale;
  }
  return gains;
}

Agreement agreement(FrameSpan frames, const Camera& camera, const Pose& current, const Pose& candidate) {
  const std::vector<double> gains = frame_gains(frames, camera, current, candidate);
  Agreement result;
  if (gains.size() < 2) return result;
  result.share_better = static_cast<double>(std::count_if(gains.begin(), gains.end(), [](double g) { return g > 0.0; })) /
                        static_cast<double>(gains.size());
  result.t = mean_over_error(gains);
  return result;
}

double beats_chance(FrameSpan frames, const Camera& camera, const Pose& T_cam_lidar, Outlines outlines) {
  std::vector<double> shares;
  for (std::size_t i = 0; i < frames.size(); ++i) {
    const LidarEdges& lidar = frames[i].lidar;
    double weight = static_cast<double>(lidar.weights.sum());
    if (outlines != Outlines::kAll) {
      const int wanted = outlines == Outlines::kUpright ? kAlongRing : kAcrossRings;
      weight = 0.0;
      for (Eigen::Index k = 0; k < lidar.size(); ++k) {
        if (lidar.kinds[static_cast<std::size_t>(k)] & wanted) weight += static_cast<double>(lidar.weights(k));
      }
    }
    if (!frames[i].edges.fair || weight <= 0.0) continue;
    const double scale = static_cast<double>(frames[i].edges.level) * weight;
    // Without a single edge in the photo, from a dead camera say, the points earn nothing. That is no better than
    // chance and must not pass for health.
    shares.push_back(scale > 0.0 ? alignment(FrameSpan(&frames[i], 1), camera, T_cam_lidar, EdgeMap::kSharp, 1, outlines).score / scale : 0.0);
  }
  return shares.size() < 2 ? std::numeric_limits<double>::infinity() : mean_over_error(shares);
}

}  // namespace cdm
