"""The bridge from a lab scale's RS-232 port to the app (``deploy/esphome/serial-scale-bridge.yaml``, ``scale_line.h``).

Covered: the C++ that reads one line of text from the scale is built with the computer's own compiler and checked
against the layouts these scales use; and the ESPHome file names the sensor and button the server asks for. The
line-reading test is skipped where there is no C++ compiler. No network.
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
#include <cstring>
#include "scale_line.h"

int main(int argc, char **argv) {
  for (int i = 1; i < argc; i++) {
    float grams = scale_line::grams(argv[i], strlen(argv[i]));
    if (std::isnan(grams)) printf("nan\n"); else printf("%.2f\n", grams);
  }
  return 0;
}
"""


@pytest.fixture(scope="module")
def read(tmp_path_factory: pytest.TempPathFactory):
    compiler = shutil.which("g++") or shutil.which("c++") or shutil.which("clang++")
    if not compiler:
        pytest.skip("no C++ compiler here")
    folder = tmp_path_factory.mktemp("scale_line")
    source = folder / "main.cpp"
    source.write_text(PROGRAM, encoding="utf-8")
    binary = folder / "read"
    subprocess.run([compiler, "-std=c++17", "-Wall", "-Werror", f"-I{ESPHOME}", str(source), "-o", str(binary)],
                   check=True, capture_output=True, timeout=120)

    def run(line: str) -> float:
        out = subprocess.run([str(binary), line], check=True, capture_output=True, text=True, timeout=20).stdout.strip()
        return math.nan if out == "nan" else float(out)

    return run


@pytest.mark.parametrize(("line", "grams"), [
    ("+  123.45 g", 123.45),
    ("-   12.30 g", -12.3),
    ("  1234.56g", 1234.56),
    ("ST,+001234.5  g", 1234.5),  # A&D's layout
    ("US,-000012.3  g", -12.3),
    ("ST,GS,+  500.00 g", 500.0),
    ("0.00 g", 0.0),
    ("+ 5000.00 g", 5000.0),
    ("   250.5", 250.5),  # no unit: grams
    ("W: 99.99 G", 99.99),
    ("+ 1.2345 kg", 1234.5),
    ("-0.01g", -0.01),
    ("- 0.01 g", -0.01),
])
def test_weight_lines_are_read(read, line: str, grams: float) -> None:
    assert read(line) == grams


@pytest.mark.parametrize("line", [
    "",
    "OL",  # over the scale's limit
    "-------",
    "+ 11.023 lb",  # the scale is not set to grams
    "+ 176.4 oz",
    "+ 250 pcs",
    "+ 99.9 %",
    "12.3 g 45.6 g",  # two numbers: not a plain weight line
    ".5 g",
    "1.2.3 g",
    "+ 99999999999 g",
    "+ 60000.00 g",  # far beyond any of these scales
    "x" * 70,
])
def test_other_lines_are_not_readings(read, line: str) -> None:
    assert math.isnan(read(line))


def test_the_serial_bridge_file_matches_what_the_server_reads() -> None:
    """The ESPHome file names the sensor and button the server asks for, and has its web server on."""
    text = (ESPHOME / "serial-scale-bridge.yaml").read_text(encoding="utf-8")
    assert "    name: Weight\n" in text and "    name: Tare\n" in text
    assert "web_server:\n  port: 80" in text
    assert "    - scale_line.h\n" in text
    assert 'baud_rate: "9600"' in text
    assert ">= 90" in text  # at most about 10 readings a second, enough for steadiness
    assert "!secret wifi_password" in text  # no password in the file
