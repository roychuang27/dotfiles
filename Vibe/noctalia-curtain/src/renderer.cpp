#include "renderer.hpp"
#include "blur.hpp"

#include <fontconfig/fontconfig.h>
#include <gdk-pixbuf/gdk-pixbuf.h>
#include <pango/pangocairo.h>

#include <algorithm>
#include <cmath>
#include <ctime>
#include <filesystem>
#include <iomanip>
#include <sstream>
#include <unordered_map>

namespace {

// Exact Style constants matching Noctalia (lib/ui/style.h)
constexpr double kSpaceXs = 4.0;
constexpr double kSpaceSm = 8.0;
constexpr double kSpaceMd = 12.0;
constexpr double kSpaceLg = 16.0;

constexpr double kBorderWidth = 1.0;

constexpr double kFontCaption = 13.5;
constexpr double kFontBody = 15.0;
constexpr double kMediaArtSize = 76.0;
constexpr double kWeatherGlyphSize = 34.0;
constexpr double kForecastGlyphSize = 14.0;

// Whole-screen brightness breathing tuning constants
constexpr double kBreathCycleSec = 12.0;       // Full inhale/exhale cycle duration in seconds
constexpr double kBreathMinBrightness = 0.70; // Lowest brightness at exhale (0.0 = black, 1.0 = full)

std::string formatDurationUs(int64_t us) {
  int64_t totalSec = std::max<int64_t>(0, us / 1000000);
  int64_t hrs = totalSec / 3600;
  int64_t mins = (totalSec % 3600) / 60;
  int64_t secs = totalSec % 60;
  std::ostringstream oss;
  if (hrs > 0) {
    oss << hrs << ':' << std::setw(2) << std::setfill('0') << mins << ':' << std::setw(2) << std::setfill('0') << secs;
  } else {
    oss << mins << ':' << std::setw(2) << std::setfill('0') << secs;
  }
  return oss.str();
}

// Codepoints from /usr/share/noctalia/assets/fonts/tabler.json
std::string utf8FromCodepoint(uint32_t cp) {
  std::string out;
  if (cp <= 0x7F) {
    out.push_back(static_cast<char>(cp));
  } else if (cp <= 0x7FF) {
    out.push_back(static_cast<char>(0xC0 | ((cp >> 6) & 0x1F)));
    out.push_back(static_cast<char>(0x80 | (cp & 0x3F)));
  } else if (cp <= 0xFFFF) {
    out.push_back(static_cast<char>(0xE0 | ((cp >> 12) & 0x0F)));
    out.push_back(static_cast<char>(0x80 | ((cp >> 6) & 0x3F)));
    out.push_back(static_cast<char>(0x80 | (cp & 0x3F)));
  } else {
    out.push_back(static_cast<char>(0xF0 | ((cp >> 18) & 0x07)));
    out.push_back(static_cast<char>(0x80 | ((cp >> 12) & 0x3F)));
    out.push_back(static_cast<char>(0x80 | ((cp >> 6) & 0x3F)));
    out.push_back(static_cast<char>(0x80 | (cp & 0x3F)));
  }
  return out;
}

std::string tablerGlyph(const std::string& name) {
  static const std::unordered_map<std::string, uint32_t> kMap = {
      {"power", 0xEB0D},
      {"refresh", 0xEB13},
      {"moon", 0xEAF8},
      {"logout", 0xEBA8},
      {"lock-open", 0xEAE1},
      {"check", 0xEA5E},
      {"disc", 0xEA90},
      {"player-skip-back", 0xED48},
      {"player-play", 0xED46},
      {"player-pause", 0xED45},
      {"player-skip-forward", 0xED49},
      {"sun", 0xEB30},
      {"sun-high", 0xF236},
      {"moon-stars", 0xECE7},
      {"cloud", 0xEA76},
      {"cloud-fog", 0xECD9},
      {"cloud-rain", 0xEA72},
      {"cloud-snow", 0xEA73},
      {"cloud-storm", 0xEA74},
      {"mist", 0xEC30},
      {"snowflake", 0xEC0B},
      {"bolt", 0xEA38},
      {"terminal-2", 0xEB38},
  };
  auto it = kMap.find(name);
  if (it != kMap.end()) return utf8FromCodepoint(it->second);
  return utf8FromCodepoint(0xEA76);
}

std::string weatherGlyphName(int wmo, bool isDay) {
  if (wmo == 0 || wmo == 1) return isDay ? "sun" : "moon-stars";
  if (wmo == 2 || wmo == 3) return "cloud";
  if (wmo == 45 || wmo == 48) return "cloud-fog";
  if ((wmo >= 51 && wmo <= 67) || (wmo >= 80 && wmo <= 82)) return "cloud-rain";
  if ((wmo >= 71 && wmo <= 77) || wmo == 85 || wmo == 86) return "cloud-snow";
  if (wmo >= 95) return "cloud-storm";
  return "cloud";
}

void setSourceColor(cairo_t* cr, const Color& c, double alphaMul = 1.0) {
  cairo_set_source_rgba(cr, c.r, c.g, c.b, c.a * alphaMul);
}

Color mixColor(const Color& a, const Color& b, double t) {
  return Color{
      a.r + (b.r - a.r) * t,
      a.g + (b.g - a.g) * t,
      a.b + (b.b - a.b) * t,
      a.a + (b.a - a.a) * t,
  };
}

void roundedRectPath(cairo_t* cr, double x, double y, double w, double h, double r) {
  r = std::min({r, w * 0.5, h * 0.5});
  if (r <= 0.0) {
    cairo_rectangle(cr, x, y, w, h);
    return;
  }
  constexpr double kPi = 3.14159265358979323846;
  cairo_new_sub_path(cr);
  cairo_arc(cr, x + w - r, y + r, r, -kPi * 0.5, 0.0);
  cairo_arc(cr, x + w - r, y + h - r, r, 0.0, kPi * 0.5);
  cairo_arc(cr, x + r, y + h - r, r, kPi * 0.5, kPi);
  cairo_arc(cr, x + r, y + r, r, kPi, kPi * 1.5);
  cairo_close_path(cr);
}

PangoLayout* makeLayoutWeight(
    cairo_t* cr,
    const std::string& text,
    const std::string& fontFamily,
    double sizePx,
    PangoWeight weight,
    int maxWidthPx = -1,
    PangoAlignment align = PANGO_ALIGN_LEFT
) {
  PangoLayout* layout = pango_cairo_create_layout(cr);
  PangoFontDescription* desc = pango_font_description_new();
  pango_font_description_set_family(desc, fontFamily.c_str());
  pango_font_description_set_absolute_size(desc, sizePx * PANGO_SCALE);
  pango_font_description_set_weight(desc, weight);
  pango_layout_set_font_description(layout, desc);
  pango_font_description_free(desc);

  pango_layout_set_text(layout, text.c_str(), -1);
  pango_layout_set_alignment(layout, align);
  if (maxWidthPx > 0) {
    pango_layout_set_width(layout, maxWidthPx * PANGO_SCALE);
    pango_layout_set_ellipsize(layout, PANGO_ELLIPSIZE_END);
  }
  return layout;
}

PangoLayout* makeLayout(
    cairo_t* cr,
    const std::string& text,
    const std::string& fontFamily,
    double sizePx,
    bool bold,
    int maxWidthPx = -1,
    PangoAlignment align = PANGO_ALIGN_LEFT
) {
  return makeLayoutWeight(
      cr, text, fontFamily, sizePx, bold ? PANGO_WEIGHT_BOLD : PANGO_WEIGHT_NORMAL, maxWidthPx, align
  );
}

void drawTextWeight(
    cairo_t* cr,
    const std::string& text,
    const std::string& fontFamily,
    double sizePx,
    PangoWeight weight,
    const Color& color,
    double alpha,
    double x,
    double y,
    double maxW = -1.0,
    PangoAlignment align = PANGO_ALIGN_LEFT,
    double* outW = nullptr,
    double* outH = nullptr
) {
  PangoLayout* layout = makeLayoutWeight(cr, text, fontFamily, sizePx, weight, static_cast<int>(maxW), align);
  int pw = 0, ph = 0;
  pango_layout_get_pixel_size(layout, &pw, &ph);
  if (outW) *outW = pw;
  if (outH) *outH = ph;

  setSourceColor(cr, color, alpha);
  cairo_move_to(cr, x, y);
  pango_cairo_show_layout(cr, layout);
  g_object_unref(layout);
}

void measureTextWeight(
    cairo_t* cr,
    const std::string& text,
    const std::string& fontFamily,
    double sizePx,
    PangoWeight weight,
    double& outW,
    double& outH
) {
  PangoLayout* layout = makeLayoutWeight(cr, text, fontFamily, sizePx, weight, -1, PANGO_ALIGN_LEFT);
  int pw = 0, ph = 0;
  pango_layout_get_pixel_size(layout, &pw, &ph);
  outW = pw;
  outH = ph;
  g_object_unref(layout);
}

void drawText(
    cairo_t* cr,
    const std::string& text,
    const std::string& fontFamily,
    double sizePx,
    bool bold,
    const Color& color,
    double alpha,
    double x,
    double y,
    double maxW = -1.0,
    PangoAlignment align = PANGO_ALIGN_LEFT,
    double* outW = nullptr,
    double* outH = nullptr
) {
  PangoLayout* layout = makeLayout(cr, text, fontFamily, sizePx, bold, static_cast<int>(maxW), align);
  int pw = 0, ph = 0;
  pango_layout_get_pixel_size(layout, &pw, &ph);
  if (outW) *outW = pw;
  if (outH) *outH = ph;

  setSourceColor(cr, color, alpha);
  cairo_move_to(cr, x, y);
  pango_cairo_show_layout(cr, layout);
  g_object_unref(layout);
}

void measureText(
    cairo_t* cr,
    const std::string& text,
    const std::string& fontFamily,
    double sizePx,
    bool bold,
    double& outW,
    double& outH
) {
  PangoLayout* layout = makeLayout(cr, text, fontFamily, sizePx, bold, -1, PANGO_ALIGN_LEFT);
  int pw = 0, ph = 0;
  pango_layout_get_pixel_size(layout, &pw, &ph);
  outW = pw;
  outH = ph;
  g_object_unref(layout);
}

void drawGlyphCentered(
    cairo_t* cr,
    const std::string& glyphName,
    double sizePx,
    const Color& color,
    double alpha,
    double cx,
    double cy
) {
  std::string utf8 = tablerGlyph(glyphName);
  PangoLayout* layout = makeLayout(cr, utf8, "noctalia-tabler-icons", sizePx, false);
  int pw = 0, ph = 0;
  pango_layout_get_pixel_size(layout, &pw, &ph);
  setSourceColor(cr, color, alpha);
  cairo_move_to(cr, std::round(cx - pw * 0.5), std::round(cy - ph * 0.5));
  pango_cairo_show_layout(cr, layout);
  g_object_unref(layout);
}

cairo_surface_t* pixbufToCairoSurface(GdkPixbuf* pb) {
  int w = gdk_pixbuf_get_width(pb);
  int h = gdk_pixbuf_get_height(pb);
  int nch = gdk_pixbuf_get_n_channels(pb);
  int rowstride = gdk_pixbuf_get_rowstride(pb);
  const guchar* pixels = gdk_pixbuf_get_pixels(pb);

  cairo_surface_t* surf = cairo_image_surface_create(CAIRO_FORMAT_ARGB32, w, h);
  cairo_surface_flush(surf);
  auto* dst = reinterpret_cast<uint32_t*>(cairo_image_surface_get_data(surf));
  int dstStride = cairo_image_surface_get_stride(surf) / 4;

  for (int y = 0; y < h; ++y) {
    const guchar* s = pixels + y * rowstride;
    uint32_t* d = dst + y * dstStride;
    for (int x = 0; x < w; ++x) {
      uint8_t r = s[x * nch + 0];
      uint8_t g = s[x * nch + 1];
      uint8_t b = s[x * nch + 2];
      uint8_t a = (nch >= 4) ? s[x * nch + 3] : 255;
      if (a < 255) {
        r = static_cast<uint8_t>((r * a) / 255);
        g = static_cast<uint8_t>((g * a) / 255);
        b = static_cast<uint8_t>((b * a) / 255);
      }
      d[x] = (static_cast<uint32_t>(a) << 24) | (static_cast<uint32_t>(r) << 16) |
             (static_cast<uint32_t>(g) << 8) | static_cast<uint32_t>(b);
    }
  }
  cairo_surface_mark_dirty(surf);
  return surf;
}

} // namespace

