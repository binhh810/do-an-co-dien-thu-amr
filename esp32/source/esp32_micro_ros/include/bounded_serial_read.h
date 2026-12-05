#pragma once
#include <algorithm>
#include <cstddef>
#include <cstdint>

// XRCE framing accepts short reads. Wait only for the first available byte,
// then drain available bytes without waiting to fill len. The ESP-IDF 4.4 UART
// read used by HardwareSerial::readBytes() reuses the wait for each ringbuffer
// chunk, so spaced chunks can exceed the XRCE call's overall deadline.
template<class SerialT, class Clock, class Idle>
size_t bounded_serial_read(SerialT &serial, uint8_t *buffer, size_t len,
                          int timeout_ms, Clock now, Idle idle) {
  if (!len) return 0;
  const uint32_t start = now();
  for (;;) {
    const int available = serial.available();
    if (available > 0)
      return serial.read(buffer, std::min(len, static_cast<size_t>(available)));
    if (timeout_ms <= 0 || uint32_t(now()-start) >= uint32_t(timeout_ms)) return 0;
    idle();
  }
}
