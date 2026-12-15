// Reads the weight from one line of text a lab scale sends from its RS-232 port.
// Used by serial-scale-bridge.yaml. It is plain C++ so tests/test_scale_serial.py can build and check it on a computer.
//
// Low-cost lab scales (RUISHAN, U.S. Solid, Bonvoisin and others) send a line of text for each reading, such as
//   "+  123.45 g", "-   12.30 g", "ST,+001234.5  g" or "  1234.56g".
// The exact layout differs by maker and is not always in the manual, so this reads any line that holds one number:
//   * the sign is the last + or - before the number (spaces may sit between them);
//   * the unit is the letters after the number: "g" or none means grams, "kg" is turned into grams;
//   * any other unit (lb, oz, ct, pcs, %) is not a reading: set the scale to grams.
#pragma once

#include <cmath>
#include <cstddef>

namespace scale_line {

static const size_t MAX_LEN = 64;
static const float MAX_GRAMS = 50000.0f;  // far above these scales; a bigger number is not a reading

inline bool is_digit(char c) { return c >= '0' && c <= '9'; }
inline bool is_letter(char c) { return (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z'); }

// The grams in one line, to a hundredth of a gram. NAN for a line that is not a weight in grams.
inline float grams(const char *line, size_t len) {
  if (line == nullptr || len == 0 || len > MAX_LEN) return NAN;
  size_t at = 0;
  bool negative = false;
  // Find the first digit, remembering a sign that comes just before it.
  for (; at < len && !is_digit(line[at]); at++) {
    if (line[at] == '-') negative = true;
    else if (line[at] == '+') negative = false;
    else if (line[at] != ' ' && line[at] != '\t' && line[at] != '.') negative = false;
  }
  if (at >= len) return NAN;
  if (at > 0 && line[at - 1] == '.') return NAN;  // ".5" is not how these scales write
  double value = 0.0;
  double scale = 0.0;  // 0 before the decimal point, then 0.1, 0.01, ...
  int digits = 0;
  for (; at < len; at++) {
    const char c = line[at];
    if (is_digit(c)) {
      digits++;
      if (digits > 9) return NAN;
      if (scale == 0.0) {
        value = value * 10.0 + (c - '0');
      } else {
        value += (c - '0') * scale;
        scale /= 10.0;
      }
    } else if (c == '.' && scale == 0.0) {
      scale = 0.1;
    } else {
      break;
    }
  }
  while (at < len && (line[at] == ' ' || line[at] == '\t')) at++;
  char unit[4] = {0, 0, 0, 0};
  size_t letters = 0;
  for (; at < len && is_letter(line[at]); at++, letters++) {
    if (letters < 3) unit[letters] = static_cast<char>(line[at] | 0x20);  // lower case
  }
  for (; at < len; at++) {
    if (is_digit(line[at])) return NAN;  // a second number: not a plain weight line
    if (line[at] == '%') return NAN;  // a percentage, not a weight
  }
  if (letters == 0 || (letters == 1 && unit[0] == 'g')) {
    // grams
  } else if (letters == 2 && unit[0] == 'k' && unit[1] == 'g') {
    value *= 1000.0;
  } else {
    return NAN;
  }
  if (negative) value = -value;
  if (std::fabs(value) > MAX_GRAMS) return NAN;
  return static_cast<float>(std::round(value * 100.0) / 100.0);
}

}  // namespace scale_line