CurtainRenderer::CurtainRenderer() = default;

CurtainRenderer::~CurtainRenderer() {
  if (cachedBg_) cairo_surface_destroy(cachedBg_);
  if (cachedArt_) cairo_surface_destroy(cachedArt_);
}

void CurtainRenderer::initFonts() {
  static bool done = false;
  if (done) return;
  done = true;

  const char* fontPath = "/usr/share/noctalia/assets/fonts/noctalia-tabler.ttf";
  if (std::filesystem::exists(fontPath)) {
    FcConfigAppFontAddFile(nullptr, reinterpret_cast<const FcChar8*>(fontPath));
  }
}

void CurtainRenderer::prepareWallpaper(const std::string& path, int physW, int physH, const NoctaliaConfig& cfg) {
  if (physW <= 0 || physH <= 0) return;
  const double blurIntensity = cfg.blurIntensity;
  if (cachedBg_ && cachedBgPath_ == path && cachedBgW_ == physW && cachedBgH_ == physH &&
      std::abs(cachedBgBlur_ - blurIntensity) < 1e-3) {
    return;
  }

  if (cachedBg_) {
    cairo_surface_destroy(cachedBg_);
    cachedBg_ = nullptr;
  }
  cachedBgPath_ = path;
  cachedBgW_ = physW;
  cachedBgH_ = physH;
  cachedBgBlur_ = blurIntensity;

  // Build final full-res pre-composited background (wallpaper + linear-light float Gaussian blur
  // + tint + top-left scrim + TPDF dither) once so per-frame rendering is a single fast memcpy
  // with zero banding or upscaling artifacts.
  cairo_surface_t* full = nullptr;
  if (!path.empty() && std::filesystem::exists(path)) {
    GError* err = nullptr;
    GdkPixbuf* pb = gdk_pixbuf_new_from_file(path.c_str(), &err);
    if (err) {
      g_error_free(err);
      err = nullptr;
    }
    if (pb) {
      const int srcW = gdk_pixbuf_get_width(pb);
      const int srcH = gdk_pixbuf_get_height(pb);
      const double scale = std::max(static_cast<double>(physW) / srcW, static_cast<double>(physH) / srcH);
      const int scaledW = std::max(physW, static_cast<int>(std::ceil(srcW * scale)));
      const int scaledH = std::max(physH, static_cast<int>(std::ceil(srcH * scale)));

      GdkPixbuf* scaled = gdk_pixbuf_scale_simple(pb, scaledW, scaledH, GDK_INTERP_BILINEAR);
      g_object_unref(pb);
      if (scaled) {
        const int cropX = (scaledW - physW) / 2;
        const int cropY = (scaledH - physH) / 2;
        GdkPixbuf* cropped = gdk_pixbuf_new_subpixbuf(scaled, cropX, cropY, physW, physH);
        full = pixbufToCairoSurface(cropped);
        g_object_unref(cropped);
        g_object_unref(scaled);
      }
    }
  }

  if (!full) {
    full = cairo_image_surface_create(CAIRO_FORMAT_ARGB32, physW, physH);
    cairo_t* bcr = cairo_create(full);
    setSourceColor(bcr, cfg.palette.surface, 1.0);
    cairo_rectangle(bcr, 0, 0, physW, physH);
    cairo_fill(bcr);
    cairo_destroy(bcr);
  }

  const double sigma = (blurIntensity > 0.01) ? (blurIntensity * 66.0) : 0.0;
  nc_blur::Rgba tint{};
  if (cfg.tintIntensity > 0.0) {
    Color c = cfg.resolveRoleColor(cfg.tintColor, cfg.tintIntensity);
    tint = nc_blur::Rgba{c.r, c.g, c.b, c.a};
  }
  nc_blur::ScrimConfig scrim{physW * 0.48, physH * 0.42, 0.34, 0.10, 0.60};
  nc_blur::processBlurredBackground(full, sigma, tint, scrim);

  cachedBg_ = full;
}

