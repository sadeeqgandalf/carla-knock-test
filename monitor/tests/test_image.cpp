#include <gtest/gtest.h>

#include <algorithm>
#include <cmath>
#include <stdexcept>

#include "cdm/experiments.hpp"
#include "cdm/image.hpp"
#include "support.hpp"

using namespace cdm;

namespace {

/// Left half dark, right half bright, with the step between columns `split - 1` and `split`.
FloatImage vertical_step(int width, int height, int split, float low = 0.f, float high = 100.f) {
  FloatImage img(width, height, low);
  for (int y = 0; y < height; ++y) {
    for (int x = split; x < width; ++x) img.at(x, y) = high;
  }
  return img;
}

}  // namespace

TEST(EdgeStrength, StepImageHasEdgesOnlyAtTheStep) {
  const FloatImage edges = edge_strength(vertical_step(12, 9, 6));
  for (int y = 1; y < 8; ++y) {
    for (int x = 1; x < 11; ++x) {
      const float expected = (x == 5 || x == 6) ? 100.f : 0.f;
      EXPECT_FLOAT_EQ(edges.at(x, y), expected) << "x=" << x << " y=" << y;
    }
  }
}

TEST(EdgeStrength, BorderPixelsAreZero) {
  const FloatImage edges = edge_strength(vertical_step(8, 6, 1));
  for (int y = 0; y < 6; ++y) {
    EXPECT_FLOAT_EQ(edges.at(0, y), 0.f);
    EXPECT_FLOAT_EQ(edges.at(7, y), 0.f);
  }
}

TEST(SpreadEdges, SingleEdgeDecaysWithChessboardDistance) {
  FloatImage edges(21, 21, 0.f);
  edges.at(10, 10) = 100.f;
  const float alpha = 0.25f, gamma = 0.9f;
  const FloatImage spread = spread_edges(edges, alpha, gamma);
  for (int y = 0; y < 21; ++y) {
    for (int x = 0; x < 21; ++x) {
      const int distance = std::max(std::abs(x - 10), std::abs(y - 10));
      const float expected = alpha * edges.at(x, y) + (1.f - alpha) * 100.f * std::pow(gamma, static_cast<float>(distance));
      EXPECT_NEAR(spread.at(x, y), expected, 1e-3f) << "x=" << x << " y=" << y;
    }
  }
}

TEST(SpreadEdges, TwoPassResultMatchesBruteForce) {
  Rng rng(7);
  FloatImage edges(17, 13);
  for (float& v : edges.data) v = rng.uniform() < 0.15 ? static_cast<float>(rng.uniform(0.0, 255.0)) : 0.f;
  const float alpha = 1.f / 3.f, gamma = 0.8f;
  const FloatImage fast = spread_edges(edges, alpha, gamma);
  for (int y = 0; y < edges.height; ++y) {
    for (int x = 0; x < edges.width; ++x) {
      float best = 0.f;
      for (int v = 0; v < edges.height; ++v) {
        for (int u = 0; u < edges.width; ++u) {
          const int distance = std::max(std::abs(x - u), std::abs(y - v));
          best = std::max(best, edges.at(u, v) * std::pow(gamma, static_cast<float>(distance)));
        }
      }
      EXPECT_NEAR(fast.at(x, y), alpha * edges.at(x, y) + (1.f - alpha) * best, 1e-2f) << "x=" << x << " y=" << y;
    }
  }
}

TEST(SampleBilinear, InterpolatesBetweenFourPixels) {
  FloatImage img(3, 3, 0.f);
  img.at(0, 0) = 0.f;
  img.at(1, 0) = 10.f;
  img.at(0, 1) = 20.f;
  img.at(1, 1) = 30.f;
  EXPECT_FLOAT_EQ(sample_bilinear(img, 0.f, 0.f), 0.f);
  EXPECT_FLOAT_EQ(sample_bilinear(img, 1.f, 1.f), 30.f);
  EXPECT_FLOAT_EQ(sample_bilinear(img, 0.5f, 0.f), 5.f);
  EXPECT_FLOAT_EQ(sample_bilinear(img, 0.5f, 0.5f), 15.f);
  EXPECT_FLOAT_EQ(sample_bilinear(img, 0.25f, 0.75f), 0.25f * 10.f + 0.75f * 20.f);
}

TEST(SampleBilinear, LastRowAndColumnAreReadable) {
  FloatImage img(4, 3, 0.f);
  img.at(3, 2) = 8.f;
  img.at(3, 1) = 4.f;
  EXPECT_FLOAT_EQ(sample_bilinear(img, 3.f, 2.f), 8.f);
  EXPECT_FLOAT_EQ(sample_bilinear(img, 3.f, 1.5f), 6.f);
}

