#pragma once

#include "config.hpp"
#include "media.hpp"

#include <cairo/cairo.h>
#include <string>
#include <vector>

enum class HitKind {
  None,
  Unlock,
  MediaPrev,
  MediaPlayPause,
  MediaNext,
  SessionAction,
};

struct HitTarget {
  HitKind kind = HitKind::None;
  int index = -1; // For SessionAction
  double x = 0.0;
  double y = 0.0;
  double w = 0.0;
  double h = 0.0;
  bool enabled = true;

  bool contains(double px, double py) const {
    return enabled && px >= x && px <= x + w && py >= y && py <= y + h;
  }
};

class CurtainRenderer {
public:
  CurtainRenderer();
  ~CurtainRenderer();

  // Register Noctalia's Tabler icon font with Fontconfig (once per process).
  static void initFonts();

  // Prepare (or reuse cached) full-res pre-composited wallpaper + tint + scrim for (physW x physH).
  void prepareWallpaper(const std::string& path, int physW, int physH, const NoctaliaConfig& cfg);

  // Render full frame onto `cr` (which has logical coordinates [0..logicalW, 0..logicalH],
  // already scaled by bufferScale/fractionalScale). Populates `targets` for hit testing.
  void render(
      cairo_t* cr,
      double logicalW,
      double logicalH,
      const std::string& outputName,
      const NoctaliaConfig& cfg,
      const MediaState& media,
      double timeSec,
      double hoverX,
      double hoverY,
      bool pointerDown,
      double fadeAlpha,
      std::vector<HitTarget>& targets
  );

private:
  cairo_surface_t* cachedBg_ = nullptr;
  std::string cachedBgPath_;
  int cachedBgW_ = 0;
  int cachedBgH_ = 0;
  double cachedBgBlur_ = -1.0;

  cairo_surface_t* cachedArt_ = nullptr;
  std::string cachedArtPath_;

  void ensureArtLoaded(const std::string& artPath, int targetPx);
};
