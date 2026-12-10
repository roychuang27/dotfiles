#pragma once

#include <atomic>
#include <cstdint>
#include <mutex>
#include <string>
#include <unordered_set>

typedef struct _GDBusConnection GDBusConnection;

struct MediaState {
  bool active = false;
  bool playing = false;
  bool canPrev = false;
  bool canNext = false;
  bool canPlayPause = false;
  std::string playerName; // bus_name or playerctl name
  std::string identity;   // e.g. "YT Music", "Brave"
  std::string title;
  std::string artist;
  std::string album;
  std::string artUrl;     // Raw mpris:artUrl (file:// or http(s)://)
  std::string artPath;    // Local filesystem path once ready
  int64_t lengthUs = 0;
  int64_t positionUs = 0;
};

class MediaController {
public:
  MediaController();
  ~MediaController();

  MediaState poll();
  void playPause();
  void next();
  void previous();

  // Returns true (and clears flag) when an async remote album art download completes.
  bool consumeArtReady();

private:
  bool pollNoctaliaDbus(MediaState& out);
  bool callNoctaliaAction(const char* method);
  MediaState pollPlayerctlFallback();
  std::string resolveArtPath(const std::string& artUrl);

  GDBusConnection* dbus_ = nullptr;
  std::string activePlayerName_;
  std::mutex artMu_;
  std::unordered_set<std::string> inFlightArt_;
  std::unordered_set<std::string> failedArt_;
  std::atomic<bool> artReady_{false};
};
