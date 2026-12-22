"""Add a menu photo to a meal photo (owner, 2026-12-20): ``POST /api/vision/menu``.

The AI copies the dish's name and description from a photo or a screenshot of a menu. The words go into the meal photo's note
("Tell the AI more"), where the person can check them, and the note is sent with the meal photo like typed text. Nothing is saved.
It follows the plate photo's switch, route and consent. No network: fake providers answer."""
from __future__ import annotations

from ai_support import FakeProvider, attach, chat
from test_vision_api import PLATE_JPG, enable, photo, ready, vc  # noqa: F401 - the fixture
from app.ai import features as F
from app.ai import prompts, schemas

PATH = "/api/vision/menu"
MENU = {"status": "ok", "dishes": [{"dish": "Salmon bowl", "description": "Grilled salmon, brown rice, edamame, avocado, ponzu"},
                                   {"dish": "Tofu bowl", "description": None}, {"dish": "salmon bowl", "description": "again"}]}


def test_a_menu_photo_lists_each_dish_to_pick_from(vc):  # noqa: F811
    enable(vc, **{"ai.vision_plate_enabled": True})
    ready(vc)
    fake = FakeProvider([chat(MENU)])
    with attach(vc.app, fake):
        r = photo(vc, PATH, PLATE_JPG)
    assert r.status_code == 200, r.text
    body = r.json()
    # Owner, 2026-12-20: "how will it know what menu item": every dish comes back once, and the person taps theirs.
    assert body["status"] == "ok" and body["dishes"] == [
        {"dish": "Salmon bowl", "text": "Salmon bowl: Grilled salmon, brown rice, edamame, avocado, ponzu"},
        {"dish": "Tofu bowl", "text": "Tofu bowl"}]
    assert body["notice"] == F.MENU_PHOTO_NOTICE
    sent = fake.bodies()[0]["messages"][1]["content"]
    assert any(p["type"] == "image_url" for p in sent)  # the menu photo itself
    assert "copy_menu_item" in " ".join(p["text"] for p in sent if p["type"] == "text")


def test_it_follows_the_plate_switch(vc):  # noqa: F811
    ready(vc)  # plate photos are off by default
    fake = FakeProvider([chat(MENU)])
    with attach(vc.app, fake):
        r = photo(vc, PATH, PLATE_JPG)
    assert r.status_code == 503 and r.json()["reason"] == "plate_disabled"
    assert fake.bodies() == []


def test_not_a_menu_and_unsure_give_no_text():
    for status, message in (("not_menu", F.NOT_MENU), ("unsure", F.MENU_UNSURE)):
        out = F.menu_photo_judge(schemas.MenuPhotoAnswer(status=status))
        assert out["status"] == status and out["dishes"] == [] and out["message"] == message
    out = F.menu_photo_judge(schemas.MenuPhotoAnswer(status="ok"))  # ok with no dishes is no menu either
    assert out["status"] == "unsure" and out["dishes"] == []


def test_the_text_fits_the_note():
    big = schemas.MenuDish(dish="Big plate", description="word " * 200)
    assert len(F.menu_photo_judge(schemas.MenuPhotoAnswer(status="ok", dishes=[big]))["dishes"][0]["text"]) <= prompts.PLATE_NOTE_CHARS
    pho = schemas.MenuDish(dish="  Pho   ga ")
    assert F.menu_photo_judge(schemas.MenuPhotoAnswer(status="ok", dishes=[pho]))["dishes"] == [{"dish": "Pho ga", "text": "Pho ga"}]


def test_the_meal_photo_offers_a_menu_photo_and_a_pick():
    from pathlib import Path
    js = (Path(__file__).resolve().parents[1] / "app" / "static" / "js" / "views" / "ai.js").read_text(encoding="utf-8")
    assert "'Add a menu photo or screenshot'" in js and "uploadPhoto('menu', blob, false, null, ai)" in js
    assert "if (dishes.length === 1) { use(dishes[0]); return; }" in js and "'Which one did you have?'" in js
