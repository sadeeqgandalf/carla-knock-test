#include "cdm/image.hpp"

#include <algorithm>
#include <cmath>
#include <stdexcept>

#include "stb_image.h"
#include "stb_image_write.h"

namespace cdm {

RgbImage read_rgb(const std::string& path) {
  int w = 0, h = 0, channels = 0;
  unsigned char* raw = stbi_load(path.c_str(), &w, &h, &channels, 3);
  if (raw == nullptr) throw std::runtime_error("cannot read image: " + path);
  RgbImage img(w, h);
  std::copy(raw, raw + img.data.size(), img.data.begin());
  stbi_image_free(raw);
  return img;
}

void write_png(const std::string& path, const RgbImage& image) {
  if (image.empty()) throw std::runtime_error("refusing to write an empty image: " + path);
  const int ok = stbi_write_png(path.c_str(), image.width, image.height, 3, image.data.data(), image.width * 3);
  if (ok == 0) throw std::runtime_error("cannot write image: " + path);
}

FloatImage to_gray(const RgbImage& rgb) {
  FloatImage gray(rgb.width, rgb.height);
  const std::size_t n = gray.data.size();
  for (std::size_t i = 0; i < n; ++i) {
    const std::uint8_t* p = &rgb.data[i * 3];
    gray.data[i] = 0.299f * static_cast<float>(p[0]) + 0.587f * static_cast<float>(p[1]) + 0.114f * static_cast<float>(p[2]);
  }
  return gray;
}

FloatImage edge_strength(const FloatImage& gray) {
  FloatImage edges(gray.width, gray.height, 0.f);
  for (int y = 1; y + 1 < gray.height; ++y) {
    for (int x = 1; x + 1 < gray.width; ++x) {
      const float centre = gray.at(x, y);
      float strongest = 0.f;
      for (int dy = -1; dy <= 1; ++dy) {
        for (int dx = -1; dx <= 1; ++dx) {
          strongest = std::max(strongest, std::abs(gray.at(x + dx, y + dy) - centre));
        }
      }
      edges.at(x, y) = strongest;
    }
  }
  return edges;
}

FloatImage spread_edges(const FloatImage& edges, float alpha, float gamma) {
  // max_q E(q) * gamma^d(p, q) under the chessboard distance satisfies
  //   S(p) = max(E(p), gamma * max over the 8 neighbours of S),
  // which a forward pass (neighbours above and to the left) followed by a
  // backward pass (neighbours below and to the right) solves exactly.
  FloatImage spread = edges;
  const int w = edges.width;
  const int h = edges.height;
  for (int y = 0; y < h; ++y) {
    for (int x = 0; x < w; ++x) {
      float best = spread.at(x, y);
      if (x > 0) best = std::max(best, gamma * spread.at(x - 1, y));
      if (y > 0) {
        best = std::max(best, gamma * spread.at(x, y - 1));
        if (x > 0) best = std::max(best, gamma * spread.at(x - 1, y - 1));
        if (x + 1 < w) best = std::max(best, gamma * spread.at(x + 1, y - 1));
      }
      spread.at(x, y) = best;
    }
  }
  for (int y = h - 1; y >= 0; --y) {
    for (int x = w - 1; x >= 0; --x) {
      float best = spread.at(x, y);
      if (x + 1 < w) best = std::max(best, gamma * spread.at(x + 1, y));
      if (y + 1 < h) {
        best = std::max(best, gamma * spread.at(x, y + 1));
        if (x + 1 < w) best = std::max(best, gamma * spread.at(x + 1, y + 1));
        if (x > 0) best = std::max(best, gamma * spread.at(x - 1, y + 1));
      }
      spread.at(x, y) = best;
    }
  }
  const std::size_t n = spread.data.size();
  for (std::size_t i = 0; i < n; ++i) {
    spread.data[i] = alpha * edges.data[i] + (1.f - alpha) * spread.data[i];
  }
  return spread;
}

FloatImage sobel_magnitude(const FloatImage& gray, bool along_x) {
  FloatImage out(gray.width, gray.height, 0.f);
  for (int y = 1; y + 1 < gray.height; ++y) {
    for (int x = 1; x + 1 < gray.width; ++x) {
      float response;
      if (along_x) {
        response = (gray.at(x + 1, y - 1) - gray.at(x - 1, y - 1)) + 2.f * (gray.at(x + 1, y) - gray.at(x - 1, y)) +
                   (gray.at(x + 1, y + 1) - gray.at(x - 1, y + 1));
      } else {
        response = (gray.at(x - 1, y + 1) - gray.at(x - 1, y - 1)) + 2.f * (gray.at(x, y + 1) - gray.at(x, y - 1)) +
                   (gray.at(x + 1, y + 1) - gray.at(x + 1, y - 1));
      }
      out.at(x, y) = std::abs(response) * 0.25f;
    }
  }
  return out;
}

FloatImage log_brightness(const FloatImage& gray, float knee) {
  FloatImage out(gray.width, gray.height);
  const float scale = 255.f / std::log1p(255.f / knee);
  for (std::size_t i = 0; i < gray.data.size(); ++i) {
    out.data[i] = scale * std::log1p(std::max(gray.data[i], 0.f) / knee);
  }
  return out;
}

void subtract_surroundings(FloatImage& map, int radius) {
  const int w = map.width;
  const int h = map.height;
  // sums(x, y) is the total of everything above and to the left, so any box takes four look-ups.
  std::vector<double> sums(static_cast<std::size_t>(w + 1) * static_cast<std::size_t>(h + 1), 0.0);
  auto sum_at = [&](int x, int y) -> double& {
    return sums[static_cast<std::size_t>(y) * static_cast<std::size_t>(w + 1) + static_cast<std::size_t>(x)];
  };
  for (int y = 0; y < h; ++y) {
    double row = 0.0;
    for (int x = 0; x < w; ++x) {
      row += static_cast<double>(map.at(x, y));
      sum_at(x + 1, y + 1) = sum_at(x + 1, y) + row;
    }
  }
  for (int y = 0; y < h; ++y) {
    const int top = std::max(0, y - radius);
    const int bottom = std::min(h, y + radius + 1);
    for (int x = 0; x < w; ++x) {
      const int left = std::max(0, x - radius);
      const int right = std::min(w, x + radius + 1);
      const double total = sum_at(right, bottom) - sum_at(left, bottom) - sum_at(right, top) + sum_at(left, top);
      map.at(x, y) -= static_cast<float>(total / (static_cast<double>(right - left) * static_cast<double>(bottom - top)));
    }
  }
}

EdgeMapPair camera_edge_map_pair(const RgbImage& rgb, const ImageEdgeParams& params) {
  FloatImage gray = to_gray(rgb);
  if (params.log_intensity) gray = log_brightness(gray, params.log_knee);

  // The edges are found once; only the spreading differs between the two maps.
  FloatImage first;
  FloatImage second;
  if (params.directional) {
    first = sobel_magnitude(gray, true);
    second = sobel_magnitude(gray, false);
  } else {
    first = edge_strength(gray);
  }

  auto spread = [&](float gamma, int surroundings_px) {
    CameraEdgeMaps maps;
    maps.vertical = spread_edges(first, params.alpha, gamma);
    if (params.directional) maps.horizontal = spread_edges(second, params.alpha, gamma);
    if (surroundings_px > 0) {
      maps.fair = true;
      double total = 0.0;
      for (FloatImage* map : {&maps.vertical, &maps.horizontal}) {
        for (const float v : map->data) total += static_cast<double>(v);
        subtract_surroundings(*map, surroundings_px);
      }
      maps.level = static_cast<float>(total / static_cast<double>(maps.vertical.data.size() + maps.horizontal.data.size()));
    }
    return maps;
  };

  EdgeMapPair pair;
  pair.sharp = spread(params.gamma, params.surroundings_px);
  if (params.wide_gamma > 0.f) pair.wide = spread(params.wide_gamma, 0);   // its job is to be felt from afar
  return pair;
}

CameraEdgeMaps camera_edge_maps(const RgbImage& rgb, const ImageEdgeParams& params) {
  ImageEdgeParams sharp_only = params;
  sharp_only.wide_gamma = 0.f;
  return camera_edge_map_pair(rgb, sharp_only).sharp;
}

}  // namespace cdm