TEST(Sobel, RespondsOnlyAcrossTheEdge) {
  const FloatImage step = vertical_step(12, 9, 6);
  const FloatImage along_x = sobel_magnitude(step, true);
  const FloatImage along_y = sobel_magnitude(step, false);
  EXPECT_FLOAT_EQ(along_x.at(5, 4), 100.f);
  EXPECT_FLOAT_EQ(along_x.at(6, 4), 100.f);
  EXPECT_FLOAT_EQ(along_x.at(2, 4), 0.f);
  for (const float v : along_y.data) EXPECT_FLOAT_EQ(v, 0.f);
}

TEST(LogBrightness, KeepsEndpointsAndOrder) {
  FloatImage gray(4, 1);
  gray.data = {0.f, 10.f, 100.f, 255.f};
  const FloatImage out = log_brightness(gray);
  EXPECT_NEAR(out.data[0], 0.f, 1e-4f);
  EXPECT_NEAR(out.data[3], 255.f, 1e-3f);
  EXPECT_LT(out.data[0], out.data[1]);
  EXPECT_LT(out.data[1], out.data[2]);
  EXPECT_LT(out.data[2], out.data[3]);
}

TEST(LogBrightness, ShadowEdgeGainsOnASunlitEdgeOfTheSameContrast) {
  // The same 2:1 brightness ratio, once in shadow and once in sunlight.
  FloatImage gray(4, 1);
  gray.data = {20.f, 40.f, 100.f, 200.f};
  const FloatImage out = log_brightness(gray);
  const float raw_ratio = (40.f - 20.f) / (200.f - 100.f);
  const float log_ratio = (out.data[1] - out.data[0]) / (out.data[3] - out.data[2]);
  EXPECT_NEAR(raw_ratio, 0.2f, 1e-6f);
  EXPECT_GT(log_ratio, 0.7f);
}

TEST(SubtractSurroundings, AnEvenMapBecomesZeroUpToTheBorder) {
  FloatImage map(20, 12, 7.f);
  subtract_surroundings(map, 3);
  for (const float v : map.data) EXPECT_NEAR(v, 0.f, 1e-5f);
}

TEST(SubtractSurroundings, MatchesTheAverageWorkedOutPixelByPixel) {
  FloatImage map(23, 17);
  for (int y = 0; y < map.height; ++y) {
    for (int x = 0; x < map.width; ++x) map.at(x, y) = static_cast<float>((x * 37 + y * 101 + x * y * 13) % 97);
  }
  const FloatImage before = map;
  const int radius = 4;
  subtract_surroundings(map, radius);
  for (int y = 0; y < map.height; ++y) {
    for (int x = 0; x < map.width; ++x) {
      double total = 0.0;
      int count = 0;
      for (int v = std::max(0, y - radius); v <= std::min(map.height - 1, y + radius); ++v) {
        for (int u = std::max(0, x - radius); u <= std::min(map.width - 1, x + radius); ++u) {
          total += static_cast<double>(before.at(u, v));
          ++count;
        }
      }
      EXPECT_NEAR(static_cast<double>(map.at(x, y)), static_cast<double>(before.at(x, y)) - total / count, 1e-4) << x << ',' << y;
    }
  }
}

TEST(CameraEdgeMaps, SurroundingsAreLeftInUnlessAskedFor) {
  const RgbImage photo = synthetic_frame(synthetic_rig(), 1).image;
  const CameraEdgeMaps plain = camera_edge_maps(photo);
  EXPECT_FLOAT_EQ(plain.level, 0.f);

  ImageEdgeParams params;
  params.surroundings_px = 15;
  const CameraEdgeMaps left = camera_edge_maps(photo, params);
  EXPECT_GT(left.level, 0.f);
  auto mean = [](const FloatImage& map) {
    double total = 0.0;
    for (const float v : map.data) total += static_cast<double>(v);
    return total / static_cast<double>(map.data.size());
  };
  EXPECT_NEAR(0.5 * (mean(plain.vertical) + mean(plain.horizontal)), static_cast<double>(left.level), 1e-3);
  EXPECT_LT(std::abs(mean(left.vertical)), 0.1 * mean(plain.vertical)) << "what is left averages out to about nothing";
}