void CurtainRenderer::ensureArtLoaded(const std::string& artPath, int targetPx) {
  if (artPath == cachedArtPath_) return;
  if (cachedArt_) {
    cairo_surface_destroy(cachedArt_);
    cachedArt_ = nullptr;
  }
  cachedArtPath_ = artPath;
  if (artPath.empty() || !std::filesystem::exists(artPath)) return;

  GError* err = nullptr;
  GdkPixbuf* pb = gdk_pixbuf_new_from_file(artPath.c_str(), &err);
  if (err) {
    g_error_free(err);
    err = nullptr;
  }
  if (!pb) return;

  int sw = gdk_pixbuf_get_width(pb);
  int sh = gdk_pixbuf_get_height(pb);
  int side = std::min(sw, sh);
  GdkPixbuf* sq = gdk_pixbuf_new_subpixbuf(pb, (sw - side) / 2, (sh - side) / 2, side, side);
  GdkPixbuf* scaled = gdk_pixbuf_scale_simple(sq, targetPx, targetPx, GDK_INTERP_BILINEAR);
  g_object_unref(sq);
  g_object_unref(pb);
  if (!scaled) return;

  cachedArt_ = pixbufToCairoSurface(scaled);
  g_object_unref(scaled);
}

void CurtainRenderer::render(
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
) {
  targets.clear();
  fadeAlpha = std::clamp(fadeAlpha, 0.0, 1.0);

  // Smooth whole-screen brightness breathing cycle (starts at 100%, dips to kBreathMinBrightness)
  constexpr double kTwoPi = 6.28318530717958647692;
  const double rawBreath = 0.5 + 0.5 * std::cos(timeSec * kTwoPi / kBreathCycleSec);
  const double breath = rawBreath * rawBreath * (3.0 - 2.0 * rawBreath);

  if (fadeAlpha <= 0.001) {
    cairo_save(cr);
    cairo_set_operator(cr, CAIRO_OPERATOR_SOURCE);
    cairo_set_source_rgba(cr, 0.0, 0.0, 0.0, 0.0);
    cairo_paint(cr);
    cairo_restore(cr);
    return;
  }

  // 1 & 2. Pre-composited full-res background (wallpaper + tint + top-left scrim)
  // Blit at 1:1 physical pixels with CAIRO_OPERATOR_SOURCE for a single fast memcpy.
  if (cachedBg_) {
    cairo_save(cr);
    cairo_identity_matrix(cr);
    if (fadeAlpha >= 0.999) {
      cairo_set_operator(cr, CAIRO_OPERATOR_SOURCE);
      cairo_set_source_surface(cr, cachedBg_, 0.0, 0.0);
      cairo_paint(cr);
    } else {
      cairo_set_operator(cr, CAIRO_OPERATOR_SOURCE);
      cairo_set_source_rgba(cr, 0.0, 0.0, 0.0, 0.0);
      cairo_paint(cr);
      cairo_set_operator(cr, CAIRO_OPERATOR_OVER);
      cairo_set_source_surface(cr, cachedBg_, 0.0, 0.0);
      cairo_paint_with_alpha(cr, fadeAlpha);
    }
    cairo_restore(cr);
  } else {
    cairo_save(cr);
    cairo_set_operator(cr, CAIRO_OPERATOR_SOURCE);
    setSourceColor(cr, cfg.palette.surface, fadeAlpha);
    cairo_paint(cr);
    cairo_restore(cr);
  }

  const bool wideLayout = (logicalW >= 1080.0);
  const double edgePadX = 56.0;
  const double edgePadBottom = 48.0;
  const std::string silentFont = "Red Hat Display";

  // 3. Top-Left Clock & Date (Red Hat Display Heavy/SemiBold)
  if (cfg.showClock) {
    std::time_t now = std::time(nullptr);
    std::tm tm{};
    localtime_r(&now, &tm);
    char timeBuf[32];
    char dateBuf[96];
    std::strftime(timeBuf, sizeof(timeBuf), "%H:%M", &tm);
    std::strftime(dateBuf, sizeof(dateBuf), "%A, %B %d, %Y", &tm);

    const double clockPx = std::clamp(logicalH * 0.105, 76.0, 118.0);
    const double datePx = std::clamp(clockPx * 0.20, 16.0, 23.0);
    const double dateOffset = -std::round(clockPx * 0.12);

    double tw = 0, th = 0, dw = 0, dh = 0;
    measureTextWeight(cr, timeBuf, silentFont, clockPx, PANGO_WEIGHT_HEAVY, tw, th);
    measureTextWeight(cr, dateBuf, silentFont, datePx, PANGO_WEIGHT_SEMIBOLD, dw, dh);

    const double blockW = std::max(tw, dw);
    const double blockX = wideLayout ? edgePadX : std::round((logicalW - blockW) * 0.5);
    const double blockY = std::max(44.0, std::round(logicalH * 0.075));

    const double timeX = wideLayout ? blockX : (blockX + (blockW - tw) * 0.5);
    const double dateX = wideLayout ? blockX : (blockX + (blockW - dw) * 0.5);
    const double dateY = blockY + th + dateOffset;

    // Soft atmospheric shadow + steady crisp typography
    drawTextWeight(cr, timeBuf, silentFont, clockPx, PANGO_WEIGHT_HEAVY,
                   Color{0, 0, 0, 0.34}, fadeAlpha, timeX, blockY + 3.0);
    drawTextWeight(cr, timeBuf, silentFont, clockPx, PANGO_WEIGHT_HEAVY,
                   Color{1, 1, 1, 0.96}, fadeAlpha, timeX, blockY);

    drawTextWeight(cr, dateBuf, silentFont, datePx, PANGO_WEIGHT_SEMIBOLD,
                   Color{0, 0, 0, 0.30}, fadeAlpha, dateX, dateY + 2.0);
    drawTextWeight(cr, dateBuf, silentFont, datePx, PANGO_WEIGHT_SEMIBOLD,
                   Color{1, 1, 1, 0.88}, fadeAlpha, dateX, dateY);
  }

  // 4. Resolve bottom full-width card geometry & visibility
  const LoginBoxConfig lb = cfg.loginBoxForOutput(outputName);
  const bool regular = !lb.compact;

  const bool showMedia = regular && lb.showMedia;
  const bool showWeather = regular && lb.showWeather && cfg.weather.valid;
  const bool showSessionRow = regular && lb.showSessionButtons && !cfg.sessionActions.empty();

  const double cardPadX = 28.0;
  const double cardPadY = 24.0;
  const double topRowH = 78.0;
  const double midGap = 16.0;
  const double bottomRowH = 54.0;
  const double compactUnlockH = 42.0;

  const double sideMargin = wideLayout ? edgePadX : kSpaceLg;
  double panelW = std::max(240.0, logicalW - 2.0 * sideMargin);
  double panelH = regular
                      ? (2.0 * cardPadY + topRowH + midGap + bottomRowH)
                      : (2.0 * cardPadY + compactUnlockH);

  double panelX = sideMargin;
  double panelY = std::max(kSpaceLg, std::round(logicalH - panelH - edgePadBottom));

  panelX = std::clamp(panelX, kSpaceLg, std::max(kSpaceLg, logicalW - panelW - kSpaceLg));
  panelY = std::clamp(panelY, kSpaceLg, std::max(kSpaceLg, logicalH - panelH - kSpaceLg));

  // 5. Optional custom hint (only shown if explicitly passed via --hint)
  if (lb.showUnlockHint && !cfg.customHint.empty()) {
    double tw = 0, th = 0;
    const double msgPx = 16.0;
    measureTextWeight(cr, cfg.customHint, silentFont, msgPx, PANGO_WEIGHT_NORMAL, tw, th);

    double hintX = wideLayout ? edgePadX : std::round((logicalW - tw) * 0.5);
    double hintY = std::max(kSpaceLg, panelY - th - 16.0);

    drawTextWeight(cr, cfg.customHint, silentFont, msgPx, PANGO_WEIGHT_NORMAL,
                   Color{0, 0, 0, 0.32}, fadeAlpha, hintX, hintY + 1.5);
    drawTextWeight(cr, cfg.customHint, silentFont, msgPx, PANGO_WEIGHT_NORMAL,
                   Color{1, 1, 1, 0.86}, fadeAlpha, hintX, hintY);
  }

  // 6. Bottom-Right Frosted Glass Card
  //    Layout (regular):
  //    +-----------------------------+-------------------+
  //    | Media (art + title/artist)  | Weather           |
  //    |                             |                   |
  //    | Play Bar (progress + ctrls) | btns (unlock/sys) |
  //    +-----------------------------+-------------------+
  const double glassOpacity = std::min(lb.backgroundOpacity, 0.76);
  const double glassRadius = std::max(lb.backgroundRadius, 18.0);
  Color panelFill = cfg.resolveRoleColor(lb.backgroundColor, glassOpacity);
  Color panelBorder = cfg.palette.outlineVariant.withAlpha(0.38);

  roundedRectPath(cr, panelX, panelY, panelW, panelH, glassRadius);
  setSourceColor(cr, panelFill, fadeAlpha);
  cairo_fill_preserve(cr);
  setSourceColor(cr, panelBorder, fadeAlpha);
  cairo_set_line_width(cr, kBorderWidth);
  cairo_stroke(cr);

  // Subtle static translucent inner sheen
  roundedRectPath(cr, panelX + 1.0, panelY + 1.0, panelW - 2.0, panelH - 2.0, std::max(0.0, glassRadius - 1.0));
  cairo_set_source_rgba(cr, 1.0, 1.0, 1.0, 0.05 * fadeAlpha);
  cairo_set_line_width(cr, 1.0);
  cairo_stroke(cr);

  const double contentX = panelX + cardPadX;
  const double contentY = panelY + cardPadY;
  const double contentW = panelW - 2.0 * cardPadX;
  const double contentH = panelH - 2.0 * cardPadY;

  if (!regular) {
    // Compact mode: Unlock button only
    HitTarget unlockHt{HitKind::Unlock, -1, contentX, contentY, contentW, compactUnlockH, true};
    targets.push_back(unlockHt);
    bool hovered = unlockHt.contains(hoverX, hoverY);

    Color btnBg = hovered
                      ? (pointerDown ? mixColor(cfg.palette.primary, cfg.palette.surface, 0.16)
                                     : mixColor(cfg.palette.primary, cfg.palette.onSurface, 0.12))
                      : cfg.palette.primary.withAlpha(0.92);
    Color btnFg = cfg.palette.onPrimary;

    roundedRectPath(cr, contentX, contentY, contentW, compactUnlockH, 10.0);
    setSourceColor(cr, btnBg, fadeAlpha);
    cairo_fill(cr);

    std::string label = "Unlock";
    double lw = 0, lh = 0;
    measureTextWeight(cr, label, silentFont, kFontBody, PANGO_WEIGHT_SEMIBOLD, lw, lh);
    const double iconW = 16.0;
    const double totalW = iconW + kSpaceSm + lw;
    const double startX = contentX + (contentW - totalW) * 0.5;
    const double midY = contentY + compactUnlockH * 0.5;

    drawGlyphCentered(cr, "lock-open", 16.0, btnFg, fadeAlpha, startX + iconW * 0.5, midY);
    drawTextWeight(cr, label, silentFont, kFontBody, PANGO_WEIGHT_SEMIBOLD, btnFg, fadeAlpha,
                   startX + iconW + kSpaceSm, midY - lh * 0.5);
  } else {
    const double colGap = 28.0;
    const double rightW = showMedia
                              ? std::clamp(std::round((contentW - colGap) * 0.30), 270.0, 420.0)
                              : contentW;
    const double leftW = showMedia ? std::max(240.0, contentW - colGap - rightW) : 0.0;
    const double leftX = contentX;
    const double rightX = showMedia ? (contentX + leftW + colGap) : contentX;

    const double topY = contentY;
    const double bottomY = contentY + topRowH + midGap;

    // Subtle vertical divider between Media/Play Bar (left) and Weather/btns (right)
    if (showMedia) {
      const double divX = std::round(contentX + leftW + colGap * 0.5) + 0.5;
      setSourceColor(cr, cfg.palette.outlineVariant.withAlpha(0.28), fadeAlpha);
      cairo_set_line_width(cr, 1.0);
      cairo_move_to(cr, divX, contentY + 2.0);
      cairo_line_to(cr, divX, contentY + contentH - 2.0);
      cairo_stroke(cr);
    }

    // === LEFT COLUMN: Media (top) + Play Bar (bottom) ===
    if (showMedia) {
      // --- Top-Left: Media Info ---
      const double artSize = kMediaArtSize;
      const double artX = leftX;
      const double artY = topY + (topRowH - artSize) * 0.5;
      const double artRadius = 12.0;

      ensureArtLoaded(media.artPath, static_cast<int>(artSize * 2));
      if (cachedArt_) {
        cairo_save(cr);
        roundedRectPath(cr, artX, artY, artSize, artSize, artRadius);
        cairo_clip(cr);
        int aw = cairo_image_surface_get_width(cachedArt_);
        int ah = cairo_image_surface_get_height(cachedArt_);
        cairo_translate(cr, artX, artY);
        cairo_scale(cr, artSize / aw, artSize / ah);
        cairo_set_source_surface(cr, cachedArt_, 0, 0);
        cairo_paint_with_alpha(cr, fadeAlpha);
        cairo_restore(cr);

        roundedRectPath(cr, artX, artY, artSize, artSize, artRadius);
        cairo_set_source_rgba(cr, 1.0, 1.0, 1.0, 0.20 * fadeAlpha);
        cairo_set_line_width(cr, 1.0);
        cairo_stroke(cr);
      } else {
        roundedRectPath(cr, artX, artY, artSize, artSize, artRadius);
        cairo_set_source_rgba(cr, 1.0, 1.0, 1.0, 0.08 * fadeAlpha);
        cairo_fill_preserve(cr);
        cairo_set_source_rgba(cr, 1.0, 1.0, 1.0, 0.14 * fadeAlpha);
        cairo_set_line_width(cr, 1.0);
        cairo_stroke(cr);
        drawGlyphCentered(cr, "disc", 26.0, cfg.palette.onSurfaceVariant, fadeAlpha,
                          artX + artSize * 0.5, artY + artSize * 0.5);
      }

      const double textX = leftX + artSize + kSpaceLg;
      const double textMaxW = std::max(60.0, leftW - artSize - kSpaceLg);

      std::string title = media.active
                              ? (!media.title.empty() ? media.title : "Unknown track")
                              : "Nothing playing";
      std::string artist = media.active
                               ? (!media.artist.empty() ? media.artist : media.identity)
                               : "";
      std::string album = (media.active && !media.album.empty() && media.album != title && media.album != artist)
                              ? media.album
                              : "";

      double tw = 0, th = 0, aw = 0, ah = 0, alw = 0, alh = 0;
      const double titlePx = kFontBody + 3.0;
      const double artistPx = kFontBody - 0.5;
      const double albumPx = 12.5;
      measureText(cr, title, cfg.fontFamily, titlePx, true, tw, th);
      if (!artist.empty()) measureText(cr, artist, cfg.fontFamily, artistPx, false, aw, ah);
      if (!album.empty()) measureText(cr, album, cfg.fontFamily, albumPx, false, alw, alh);

      double stackH = th;
      if (!artist.empty()) stackH += 4.0 + ah;
      if (!album.empty()) stackH += 3.0 + alh;
      double ty = topY + (topRowH - stackH) * 0.5;

      drawText(cr, title, cfg.fontFamily, titlePx, true, cfg.palette.onSurface, fadeAlpha,
               textX, ty, textMaxW);
      ty += th;
      if (!artist.empty()) {
        ty += 4.0;
        drawText(cr, artist, cfg.fontFamily, artistPx, false, cfg.palette.onSurfaceVariant, fadeAlpha,
                 textX, ty, textMaxW);
        ty += ah;
      }
      if (!album.empty()) {
        ty += 3.0;
        drawText(cr, album, cfg.fontFamily, albumPx, false, cfg.palette.onSurfaceVariant.withAlpha(0.74), fadeAlpha,
                 textX, ty, textMaxW);
      }

      // --- Bottom-Left: Play Bar (progress bar + timestamps + centered playback controls) ---
      const bool hasProgress = media.active && media.lengthUs > 0 && media.positionUs >= 0;
      const double barY = bottomY + 3.0;
      const double barH = 4.5;

      // Full-width track rail
      roundedRectPath(cr, leftX, barY, leftW, barH, barH * 0.5);
      cairo_set_source_rgba(cr, 1.0, 1.0, 1.0, (media.active ? 0.14 : 0.08) * fadeAlpha);
      cairo_fill(cr);

      if (hasProgress) {
        double ratio = std::clamp(static_cast<double>(media.positionUs) / static_cast<double>(media.lengthUs), 0.0, 1.0);
        double fillW = std::max(barH, leftW * ratio);
        roundedRectPath(cr, leftX, barY, fillW, barH, barH * 0.5);
        setSourceColor(cr, cfg.palette.primary, fadeAlpha * 0.92);
        cairo_fill(cr);

        // Crisp progress dot
        const double dotX = std::clamp(leftX + fillW, leftX + 4.5, leftX + leftW - 4.5);
        const double dotY = barY + barH * 0.5;
        cairo_arc(cr, dotX, dotY, 4.5, 0, 2.0 * M_PI);
        setSourceColor(cr, cfg.palette.primary, fadeAlpha);
        cairo_fill(cr);
      }

      const double ctrlRowH = 38.0;
      const double ctrlRowY = bottomY + bottomRowH - ctrlRowH;
      const double ctrlMidY = ctrlRowY + ctrlRowH * 0.5;

      // Timestamps flanking the controls
      if (hasProgress) {
        std::string posStr = formatDurationUs(media.positionUs);
        std::string durStr = formatDurationUs(media.lengthUs);
        double pw = 0, ph = 0, dw = 0, dh = 0;
        measureText(cr, posStr, cfg.fontFamily, 12.0, false, pw, ph);
        measureText(cr, durStr, cfg.fontFamily, 12.0, false, dw, dh);
        drawText(cr, posStr, cfg.fontFamily, 12.0, false, cfg.palette.onSurfaceVariant.withAlpha(0.85), fadeAlpha,
                 leftX, ctrlMidY - ph * 0.5);
        drawText(cr, durStr, cfg.fontFamily, 12.0, false, cfg.palette.onSurfaceVariant.withAlpha(0.85), fadeAlpha,
                 leftX + leftW - dw, ctrlMidY - dh * 0.5);
      }

      // Centered Prev / Play-Pause / Next controls
      if (lb.showMediaControls) {
        const double sideSize = 34.0;
        const double playSize = 38.0;
        const double ctrlGap = 12.0;
        const double totalCtrlW = sideSize + ctrlGap + playSize + ctrlGap + sideSize;
        double cxBtn = leftX + (leftW - totalCtrlW) * 0.5;

        struct MBtn {
          HitKind kind;
          const char* glyph;
          bool enabled;
          bool isPrimary;
          double size;
        };
        MBtn btns[3] = {
            {HitKind::MediaPrev, "player-skip-back", media.active && media.canPrev, false, sideSize},
            {HitKind::MediaPlayPause, media.playing ? "player-pause" : "player-play",
             media.active && media.canPlayPause, true, playSize},
            {HitKind::MediaNext, "player-skip-forward", media.active && media.canNext, false, sideSize},
        };

        for (int i = 0; i < 3; ++i) {
          const double sz = btns[i].size;
          const double cyBtn = ctrlMidY - sz * 0.5;
          HitTarget ht{btns[i].kind, -1, cxBtn, cyBtn, sz, sz, btns[i].enabled};
          targets.push_back(ht);
          bool hovered = ht.contains(hoverX, hoverY);

          if (btns[i].isPrimary) {
            Color bg = btns[i].enabled
                           ? (hovered
                                  ? (pointerDown ? mixColor(cfg.palette.primary, cfg.palette.surface, 0.16)
                                                 : mixColor(cfg.palette.primary, cfg.palette.onSurface, 0.12))
                                  : cfg.palette.primary.withAlpha(0.90))
                           : Color{1.0, 1.0, 1.0, 0.08};
            Color fg = btns[i].enabled ? cfg.palette.onPrimary : cfg.palette.onSurfaceVariant.withAlpha(0.40);
            roundedRectPath(cr, cxBtn, cyBtn, sz, sz, sz * 0.5);
            setSourceColor(cr, bg, fadeAlpha);
            cairo_fill(cr);
            drawGlyphCentered(cr, btns[i].glyph, 18.0, fg, fadeAlpha, cxBtn + sz * 0.5, cyBtn + sz * 0.5);
          } else {
            if (hovered) {
              roundedRectPath(cr, cxBtn, cyBtn, sz, sz, 10.0);
              cairo_set_source_rgba(cr, 1.0, 1.0, 1.0, (pointerDown ? 0.26 : 0.14) * fadeAlpha);
              cairo_fill(cr);
            }
            Color iconColor = hovered ? cfg.palette.primary : cfg.palette.onSurface;
            double alphaMul = btns[i].enabled ? 1.0 : 0.35;
            drawGlyphCentered(cr, btns[i].glyph, 16.0, iconColor, fadeAlpha * alphaMul,
                              cxBtn + sz * 0.5, cyBtn + sz * 0.5);
          }
          cxBtn += sz + ctrlGap;
        }
      }
    }

    // === RIGHT COLUMN: Weather (top) + btns (bottom) ===
    // --- Top-Right: Weather ---
    if (showWeather) {
      const auto& w = cfg.weather;
      const double curRowH = 44.0;
      const double curMidY = topY + curRowH * 0.5;

      // Current weather glyph + temp + condition/humidity
      drawGlyphCentered(cr, weatherGlyphName(w.weatherCode, w.isDay), kWeatherGlyphSize,
                        cfg.palette.primary, fadeAlpha, rightX + kWeatherGlyphSize * 0.5, curMidY);

      std::string tempStr = std::to_string(w.tempC) + "°C";
      std::string metaStr = w.condition + " · " + std::to_string(w.humidity) + "%";
      double tempW = 0, tempH = 0, metaW = 0, metaH = 0;
      measureText(cr, tempStr, cfg.fontFamily, 20.0, true, tempW, tempH);
      measureText(cr, metaStr, cfg.fontFamily, 12.5, false, metaW, metaH);

      const double wtx = rightX + kWeatherGlyphSize + kSpaceMd;
      const double wtMaxW = std::max(40.0, rightW - kWeatherGlyphSize - kSpaceMd);
      const double textTotalH = tempH + 2.0 + metaH;
      drawText(cr, tempStr, cfg.fontFamily, 20.0, true, cfg.palette.primary, fadeAlpha,
               wtx, curMidY - textTotalH * 0.5, wtMaxW);
      drawText(cr, metaStr, cfg.fontFamily, 12.5, false, cfg.palette.onSurfaceVariant, fadeAlpha,
               wtx, curMidY - textTotalH * 0.5 + tempH + 2.0, wtMaxW);

      // Compact multi-day forecast strip below current weather
      if (!w.forecast.empty()) {
        const int maxDays = (rightW >= 250.0) ? 3 : 2;
        const int fitDays = std::min(maxDays, static_cast<int>(w.forecast.size()));
        const double stripY = topY + curRowH + 8.0;
        const double stripH = topRowH - curRowH - 8.0;
        const double stripMidY = stripY + stripH * 0.5;
        const double slotW = rightW / static_cast<double>(fitDays);

        for (int d = 0; d < fitDays; ++d) {
          const auto& fd = w.forecast[d];
          std::string hiLo = std::to_string(fd.minC) + "/" + std::to_string(fd.maxC) + "°";
          double dw = 0, dh = 0, hw = 0, hh = 0;
          measureText(cr, fd.dayLabel, cfg.fontFamily, 11.5, false, dw, dh);
          measureText(cr, hiLo, cfg.fontFamily, 11.5, false, hw, hh);

          const double itemGap = 4.0;
          const double itemW = dw + itemGap + kForecastGlyphSize + itemGap + hw;
          double sx = rightX + d * slotW + std::max(0.0, (slotW - itemW) * 0.5);

          drawText(cr, fd.dayLabel, cfg.fontFamily, 11.5, false, cfg.palette.onSurfaceVariant.withAlpha(0.82),
                   fadeAlpha, sx, stripMidY - dh * 0.5);
          sx += dw + itemGap;
          drawGlyphCentered(cr, weatherGlyphName(fd.weatherCode, true), kForecastGlyphSize,
                            cfg.palette.primary, fadeAlpha * 0.92, sx + kForecastGlyphSize * 0.5, stripMidY);
          sx += kForecastGlyphSize + itemGap;
          drawText(cr, hiLo, cfg.fontFamily, 11.5, false, cfg.palette.onSurfaceVariant,
                   fadeAlpha, sx, stripMidY - hh * 0.5);
        }
      }
    }

    // --- Bottom-Right: btns (Unlock + compact session icon buttons + hover label) ---
    {
      const double btnRowH = 38.0;
      const double btnRowY = bottomY + bottomRowH - btnRowH;
      const double btnGap = 6.0;

      const int n = showSessionRow ? static_cast<int>(cfg.sessionActions.size()) : 0;
      double sessBtnW = 0.0;
      double unlockW = rightW;
      if (n > 0) {
        sessBtnW = std::clamp(std::floor((rightW - 88.0 - btnGap * n) / n), 30.0, 38.0);
        const double sessionsTotalW = n * sessBtnW + (n - 1) * btnGap;
        unlockW = std::max(38.0, rightW - sessionsTotalW - kSpaceSm);
      }

      std::string hoveredLabel;

      // Unlock button
      {
        HitTarget unlockHt{HitKind::Unlock, -1, rightX, btnRowY, unlockW, btnRowH, true};
        targets.push_back(unlockHt);
        bool hovered = unlockHt.contains(hoverX, hoverY);
        if (hovered) hoveredLabel = "Unlock";

        Color btnBg = hovered
                          ? (pointerDown ? mixColor(cfg.palette.primary, cfg.palette.surface, 0.16)
                                         : mixColor(cfg.palette.primary, cfg.palette.onSurface, 0.12))
                          : cfg.palette.primary.withAlpha(0.92);
        Color btnFg = cfg.palette.onPrimary;

        roundedRectPath(cr, rightX, btnRowY, unlockW, btnRowH, 10.0);
        setSourceColor(cr, btnBg, fadeAlpha);
        cairo_fill(cr);

        const double midY = btnRowY + btnRowH * 0.5;
        if (unlockW >= 86.0) {
          std::string label = "Unlock";
          double lw = 0, lh = 0;
          measureTextWeight(cr, label, silentFont, kFontCaption, PANGO_WEIGHT_SEMIBOLD, lw, lh);
          const double iconW = 15.0;
          const double totalW = iconW + 6.0 + lw;
          const double startX = rightX + (unlockW - totalW) * 0.5;
          drawGlyphCentered(cr, "lock-open", 15.0, btnFg, fadeAlpha, startX + iconW * 0.5, midY);
          drawTextWeight(cr, label, silentFont, kFontCaption, PANGO_WEIGHT_SEMIBOLD, btnFg, fadeAlpha,
                         startX + iconW + 6.0, midY - lh * 0.5);
        } else {
          drawGlyphCentered(cr, "lock-open", 16.0, btnFg, fadeAlpha, rightX + unlockW * 0.5, midY);
        }
      }

      // Compact icon-only session action buttons
      if (n > 0) {
        double bx = rightX + unlockW + kSpaceSm;
        for (int i = 0; i < n; ++i) {
          const auto& sa = cfg.sessionActions[i];
          HitTarget sht{HitKind::SessionAction, i, bx, btnRowY, sessBtnW, btnRowH, true};
          targets.push_back(sht);
          bool hovered = sht.contains(hoverX, hoverY);
          if (hovered) hoveredLabel = sa.label;

          Color fill = hovered
                           ? Color{1.0, 1.0, 1.0, pointerDown ? 0.28 : 0.18}
                           : Color{1.0, 1.0, 1.0, 0.07};
          Color border = hovered
                             ? Color{1.0, 1.0, 1.0, 0.26}
                             : cfg.palette.outlineVariant.withAlpha(0.30);
          Color fg = hovered ? Color{1.0, 1.0, 1.0, 0.98} : cfg.palette.onSurfaceVariant;
          if (sa.variant == "destructive") {
            fg = cfg.palette.error;
          }

          roundedRectPath(cr, bx, btnRowY, sessBtnW, btnRowH, 10.0);
          setSourceColor(cr, fill, fadeAlpha);
          cairo_fill_preserve(cr);
          setSourceColor(cr, border, fadeAlpha);
          cairo_set_line_width(cr, kBorderWidth);
          cairo_stroke(cr);

          drawGlyphCentered(cr, sa.glyph, 16.0, fg, fadeAlpha,
                            bx + sessBtnW * 0.5, btnRowY + btnRowH * 0.5);

          bx += sessBtnW + btnGap;
        }
      }

      // Subtle hover caption above the button row (aligned with left progress bar)
      if (!hoveredLabel.empty()) {
        double hw = 0, hh = 0;
        measureText(cr, hoveredLabel, cfg.fontFamily, 11.5, false, hw, hh);
        drawText(cr, hoveredLabel, cfg.fontFamily, 11.5, false, cfg.palette.onSurfaceVariant.withAlpha(0.88),
                 fadeAlpha, rightX + rightW - hw, bottomY + (14.0 - hh) * 0.5);
      }
    }
  }

  // 7. Whole-screen brightness breathing (100% -> kBreathMinBrightness -> 100%)
  const double dimAlpha = (1.0 - kBreathMinBrightness) * (1.0 - breath) * fadeAlpha;
  if (dimAlpha > 0.001) {
    cairo_set_source_rgba(cr, 0.0, 0.0, 0.0, dimAlpha);
    cairo_rectangle(cr, 0.0, 0.0, logicalW, logicalH);
    cairo_fill(cr);
  }
}
