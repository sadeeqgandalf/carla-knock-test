#pragma once
// Minimal image types, PNG input/output, and the camera edge map.

#include <cstddef>
#include <cstdint>
#include <string>
#include <vector>

namespace cdm {

/// Single-channel float image, row-major.
struct FloatImage {
  int width = 0;
  int height = 0;
  std::vector<float> data;

  FloatImage() = default;
  FloatImage(int w, int h, float fill = 0.f)
      : width(w), height(h), data(static_cast<std::size_t>(w) * static_cast<std::size_t>(h), fill) {}

  float& at(int x, int y) { return data[static_cast<std::size_t>(y) * static_cast<std::size_t>(width) + static_cast<std::size_t>(x)]; }
  float at(int x, int y) const { return data[static_cast<std::size_t>(y) * static_cast<std::size_t>(width) + static_cast<std::size_t>(x)]; }
  bool empty() const { return data.empty(); }
};

/// 8-bit RGB image, row-major, three bytes per pixel.
struct RgbImage {
  int width = 0;
  int height = 0;
  std::vector<std::uint8_t> data;

  RgbImage() = default;
  RgbImage(int w, int h) : width(w), height(h), data(static_cast<std::size_t>(w) * static_cast<std::size_t>(h) * 3, 0) {}

  std::uint8_t* pixel(int x, int y) { return &data[(static_cast<std::size_t>(y) * static_cast<std::size_t>(width) + static_cast<std::size_t>(x)) * 3]; }
  const std::uint8_t* pixel(int x, int y) const { return &data[(static_cast<std::size_t>(y) * static_cast<std::size_t>(width) + static_cast<std::size_t>(x)) * 3]; }
  bool empty() const { return data.empty(); }
};

/// Read a PNG or JPEG as RGB. Throws std::runtime_error if the file cannot be decoded.
RgbImage read_rgb(const std::string& path);

/// Write an RGB image as PNG. Throws std::runtime_error on failure.
void write_png(const std::string& path, const RgbImage& image);

/// Luminance in 0..255 (Rec. 601 weights).
FloatImage to_gray(const RgbImage& rgb);

/// Edge strength per pixel: the largest absolute brightness difference to any of
/// its eight neighbours. Border pixels are zero.
FloatImage edge_strength(const FloatImage& gray);

/// Spread each edge outward so that a point landing near an edge still earns
/// part of the reward:
///
///   D(p) = alpha * E(p) + (1 - alpha) * max_q E(q) * gamma^chebyshev(p, q)
///
/// The reward halves log(0.5) / log(gamma) pixels from an edge: about 34 pixels
/// at gamma 0.98, about 3 at 0.8. This is the inverse distance transform from
/// Levinson and Thrun (RSS 2013), computed exactly with two raster passes.
FloatImage spread_edges(const FloatImage& edges, float alpha = 1.f / 3.f, float gamma = 0.98f);

/// Absolute Sobel response to brightness changing along x (`along_x` true,
/// which picks out vertical edges) or along y (horizontal edges), scaled so a
/// unit step between neighbouring columns or rows gives 1.
FloatImage sobel_magnitude(const FloatImage& gray, bool along_x);

/// Compress brightness so that equal ratios become equal differences:
/// 255 * log(1 + v / knee) / log(1 + 255 / knee). An outline in shadow then
/// counts about as much as the same outline in sunlight.
FloatImage log_brightness(const FloatImage& gray, float knee = 16.f);

/// Subtract from every pixel the average of the map within `radius` pixels of it (a square, cut
/// off at the border). What is left is how far an edge stands out from its surroundings.
void subtract_surroundings(FloatImage& map, int radius);

struct ImageEdgeParams {
  float alpha = 1.f / 3.f;

  /// Reach of the sharp map, the one the monitor reads. The reward halves
  /// about 3 pixels from an edge, so a point has to land on an edge to be paid
  /// for it. The paper's 0.98 (34 pixels) lets one strong edge, such as a
  /// skyline, attract every point within tens of pixels whether or not the
  /// lidar sees that edge; on one development drive that pulled the estimate
  /// several degrees away from a calibration that was correct.
  float gamma = 0.8f;

  /// Reach of an optional second, wide map for the two-step search in
  /// search.hpp. Zero, the default, leaves it out: on the development drives
  /// the two-step search did not beat a single search on the sharp map.
  float wide_gamma = 0.f;

  /// Keep vertical and horizontal image edges in separate maps, so a lidar
  /// outline is only rewarded by image edges of the matching direction. With
  /// the paper's wide reach this made no difference; with the sharp map it
  /// removed the last wrong readings on the development drives.
  bool directional = true;
  /// Take edges of log brightness instead of raw brightness.
  /// Off by default for the same reason.
  bool log_intensity = false;
  float log_knee = 16.f;

  /// Above zero: an edge only counts for how far it stands out from the average within this many
  /// pixels. The score is a sum over the points inside the picture, so without this it can be raised
  /// by turning the camera until more points fall inside, or until they lie on leaves, where there are
  /// edges everywhere. With it, busy texture earns a point nothing on average, and so does leaving the
  /// picture.
  int surroundings_px = 0;
};

/// The spread edge maps the alignment score samples.
struct CameraEdgeMaps {
  /// Edges where brightness changes left to right (upright outlines). Without
  /// direction matching this holds edges of every direction and `horizontal`
  /// is left empty.
  FloatImage vertical;
  /// Edges where brightness changes top to bottom. Empty means "use `vertical`".
  FloatImage horizontal;
  /// The surroundings were subtracted, so rewards go both ways and chance earns nothing on average.
  bool fair = false;
  /// The maps' average before that, or zero if it was not done. A score made of fair maps can be near zero,
  /// and this says how large it could have been. Fair and zero: the photo shows no edge at all.
  float level = 0.f;

  const FloatImage& for_ring_steps() const { return vertical; }
  const FloatImage& for_cross_steps() const { return horizontal.empty() ? vertical : horizontal; }
};

/// The sharp maps: spread with `params.gamma`.
CameraEdgeMaps camera_edge_maps(const RgbImage& rgb, const ImageEdgeParams& params = {});

/// Sharp and wide maps of the same image. `wide` is empty when wide_gamma is zero.
struct EdgeMapPair {
  CameraEdgeMaps sharp;
  CameraEdgeMaps wide;
};

EdgeMapPair camera_edge_map_pair(const RgbImage& rgb, const ImageEdgeParams& params = {});

/// Bilinear lookup. The caller guarantees 0 <= x <= width-1 and 0 <= y <= height-1.
inline float sample_bilinear(const FloatImage& img, float x, float y) {
  int x0 = static_cast<int>(x);
  int y0 = static_cast<int>(y);
  if (x0 >= img.width - 1) x0 = img.width - 2;
  if (y0 >= img.height - 1) y0 = img.height - 2;
  const float fx = x - static_cast<float>(x0);
  const float fy = y - static_cast<float>(y0);
  const float* row0 = &img.data[static_cast<std::size_t>(y0) * static_cast<std::size_t>(img.width) + static_cast<std::size_t>(x0)];
  const float* row1 = row0 + img.width;
  const float top = row0[0] + fx * (row0[1] - row0[0]);
  const float bottom = row1[0] + fx * (row1[1] - row1[0]);
  return top + fy * (bottom - top);
}

}  // namespace cdm
