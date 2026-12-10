#pragma once

#include <cairo/cairo.h>

namespace nc_blur {

struct Rgba {
  double r = 0.0;
  double g = 0.0;
  double b = 0.0;
  double a = 0.0;
};

struct ScrimConfig {
  double x1 = 0.0;      // Linear gradient endpoint X in pixels (start is 0, 0)
  double y1 = 0.0;      // Linear gradient endpoint Y in pixels
  double alpha0 = 0.34; // Alpha at stop 0.0
  double alphaMid = 0.10;
  double midPos = 0.60; // Stop position in (0, 1)
};

// High-precision linear-light floating-point 4-pass Gaussian blur (Kovesi) +
// tint + top-left scrim + triangular-PDF Interleaved Gradient Noise dithering
// on a full-resolution opaque Cairo ARGB32 surface.
// `sigma` is Gaussian standard deviation in pixels (<= 0 skips blur, still applies tint/scrim/dither).
void processBlurredBackground(
    cairo_surface_t* surface,
    double sigma,
    const Rgba& tint,
    const ScrimConfig& scrim
);

// High-precision floating-point Gaussian blur + TPDF dither on an ARGB32 surface.
void blurSurface(cairo_surface_t* surface, double sigma);

} // namespace nc_blur
