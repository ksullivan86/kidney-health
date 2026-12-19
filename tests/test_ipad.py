"""The iPhone app also runs on iPad (owner, 2026-12-19: "i do want to have ipad versions of the apps"; docs/dev/two-apps.md "iPad
and Mac"): the project lists both device families, the iPad turns every way (Apple needs that for split view), the app's own
words name the device it runs on, and CI runs the tests on an iPad simulator too. No network."""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROJECT = (ROOT / "ios" / "KidneyHealth.xcodeproj" / "project.pbxproj").read_text(encoding="utf-8")
CI = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
SWIFT = {p.name: p.read_text(encoding="utf-8") for p in (ROOT / "ios" / "KidneyHealth").glob("*.swift")}


def test_every_target_is_for_iphone_and_ipad() -> None:
    families = re.findall(r"TARGETED_DEVICE_FAMILY = ([^;]+);", PROJECT)
    assert families and set(families) == {'"1,2"'}


def test_the_ipad_turns_every_way() -> None:
    ipad = re.findall(r'INFOPLIST_KEY_UISupportedInterfaceOrientations_iPad = "([^"]+)";', PROJECT)
    assert len(ipad) == 2  # Debug and Release
    for value in ipad:
        assert set(value.split()) == {"UIInterfaceOrientationPortrait", "UIInterfaceOrientationPortraitUpsideDown",
                                      "UIInterfaceOrientationLandscapeLeft", "UIInterfaceOrientationLandscapeRight"}
    assert "UIRequiresFullScreen" not in PROJECT  # split view stays possible


def test_the_apps_own_words_name_the_device() -> None:
    assert "isiOSAppOnMac" in SWIFT["DeviceName.swift"] and "UIDevice" not in SWIFT["DeviceName.swift"]
    assert "under On My iPhone" not in SWIFT["ContentView.swift"] and "DeviceName.filesPlace" in SWIFT["ContentView.swift"]
    sync = SWIFT["SyncModel.swift"]
    assert 'removeKeysQuestion = "Your log on this \\(DeviceName.word) is new' in sync
    assert 'var text = "This \\(DeviceName.word) will send' in sync


def _pick(family: str | None) -> subprocess.CompletedProcess[str]:
    devices = {"devices": {"com.apple.CoreSimulator.SimRuntime.iOS-27-0": [
        {"name": "iPad Air 13-inch (M4)", "udid": "IPAD", "isAvailable": True},
        {"name": "iPhone 18", "udid": "PHONE", "isAvailable": True}]}}
    args = [sys.executable, str(ROOT / "ios" / "pick_simulator.py")] + ([family] if family else [])
    return subprocess.run(args, input=json.dumps(devices), capture_output=True, text=True, check=False)


def test_ci_runs_the_tests_on_an_iphone_and_an_ipad() -> None:
    assert _pick(None).stdout.strip() == "PHONE"
    assert _pick("iPad").stdout.strip() == "IPAD"
    assert "python3 ios/pick_simulator.py iPad" in CI
