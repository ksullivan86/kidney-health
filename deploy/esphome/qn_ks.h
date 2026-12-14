// Reads the weight a "QN-KS" Bluetooth kitchen scale sends (Arboleaf CK10A, Yolanda CK10A and others).
// Used by arboleaf-scale-bridge.yaml. The layout is from jaxer/ha-qn-kitchen-scale docs/protocol.md
// (MIT, read 2026-12-13), which was captured from a Yolanda CK10A. It is plain C++ so tests/test_scale_bridge.py
// can build and check it on a computer.
//
// The scale notifies on characteristic FFF1 of service FFF0, about 5 times a second, with no command needed.
// A weight message is 18 bytes:
//   0-1   10 12            header
//   8     flags            0x08 steady, 0x10 the weight is in tenths of a gram (below 1 kg), else whole grams;
//                          the low two bits are the scale's own tare: 2 means the weight is below zero
//   9-10  weight           big-endian, never negative by itself
//   17    checksum         the low byte of the sum of bytes 0 to 16
// Pressing the scale's own tare key sends the 4 bytes 15 04 01 1A first.
#pragma once

#include <cmath>
#include <cstddef>
#include <cstdint>

namespace qn_ks {

static const size_t FRAME_LEN = 18;
static const float MAX_GRAMS = 20000.0f;  // far above any kitchen scale; a bigger number is not a reading

// True for the short message the scale sends when its own tare key is pressed.
inline bool is_tare_key(const uint8_t *data, size_t len) {
  return len == 4 && data[0] == 0x15 && data[1] == 0x04 && data[2] == 0x01 && data[3] == 0x1A;
}

// The grams in one weight message, to a tenth of a gram. NAN for anything that is not a good weight message.
inline float grams(const uint8_t *data, size_t len) {
  if (data == nullptr || len != FRAME_LEN || data[0] != 0x10 || data[1] != 0x12) return NAN;
  uint8_t sum = 0;
  for (size_t i = 0; i < FRAME_LEN - 1; i++) sum = static_cast<uint8_t>(sum + data[i]);
  if (sum != data[FRAME_LEN - 1]) return NAN;
  const uint8_t flags = data[8];
  float value = static_cast<float>((static_cast<uint16_t>(data[9]) << 8) | data[10]);
  if (flags & 0x10) value /= 10.0f;
  if ((flags & 0x03) == 0x02) value = -value;
  if (std::fabs(value) > MAX_GRAMS) return NAN;
  return std::round(value * 10.0f) / 10.0f;
}

// True when the scale itself says the weight is holding still. The app works steadiness out for itself.
inline bool steady(const uint8_t *data, size_t len) {
  return !std::isnan(grams(data, len)) && (data[8] & 0x08) != 0;
}

}  // namespace qn_ks
