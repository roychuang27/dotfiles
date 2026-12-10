#include "media.hpp"

#include <curl/curl.h>
#include <gio/gio.h>
#include <playerctl/playerctl.h>

#include <cstdio>
#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <iomanip>
#include <sstream>
#include <string>
#include <thread>

namespace {

constexpr const char* kNoctaliaBus = "dev.noctalia.Mpris";
constexpr const char* kNoctaliaPath = "/dev/noctalia/Mpris";
constexpr const char* kNoctaliaIface = "dev.noctalia.Mpris";

std::string urlDecode(const std::string& in) {
  std::string out;
  out.reserve(in.size());
  for (size_t i = 0; i < in.size(); ++i) {
    if (in[i] == '%' && i + 2 < in.size()) {
      std::string hex = in.substr(i + 1, 2);
      char c = static_cast<char>(std::strtoul(hex.c_str(), nullptr, 16));
      out.push_back(c);
      i += 2;
    } else {
      out.push_back(in[i]);
    }
  }
  return out;
}

uint64_t fnv1a64(const std::string& s) {
  uint64_t h = 14695981039346656037ULL;
  for (unsigned char c : s) {
    h ^= c;
    h *= 1099511628211ULL;
  }
  return h;
}

std::string artCacheDir() {
  const char* xdg = std::getenv("XDG_CACHE_HOME");
  std::string base;
  if (xdg && *xdg) {
    base = xdg;
  } else {
    const char* home = std::getenv("HOME");
    base = (home && *home) ? (std::string(home) + "/.cache") : "/tmp";
  }
  std::string dir = base + "/noctalia-curtain/art";
  std::error_code ec;
  std::filesystem::create_directories(dir, ec);
  return dir;
}

struct CurlWriteCtx {
  std::ofstream* ofs = nullptr;
  size_t total = 0;
  static constexpr size_t kMaxBytes = 8 * 1024 * 1024;
};

size_t curlWriteCb(char* ptr, size_t size, size_t nmemb, void* userdata) {
  auto* ctx = static_cast<CurlWriteCtx*>(userdata);
  size_t bytes = size * nmemb;
  if (ctx->total + bytes > CurlWriteCtx::kMaxBytes) return 0;
  ctx->ofs->write(ptr, static_cast<std::streamsize>(bytes));
  if (!(*ctx->ofs)) return 0;
  ctx->total += bytes;
  return bytes;
}

bool downloadUrlToFile(const std::string& url, const std::string& destPath) {
  std::string tmpPath = destPath + ".tmp";
  std::ofstream ofs(tmpPath, std::ios::binary | std::ios::trunc);
  if (!ofs) return false;

  CURL* curl = curl_easy_init();
  if (!curl) return false;

  CurlWriteCtx ctx{&ofs, 0};
  curl_easy_setopt(curl, CURLOPT_URL, url.c_str());
  curl_easy_setopt(curl, CURLOPT_FOLLOWLOCATION, 1L);
  curl_easy_setopt(curl, CURLOPT_MAXREDIRS, 5L);
  curl_easy_setopt(curl, CURLOPT_TIMEOUT, 4L);
  curl_easy_setopt(curl, CURLOPT_CONNECTTIMEOUT, 3L);
  curl_easy_setopt(curl, CURLOPT_NOSIGNAL, 1L);
  curl_easy_setopt(curl, CURLOPT_USERAGENT, "noctalia-curtain/1.0");
  curl_easy_setopt(curl, CURLOPT_WRITEFUNCTION, curlWriteCb);
  curl_easy_setopt(curl, CURLOPT_WRITEDATA, &ctx);

  CURLcode res = curl_easy_perform(curl);
  long httpCode = 0;
  curl_easy_getinfo(curl, CURLINFO_RESPONSE_CODE, &httpCode);
  curl_easy_cleanup(curl);
  ofs.close();

  std::error_code ec;
  if (res == CURLE_OK && httpCode >= 200 && httpCode < 300 && ctx.total > 64) {
    std::filesystem::rename(tmpPath, destPath, ec);
    return !ec;
  }
  std::filesystem::remove(tmpPath, ec);
  return false;
}

std::string lookupString(GVariant* dict, const char* key) {
  GVariant* v = g_variant_lookup_value(dict, key, G_VARIANT_TYPE_STRING);
  if (!v) return {};
  std::string out = g_variant_get_string(v, nullptr);
  g_variant_unref(v);
  return out;
}

bool lookupBool(GVariant* dict, const char* key, bool fallback = false) {
  GVariant* v = g_variant_lookup_value(dict, key, G_VARIANT_TYPE_BOOLEAN);
  if (!v) return fallback;
  bool out = (g_variant_get_boolean(v) != FALSE);
  g_variant_unref(v);
  return out;
}

int64_t lookupInt64(GVariant* dict, const char* key, int64_t fallback = 0) {
  GVariant* v = g_variant_lookup_value(dict, key, G_VARIANT_TYPE_INT64);
  if (!v) return fallback;
  int64_t out = g_variant_get_int64(v);
  g_variant_unref(v);
  return out;
}

std::string lookupArtists(GVariant* dict) {
  GVariant* v = g_variant_lookup_value(dict, "artists", G_VARIANT_TYPE_STRING_ARRAY);
  if (!v) return {};
  gsize n = 0;
  const gchar** arr = g_variant_get_strv(v, &n);
  std::string joined;
  for (gsize i = 0; i < n; ++i) {
    if (!arr[i] || !*arr[i]) continue;
    if (!joined.empty()) joined += ", ";
    joined += arr[i];
  }
  g_free(arr);
  g_variant_unref(v);
  return joined;
}

PlayerctlPlayer* findBestPlayerFallback(std::string& outName) {
  GError* err = nullptr;
  GList* names = playerctl_list_players(&err);
  if (err) {
    g_error_free(err);
    err = nullptr;
  }
  if (!names) return nullptr;

  PlayerctlPlayer* best = nullptr;
  std::string bestName;

  for (GList* l = names; l != nullptr; l = l->next) {
    auto* pname = static_cast<PlayerctlPlayerName*>(l->data);
    if (!pname) continue;

    PlayerctlPlayer* p = playerctl_player_new_from_name(pname, &err);
    if (err) {
      g_error_free(err);
      err = nullptr;
    }
    if (!p) continue;

    PlayerctlPlaybackStatus status = PLAYERCTL_PLAYBACK_STATUS_STOPPED;
    g_object_get(p, "playback-status", &status, nullptr);

    if (status == PLAYERCTL_PLAYBACK_STATUS_PLAYING) {
      if (best) g_object_unref(best);
      best = p;
      bestName = pname->name ? pname->name : "";
      break;
    }
    if (!best && status == PLAYERCTL_PLAYBACK_STATUS_PAUSED) {
      best = p;
      bestName = pname->name ? pname->name : "";
    } else if (!best) {
      best = p;
      bestName = pname->name ? pname->name : "";
    } else {
      g_object_unref(p);
    }
  }

  g_list_free_full(names, reinterpret_cast<GDestroyNotify>(playerctl_player_name_free));
  outName = bestName;
  return best;
}

} // namespace