TEST(CameraEdgeMaps, PlainModeKeepsASingleMapAndDirectionalModeSplitsIt) {
  RgbImage rgb(16, 12);
  for (int y = 0; y < 12; ++y) {
    for (int x = 8; x < 16; ++x) std::fill_n(rgb.pixel(x, y), 3, static_cast<std::uint8_t>(200));
  }
  ImageEdgeParams params;
  params.directional = false;
  const CameraEdgeMaps plain = camera_edge_maps(rgb, params);
  EXPECT_FALSE(plain.vertical.empty());
  EXPECT_TRUE(plain.horizontal.empty());
  EXPECT_EQ(&plain.for_cross_steps(), &plain.for_ring_steps());

  params.directional = true;
  const CameraEdgeMaps split = camera_edge_maps(rgb, params);
  EXPECT_FALSE(split.horizontal.empty());
  EXPECT_NE(&split.for_cross_steps(), &split.for_ring_steps());
  // A vertical step has no top-to-bottom brightness change at all.
  EXPECT_GT(*std::max_element(split.vertical.data.begin(), split.vertical.data.end()), 100.f);
  EXPECT_FLOAT_EQ(*std::max_element(split.horizontal.data.begin(), split.horizontal.data.end()), 0.f);
}

TEST(EdgeMapPair, WideMapIsOptionalAndNeverBelowTheSharpOne) {
  RgbImage rgb(40, 30);
  for (int y = 10; y < 22; ++y) {
    for (int x = 14; x < 30; ++x) std::fill_n(rgb.pixel(x, y), 3, static_cast<std::uint8_t>(180));
  }
  ImageEdgeParams params;
  params.gamma = 0.7f;
  params.wide_gamma = 0.f;
  params.directional = false;
  const EdgeMapPair sharp_only = camera_edge_map_pair(rgb, params);
  EXPECT_TRUE(sharp_only.wide.vertical.empty());
  EXPECT_EQ(sharp_only.sharp.vertical.data, camera_edge_maps(rgb, params).vertical.data);

  params.wide_gamma = 0.98f;
  const EdgeMapPair both = camera_edge_map_pair(rgb, params);
  ASSERT_EQ(both.wide.vertical.data.size(), both.sharp.vertical.data.size());
  EXPECT_EQ(both.sharp.vertical.data, sharp_only.sharp.vertical.data) << "asking for a wide map must not change the sharp one";
  for (std::size_t i = 0; i < both.sharp.vertical.data.size(); ++i) {
    EXPECT_GE(both.wide.vertical.data[i], both.sharp.vertical.data[i]) << "pixel " << i;
  }
  // Ten pixels left of the box: almost nothing left of the sharp reward, most of the wide one.
  const float sharp_far = both.sharp.vertical.at(3, 15);
  const float wide_far = both.wide.vertical.at(3, 15);
  const float at_edge = both.sharp.vertical.at(13, 15);
  EXPECT_LT(sharp_far, 0.05f * at_edge);
  EXPECT_GT(wide_far, 0.5f * at_edge);
}

TEST(Png, WriteThenReadGivesTheSamePixels) {
  const cdm::testing::TempDir dir("png");
  RgbImage img(7, 5);
  for (std::size_t i = 0; i < img.data.size(); ++i) img.data[i] = static_cast<std::uint8_t>((i * 37) % 256);
  write_png(dir.file("a.png"), img);
  const RgbImage back = read_rgb(dir.file("a.png"));
  EXPECT_EQ(back.width, 7);
  EXPECT_EQ(back.height, 5);
  EXPECT_EQ(back.data, img.data);
}

TEST(Png, UnreadableFilesThrow) {
  const cdm::testing::TempDir dir("png_missing");
  EXPECT_THROW(read_rgb(dir.file("nothing-here.png")), std::runtime_error);
  EXPECT_THROW(write_png(dir.file("empty.png"), RgbImage{}), std::runtime_error);
}

TEST(ToGray, UsesLuminanceWeights) {
  RgbImage rgb(3, 1);
  const std::uint8_t colours[3][3] = {{255, 0, 0}, {0, 255, 0}, {0, 0, 255}};
  for (int x = 0; x < 3; ++x) std::copy_n(colours[x], 3, rgb.pixel(x, 0));
  const FloatImage gray = to_gray(rgb);
  EXPECT_NEAR(gray.at(0, 0), 0.299f * 255.f, 1e-3f);
  EXPECT_NEAR(gray.at(1, 0), 0.587f * 255.f, 1e-3f);
  EXPECT_NEAR(gray.at(2, 0), 0.114f * 255.f, 1e-3f);
}
