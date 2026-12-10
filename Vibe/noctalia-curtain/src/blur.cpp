#include "blur.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <vector>

namespace nc_blur {

namespace {

// Exact IEC 61966-2-1 sRGB -> linear LUT for 8-bit channel values.
const std::array<float, 256>& srgbToLinearLut() {
  static const std::array<float, 256> lut = [] {
    std::array<float, 256> t{};
    for (int i = 0; i < 256; ++i) {
      double s = static_cast<double>(i) / 255.0;
      double lin = (s <= 0.04045) ? (s / 12.92) : std::pow((s + 0.055) / 1.055, 2.4);
      t[static_cast<size_t>(i)] = static_cast<float>(lin);
    }
    return t;
  }();
  return lut;
}

inline float linearToSrgb(float c) {
  c = std::clamp(c, 0.0f, 1.0f);
  if (c <= 0.0031308f) return c * 12.92f;
  return 1.055f * std::pow(c, 1.0f / 2.4f) - 0.055f;
}

// Peter Kovesi's optimal box radii for 4-pass separable Gaussian approximation.
std::array<int, 4> boxesForGauss(double sigma) {
  constexpr int n = 4;
  double wIdeal = std::sqrt((12.0 * sigma * sigma / n) + 1.0);
  int wl = static_cast<int>(std::floor(wIdeal));
  if (wl % 2 == 0) --wl;
  if (wl < 1) wl = 1;
  int wu = wl + 2;

  double mIdeal = (12.0 * sigma * sigma - n * wl * wl - 4 * n * wl - 3 * n) / (-4.0 * wl - 4.0);
  int m = static_cast<int>(std::lround(mIdeal));

  std::array<int, 4> radii{};
  for (int i = 0; i < n; ++i) {
    int width = (i < m) ? wl : wu;
    radii[static_cast<size_t>(i)] = std::max(0, (width - 1) / 2);
  }
  return radii;
}

// Horizontal box blur in float with double sliding-window accumulator (zero drift).
void boxBlurH(const float* src, float* dst, int w, int h, int r) {
  const double invDiam = 1.0 / static_cast<double>(2 * r + 1);
  for (int y = 0; y < h; ++y) {
    const float* rowSrc = src + static_cast<size_t>(y) * w;
    float* rowDst = dst + static_cast<size_t>(y) * w;

    double sum = 0.0;
    for (int i = -r; i <= r; ++i) {
      sum += static_cast<double>(rowSrc[std::clamp(i, 0, w - 1)]);
    }
    for (int x = 0; x < w; ++x) {
      rowDst[x] = static_cast<float>(sum * invDiam);
      int addX = std::min(x + r + 1, w - 1);
      int subX = std::max(x - r, 0);
      sum += static_cast<double>(rowSrc[addX]) - static_cast<double>(rowSrc[subX]);
    }
  }
}

// Cache-friendly row-major vertical box blur in float with double column accumulators.
void boxBlurV(const float* src, float* dst, int w, int h, int r, std::vector<double>& colSum) {
  const double invDiam = 1.0 / static_cast<double>(2 * r + 1);
  std::fill(colSum.begin(), colSum.end(), 0.0);

  for (int i = -r; i <= r; ++i) {
    const float* rowSrc = src + static_cast<size_t>(std::clamp(i, 0, h - 1)) * w;
    for (int x = 0; x < w; ++x) {
      colSum[static_cast<size_t>(x)] += static_cast<double>(rowSrc[x]);
    }
  }

  for (int y = 0; y < h; ++y) {
    float* rowDst = dst + static_cast<size_t>(y) * w;
    const float* rowAdd = src + static_cast<size_t>(std::min(y + r + 1, h - 1)) * w;
    const float* rowSub = src + static_cast<size_t>(std::max(y - r, 0)) * w;
    for (int x = 0; x < w; ++x) {
      rowDst[x] = static_cast<float>(colSum[static_cast<size_t>(x)] * invDiam);
      colSum[static_cast<size_t>(x)] += static_cast<double>(rowAdd[x]) - static_cast<double>(rowSub[x]);
    }
  }
}

void blurPlane(std::vector<float>& plane, std::vector<float>& tmp, std::vector<double>& colSum,
               int w, int h, const std::array<int, 4>& radii) {
  for (int r : radii) {
    if (r <= 0) continue;
    boxBlurH(plane.data(), tmp.data(), w, h, r);
    boxBlurV(tmp.data(), plane.data(), w, h, r, colSum);
  }
}

// Interleaved Gradient Noise (Jimenez 2014) remapped to Triangular PDF in [-1.0, +1.0].
inline float tpdfIgnDither(int x, int y) {
  float a = 0.06711056f * static_cast<float>(x) + 0.00583715f * static_cast<float>(y);
  float u = std::fmod(52.9829189f * (a - std::floor(a)), 1.0f);
  return (u < 0.5f) ? (std::sqrt(2.0f * u) - 1.0f) : (1.0f - std::sqrt(2.0f * (1.0f - u)));
}

inline uint32_t quantize8(float c, float dither) {
  int v = static_cast<int>(std::floor(c * 255.0f + 0.5f + dither));
  return static_cast<uint32_t>(std::clamp(v, 0, 255));
}

} // namespace

void processBlurredBackground(
    cairo_surface_t* surface,
    double sigma,
    const Rgba& tint,
    const ScrimConfig& scrim
) {
  if (!surface) return;
  cairo_surface_flush(surface);

  const int w = cairo_image_surface_get_width(surface);
  const int h = cairo_image_surface_get_height(surface);
  const int stride = cairo_image_surface_get_stride(surface);
  if (w <= 0 || h <= 0 || stride < w * 4) return;

  auto* baseBytes = cairo_image_surface_get_data(surface);
  if (!baseBytes) return;

  const size_t n = static_cast<size_t>(w) * static_cast<size_t>(h);
  const auto& lut = srgbToLinearLut();

  std::vector<float> planeR(n);
  std::vector<float> planeG(n);
  std::vector<float> planeB(n);

  // 1. Unpack ARGB32 -> linear-light float planes
  for (int y = 0; y < h; ++y) {
    const auto* row = reinterpret_cast<const uint32_t*>(baseBytes + static_cast<size_t>(y) * stride);
    size_t rowOff = static_cast<size_t>(y) * w;
    for (int x = 0; x < w; ++x) {
      uint32_t p = row[x];
      planeR[rowOff + x] = lut[(p >> 16) & 0xFF];
      planeG[rowOff + x] = lut[(p >> 8) & 0xFF];
      planeB[rowOff + x] = lut[p & 0xFF];
    }
  }

  // 2. 4-pass full-resolution floating-point Gaussian blur in linear light
  if (sigma > 0.25) {
    const auto radii = boxesForGauss(sigma);
    std::vector<float> tmp(n);
    std::vector<double> colSum(static_cast<size_t>(w));
    blurPlane(planeR, tmp, colSum, w, h, radii);
    blurPlane(planeG, tmp, colSum, w, h, radii);
    blurPlane(planeB, tmp, colSum, w, h, radii);
  }

  // 3. Linear -> sRGB float, composite tint + scrim in float, then TPDF-dithered 8-bit quantization
  const bool applyTint = tint.a > 1e-6;
  const float ta = static_cast<float>(std::clamp(tint.a, 0.0, 1.0));
  const float invTa = 1.0f - ta;
  const float tr = static_cast<float>(tint.r) * ta;
  const float tg = static_cast<float>(tint.g) * ta;
  const float tb = static_cast<float>(tint.b) * ta;

  const double scrimLenSq = scrim.x1 * scrim.x1 + scrim.y1 * scrim.y1;
  const bool applyScrim = (scrimLenSq > 1e-6) && (scrim.alpha0 > 1e-6 || scrim.alphaMid > 1e-6);
  const double invScrimLenSq = applyScrim ? (1.0 / scrimLenSq) : 0.0;
  const float midPos = static_cast<float>(std::clamp(scrim.midPos, 1e-4, 1.0 - 1e-4));
  const float invMidPos = 1.0f / midPos;
  const float invTailSpan = 1.0f / (1.0f - midPos);
  const float alpha0 = static_cast<float>(std::clamp(scrim.alpha0, 0.0, 1.0));
  const float alphaMid = static_cast<float>(std::clamp(scrim.alphaMid, 0.0, 1.0));

  for (int y = 0; y < h; ++y) {
    auto* row = reinterpret_cast<uint32_t*>(baseBytes + static_cast<size_t>(y) * stride);
    size_t rowOff = static_cast<size_t>(y) * w;
    const double yTerm = (static_cast<double>(y) + 0.5) * scrim.y1;

    for (int x = 0; x < w; ++x) {
      float r = linearToSrgb(planeR[rowOff + x]);
      float g = linearToSrgb(planeG[rowOff + x]);
      float b = linearToSrgb(planeB[rowOff + x]);

      if (applyTint) {
        r = r * invTa + tr;
        g = g * invTa + tg;
        b = b * invTa + tb;
      }

      if (applyScrim) {
        float t = static_cast<float>(((static_cast<double>(x) + 0.5) * scrim.x1 + yTerm) * invScrimLenSq);
        t = std::clamp(t, 0.0f, 1.0f);
        float sa = (t <= midPos)
                       ? (alpha0 + (alphaMid - alpha0) * (t * invMidPos))
                       : (alphaMid * (1.0f - (t - midPos) * invTailSpan));
        float keep = 1.0f - sa;
        r *= keep;
        g *= keep;
        b *= keep;
      }

      float dither = tpdfIgnDither(x, y);
      row[x] = 0xFF000000u | (quantize8(r, dither) << 16) | (quantize8(g, dither) << 8) | quantize8(b, dither);
    }
  }

  cairo_surface_mark_dirty(surface);
}

void blurSurface(cairo_surface_t* surface, double sigma) {
  processBlurredBackground(surface, sigma, Rgba{}, ScrimConfig{0.0, 0.0, 0.0, 0.0, 0.5});
}

} // namespace nc_blur
