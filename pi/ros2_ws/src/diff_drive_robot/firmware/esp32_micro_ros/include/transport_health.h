#pragma once
#include <cstdint>
// Valid commands already prove the XRCE session is receiving traffic. A single
// delayed pong must not tear down an otherwise live encoder stream.
struct TransportHealth {
  uint8_t ping_failures=0, sync_failures=0;
  bool epoch_initialized=false;
  uint32_t last_good_sync=0;
  void on_sync_success(uint32_t now) {
    epoch_initialized=true; last_good_sync=now; sync_failures=0;
  }
  bool epoch_valid(uint32_t now) const {
    return epoch_initialized && uint32_t(now-last_good_sync)<=30000;
  }
  bool needs_ping(uint32_t now,uint32_t last_command,uint32_t command_timeout) {
    if(last_command && uint32_t(now-last_command)<command_timeout) {
      ping_failures=0;
      return false;
    }
    return true;
  }
  bool ping_lost(bool success) {
    ping_failures=success?0:uint8_t(ping_failures<3?ping_failures+1:3);
    return ping_failures>=3;
  }
  bool sync_lost(bool success) {
    sync_failures=success?0:uint8_t(sync_failures<3?sync_failures+1:3);
    return sync_failures>=3;
  }
};
