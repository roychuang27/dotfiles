#include "config.hpp"
#include "inhibitor.hpp"
#include "media.hpp"
#include "renderer.hpp"

#include "cursor-shape-v1-client-protocol.h"
#include "fractional-scale-v1-client-protocol.h"
#include "idle-inhibit-unstable-v1-client-protocol.h"
#include "viewporter-client-protocol.h"
#define namespace wl_namespace
#include "wlr-layer-shell-unstable-v1-client-protocol.h"
#undef namespace

#include <cairo/cairo.h>
#include <linux/input-event-codes.h>
#include <poll.h>
#include <signal.h>
#include <sys/mman.h>
#include <unistd.h>
#include <wayland-client.h>
#include <xkbcommon/xkbcommon.h>

#include <algorithm>
#include <atomic>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <memory>
#include <string>
#include <vector>

namespace {

using Clock = std::chrono::steady_clock;

std::atomic<bool> g_dismissRequested{false};
std::atomic<bool> g_immediateQuit{false};

void handleSignal(int sig) {
  if (sig == SIGUSR1) {
    g_dismissRequested.store(true);
  } else {
    g_immediateQuit.store(true);
  }
}

std::string pidFilePath() {
  const char* xdg = std::getenv("XDG_RUNTIME_DIR");
  std::string base = (xdg && *xdg) ? std::string(xdg) : std::string("/tmp");
  return base + "/noctalia-curtain.pid";
}

bool tryToggleExisting() {
  std::string path = pidFilePath();
  std::ifstream ifs(path);
  if (!ifs) return false;
  pid_t pid = 0;
  ifs >> pid;
  if (pid <= 1) return false;
  if (kill(pid, 0) == 0) {
    kill(pid, SIGUSR1);
    return true;
  }
  return false;
}

void writePidFile() {
  std::ofstream ofs(pidFilePath(), std::ios::trunc);
  if (ofs) ofs << getpid() << "\n";
}

void removePidFile() {
  std::error_code ec;
  std::filesystem::remove(pidFilePath(), ec);
}

struct ShmBuffer {
  wl_buffer* buffer = nullptr;
  void* data = nullptr;
  size_t size = 0;
  int width = 0;
  int height = 0;
  int stride = 0;
  bool busy = false;

