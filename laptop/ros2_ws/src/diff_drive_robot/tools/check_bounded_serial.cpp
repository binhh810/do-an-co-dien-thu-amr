#include <iostream>
#include <vector>
#include <utility>
#include "../firmware/esp32_micro_ros/include/bounded_serial_read.h"
struct FakeSerial {
  uint64_t now=0;
  std::vector<std::pair<uint64_t,uint8_t>> data;
  size_t consumed=0;
  int available() const {
    size_t n=consumed;
    while(n<data.size() && data[n].first<=now) ++n;
    return int(n-consumed);
  }
  size_t read(uint8_t *b,size_t len) {
    const size_t n=std::min(len,size_t(available()));
    for(size_t i=0;i<n;++i) b[i]=data[consumed++].second;
    return n;
  }
};
int main() {
  bool pass=true;
  auto check=[&](bool ok,const char *label){std::cout<<(ok?"PASS ":"FAIL ")<<label<<'\n';pass &=ok;};
  FakeSerial legacy;legacy.data={{90,1},{180,2},{270,3},{360,4},{450,5}};
  uint8_t buffer[8]{};
  // Model ESP-IDF 4.4 uart_read_bytes(): each ringbuffer receive reuses
  // ticks_to_wait. In this regression case each arriving chunk is one byte.
  size_t old_n=0;
  for(;old_n<5;old_n++) {
    const auto start=legacy.now;
    while(!legacy.available() && legacy.now-start<100) ++legacy.now;
    if(!legacy.available()) break;
    legacy.read(buffer+old_n,1);
  }
  check(old_n==5 && legacy.now==450,"reproduce old 100 ms read lasting 450 ms with spaced bytes");
  FakeSerial s;s.data=legacy.data;
  auto read=[&](size_t len,int timeout) {
    return bounded_serial_read(s,buffer,len,timeout,[&](){return uint32_t(s.now);},[&](){++s.now;});
  };
  check(read(5,100)==1 && s.now==90 && buffer[0]==1,"return partial data immediately instead of waiting to fill buffer");
  check(read(4,10)==0 && s.now==100,"remaining XRCE deadline remains bounded");
  check(read(5,0)==0 && s.now==100,"empty nonblocking poll returns immediately");
  s.now=180;
  check(read(5,0)==1 && s.now==180 && buffer[0]==2,"nonblocking poll drains available data");
  check(read(0,100)==0 && s.now==180,"zero length read never waits");
  s.data.clear();s.consumed=0;s.now=UINT32_MAX-5ull;
  const auto before=s.now;
  check(read(5,10)==0 && s.now-before==10,"deadline handles millis counter wrap");
  check(read(5,-1)==0,"negative timeout is nonblocking");
  return pass?0:1;
}