MediaController::MediaController() {
  static bool curlInit = false;
  if (!curlInit) {
    curl_global_init(CURL_GLOBAL_DEFAULT);
    curlInit = true;
  }
  GError* err = nullptr;
  dbus_ = g_bus_get_sync(G_BUS_TYPE_SESSION, nullptr, &err);
  if (err) {
    g_error_free(err);
    dbus_ = nullptr;
  }
}

MediaController::~MediaController() {
  if (dbus_) {
    g_object_unref(dbus_);
    dbus_ = nullptr;
  }
}

bool MediaController::consumeArtReady() {
  return artReady_.exchange(false);
}

std::string MediaController::resolveArtPath(const std::string& artUrl) {
  if (artUrl.empty()) return {};

  if (artUrl.rfind("file://", 0) == 0) {
    std::string p = urlDecode(artUrl.substr(7));
    if (std::filesystem::exists(p)) return p;
    return {};
  }

  if (artUrl.rfind("http://", 0) == 0 || artUrl.rfind("https://", 0) == 0) {
    std::ostringstream oss;
    oss << std::hex << std::setw(16) << std::setfill('0') << fnv1a64(artUrl);
    std::string cached = artCacheDir() + "/" + oss.str() + ".img";

    std::error_code ec;
    if (std::filesystem::exists(cached, ec) && std::filesystem::file_size(cached, ec) > 64) {
      return cached;
    }

    // Launch non-blocking background fetch if not already in flight or failed.
    {
      std::lock_guard<std::mutex> lk(artMu_);
      if (inFlightArt_.count(artUrl) || failedArt_.count(artUrl)) {
        return {};
      }
      inFlightArt_.insert(artUrl);
    }

    std::thread([this, artUrl, cached]() {
      bool ok = downloadUrlToFile(artUrl, cached);
      {
        std::lock_guard<std::mutex> lk(artMu_);
        inFlightArt_.erase(artUrl);
        if (!ok) failedArt_.insert(artUrl);
      }
      if (ok) {
        artReady_.store(true);
      }
    }).detach();
  }

  return {};
}

