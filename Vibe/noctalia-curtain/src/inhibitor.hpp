#pragma once

class SleepInhibitor {
public:
  SleepInhibitor() = default;
  ~SleepInhibitor();

  SleepInhibitor(const SleepInhibitor&) = delete;
  SleepInhibitor& operator=(const SleepInhibitor&) = delete;

  bool acquire();
  void release();
  bool active() const { return fd_ >= 0; }

private:
  int fd_ = -1;
};