  void destroy() {
    if (buffer) {
      wl_buffer_destroy(buffer);
      buffer = nullptr;
    }
    if (data && data != MAP_FAILED) {
      munmap(data, size);
      data = nullptr;
    }
    size = 0;
    width = height = stride = 0;
    busy = false;
  }
};

void bufferRelease(void* data, wl_buffer*) {
  auto* buf = static_cast<ShmBuffer*>(data);
  buf->busy = false;
}

const wl_buffer_listener kBufferListener = {
    .release = bufferRelease,
};

bool allocateShmBuffer(wl_shm* shm, ShmBuffer& buf, int width, int height) {
  buf.destroy();
  if (width <= 0 || height <= 0) return false;

  int stride = width * 4;
  size_t size = static_cast<size_t>(stride) * static_cast<size_t>(height);

  int fd = memfd_create("noctalia-curtain", MFD_CLOEXEC);
  if (fd < 0) return false;
  if (ftruncate(fd, static_cast<off_t>(size)) < 0) {
    close(fd);
    return false;
  }

  void* data = mmap(nullptr, size, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
  if (data == MAP_FAILED) {
    close(fd);
    return false;
  }

  wl_shm_pool* pool = wl_shm_create_pool(shm, fd, static_cast<int32_t>(size));
  close(fd);
  if (!pool) {
    munmap(data, size);
    return false;
  }

  wl_buffer* wlBuf = wl_shm_pool_create_buffer(pool, 0, width, height, stride, WL_SHM_FORMAT_ARGB8888);
  wl_shm_pool_destroy(pool);
  if (!wlBuf) {
    munmap(data, size);
    return false;
  }

  buf.buffer = wlBuf;
  buf.data = data;
  buf.size = size;
  buf.width = width;
  buf.height = height;
  buf.stride = stride;
  buf.busy = false;
  wl_buffer_add_listener(wlBuf, &kBufferListener, &buf);
  return true;
}

struct App;

struct OutputSurface {
  App* app = nullptr;
  uint32_t globalName = 0;
  wl_output* output = nullptr;
  std::string outputName;
  int32_t intScale = 1;
  uint32_t fracScale120 = 0; // 0 = not received yet

  wl_surface* surface = nullptr;
  zwlr_layer_surface_v1* layerSurface = nullptr;
  wp_viewport* viewport = nullptr;
  wp_fractional_scale_v1* fractionalScale = nullptr;
  zwp_idle_inhibitor_v1* idleInhibitor = nullptr;

  int logicalW = 0;
  int logicalH = 0;
  bool configured = false;
  bool needsRedraw = true;
  wl_callback* frameCb = nullptr;
  bool framePending = false;

  ShmBuffer buffers[3];
  CurtainRenderer renderer;
  std::vector<HitTarget> targets;

  double effectiveScale() const {
    if (fracScale120 > 0) return static_cast<double>(fracScale120) / 120.0;
    return static_cast<double>(std::max(1, intScale));
  }

  void destroy() {
    if (frameCb) { wl_callback_destroy(frameCb); frameCb = nullptr; }
    framePending = false;
    for (auto& b : buffers) b.destroy();
    if (idleInhibitor) { zwp_idle_inhibitor_v1_destroy(idleInhibitor); idleInhibitor = nullptr; }
    if (fractionalScale) { wp_fractional_scale_v1_destroy(fractionalScale); fractionalScale = nullptr; }
    if (viewport) { wp_viewport_destroy(viewport); viewport = nullptr; }
    if (layerSurface) { zwlr_layer_surface_v1_destroy(layerSurface); layerSurface = nullptr; }
    if (surface) { wl_surface_destroy(surface); surface = nullptr; }
    if (output) { wl_output_destroy(output); output = nullptr; }
  }
};

struct App {
  NoctaliaConfig cfg;
  MediaController mediaCtrl;
  MediaState media;
  SleepInhibitor sleepInhibitor;

  wl_display* display = nullptr;
  wl_registry* registry = nullptr;
  wl_compositor* compositor = nullptr;
  wl_shm* shm = nullptr;
  wl_seat* seat = nullptr;
  zwlr_layer_shell_v1* layerShell = nullptr;
  wp_viewporter* viewporter = nullptr;
  wp_fractional_scale_manager_v1* fracScaleMgr = nullptr;
  wp_cursor_shape_manager_v1* cursorShapeMgr = nullptr;
  zwp_idle_inhibit_manager_v1* idleInhibitMgr = nullptr;

  wl_keyboard* keyboard = nullptr;
  wl_pointer* pointer = nullptr;
  wp_cursor_shape_device_v1* cursorDevice = nullptr;

  xkb_context* xkbCtx = nullptr;
  xkb_keymap* xkbKeymap = nullptr;
  xkb_state* xkbState = nullptr;

  std::vector<std::unique_ptr<OutputSurface>> surfaces;

  // Pointer state
  OutputSurface* pointerSurface = nullptr;
  double pointerX = -1000.0;
  double pointerY = -1000.0;
  bool pointerDown = false;
  uint32_t lastEnterSerial = 0;
  bool pointerOverInteractive = false;

  // Animation state
  enum class Phase { FadeIn, Shown, FadeOut, Done };
  Phase phase = Phase::FadeIn;
  Clock::time_point phaseStart = Clock::now();
  double fadeAlpha = 0.0;

  bool pendingSessionAction = false;
  SessionAction chosenAction;

  void startDismiss() {
    if (phase == Phase::FadeOut || phase == Phase::Done) return;
    phase = Phase::FadeOut;
    phaseStart = Clock::now();
  }

  void markAllDirty() {
    for (auto& s : surfaces) s->needsRedraw = true;
  }

  void updateCursorShape() {
    if (!cursorDevice || !pointerSurface || lastEnterSerial == 0) return;
    bool interactive = false;
    for (const auto& t : pointerSurface->targets) {
      if (t.contains(pointerX, pointerY)) {
        interactive = true;
        break;
      }
    }
    if (interactive != pointerOverInteractive) {
      pointerOverInteractive = interactive;
      wp_cursor_shape_device_v1_set_shape(
          cursorDevice,
          lastEnterSerial,
          interactive ? WP_CURSOR_SHAPE_DEVICE_V1_SHAPE_POINTER
                      : WP_CURSOR_SHAPE_DEVICE_V1_SHAPE_DEFAULT
      );
    }
  }
};

// --- Layer surface listeners ---
void layerConfigure(void* data, zwlr_layer_surface_v1* ls, uint32_t serial, uint32_t w, uint32_t h) {
  auto* os = static_cast<OutputSurface*>(data);
  zwlr_layer_surface_v1_ack_configure(ls, serial);
  if (w > 0 && h > 0) {
    os->logicalW = static_cast<int>(w);
    os->logicalH = static_cast<int>(h);
  }
  os->configured = true;
  os->needsRedraw = true;
}

void layerClosed(void* data, zwlr_layer_surface_v1*) {
  auto* os = static_cast<OutputSurface*>(data);
  if (os && os->app) {
    os->app->phase = App::Phase::Done;
  }
}

const zwlr_layer_surface_v1_listener kLayerSurfaceListener = {
    .configure = layerConfigure,
    .closed = layerClosed,
};

// --- Fractional scale listener ---
void fracPreferredScale(void* data, wp_fractional_scale_v1*, uint32_t scale120) {
  auto* os = static_cast<OutputSurface*>(data);
  if (scale120 > 0 && os->fracScale120 != scale120) {
    os->fracScale120 = scale120;
    os->needsRedraw = true;
  }
}

const wp_fractional_scale_v1_listener kFracScaleListener = {
    .preferred_scale = fracPreferredScale,
};

// --- Output listener ---
void outputGeometry(void*, wl_output*, int32_t, int32_t, int32_t, int32_t, int32_t, const char*, const char*, int32_t) {}
void outputMode(void*, wl_output*, uint32_t, int32_t, int32_t, int32_t) {}
void outputDone(void* data, wl_output*) {
  auto* os = static_cast<OutputSurface*>(data);
  os->needsRedraw = true;
}
void outputScale(void* data, wl_output*, int32_t factor) {
  auto* os = static_cast<OutputSurface*>(data);
  os->intScale = std::max(1, factor);
  os->needsRedraw = true;
}
void outputName(void* data, wl_output*, const char* name) {
  auto* os = static_cast<OutputSurface*>(data);
  os->outputName = name ? name : "";
  os->needsRedraw = true;
}
void outputDescription(void*, wl_output*, const char*) {}

const wl_output_listener kOutputListener = {
    .geometry = outputGeometry,
    .mode = outputMode,
    .done = outputDone,
    .scale = outputScale,
    .name = outputName,
    .description = outputDescription,
};

void createLayerSurfaceForOutput(App& app, OutputSurface& os) {
  if (!app.compositor || !app.layerShell || os.surface) return;

  os.surface = wl_compositor_create_surface(app.compositor);
  if (!os.surface) return;

  os.layerSurface = zwlr_layer_shell_v1_get_layer_surface(
      app.layerShell, os.surface, os.output, ZWLR_LAYER_SHELL_V1_LAYER_OVERLAY, "noctalia-curtain"
  );
  if (!os.layerSurface) return;

  zwlr_layer_surface_v1_set_anchor(
      os.layerSurface,
      ZWLR_LAYER_SURFACE_V1_ANCHOR_TOP | ZWLR_LAYER_SURFACE_V1_ANCHOR_BOTTOM |
          ZWLR_LAYER_SURFACE_V1_ANCHOR_LEFT | ZWLR_LAYER_SURFACE_V1_ANCHOR_RIGHT
  );
  zwlr_layer_surface_v1_set_exclusive_zone(os.layerSurface, -1);
  zwlr_layer_surface_v1_set_keyboard_interactivity(
      os.layerSurface, ZWLR_LAYER_SURFACE_V1_KEYBOARD_INTERACTIVITY_EXCLUSIVE
  );
  zwlr_layer_surface_v1_set_size(os.layerSurface, 0, 0);
  zwlr_layer_surface_v1_add_listener(os.layerSurface, &kLayerSurfaceListener, &os);

  if (app.viewporter) {
    os.viewport = wp_viewporter_get_viewport(app.viewporter, os.surface);
  }
  if (app.fracScaleMgr) {
    os.fractionalScale = wp_fractional_scale_manager_v1_get_fractional_scale(app.fracScaleMgr, os.surface);
    wp_fractional_scale_v1_add_listener(os.fractionalScale, &kFracScaleListener, &os);
  }
  if (app.cfg.enableInhibit && app.idleInhibitMgr) {
    os.idleInhibitor = zwp_idle_inhibit_manager_v1_create_inhibitor(app.idleInhibitMgr, os.surface);
  }

  wl_surface_commit(os.surface);
}

// --- Keyboard listeners ---
void kbKeymap(void* data, wl_keyboard*, uint32_t format, int32_t fd, uint32_t size) {
  auto* app = static_cast<App*>(data);
  if (format != WL_KEYBOARD_KEYMAP_FORMAT_XKB_V1) {
    close(fd);
    return;
  }
  void* map = mmap(nullptr, size, PROT_READ, MAP_PRIVATE, fd, 0);
  close(fd);
  if (map == MAP_FAILED) return;

  if (app->xkbState) { xkb_state_unref(app->xkbState); app->xkbState = nullptr; }
  if (app->xkbKeymap) { xkb_keymap_unref(app->xkbKeymap); app->xkbKeymap = nullptr; }

  app->xkbKeymap = xkb_keymap_new_from_string(
      app->xkbCtx, static_cast<const char*>(map), XKB_KEYMAP_FORMAT_TEXT_V1, XKB_KEYMAP_COMPILE_NO_FLAGS
  );
  munmap(map, size);
  if (app->xkbKeymap) {
    app->xkbState = xkb_state_new(app->xkbKeymap);
  }
}

void kbEnter(void*, wl_keyboard*, uint32_t, wl_surface*, wl_array*) {}
void kbLeave(void*, wl_keyboard*, uint32_t, wl_surface*) {}

bool isIgnoredKey(xkb_keysym_t sym) {
  switch (sym) {
    case XKB_KEY_Shift_L:
    case XKB_KEY_Shift_R:
    case XKB_KEY_Control_L:
    case XKB_KEY_Control_R:
    case XKB_KEY_Alt_L:
    case XKB_KEY_Alt_R:
    case XKB_KEY_Meta_L:
    case XKB_KEY_Meta_R:
    case XKB_KEY_Super_L:
    case XKB_KEY_Super_R:
    case XKB_KEY_Hyper_L:
    case XKB_KEY_Hyper_R:
    case XKB_KEY_Caps_Lock:
    case XKB_KEY_Num_Lock:
    case XKB_KEY_Scroll_Lock:
    case XKB_KEY_ISO_Level3_Shift:
    case XKB_KEY_XF86AudioRaiseVolume:
    case XKB_KEY_XF86AudioLowerVolume:
    case XKB_KEY_XF86AudioMute:
    case XKB_KEY_XF86AudioMicMute:
    case XKB_KEY_XF86MonBrightnessUp:
    case XKB_KEY_XF86MonBrightnessDown:
      return true;
    default:
      return false;
  }
}

void kbKey(void* data, wl_keyboard*, uint32_t, uint32_t, uint32_t key, uint32_t state) {
  auto* app = static_cast<App*>(data);
  if (state != WL_KEYBOARD_KEY_STATE_PRESSED) return;
  if (!app->xkbState) {
    app->startDismiss();
    return;
  }

  xkb_keysym_t sym = xkb_state_key_get_one_sym(app->xkbState, key + 8);

  // Media keys work directly on the curtain without dismissing it
  if (sym == XKB_KEY_XF86AudioPlay || sym == XKB_KEY_XF86AudioPause) {
    app->mediaCtrl.playPause();
    app->media = app->mediaCtrl.poll();
    app->markAllDirty();
    return;
  }
  if (sym == XKB_KEY_XF86AudioNext) {
    app->mediaCtrl.next();
    app->media = app->mediaCtrl.poll();
    app->markAllDirty();
    return;
  }
  if (sym == XKB_KEY_XF86AudioPrev) {
    app->mediaCtrl.previous();
    app->media = app->mediaCtrl.poll();
    app->markAllDirty();
    return;
  }

  if (isIgnoredKey(sym)) return;

  if (app->cfg.strictKeys) {
    if (sym == XKB_KEY_Escape || sym == XKB_KEY_Return || sym == XKB_KEY_KP_Enter || sym == XKB_KEY_space) {
      app->startDismiss();
    }
  } else {
    app->startDismiss();
  }
}

void kbModifiers(void* data, wl_keyboard*, uint32_t, uint32_t depressed, uint32_t latched, uint32_t locked, uint32_t group) {
  auto* app = static_cast<App*>(data);
  if (app->xkbState) {
    xkb_state_update_mask(app->xkbState, depressed, latched, locked, 0, 0, group);
  }
}

void kbRepeatInfo(void*, wl_keyboard*, int32_t, int32_t) {}

const wl_keyboard_listener kKeyboardListener = {
    .keymap = kbKeymap,
    .enter = kbEnter,
    .leave = kbLeave,
    .key = kbKey,
    .modifiers = kbModifiers,
    .repeat_info = kbRepeatInfo,
};

// --- Pointer listeners ---
void ptrEnter(void* data, wl_pointer*, uint32_t serial, wl_surface* surf, wl_fixed_t sx, wl_fixed_t sy) {
  auto* app = static_cast<App*>(data);
  app->lastEnterSerial = serial;
  app->pointerSurface = nullptr;
  for (auto& os : app->surfaces) {
    if (os->surface == surf) {
      app->pointerSurface = os.get();
      break;
    }
  }
  app->pointerX = wl_fixed_to_double(sx);
  app->pointerY = wl_fixed_to_double(sy);
  app->pointerOverInteractive = false;
  if (app->cursorDevice) {
    wp_cursor_shape_device_v1_set_shape(app->cursorDevice, serial, WP_CURSOR_SHAPE_DEVICE_V1_SHAPE_DEFAULT);
  }
  app->updateCursorShape();
  if (app->pointerSurface) app->pointerSurface->needsRedraw = true;
}

void ptrLeave(void* data, wl_pointer*, uint32_t, wl_surface*) {
  auto* app = static_cast<App*>(data);
  if (app->pointerSurface) app->pointerSurface->needsRedraw = true;
  app->pointerSurface = nullptr;
  app->pointerX = -1000.0;
  app->pointerY = -1000.0;
  app->pointerDown = false;
  app->pointerOverInteractive = false;
}

void ptrMotion(void* data, wl_pointer*, uint32_t, wl_fixed_t sx, wl_fixed_t sy) {
  auto* app = static_cast<App*>(data);
  app->pointerX = wl_fixed_to_double(sx);
  app->pointerY = wl_fixed_to_double(sy);
  app->updateCursorShape();
  if (app->pointerSurface) app->pointerSurface->needsRedraw = true;
}

void ptrButton(void* data, wl_pointer*, uint32_t, uint32_t, uint32_t button, uint32_t state) {
  auto* app = static_cast<App*>(data);
  if (button != BTN_LEFT) return;

  if (state == WL_POINTER_BUTTON_STATE_PRESSED) {
    app->pointerDown = true;
    if (app->pointerSurface) app->pointerSurface->needsRedraw = true;
  } else if (state == WL_POINTER_BUTTON_STATE_RELEASED) {
    bool wasDown = app->pointerDown;
    app->pointerDown = false;
    if (app->pointerSurface) app->pointerSurface->needsRedraw = true;
    if (!wasDown || !app->pointerSurface) return;

    for (const auto& t : app->pointerSurface->targets) {
      if (!t.contains(app->pointerX, app->pointerY)) continue;
      switch (t.kind) {
        case HitKind::Unlock:
          app->startDismiss();
          return;
        case HitKind::MediaPrev:
          app->mediaCtrl.previous();
          app->media = app->mediaCtrl.poll();
          app->markAllDirty();
          return;
        case HitKind::MediaPlayPause:
          app->mediaCtrl.playPause();
          app->media = app->mediaCtrl.poll();
          app->markAllDirty();
          return;
        case HitKind::MediaNext:
          app->mediaCtrl.next();
          app->media = app->mediaCtrl.poll();
          app->markAllDirty();
          return;
        case HitKind::SessionAction:
          if (t.index >= 0 && t.index < static_cast<int>(app->cfg.sessionActions.size())) {
            app->pendingSessionAction = true;
            app->chosenAction = app->cfg.sessionActions[t.index];
            app->startDismiss();
          }
          return;
        case HitKind::None:
          break;
      }
    }
  }
}

void ptrAxis(void*, wl_pointer*, uint32_t, uint32_t, wl_fixed_t) {}
void ptrFrame(void*, wl_pointer*) {}
void ptrAxisSource(void*, wl_pointer*, uint32_t) {}
void ptrAxisStop(void*, wl_pointer*, uint32_t, uint32_t) {}
void ptrAxisDiscrete(void*, wl_pointer*, uint32_t, int32_t) {}
void ptrAxisValue120(void*, wl_pointer*, uint32_t, int32_t) {}
void ptrAxisRelativeDirection(void*, wl_pointer*, uint32_t, uint32_t) {}

const wl_pointer_listener kPointerListener = {
    .enter = ptrEnter,
    .leave = ptrLeave,
    .motion = ptrMotion,
    .button = ptrButton,
    .axis = ptrAxis,
    .frame = ptrFrame,
    .axis_source = ptrAxisSource,
    .axis_stop = ptrAxisStop,
    .axis_discrete = ptrAxisDiscrete,
    .axis_value120 = ptrAxisValue120,
    .axis_relative_direction = ptrAxisRelativeDirection,
};

// --- Seat listener ---
void seatCapabilities(void* data, wl_seat* seat, uint32_t caps) {
  auto* app = static_cast<App*>(data);
  if ((caps & WL_SEAT_CAPABILITY_KEYBOARD) && !app->keyboard) {
    app->keyboard = wl_seat_get_keyboard(seat);
    wl_keyboard_add_listener(app->keyboard, &kKeyboardListener, app);
  }
  if ((caps & WL_SEAT_CAPABILITY_POINTER) && !app->pointer) {
    app->pointer = wl_seat_get_pointer(seat);
    wl_pointer_add_listener(app->pointer, &kPointerListener, app);
    if (app->cursorShapeMgr && !app->cursorDevice) {
      app->cursorDevice = wp_cursor_shape_manager_v1_get_pointer(app->cursorShapeMgr, app->pointer);
    }
  }
}

void seatName(void*, wl_seat*, const char*) {}

const wl_seat_listener kSeatListener = {
    .capabilities = seatCapabilities,
    .name = seatName,
};

// --- Registry listeners ---
void regGlobal(void* data, wl_registry* reg, uint32_t name, const char* iface, uint32_t version) {
  auto* app = static_cast<App*>(data);
  if (std::strcmp(iface, wl_compositor_interface.name) == 0) {
    app->compositor = static_cast<wl_compositor*>(wl_registry_bind(reg, name, &wl_compositor_interface, std::min(version, 4u)));
  } else if (std::strcmp(iface, wl_shm_interface.name) == 0) {
    app->shm = static_cast<wl_shm*>(wl_registry_bind(reg, name, &wl_shm_interface, 1));
  } else if (std::strcmp(iface, zwlr_layer_shell_v1_interface.name) == 0) {
    app->layerShell = static_cast<zwlr_layer_shell_v1*>(
        wl_registry_bind(reg, name, &zwlr_layer_shell_v1_interface, std::min(version, 4u))
    );
  } else if (std::strcmp(iface, wl_seat_interface.name) == 0) {
    app->seat = static_cast<wl_seat*>(wl_registry_bind(reg, name, &wl_seat_interface, std::min(version, 7u)));
    wl_seat_add_listener(app->seat, &kSeatListener, app);
  } else if (std::strcmp(iface, wp_viewporter_interface.name) == 0) {
    app->viewporter = static_cast<wp_viewporter*>(wl_registry_bind(reg, name, &wp_viewporter_interface, 1));
  } else if (std::strcmp(iface, wp_fractional_scale_manager_v1_interface.name) == 0) {
    app->fracScaleMgr = static_cast<wp_fractional_scale_manager_v1*>(
        wl_registry_bind(reg, name, &wp_fractional_scale_manager_v1_interface, 1)
    );
  } else if (std::strcmp(iface, wp_cursor_shape_manager_v1_interface.name) == 0) {
    app->cursorShapeMgr = static_cast<wp_cursor_shape_manager_v1*>(
        wl_registry_bind(reg, name, &wp_cursor_shape_manager_v1_interface, 1)
    );
    if (app->pointer && !app->cursorDevice) {
      app->cursorDevice = wp_cursor_shape_manager_v1_get_pointer(app->cursorShapeMgr, app->pointer);
    }
  } else if (std::strcmp(iface, zwp_idle_inhibit_manager_v1_interface.name) == 0) {
    app->idleInhibitMgr = static_cast<zwp_idle_inhibit_manager_v1*>(
        wl_registry_bind(reg, name, &zwp_idle_inhibit_manager_v1_interface, 1)
    );
  } else if (std::strcmp(iface, wl_output_interface.name) == 0) {
    auto os = std::make_unique<OutputSurface>();
    os->app = app;
    os->globalName = name;
    os->output = static_cast<wl_output*>(wl_registry_bind(reg, name, &wl_output_interface, std::min(version, 4u)));
    wl_output_add_listener(os->output, &kOutputListener, os.get());
    app->surfaces.push_back(std::move(os));
  }
}

void regGlobalRemove(void* data, wl_registry*, uint32_t name) {
  auto* app = static_cast<App*>(data);
  for (auto it = app->surfaces.begin(); it != app->surfaces.end(); ++it) {
    if ((*it)->globalName == name) {
      if (app->pointerSurface == it->get()) app->pointerSurface = nullptr;
      (*it)->destroy();
      app->surfaces.erase(it);
      break;
    }
  }
}

const wl_registry_listener kRegistryListener = {
    .global = regGlobal,
    .global_remove = regGlobalRemove,
};

void frameDone(void* data, wl_callback* cb, uint32_t) {
  auto* os = static_cast<OutputSurface*>(data);
  if (cb) wl_callback_destroy(cb);
  if (os->frameCb == cb) os->frameCb = nullptr;
  os->framePending = false;
  os->needsRedraw = true;
}

const wl_callback_listener kFrameListener = {
    .done = frameDone,
};

void renderOutput(App& app, OutputSurface& os, double timeSec) {
  if (!os.configured || os.logicalW <= 0 || os.logicalH <= 0 || !app.shm) return;

  const double scale = os.effectiveScale();
  const int physW = std::max(1, static_cast<int>(std::lround(os.logicalW * scale)));
  const int physH = std::max(1, static_cast<int>(std::lround(os.logicalH * scale)));

  // Pick a free buffer (triple-buffered for smooth high-refresh pacing)
  ShmBuffer* buf = nullptr;
  for (auto& b : os.buffers) {
    if (!b.busy) {
      buf = &b;
      break;
    }
  }
  if (!buf) return;

  if (buf->width != physW || buf->height != physH || !buf->buffer) {
    if (!allocateShmBuffer(app.shm, *buf, physW, physH)) return;
  }

  os.renderer.prepareWallpaper(app.cfg.wallpaperForOutput(os.outputName), physW, physH, app.cfg);

  cairo_surface_t* csurf = cairo_image_surface_create_for_data(
      static_cast<unsigned char*>(buf->data), CAIRO_FORMAT_ARGB32, physW, physH, buf->stride
  );
  cairo_t* cr = cairo_create(csurf);

  cairo_scale(cr, static_cast<double>(physW) / os.logicalW, static_cast<double>(physH) / os.logicalH);

  const double hx = (app.pointerSurface == &os) ? app.pointerX : -1000.0;
  const double hy = (app.pointerSurface == &os) ? app.pointerY : -1000.0;
  const bool pdown = (app.pointerSurface == &os) && app.pointerDown;

  os.renderer.render(
      cr, os.logicalW, os.logicalH, os.outputName, app.cfg, app.media, timeSec,
      hx, hy, pdown, app.fadeAlpha, os.targets
  );

  cairo_destroy(cr);
  cairo_surface_destroy(csurf);

  if (os.viewport) {
    wp_viewport_set_destination(os.viewport, os.logicalW, os.logicalH);
  } else {
    wl_surface_set_buffer_scale(os.surface, std::max(1, os.intScale));
  }

  // Request compositor vsync callback before committing so animation locks to native refresh rate
  if (os.frameCb) {
    wl_callback_destroy(os.frameCb);
    os.frameCb = nullptr;
  }
  os.frameCb = wl_surface_frame(os.surface);
  wl_callback_add_listener(os.frameCb, &kFrameListener, &os);
  os.framePending = true;

  buf->busy = true;
  wl_surface_attach(os.surface, buf->buffer, 0, 0);
  wl_surface_damage_buffer(os.surface, 0, 0, physW, physH);
  wl_surface_commit(os.surface);
  os.needsRedraw = false;
}

void printHelp() {
  std::cout << "noctalia-curtain — Passwordless display curtain blending Noctalia + Silent SDDM\n\n"
            << "Usage: noctalia-curtain [options]\n\n"
            << "Options:\n"
            << "  --toggle          If already running, smoothly dismiss it instead of opening\n"
            << "                    (default behavior when invoked while active)\n"
            << "  --clock           Show the top-left clock and date (default: on)\n"
            << "  --no-clock        Hide the top-left clock and date\n"
            << "  --no-inhibit      Do not inhibit system idle/sleep while active\n"
            << "  --strict-keys     Only dismiss on Space, Enter, or Escape (not arbitrary keys)\n"
            << "  --blur <0.0-1.0>  Override background blur intensity (default from Noctalia)\n"
            << "  --tint <0.0-1.0>  Override background tint intensity (default from Noctalia)\n"
            << "  --hint <text>     Optional custom bottom-left prompt text\n"
            << "  -h, --help        Show this help\n";
}

} // namespace

int main(int argc, char** argv) {
  bool showClock = true;
  bool strictKeys = false;
  bool enableInhibit = true;
  double blurOverride = -1.0;
  double tintOverride = -1.0;
  std::string customHint;

  for (int i = 1; i < argc; ++i) {
    std::string arg = argv[i];
    if (arg == "-h" || arg == "--help") {
      printHelp();
      return 0;
    } else if (arg == "--toggle") {
      // Default behavior already toggles existing instance
    } else if (arg == "--clock") {
      showClock = true;
    } else if (arg == "--no-clock") {
      showClock = false;
    } else if (arg == "--no-inhibit") {
      enableInhibit = false;
    } else if (arg == "--strict-keys") {
      strictKeys = true;
    } else if (arg == "--blur" && i + 1 < argc) {
      blurOverride = std::clamp(std::atof(argv[++i]), 0.0, 1.0);
    } else if (arg == "--tint" && i + 1 < argc) {
      tintOverride = std::clamp(std::atof(argv[++i]), 0.0, 1.0);
    } else if (arg == "--hint" && i + 1 < argc) {
      customHint = argv[++i];
    }
  }

  // Single-instance toggle: if already running, dismiss it smoothly and exit.
  if (tryToggleExisting()) {
    return 0;
  }

  signal(SIGUSR1, handleSignal);
  signal(SIGINT, handleSignal);
  signal(SIGTERM, handleSignal);

  CurtainRenderer::initFonts();

  App app;
  app.cfg = loadNoctaliaConfig();
  app.cfg.showClock = showClock;
  app.cfg.strictKeys = strictKeys;
  app.cfg.enableInhibit = enableInhibit;
  app.cfg.customHint = customHint;
  if (blurOverride >= 0.0) app.cfg.blurIntensity = blurOverride;
  if (tintOverride >= 0.0) app.cfg.tintIntensity = tintOverride;

  if (app.cfg.enableInhibit) {
    app.sleepInhibitor.acquire();
  }

  app.media = app.mediaCtrl.poll();
  app.xkbCtx = xkb_context_new(XKB_CONTEXT_NO_FLAGS);

  app.display = wl_display_connect(nullptr);
  if (!app.display) {
    std::cerr << "noctalia-curtain: failed to connect to Wayland display\n";
    return 1;
  }

  app.registry = wl_display_get_registry(app.display);
  wl_registry_add_listener(app.registry, &kRegistryListener, &app);
  wl_display_roundtrip(app.display);
  wl_display_roundtrip(app.display); // Receive wl_output names & modes

  if (!app.compositor || !app.shm || !app.layerShell) {
    std::cerr << "noctalia-curtain: compositor missing wl_compositor, wl_shm, or zwlr_layer_shell_v1\n";
    wl_display_disconnect(app.display);
    return 1;
  }

  if (app.surfaces.empty()) {
    std::cerr << "noctalia-curtain: no Wayland outputs found\n";
    wl_display_disconnect(app.display);
    return 1;
  }

  for (auto& os : app.surfaces) {
    createLayerSurfaceForOutput(app, *os);
  }
  wl_display_roundtrip(app.display);

  writePidFile();

  app.phase = App::Phase::FadeIn;
  auto animOrigin = Clock::now();
  app.phaseStart = animOrigin;
  auto lastPoll = animOrigin;
  constexpr double kFadeInMs = 180.0;
  constexpr double kFadeOutMs = 150.0;

  int wlFd = wl_display_get_fd(app.display);

  while (app.phase != App::Phase::Done && !g_immediateQuit.load()) {
    if (g_dismissRequested.exchange(false)) {
      app.startDismiss();
    }

    auto now = Clock::now();
    double timeSec = std::chrono::duration<double>(now - animOrigin).count();

    // Update fade animation
    if (app.phase == App::Phase::FadeIn) {
      double t = std::chrono::duration<double, std::milli>(now - app.phaseStart).count() / kFadeInMs;
      if (t >= 1.0) {
        app.fadeAlpha = 1.0;
        app.phase = App::Phase::Shown;
      } else {
        double inv = 1.0 - t;
        app.fadeAlpha = 1.0 - inv * inv * inv; // cubic ease-out
      }
      app.markAllDirty();
    } else if (app.phase == App::Phase::FadeOut) {
      double t = std::chrono::duration<double, std::milli>(now - app.phaseStart).count() / kFadeOutMs;
      if (t >= 1.0) {
        app.fadeAlpha = 0.0;
        app.phase = App::Phase::Done;
        break;
      } else {
        app.fadeAlpha = (1.0 - t) * (1.0 - t); // quad ease-in
      }
      app.markAllDirty();
    }

    // Periodic 1s refresh of Noctalia MPRIS, weather cache, and clock
    // (or immediate refresh when async album art finishes downloading)
    bool artJustLoaded = app.mediaCtrl.consumeArtReady();
    if (artJustLoaded || std::chrono::duration<double>(now - lastPoll).count() >= 1.0) {
      if (!artJustLoaded) lastPoll = now;
      app.media = app.mediaCtrl.poll();
      if (!artJustLoaded) reloadWeatherCache(app.cfg);
      app.markAllDirty();
    }

    // Render any dirty configured surfaces that are ready for the next vsync frame
    bool anyPending = false;
    for (auto& os : app.surfaces) {
      if (os->configured && os->needsRedraw && !os->framePending) {
        renderOutput(app, *os, timeSec);
      }
      if (os->framePending) anyPending = true;
    }

    // Flush Wayland requests
    while (wl_display_prepare_read(app.display) != 0) {
      wl_display_dispatch_pending(app.display);
    }
    wl_display_flush(app.display);

    // Block on Wayland fd so we wake immediately on compositor vsync (wl_surface_frame);
    // keep a short fallback timeout if no frame callback is active yet.
    int timeoutMs = anyPending ? 50 : 8;

    pollfd pfd{};
    pfd.fd = wlFd;
    pfd.events = POLLIN;
    int ret = poll(&pfd, 1, timeoutMs);
    if (ret > 0) {
      wl_display_read_events(app.display);
      wl_display_dispatch_pending(app.display);
    } else {
      wl_display_cancel_read(app.display);
    }
  }

  removePidFile();

  // Release sleep/idle inhibitors before cleanup/session actions
  app.sleepInhibitor.release();

  // Clean up Wayland resources
  for (auto& os : app.surfaces) os->destroy();
  app.surfaces.clear();
  if (app.cursorDevice) wp_cursor_shape_device_v1_destroy(app.cursorDevice);
  if (app.pointer) wl_pointer_destroy(app.pointer);
  if (app.keyboard) wl_keyboard_destroy(app.keyboard);
  if (app.xkbState) xkb_state_unref(app.xkbState);
  if (app.xkbKeymap) xkb_keymap_unref(app.xkbKeymap);
  if (app.xkbCtx) xkb_context_unref(app.xkbCtx);
  if (app.idleInhibitMgr) zwp_idle_inhibit_manager_v1_destroy(app.idleInhibitMgr);
  if (app.cursorShapeMgr) wp_cursor_shape_manager_v1_destroy(app.cursorShapeMgr);
  if (app.fracScaleMgr) wp_fractional_scale_manager_v1_destroy(app.fracScaleMgr);
  if (app.viewporter) wp_viewporter_destroy(app.viewporter);
  if (app.layerShell) zwlr_layer_shell_v1_destroy(app.layerShell);
  if (app.seat) wl_seat_destroy(app.seat);
  if (app.shm) wl_shm_destroy(app.shm);
  if (app.compositor) wl_compositor_destroy(app.compositor);
  if (app.registry) wl_registry_destroy(app.registry);
  wl_display_disconnect(app.display);

  if (app.pendingSessionAction) {
    runSessionAction(app.chosenAction);
  }
  return 0;
}