bool MediaController::pollNoctaliaDbus(MediaState& st) {
  if (!dbus_) {
    GError* err = nullptr;
    dbus_ = g_bus_get_sync(G_BUS_TYPE_SESSION, nullptr, &err);
    if (err) {
      g_error_free(err);
      dbus_ = nullptr;
      return false;
    }
  }

  GError* err = nullptr;
  GVariant* reply = g_dbus_connection_call_sync(
      dbus_,
      kNoctaliaBus,
      kNoctaliaPath,
      kNoctaliaIface,
      "GetActivePlayer",
      nullptr,
      G_VARIANT_TYPE("(ba{sv})"),
      G_DBUS_CALL_FLAGS_NONE,
      400, // 400ms timeout
      nullptr,
      &err
  );
  if (err || !reply) {
    if (err) g_error_free(err);
    return false;
  }

  gboolean hasActive = FALSE;
  GVariant* dict = nullptr;
  g_variant_get(reply, "(b@a{sv})", &hasActive, &dict);

  if (hasActive && dict) {
    st.active = true;
    st.playerName = lookupString(dict, "bus_name");
    st.identity = lookupString(dict, "identity");
    st.title = lookupString(dict, "title");
    st.artist = lookupArtists(dict);
    st.album = lookupString(dict, "album");
    st.artUrl = lookupString(dict, "art_url");
    st.artPath = resolveArtPath(st.artUrl);
    st.lengthUs = lookupInt64(dict, "length_us", 0);
    st.positionUs = lookupInt64(dict, "position_us", 0);

    std::string status = lookupString(dict, "playback_status");
    st.playing = (status == "Playing");
    st.canPrev = lookupBool(dict, "can_go_previous", false);
    st.canNext = lookupBool(dict, "can_go_next", false);
    bool canPlay = lookupBool(dict, "can_play", false);
    bool canPause = lookupBool(dict, "can_pause", false);
    st.canPlayPause = canPlay || canPause;

    if (st.title.empty()) {
      st.title = st.identity.empty() ? "Nothing playing" : st.identity;
    }
    activePlayerName_ = st.playerName;
  } else {
    activePlayerName_.clear();
  }

  if (dict) g_variant_unref(dict);
  g_variant_unref(reply);
  return true;
}

bool MediaController::callNoctaliaAction(const char* method) {
  if (!dbus_) return false;
  GError* err = nullptr;
  GVariant* reply = g_dbus_connection_call_sync(
      dbus_,
      kNoctaliaBus,
      kNoctaliaPath,
      kNoctaliaIface,
      method,
      nullptr,
      G_VARIANT_TYPE("(b)"),
      G_DBUS_CALL_FLAGS_NONE,
      400,
      nullptr,
      &err
  );
  if (err || !reply) {
    if (err) g_error_free(err);
    return false;
  }
  gboolean ok = FALSE;
  g_variant_get(reply, "(b)", &ok);
  g_variant_unref(reply);
  return ok != FALSE;
}

MediaState MediaController::pollPlayerctlFallback() {
  MediaState st;
  std::string pname;
  PlayerctlPlayer* p = findBestPlayerFallback(pname);
  if (!p) {
    activePlayerName_.clear();
    return st;
  }

  activePlayerName_ = pname;
  st.active = true;
  st.playerName = pname;

  PlayerctlPlaybackStatus status = PLAYERCTL_PLAYBACK_STATUS_STOPPED;
  gboolean canPrev = FALSE, canNext = FALSE, canPlay = FALSE, canPause = FALSE;
  g_object_get(
      p,
      "playback-status", &status,
      "can-go-previous", &canPrev,
      "can-go-next", &canNext,
      "can-play", &canPlay,
      "can-pause", &canPause,
      nullptr
  );

  st.playing = (status == PLAYERCTL_PLAYBACK_STATUS_PLAYING);
  st.canPrev = (canPrev != FALSE);
  st.canNext = (canNext != FALSE);
  st.canPlayPause = (canPlay != FALSE || canPause != FALSE);

  GError* err = nullptr;
  gchar* title = playerctl_player_get_title(p, &err);
  if (err) { g_error_free(err); err = nullptr; }
  if (title) { st.title = title; g_free(title); }

  gchar* artist = playerctl_player_get_artist(p, &err);
  if (err) { g_error_free(err); err = nullptr; }
  if (artist) { st.artist = artist; g_free(artist); }

  gchar* artUrl = playerctl_player_print_metadata_prop(p, "mpris:artUrl", &err);
  if (err) { g_error_free(err); err = nullptr; }
  if (artUrl) {
    st.artUrl = artUrl;
    st.artPath = resolveArtPath(st.artUrl);
    g_free(artUrl);
  }

  if (st.title.empty()) st.title = "Nothing playing";
  g_object_unref(p);
  return st;
}

MediaState MediaController::poll() {
  MediaState st;
  if (pollNoctaliaDbus(st)) {
    return st;
  }
  return pollPlayerctlFallback();
}

void MediaController::playPause() {
  if (callNoctaliaAction("PlayPauseActive")) return;
  std::string pname;
  if (PlayerctlPlayer* p = findBestPlayerFallback(pname)) {
    GError* err = nullptr;
    playerctl_player_play_pause(p, &err);
    if (err) g_error_free(err);
    g_object_unref(p);
  }
}

void MediaController::next() {
  if (callNoctaliaAction("NextActive")) return;
  std::string pname;
  if (PlayerctlPlayer* p = findBestPlayerFallback(pname)) {
    GError* err = nullptr;
    playerctl_player_next(p, &err);
    if (err) g_error_free(err);
    g_object_unref(p);
  }
}

void MediaController::previous() {
  if (callNoctaliaAction("PreviousActive")) return;
  std::string pname;
  if (PlayerctlPlayer* p = findBestPlayerFallback(pname)) {
    GError* err = nullptr;
    playerctl_player_previous(p, &err);
    if (err) g_error_free(err);
    g_object_unref(p);
  }
}
