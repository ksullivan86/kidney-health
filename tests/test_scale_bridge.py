"""The bridge from a Bluetooth kitchen scale to the app (``deploy/esphome/arboleaf-scale-bridge.yaml``, ``qn_ks.h``).

Covered: the C++ that reads a "QN-KS" scale's messages is built with the computer's own compiler and checked against a
message captured from a real scale and against made-up ones; and the ESPHome file names the sensor and button the server
asks for. The decoding test is skipped where there is no C++ compiler. No network.
"""
from __future__ import annotations

import math
import shutil
import subprocess
from pathlib import Path

import pytest

ESPHOME = Path(__file__).resolve().parents[1] / "deploy" / "esphome"

PROGRAM = r"""
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <vector>
#include "qn_ks.h"

int main(int argc, char **argv) {
  for (int i = 1; i < argc; i++) {
    std::vector<uint8_t> bytes;
    const char *hex = argv[i];
    for (size_t at = 0; at + 1 < strlen(hex); at += 2) {
      char pair[3] = {hex[at], hex[at + 1], 0};
      bytes.push_back(static_cast<uint8_t>(strtoul(pair, nullptr, 16)));
    }
    float grams = qn_ks::grams(bytes.data(), bytes.size());
    char text[32] = "nan";
    if (!std::isnan(grams)) snprintf(text, sizeof(text), "%.1f", grams);
    printf("%s %d %d\n", text, qn_ks::steady(bytes.data(), bytes.size()) ? 1 : 0,
           qn_ks::is_tare_key(bytes.data(), bytes.size()) ? 1 : 0);
  }
  return 0;
}
"""


def frame(weight: int, flags: int) -> str:
    """An 18-byte weight message as hex, with the constant bytes the real scale sends and a right checksum."""
    body = bytes([0x10, 0x12, 0x00, 0x4C, 0x01, 0x02, 0x05, 0x01, flags, weight >> 8, weight & 0xFF,
                  0x7E if flags & 0x10 else 0x3E, 0x1F, 0x02, 0x58, 0x02, 0x01 if flags & 0x10 else 0x00])
    return (body + bytes([sum(body) & 0xFF])).hex()


# From jaxer/ha-qn-kitchen-scale docs/protocol.md: a Yolanda CK10A showing 652.5 g, steady.
REAL = "1012004c01020501b9197d7e1f02580201c0"


@pytest.fixture(scope="module")
def decode(tmp_path_factory: pytest.TempPathFactory):
    compiler = shutil.which("g++") or shutil.which("c++") or shutil.which("clang++")
    if not compiler:
        pytest.skip("no C++ compiler here")
    folder = tmp_path_factory.mktemp("qn_ks")
    source = folder / "main.cpp"
    source.write_text(PROGRAM, encoding="utf-8")
    binary = folder / "decode"
    subprocess.run([compiler, "-std=c++17", "-Wall", "-Werror", f"-I{ESPHOME}", str(source), "-o", str(binary)],
                   check=True, capture_output=True, timeout=120)

    def run(*frames: str) -> list[tuple[float, bool, bool]]:
        out = subprocess.run([str(binary), *frames], check=True, capture_output=True, text=True, timeout=20).stdout
        rows = []
        for line in out.splitlines():
            grams, steady, tare_key = line.split()
            rows.append((math.nan if grams == "nan" else float(grams), steady == "1", tare_key == "1"))
        return rows

    return run


def test_the_frame_helper_makes_the_real_message() -> None:
    assert frame(0x197D, 0xB9) == REAL


def test_a_real_message_is_read(decode) -> None:
    assert decode(REAL) == [(652.5, True, False)]


@pytest.mark.parametrize(("weight", "flags", "grams", "steady"), [
    (1601, 0xA0, 1601.0, False),  # at 1 kg and over the scale sends whole grams
    (1600, 0xA8, 1600.0, True),
    (5000, 0xA8, 5000.0, True),
    (0, 0xB8, 0.0, True),
    (123, 0xB0, 12.3, False),  # tenths of a gram below 1 kg
    (9999, 0xB8, 999.9, True),
    (250, 0xB2, -25.0, False),  # the scale's own tare is set and the bowl was taken off
    (250, 0xB3, 25.0, False),
    (250, 0xB1, 25.0, False),
])
def test_made_up_messages_are_read(decode, weight: int, flags: int, grams: float, steady: bool) -> None:
    assert decode(frame(weight, flags)) == [(grams, steady, False)]


def test_a_message_that_is_not_a_weight_is_not_a_reading(decode) -> None:
    bad_sum = REAL[:-2] + "c1"
    bad_header = "11" + frame(100, 0xB8)[2:]
    rows = decode(bad_sum, bad_header, REAL[:-2], REAL + "00", "00", frame(0xFFFF, 0xA8))
    assert all(math.isnan(grams) and not steady and not tare_key for grams, steady, tare_key in rows)


def test_the_scales_own_tare_key_is_seen(decode) -> None:
    grams, steady, tare_key = decode("1504011a")[0]
    assert math.isnan(grams) and not steady and tare_key
    assert decode("1504011b")[0][2] is False


def test_the_bridge_file_matches_what_the_server_reads() -> None:
    """The ESPHome file names the sensor and button the server asks for, and has its web server on."""
    text = (ESPHOME / "arboleaf-scale-bridge.yaml").read_text(encoding="utf-8")
    assert "    name: Weight\n" in text and "    name: Tare\n" in text
    assert "web_server:\n  port: 80" in text
    assert 'service_uuid: "FFF0"' in text and 'characteristic_uuid: "FFF1"' in text
    assert "    - qn_ks.h\n" in text
    assert "interval: 1s" in text  # a still weight is sent again, so the server does not drop the scale
    assert "!secret kitchen_scale_wifi_password" in text  # no password in the file, and its own secret names
