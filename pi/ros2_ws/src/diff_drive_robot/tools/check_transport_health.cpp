#include <iostream>
#include "../firmware/esp32_micro_ros/include/transport_health.h"
int main() {
  bool pass=true;
  auto check=[&](bool ok,const char *s){std::cout<<(ok?"PASS ":"FAIL ")<<s<<'\n';pass &=ok;};
  TransportHealth h;
  check(!h.needs_ping(1000,900,250),"fresh commands skip redundant blocking ping");
  check(h.needs_ping(1000,0,250),"no commands still probes agent");
  check(h.needs_ping(1150,900,250),"commands at watchdog expiry do not prove liveness");
  check(!h.ping_lost(false),"one delayed pong does not destroy encoder session");
  check(!h.ping_lost(false),"second failed ping preserves session while commands stay stopped");
  check(h.ping_lost(false),"third consecutive failed ping requests reconnect");
  check(!h.ping_lost(true) && h.ping_failures==0,"successful pong resets failure count");
  h.ping_lost(false);h.ping_lost(false);
  check(!h.needs_ping(1000,950,250) && h.ping_failures==0,"fresh command resets failed-probe history");
  check(!h.needs_ping(30,UINT32_MAX-50u,250),"command liveness handles millis wrap");
  check(!h.sync_lost(false),"single failed epoch refresh preserves last synchronized session");
  check(!h.sync_lost(true) && h.sync_failures==0,"successful epoch refresh resets failure count");
  check(!h.sync_lost(false) && !h.sync_lost(false) && h.sync_lost(false),"repeated epoch refresh failures reconnect");
  check(!h.epoch_valid(10),"epoch is invalid before first successful synchronization");
  h.on_sync_success(100);
  h.sync_lost(false);
  check(h.epoch_valid(1100),"failed refresh preserves recently synchronized epoch");
  check(!h.epoch_valid(30101),"last synchronized epoch expires after bounded grace");
  h.on_sync_success(UINT32_MAX-50u);
  check(h.epoch_valid(30),"epoch validity handles millis wrap");
  return pass?0:1;
}
