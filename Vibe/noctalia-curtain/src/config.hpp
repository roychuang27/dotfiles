#pragma once

#include <string>
#include <unordered_map>
#include <vector>

struct Color {
  double r = 0.0;
  double g = 0.0;
  double b = 0.0;
  double a = 1.0;

  Color withAlpha(double alpha) const { return Color{r, g, b, a * alpha}; }
};

struct Palette {
  Color primary;
  Color onPrimary;
  Color secondary;
  Color onSecondary;
  Color tertiary;
  Color surface;
  Color onSurface;
  Color surfaceContainer;
  Color onSurfaceVariant;
  Color outlineVariant;
  Color hover;
  Color onHover;
  Color error;
};

struct SessionAction {
  std::string action;      // "shutdown", "reboot", "suspend", "lock_and_suspend", "logout", "command"
  std::string label;
  std::string glyph;       // Tabler icon key
  std::string command;     // Optional custom command
  std::string variant;     // "default", "primary", "destructive", etc.
};

struct LoginBoxConfig {
  double boxWidth = 720.0;
  double cx = -1.0;        // < 0 means default bottom-center
  double cy = -1.0;
  double placementWidth = 0.0;
  double placementHeight = 0.0;
  std::string backgroundColor = "surface_container";
  double backgroundOpacity = 0.88;
  double backgroundRadius = 12.0;
  double inputRadius = 6.0;
  bool showMedia = true;
  bool showMediaControls = true;
  bool showWeather = true;
  bool showSessionButtons = true;
  bool showUnlockHint = true;
  bool compact = false;
};

struct WeatherForecastDay {
  std::string dayLabel;    // e.g. "Thu"
  int weatherCode = 0;
  int minC = 0;
  int maxC = 0;
};

struct WeatherData {
  bool valid = false;
  int tempC = 0;
  int apparentC = 0;
  int humidity = 0;
  int weatherCode = 0;
  bool isDay = true;
  double windKmh = 0.0;
  std::string condition;
  std::string location;
  std::vector<WeatherForecastDay> forecast;
};

struct NoctaliaConfig {
  Palette palette;
  bool darkMode = true;
  bool pureBlackDark = true;
  std::string fontFamily = "Adwaita Sans";

  // Background
  std::string defaultWallpaper;
  std::unordered_map<std::string, std::string> monitorWallpapers;
  double blurIntensity = 0.5;
  double tintIntensity = 0.3;
  std::string tintColor = "surface";

  // Login box per output (key = connector name e.g. "eDP-1")
  std::unordered_map<std::string, LoginBoxConfig> loginBoxes;
  LoginBoxConfig defaultLoginBox;

  // Session actions (filtered: no "lock", lock_and_suspend -> Suspend)
  std::vector<SessionAction> sessionActions;

  // Weather cache
  WeatherData weather;

  // CLI overrides
  bool showClock = true;
  bool strictKeys = false;
  bool enableInhibit = true;
  std::string customHint;
  std::string colorSource;

  std::string wallpaperForOutput(const std::string& outputName) const;
  LoginBoxConfig loginBoxForOutput(const std::string& outputName) const;
  Color resolveRoleColor(const std::string& roleOrHex, double alpha = 1.0) const;
};

bool parseHexColor(const std::string& hex, Color& out);
NoctaliaConfig loadNoctaliaConfig();
void reloadWeatherCache(NoctaliaConfig& cfg);
void runSessionAction(const SessionAction& action);
