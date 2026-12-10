#include "config.hpp"
#include "json.hpp"

#include <toml++/toml.hpp>

#include <algorithm>
#include <cmath>
#include <cstdlib>
#include <ctime>
#include <filesystem>
#include <fstream>
#include <sstream>
#include <unistd.h>

namespace fs = std::filesystem;

namespace {

std::string homeDir() {
  const char* h = std::getenv("HOME");
  return h ? std::string(h) : std::string("/tmp");
}

std::string readFileText(const fs::path& p) {
  std::ifstream ifs(p, std::ios::binary);
  if (!ifs) return {};
  std::ostringstream oss;
  oss << ifs.rdbuf();
  return oss.str();
}

Palette defaultDarkPalette(bool pureBlack) {
  Palette p;
  parseHexColor("#61d4ff", p.primary);
  parseHexColor("#003545", p.onPrimary);
  parseHexColor("#b4cad5", p.secondary);
  parseHexColor("#1e333c", p.onSecondary);
  parseHexColor("#c5c3ea", p.tertiary);
  parseHexColor(pureBlack ? "#000000" : "#131313", p.surface);
  parseHexColor("#e2e2e2", p.onSurface);
  parseHexColor(pureBlack ? "#0e0e0e" : "#1f1f1f", p.surfaceContainer);
  parseHexColor("#c6c6c6", p.onSurfaceVariant);
  parseHexColor("#474747", p.outlineVariant);
  parseHexColor("#c5c3ea", p.hover);
  parseHexColor("#2e2d4d", p.onHover);
  parseHexColor("#ffb4ab", p.error);
  return p;
}

std::string trimCopy(const std::string& s) {
  size_t b = 0;
  while (b < s.size() && (s[b] == ' ' || s[b] == '\t' || s[b] == '\r' || s[b] == '\n')) ++b;
  size_t e = s.size();
  while (e > b && (s[e - 1] == ' ' || s[e - 1] == '\t' || s[e - 1] == '\r' || s[e - 1] == '\n')) --e;
  return s.substr(b, e - b);
}

std::string expandEnvHome(std::string p) {
  const std::string home = homeDir();
  if (p.rfind("~/", 0) == 0) return home + p.substr(1);
  if (p.rfind("$HOME/", 0) == 0) return home + p.substr(5);
  return p;
}

bool parseKdeColor(const std::string& raw, Color& out) {
  std::string s = trimCopy(raw);
  if (s.empty()) return false;
  if (s[0] == '#') return parseHexColor(s, out);

  // Comma-separated R,G,B[,A] (0..255)
  std::vector<int> vals;
  std::stringstream ss(s);
  std::string tok;
  while (std::getline(ss, tok, ',')) {
    std::string t = trimCopy(tok);
    if (t.empty()) return false;
    char* endp = nullptr;
    long v = std::strtol(t.c_str(), &endp, 10);
    if (!endp || *endp != '\0') return false;
    vals.push_back(static_cast<int>(std::clamp<long>(v, 0, 255)));
  }
  if (vals.size() < 3) return false;
  out.r = vals[0] / 255.0;
  out.g = vals[1] / 255.0;
  out.b = vals[2] / 255.0;
  out.a = vals.size() >= 4 ? (vals[3] / 255.0) : 1.0;
  return true;
}

using IniMap = std::unordered_map<std::string, std::unordered_map<std::string, std::string>>;

IniMap parseIniFile(const fs::path& path) {
  IniMap data;
  std::ifstream ifs(path);
  if (!ifs) return data;
  std::string line;
  std::string section;
  while (std::getline(ifs, line)) {
    std::string t = trimCopy(line);
    if (t.empty() || t[0] == '#' || t[0] == ';') continue;
    if (t.front() == '[' && t.back() == ']') {
      section = t.substr(1, t.size() - 2);
      continue;
    }
    auto eq = t.find('=');
    if (eq == std::string::npos) continue;
    std::string key = trimCopy(t.substr(0, eq));
    std::string val = trimCopy(t.substr(eq + 1));
    data[section][key] = val;
  }
  return data;
}

bool loadPaletteFromQtCtConf(const fs::path& qtctConfPath, bool requireCustomPalette, Palette& pal, bool& darkMode) {
  if (!fs::exists(qtctConfPath)) return false;
  IniMap ini = parseIniFile(qtctConfPath);
  auto appIt = ini.find("Appearance");
  if (appIt == ini.end()) return false;
  const auto& app = appIt->second;

  if (requireCustomPalette) {
    auto cpIt = app.find("custom_palette");
    if (cpIt == app.end() || cpIt->second != "true") return false;
  }
  auto spIt = app.find("color_scheme_path");
  if (spIt == app.end() || spIt->second.empty()) return false;

  fs::path schemePath = expandEnvHome(spIt->second);
  if (!fs::exists(schemePath)) return false;

  IniMap scheme = parseIniFile(schemePath);
  auto csIt = scheme.find("ColorScheme");
  if (csIt == scheme.end()) return false;
  auto acIt = csIt->second.find("active_colors");
  if (acIt == csIt->second.end()) return false;

  // QPalette roles (0..21):
  // 0:windowText, 1:button, 2:light, 3:midlight, 4:dark, 5:mid, 6:text, 7:brightText,
  // 8:buttonText, 9:base, 10:window, 11:shadow, 12:highlight, 13:highlightedText,
  // 14:link, 15:linkVisited, 16:alternateBase, 17:noRole, 18:toolTipBase,
  // 19:toolTipText, 20:placeholderText, 21:accent
  std::vector<Color> roles;
  std::stringstream ss(acIt->second);
  std::string tok;
  while (std::getline(ss, tok, ',')) {
    Color c;
    if (parseKdeColor(tok, c)) {
      roles.push_back(c);
    }
  }
  if (roles.size() < 16) return false;

  const Color& windowText = roles[0];
  const Color& button = roles[1];
  const Color& mid = roles[5];
  const Color& base = roles[9];
  const Color& window = roles[10];
  const Color& highlight = roles[12];
  const Color& highlightedText = roles[13];
  const Color& link = roles[14];
  const Color& linkVisited = roles[15];
  const Color& placeholder = roles.size() > 20 ? roles[20] : mid;
  const Color& accent = roles.size() > 21 ? roles[21] : highlight;

  pal.primary = accent;
  pal.onPrimary = highlightedText;
  pal.secondary = link;
  pal.onSecondary = highlightedText;
  pal.tertiary = linkVisited;
  pal.surface = base;
  pal.surfaceContainer = (window.r + window.g + window.b > 0.01) ? window : button;
  pal.onSurface = windowText;
  pal.onSurfaceVariant = placeholder;
  pal.outlineVariant = Color{
      button.r * 0.65 + mid.r * 0.35,
      button.g * 0.65 + mid.g * 0.35,
      button.b * 0.65 + mid.b * 0.35,
      1.0,
  };
  pal.hover = accent;
  pal.onHover = highlightedText;

  double lum = 0.2126 * pal.surface.r + 0.7152 * pal.surface.g + 0.0722 * pal.surface.b;
  darkMode = (lum < 0.5);
  return true;
}

bool loadPaletteFromKdeGlobals(const fs::path& home, Palette& pal, bool& darkMode, std::string& fontFamily) {
  fs::path kdePath = home / ".config/kdeglobals";
  if (!fs::exists(kdePath)) return false;

  IniMap ini = parseIniFile(kdePath);
  auto getColor = [](const IniMap& m, const char* sec, const char* key, Color& out) -> bool {
    auto sit = m.find(sec);
    if (sit == m.end()) return false;
    auto kit = sit->second.find(key);
    if (kit == sit->second.end()) return false;
    return parseKdeColor(kit->second, out);
  };

  // If [Colors:Window] isn't inline in kdeglobals, resolve [General] ColorScheme=<Name>
  IniMap schemeIni;
  if (ini.find("Colors:Window") == ini.end()) {
    auto git = ini.find("General");
    if (git != ini.end()) {
      auto csIt = git->second.find("ColorScheme");
      if (csIt != git->second.end() && !csIt->second.empty()) {
        std::string name = csIt->second;
        fs::path localScheme = home / ".local/share/color-schemes" / (name + ".colors");
        fs::path sysScheme = fs::path("/usr/share/color-schemes") / (name + ".colors");
        if (fs::exists(localScheme)) schemeIni = parseIniFile(localScheme);
        else if (fs::exists(sysScheme)) schemeIni = parseIniFile(sysScheme);
      }
    }
  }
  const IniMap& src = (ini.find("Colors:Window") != ini.end()) ? ini : schemeIni;
  if (src.find("Colors:Window") == src.end() && src.find("Colors:Selection") == src.end()) {
    return false;
  }

  // Optional KDE font sync
  if (auto git = ini.find("General"); git != ini.end()) {
    if (auto fit = git->second.find("font"); fit != git->second.end() && !fit->second.empty()) {
      auto comma = fit->second.find(',');
      std::string fam = trimCopy(comma == std::string::npos ? fit->second : fit->second.substr(0, comma));
      if (!fam.empty()) fontFamily = fam;
    }
  }

  Color winBg, winAlt, winFg, winInactive, winLink, winVisited, winNeg, winHover, winFocus, winActive;
  Color viewBg, btnBg, selBg, selFg;

  bool hasWinBg = getColor(src, "Colors:Window", "BackgroundNormal", winBg);
  bool hasWinAlt = getColor(src, "Colors:Window", "BackgroundAlternate", winAlt);
  bool hasWinFg = getColor(src, "Colors:Window", "ForegroundNormal", winFg);
  bool hasWinInactive = getColor(src, "Colors:Window", "ForegroundInactive", winInactive);
  bool hasWinLink = getColor(src, "Colors:Window", "ForegroundLink", winLink);
  bool hasWinVisited = getColor(src, "Colors:Window", "ForegroundVisited", winVisited);
  bool hasWinNeg = getColor(src, "Colors:Window", "ForegroundNegative", winNeg);
  bool hasWinHover = getColor(src, "Colors:Window", "DecorationHover", winHover);
  bool hasWinFocus = getColor(src, "Colors:Window", "DecorationFocus", winFocus);
  bool hasWinActive = getColor(src, "Colors:Window", "ForegroundActive", winActive);
  bool hasViewBg = getColor(src, "Colors:View", "BackgroundNormal", viewBg);
  bool hasBtnBg = getColor(src, "Colors:Button", "BackgroundNormal", btnBg);
  bool hasSelBg = getColor(src, "Colors:Selection", "BackgroundNormal", selBg);
  bool hasSelFg = getColor(src, "Colors:Selection", "ForegroundNormal", selFg);

  if (hasSelBg) pal.primary = selBg;
  else if (hasWinFocus) pal.primary = winFocus;
  else if (hasWinActive) pal.primary = winActive;

  if (hasSelFg) pal.onPrimary = selFg;
  else if (hasWinFg) pal.onPrimary = winFg;

  if (hasWinLink) pal.secondary = winLink;
  else pal.secondary = pal.primary;
  pal.onSecondary = pal.onPrimary;

  if (hasWinVisited) pal.tertiary = winVisited;
  else pal.tertiary = pal.secondary;

  if (hasViewBg) pal.surface = viewBg;
  else if (hasWinBg) pal.surface = winBg;

  if (hasWinBg) pal.surfaceContainer = winBg;
  else if (hasBtnBg) pal.surfaceContainer = btnBg;

  if (hasWinFg) pal.onSurface = winFg;
  if (hasWinInactive) pal.onSurfaceVariant = winInactive;

  if (hasBtnBg && hasWinInactive) {
    pal.outlineVariant = Color{
        btnBg.r * 0.72 + winInactive.r * 0.28,
        btnBg.g * 0.72 + winInactive.g * 0.28,
        btnBg.b * 0.72 + winInactive.b * 0.28,
        1.0,
    };
  } else if (hasWinAlt) {
    pal.outlineVariant = winAlt;
  }

  if (hasWinHover) pal.hover = winHover;
  else pal.hover = pal.primary;
  pal.onHover = pal.onPrimary;

  if (hasWinNeg) pal.error = winNeg;

  double lum = 0.2126 * pal.surface.r + 0.7152 * pal.surface.g + 0.0722 * pal.surface.b;
  darkMode = (lum < 0.5);
  return true;
}

std::string urlEncodeFilename(const std::string& s) {
  static constexpr char kHex[] = "0123456789ABCDEF";
  std::string out;
  out.reserve(s.size());
  for (unsigned char c : s) {
    if ((c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') ||
        c == '-' || c == '_' || c == '.' || c == '~') {
      out.push_back(static_cast<char>(c));
    } else {
      out.push_back('%');
      out.push_back(kHex[(c >> 4) & 0x0F]);
      out.push_back(kHex[c & 0x0F]);
    }
  }
  return out;
}

bool loadPaletteFromNoctaliaQtScheme(const fs::path& schemePath, bool pureBlackDark, Palette& pal, bool& darkMode) {
  if (!fs::exists(schemePath)) return false;
  IniMap scheme = parseIniFile(schemePath);
  auto csIt = scheme.find("ColorScheme");
  if (csIt == scheme.end()) return false;
  auto acIt = csIt->second.find("active_colors");
  if (acIt == csIt->second.end()) return false;

  // Noctalia qtct.conf template QPalette roles (0..21):
  // 0:on_surface, 1:surface_container_high, 4:outline_variant, 5:outline,
  // 9:surface_container_lowest, 10:surface, 12:primary_container,
  // 13:on_primary_container, 14:primary, 15:tertiary, 16:surface_container,
  // 20:on_surface_variant, 21:primary
  std::vector<Color> roles;
  std::stringstream ss(acIt->second);
  std::string tok;
  while (std::getline(ss, tok, ',')) {
    Color c;
    if (parseKdeColor(tok, c)) {
      roles.push_back(c);
    }
  }
  if (roles.size() < 16) return false;

  const Color& onSurface = roles[0];
  const Color& surfaceContainerHigh = roles[1];
  const Color& outlineVariant = roles[4];
  const Color& outline = roles[5];
  const Color& surface = roles[10];
  const Color& primary = roles.size() > 21 ? roles[21] : roles[14];
  const Color& tertiary = roles[15];
  const Color& surfaceContainer = roles.size() > 16 ? roles[16] : surfaceContainerHigh;
  const Color& onSurfaceVariant = roles.size() > 20 ? roles[20] : outline;

  pal.primary = primary;
  pal.tertiary = tertiary;
  pal.secondary = Color{
      primary.r * 0.45 + tertiary.r * 0.55,
      primary.g * 0.45 + tertiary.g * 0.55,
      primary.b * 0.45 + tertiary.b * 0.55,
      1.0,
  };
  pal.surface = surface;
  pal.surfaceContainer =
      (surfaceContainer.r + surfaceContainer.g + surfaceContainer.b > 0.01) ? surfaceContainer : surfaceContainerHigh;
  pal.onSurface = onSurface;
  pal.onSurfaceVariant = onSurfaceVariant;
  pal.outlineVariant = outlineVariant;
  pal.hover = primary;

  double primaryLum = 0.2126 * primary.r + 0.7152 * primary.g + 0.0722 * primary.b;
  Color onAccent = (primaryLum > 0.42)
                       ? Color{primary.r * 0.10, primary.g * 0.14, primary.b * 0.16, 1.0}
                       : Color{1.0, 1.0, 1.0, 1.0};
  pal.onPrimary = onAccent;
  pal.onSecondary = onAccent;
  pal.onHover = onAccent;

  double surfaceLum = 0.2126 * pal.surface.r + 0.7152 * pal.surface.g + 0.0722 * pal.surface.b;
  darkMode = (surfaceLum < 0.5);
  if (darkMode && pureBlackDark) {
    pal.surface = Color{0.0, 0.0, 0.0, 1.0};
  }
  parseHexColor(darkMode ? "#ffb4ab" : "#ba1a1a", pal.error);
  return true;
}

bool loadPaletteFromJson(const fs::path& path, bool darkMode, bool pureBlackDark, Palette& pal) {
  std::string text = readFileText(path);
  if (text.empty()) return false;
  auto root = nc_json::parse(text);
  const auto* modeObj = root.get(darkMode ? "dark" : "light");
  if (!modeObj || !modeObj->isObject()) {
    modeObj = root.isObject() ? &root : nullptr;
  }
  if (!modeObj) return false;

  bool anyParsed = false;
  auto pick = [&](const char* key, Color& dst) {
    if (const auto* v = modeObj->get(key); v && v->isString()) {
      if (parseHexColor(v->asString(), dst)) {
        anyParsed = true;
      }
    }
  };
  pick("primary", pal.primary);
  pick("on_primary", pal.onPrimary);
  pick("secondary", pal.secondary);
  pick("on_secondary", pal.onSecondary);
  pick("tertiary", pal.tertiary);
  pick("surface", pal.surface);
  pick("on_surface", pal.onSurface);
  pick("surface_container", pal.surfaceContainer);
  pick("on_surface_variant", pal.onSurfaceVariant);
  pick("outline_variant", pal.outlineVariant);
  pick("hover", pal.hover);
  pick("on_hover", pal.onHover);
  pick("error", pal.error);

  if (!anyParsed) return false;
  if (darkMode && pureBlackDark) {
    pal.surface = Color{0.0, 0.0, 0.0, 1.0};
  }
  return true;
}

std::string wmoDescription(int code) {
  switch (code) {
    case 0: return "Clear";
    case 1: return "Mainly Clear";
    case 2: return "Partly Cloudy";
    case 3: return "Overcast";
    case 45:
    case 48: return "Fog";
    case 51:
    case 53:
    case 55: return "Drizzle";
    case 56:
    case 57: return "Freezing Drizzle";
    case 61:
    case 63:
    case 65: return "Rain";
    case 66:
    case 67: return "Freezing Rain";
    case 71:
    case 73:
    case 75:
    case 77: return "Snow";
    case 80:
    case 81:
    case 82: return "Showers";
    case 85:
    case 86: return "Snow Showers";
    case 95:
    case 96:
    case 99: return "Thunderstorm";
    default: return "Cloudy";
  }
}

std::string weekdayFromIso(const std::string& iso) {
  if (iso.size() < 10) return "";
  std::tm tm{};
  tm.tm_year = std::atoi(iso.substr(0, 4).c_str()) - 1900;
  tm.tm_mon = std::atoi(iso.substr(5, 2).c_str()) - 1;
  tm.tm_mday = std::atoi(iso.substr(8, 2).c_str());
  tm.tm_hour = 12;
  std::mktime(&tm);
  static const char* kDays[] = {"Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"};
  if (tm.tm_wday >= 0 && tm.tm_wday < 7) return kDays[tm.tm_wday];
  return "";
}

std::string defaultSessionLabel(const std::string& action) {
  if (action == "shutdown") return "Shutdown";
  if (action == "reboot") return "Reboot";
  if (action == "reboot_uefi") return "UEFI";
  if (action == "suspend" || action == "lock_and_suspend") return "Suspend";
  if (action == "logout") return "Logout";
  return action;
}

std::string defaultSessionGlyph(const std::string& action) {
  if (action == "shutdown") return "power";
  if (action == "reboot" || action == "reboot_uefi") return "refresh";
  if (action == "suspend" || action == "lock_and_suspend") return "moon";
  if (action == "logout") return "logout";
  return "terminal-2";
}

} // namespace

bool parseHexColor(const std::string& hex, Color& out) {
  if (hex.empty()) return false;
  std::string s = hex[0] == '#' ? hex.substr(1) : hex;
  if (s.size() != 6 && s.size() != 8) return false;
  auto byteAt = [&](size_t idx) -> double {
    return static_cast<double>(std::strtoul(s.substr(idx, 2).c_str(), nullptr, 16)) / 255.0;
  };
  out.r = byteAt(0);
  out.g = byteAt(2);
  out.b = byteAt(4);
  out.a = s.size() == 8 ? byteAt(6) : 1.0;
  return true;
}

std::string NoctaliaConfig::wallpaperForOutput(const std::string& outputName) const {
  if (!outputName.empty()) {
    auto it = monitorWallpapers.find(outputName);
    if (it != monitorWallpapers.end() && !it->second.empty() && fs::exists(it->second)) {
      return it->second;
    }
  }
  if (!defaultWallpaper.empty() && fs::exists(defaultWallpaper)) {
    return defaultWallpaper;
  }
  const std::string fallback = "/usr/share/noctalia/assets/noctalia-wallpaper.png";
  if (fs::exists(fallback)) return fallback;
  return {};
}

LoginBoxConfig NoctaliaConfig::loginBoxForOutput(const std::string& outputName) const {
  auto it = loginBoxes.find(outputName);
  if (it != loginBoxes.end()) return it->second;
  return defaultLoginBox;
}

Color NoctaliaConfig::resolveRoleColor(const std::string& roleOrHex, double alpha) const {
  Color c;
  if (!roleOrHex.empty() && roleOrHex[0] == '#' && parseHexColor(roleOrHex, c)) {
    return c.withAlpha(alpha);
  }
  if (roleOrHex == "primary") c = palette.primary;
  else if (roleOrHex == "on_primary") c = palette.onPrimary;
  else if (roleOrHex == "secondary") c = palette.secondary;
  else if (roleOrHex == "tertiary") c = palette.tertiary;
  else if (roleOrHex == "surface") c = palette.surface;
  else if (roleOrHex == "on_surface") c = palette.onSurface;
  else if (roleOrHex == "surface_container") c = palette.surfaceContainer;
  else if (roleOrHex == "on_surface_variant") c = palette.onSurfaceVariant;
  else if (roleOrHex == "outline_variant") c = palette.outlineVariant;
  else if (roleOrHex == "hover") c = palette.hover;
  else if (roleOrHex == "error") c = palette.error;
  else c = palette.surfaceContainer;
  return c.withAlpha(alpha);
}

void reloadWeatherCache(NoctaliaConfig& cfg) {
  fs::path weatherPath = fs::path(homeDir()) / ".cache/noctalia/weather.json";
  std::string text = readFileText(weatherPath);
  if (text.empty()) {
    cfg.weather.valid = false;
    return;
  }
  auto root = nc_json::parse(text);
  const auto* snap = root.get("snapshot");
  if (!snap || !snap->isObject()) {
    cfg.weather.valid = false;
    return;
  }
  const auto* cur = snap->get("current");
  if (!cur || !cur->isObject()) {
    cfg.weather.valid = false;
    return;
  }

  WeatherData w;
  w.valid = true;
  if (const auto* v = cur->get("temperature_c")) w.tempC = static_cast<int>(std::lround(v->asNumber()));
  if (const auto* v = cur->get("apparent_temperature_c")) w.apparentC = static_cast<int>(std::lround(v->asNumber()));
  if (const auto* v = cur->get("relative_humidity_percent")) w.humidity = static_cast<int>(std::lround(v->asNumber()));
  if (const auto* v = cur->get("weather_code")) w.weatherCode = static_cast<int>(std::lround(v->asNumber()));
  if (const auto* v = cur->get("is_day")) w.isDay = v->asBool(true);
  if (const auto* v = cur->get("wind_speed_kmh")) w.windKmh = v->asNumber();
  w.condition = wmoDescription(w.weatherCode);
  w.location = cfg.weather.location;

  if (const auto* days = snap->get("forecast_days"); days && days->isArray()) {
    for (const auto& d : days->asArray()) {
      if (!d.isObject()) continue;
      WeatherForecastDay fd;
      if (const auto* v = d.get("date_iso")) fd.dayLabel = weekdayFromIso(v->asString());
      if (const auto* v = d.get("weather_code")) fd.weatherCode = static_cast<int>(std::lround(v->asNumber()));
      if (const auto* v = d.get("temperature_min_c")) fd.minC = static_cast<int>(std::lround(v->asNumber()));
      if (const auto* v = d.get("temperature_max_c")) fd.maxC = static_cast<int>(std::lround(v->asNumber()));
      if (!fd.dayLabel.empty()) w.forecast.push_back(std::move(fd));
    }
  }
  cfg.weather = std::move(w);
}

NoctaliaConfig loadNoctaliaConfig() {
  NoctaliaConfig cfg;
  const fs::path home = homeDir();
  const fs::path settingsPath = home / ".local/state/noctalia/settings.toml";
  std::string themeSource;
  std::string communityPalette;
  std::string customPalette;

  try {
    if (fs::exists(settingsPath)) {
      toml::table tbl = toml::parse_file(settingsPath.string());

      // Theme
      if (auto theme = tbl["theme"].as_table()) {
        if (auto m = (*theme)["mode"].value<std::string>()) {
          cfg.darkMode = (*m != "light");
        }
        if (auto pb = (*theme)["pure_black_dark"].value<bool>()) {
          cfg.pureBlackDark = *pb;
        }
        if (auto src = (*theme)["source"].value<std::string>()) {
          themeSource = *src;
        }
        if (auto cp = (*theme)["community_palette"].value<std::string>()) {
          communityPalette = *cp;
        }
        if (auto cust = (*theme)["custom_palette"].value<std::string>()) {
          customPalette = *cust;
        } else if (auto palName = (*theme)["palette"].value<std::string>()) {
          customPalette = *palName;
        }
      }

      // Font
      if (auto barDef = tbl["bar"]["default"].as_table()) {
        if (auto ff = (*barDef)["font_family"].value<std::string>(); ff && !ff->empty()) {
          cfg.fontFamily = *ff;
        }
      }

      // Location
      if (auto loc = tbl["location"].as_table()) {
        if (auto addr = (*loc)["address"].value<std::string>()) {
          cfg.weather.location = *addr;
        }
      }

      // Lockscreen background settings
      if (auto ls = tbl["lockscreen"].as_table()) {
        if (auto v = (*ls)["blur_intensity"].value<double>()) cfg.blurIntensity = std::clamp(*v, 0.0, 1.0);
        if (auto v = (*ls)["tint_intensity"].value<double>()) cfg.tintIntensity = std::clamp(*v, 0.0, 1.0);
        if (auto v = (*ls)["tint_color"].value<std::string>(); v && !v->empty()) cfg.tintColor = *v;
        if (auto v = (*ls)["wallpaper"].value<std::string>(); v && !v->empty()) cfg.defaultWallpaper = *v;
      }

      // Wallpaper
      if (auto wp = tbl["wallpaper"].as_table()) {
        if (cfg.defaultWallpaper.empty()) {
          if (auto p = (*wp)["default"]["path"].value<std::string>(); p && !p->empty()) {
            cfg.defaultWallpaper = *p;
          } else if (auto p2 = (*wp)["last"]["path"].value<std::string>(); p2 && !p2->empty()) {
            cfg.defaultWallpaper = *p2;
          }
        }
        if (auto mons = (*wp)["monitors"].as_table()) {
          for (const auto& [k, v] : *mons) {
            if (auto mt = v.as_table()) {
              if (auto mp = (*mt)["path"].value<std::string>(); mp && !mp->empty()) {
                cfg.monitorWallpapers[std::string(k.str())] = *mp;
              }
            }
          }
        }
      }

      // Login box widgets
      if (auto widgets = tbl["lockscreen_widgets"]["widget"].as_table()) {
        for (const auto& [k, v] : *widgets) {
          auto wt = v.as_table();
          if (!wt) continue;
          auto type = (*wt)["type"].value<std::string>();
          if (!type || *type != "login_box") continue;
          auto output = (*wt)["output"].value<std::string>();
          if (!output || output->empty()) continue;

          LoginBoxConfig lb;
          if (auto bw = (*wt)["box_width"].value<double>()) lb.boxWidth = *bw;
          if (auto cx = (*wt)["cx"].value<double>()) lb.cx = *cx;
          if (auto cy = (*wt)["cy"].value<double>()) lb.cy = *cy;
          if (auto pw = (*wt)["placement_width"].value<double>()) lb.placementWidth = *pw;
          if (auto ph = (*wt)["placement_height"].value<double>()) lb.placementHeight = *ph;

          if (auto st = (*wt)["settings"].as_table()) {
            if (auto bc = (*st)["background_color"].value<std::string>()) lb.backgroundColor = *bc;
            if (auto bo = (*st)["background_opacity"].value<double>()) lb.backgroundOpacity = std::clamp(*bo, 0.0, 1.0);
            if (auto br = (*st)["background_radius"].value<double>()) lb.backgroundRadius = std::clamp(*br, 0.0, 32.0);
            if (auto ir = (*st)["input_radius"].value<double>()) lb.inputRadius = std::clamp(*ir, 0.0, 32.0);
            if (auto lay = (*st)["layout"].value<std::string>()) lb.compact = (*lay == "compact");
            if (auto b = (*st)["show_media"].value<bool>()) lb.showMedia = *b;
            if (auto b = (*st)["show_media_controls"].value<bool>()) lb.showMediaControls = *b;
            if (auto b = (*st)["show_weather"].value<bool>()) lb.showWeather = *b;
            if (auto b = (*st)["show_session_buttons"].value<bool>()) lb.showSessionButtons = *b;
            if (auto b = (*st)["show_unlock_hint"].value<bool>()) lb.showUnlockHint = *b;
          }
          cfg.loginBoxes[*output] = lb;
        }
      }

      // Session actions
      if (auto actions = tbl["shell"]["session"]["actions"].as_array()) {
        bool hasExplicitSuspend = false;
        for (const auto& elem : *actions) {
          if (auto at = elem.as_table()) {
            bool en = (*at)["enabled"].value_or(true);
            auto act = (*at)["action"].value_or(std::string{});
            if (en && act == "suspend") hasExplicitSuspend = true;
          }
        }
        for (const auto& elem : *actions) {
          auto at = elem.as_table();
          if (!at) continue;
          bool en = (*at)["enabled"].value_or(true);
          std::string act = (*at)["action"].value_or(std::string{});
          if (!en || act.empty() || act == "lock") continue;
          if (act == "lock_and_suspend" && hasExplicitSuspend) continue;

          SessionAction sa;
          sa.action = act;
          sa.label = (*at)["label"].value_or(defaultSessionLabel(act));
          sa.glyph = (*at)["glyph"].value_or(defaultSessionGlyph(act));
          sa.command = (*at)["command"].value_or(std::string{});
          sa.variant = (*at)["variant"].value_or(std::string("default"));
          cfg.sessionActions.push_back(std::move(sa));
        }
      }
    }
  } catch (...) {
    // Fall back gracefully to defaults if TOML parsing fails.
  }

  if (cfg.sessionActions.empty()) {
    cfg.sessionActions = {
        {"shutdown", "Shutdown", "power", "", "default"},
        {"reboot", "Reboot", "refresh", "", "default"},
        {"lock_and_suspend", "Suspend", "moon", "", "default"},
        {"logout", "Logout", "logout", "", "default"},
    };
  }

  // Palette: prioritize Noctalia's active color scheme first, falling back to
  // KDE/Qt configs only if no Noctalia palette source is available.
  cfg.palette = defaultDarkPalette(cfg.pureBlackDark);
  bool loadedPalette = false;

  auto tryPaletteJson = [&](const fs::path& p, const char* sourceName) -> bool {
    if (!fs::exists(p) || !fs::is_regular_file(p)) return false;
    if (loadPaletteFromJson(p, cfg.darkMode, cfg.pureBlackDark, cfg.palette)) {
      cfg.colorSource = sourceName;
      return true;
    }
    return false;
  };

  // 1. Optional live Noctalia template JSON cache (if configured by user)
  loadedPalette = tryPaletteJson(home / ".cache/noctalia/curtain-colors.json", "noctalia-cache");

  // 2. Active Noctalia theme source from ~/.local/state/noctalia/settings.toml
  if (!loadedPalette && themeSource == "community" && !communityPalette.empty()) {
    fs::path commDir = home / ".local/state/noctalia/community-palettes";
    loadedPalette = tryPaletteJson(commDir / (communityPalette + ".json"), "noctalia-community") ||
                    tryPaletteJson(commDir / (urlEncodeFilename(communityPalette) + ".json"), "noctalia-community");
  }
  if (!loadedPalette && themeSource == "custom" && !customPalette.empty()) {
    fs::path palDir = home / ".config/noctalia/palettes";
    loadedPalette = tryPaletteJson(palDir / (customPalette + ".json"), "noctalia-custom") ||
                    tryPaletteJson(palDir / (urlEncodeFilename(customPalette) + ".json"), "noctalia-custom");
  }

  // 3. Noctalia's live template-generated scheme (tracks wallpaper/m3-rainbow & mode changes live)
  if (!loadedPalette &&
      loadPaletteFromNoctaliaQtScheme(home / ".config/qt6ct/colors/noctalia.conf", cfg.pureBlackDark, cfg.palette,
                                      cfg.darkMode)) {
    cfg.colorSource = "noctalia-template";
    loadedPalette = true;
  }
  if (!loadedPalette &&
      loadPaletteFromNoctaliaQtScheme(home / ".config/qt5ct/colors/noctalia.conf", cfg.pureBlackDark, cfg.palette,
                                      cfg.darkMode)) {
    cfg.colorSource = "noctalia-template";
    loadedPalette = true;
  }

  // 4. Fallback: newest custom palette JSON in ~/.config/noctalia/palettes/
  if (!loadedPalette) {
    fs::path palDir = home / ".config/noctalia/palettes";
    if (fs::exists(palDir) && fs::is_directory(palDir)) {
      fs::path newest;
      fs::file_time_type newestTime{};
      for (const auto& entry : fs::directory_iterator(palDir)) {
        if (entry.is_regular_file() && entry.path().extension() == ".json") {
          auto t = entry.last_write_time();
          if (newest.empty() || t > newestTime) {
            newest = entry.path();
            newestTime = t;
          }
        }
      }
      if (!newest.empty()) {
        loadedPalette = tryPaletteJson(newest, "noctalia-palette");
      }
    }
  }

  // 5. Fallback: KDE/Qt color configs
  if (!loadedPalette) {
    const char* qtThemeEnv = std::getenv("QT_QPA_PLATFORMTHEME");
    std::string qtTheme = qtThemeEnv ? std::string(qtThemeEnv) : std::string{};

    if (qtTheme == "qt6ct") {
      if (loadPaletteFromQtCtConf(home / ".config/qt6ct/qt6ct.conf", true, cfg.palette, cfg.darkMode)) {
        cfg.colorSource = "qt6ct";
        loadedPalette = true;
      }
    } else if (qtTheme == "qt5ct") {
      if (loadPaletteFromQtCtConf(home / ".config/qt5ct/qt5ct.conf", true, cfg.palette, cfg.darkMode)) {
        cfg.colorSource = "qt5ct";
        loadedPalette = true;
      }
    }

    if (!loadedPalette && loadPaletteFromKdeGlobals(home, cfg.palette, cfg.darkMode, cfg.fontFamily)) {
      cfg.colorSource = "kdeglobals";
      loadedPalette = true;
    }
    if (!loadedPalette && loadPaletteFromQtCtConf(home / ".config/qt6ct/qt6ct.conf", false, cfg.palette, cfg.darkMode)) {
      cfg.colorSource = "qt6ct";
      loadedPalette = true;
    }
    if (!loadedPalette && loadPaletteFromQtCtConf(home / ".config/qt5ct/qt5ct.conf", false, cfg.palette, cfg.darkMode)) {
      cfg.colorSource = "qt5ct";
      loadedPalette = true;
    }
  }

  reloadWeatherCache(cfg);
  return cfg;
}

void runSessionAction(const SessionAction& action) {
  pid_t pid = fork();
  if (pid != 0) return;

  setsid();
  if (!action.command.empty()) {
    execl("/bin/sh", "sh", "-c", action.command.c_str(), nullptr);
    _exit(127);
  }

  std::string ipcName = action.action;
  std::replace(ipcName.begin(), ipcName.end(), '_', '-');
  execlp("noctalia", "noctalia", "msg", "session", ipcName.c_str(), nullptr);

  // Fallbacks if noctalia CLI is unavailable
  if (action.action == "shutdown") {
    execlp("systemctl", "systemctl", "poweroff", nullptr);
  } else if (action.action == "reboot") {
    execlp("systemctl", "systemctl", "reboot", nullptr);
  } else if (action.action == "suspend" || action.action == "lock_and_suspend") {
    execlp("systemctl", "systemctl", "suspend", nullptr);
  }
  _exit(127);
}
