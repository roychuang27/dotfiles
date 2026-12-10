#include "inhibitor.hpp"

#include <gio/gio.h>
#include <gio/gunixfdlist.h>
#include <unistd.h>

SleepInhibitor::~SleepInhibitor() {
  release();
}

bool SleepInhibitor::acquire() {
  if (fd_ >= 0) {
    return true;
  }

  GError* err = nullptr;
  GDBusConnection* conn = g_bus_get_sync(G_BUS_TYPE_SYSTEM, nullptr, &err);
  if (!conn) {
    g_clear_error(&err);
    return false;
  }

  GUnixFDList* outFdList = nullptr;
  GVariant* res = g_dbus_connection_call_with_unix_fd_list_sync(
      conn,
      "org.freedesktop.login1",
      "/org/freedesktop/login1",
      "org.freedesktop.login1.Manager",
      "Inhibit",
      g_variant_new("(ssss)", "idle:sleep", "noctalia-curtain",
                    "Display curtain is active", "block"),
      G_VARIANT_TYPE("(h)"),
      G_DBUS_CALL_FLAGS_NONE,
      1500,
      nullptr,
      &outFdList,
      nullptr,
      &err);

  g_object_unref(conn);

  if (!res) {
    g_clear_error(&err);
    if (outFdList) {
      g_object_unref(outFdList);
    }
    return false;
  }

  gint32 fdIdx = -1;
  g_variant_get(res, "(h)", &fdIdx);
  g_variant_unref(res);

  if (!outFdList) {
    return false;
  }

  int fd = g_unix_fd_list_get(outFdList, fdIdx, &err);
  g_object_unref(outFdList);

  if (fd < 0) {
    g_clear_error(&err);
    return false;
  }

  fd_ = fd;
  return true;
}

void SleepInhibitor::release() {
  if (fd_ >= 0) {
    ::close(fd_);
    fd_ = -1;
  }
}
