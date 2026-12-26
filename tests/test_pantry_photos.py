"""Photos of pantry items (design note 63; ``app/pantry_photos.py``): the person's own, and the product's from Open Food Facts, which is
asked and shown only for a person who picked it."""
from __future__ import annotations

import base64
import subprocess
from pathlib import Path

import httpx2
import pytest
from fastapi.testclient import TestClient

from app import barcode, db, migrations, off, pantry_photos
from app.auth import clock
from app.migrations import m069_pantry_photos as m069
from barcode_support import Replay
from conftest import insert_users

SHAKE = "0643843805984"
CHIPS = "0856802008818"
ADDRESS = "https://images.openfoodfacts.org/images/products/064/384/380/5984/front_en.258.400.jpg"
NOW = "2026-12-26T10:00:00.000000Z"


def jpeg(shade: int = 90, size: tuple[int, int] | None = None, exif: bytes = b"") -> bytes:
    """A small photo with no imaging library: ``shade`` changes its first quantization value, so each one is another picture."""
    data = bytearray((Path(__file__).parent / "fixtures" / "ai" / "images" / "gray.jpg").read_bytes())
    table = data.index(b"\xff\xdb")
    data[table + 5] = 1 + shade
    if size:
        frame = data.index(b"\xff\xc0")
        data[frame + 5:frame + 9] = size[1].to_bytes(2, "big") + size[0].to_bytes(2, "big")
    app1 = b"\xff\xe1" + (len(exif) + 2).to_bytes(2, "big") + exif if exif else b""
    return bytes(data[:2]) + app1 + bytes(data[2:])


def b64(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


class Shelf:
    """Open Food Facts with one product photo for every barcode in ``photos``."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch, **photos: bytes) -> None:
        self.address = ADDRESS
        self.photos = {k.removeprefix("c"): v for k, v in photos.items()}
        self.status = 200
        self.replay = Replay(handlers={"https://world.openfoodfacts.org/api/": self.product, "https://images.openfoodfacts.org/": self.picture})
        monkeypatch.setattr(barcode, "off_transport", lambda: self.replay)
        monkeypatch.setattr(barcode, "sleep", lambda s: None)
        self.last = ""

    def product(self, request: httpx2.Request) -> httpx2.Response:
        assert request.url.path.startswith("/api/v3.4/product/") and str(request.url).endswith("?fields=image_front_url")
        self.last = request.url.path.rsplit("/", 1)[1]
        if self.status != 200:
            return httpx2.Response(self.status, json={})
        found = {"image_front_url": self.address} if self.last in self.photos else {}
        return httpx2.Response(200, json={"status": "success", "product": found})

    def picture(self, request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(200, headers={"Content-Type": "image/jpeg"}, content=self.photos[self.last])

    @property
    def asked(self) -> int:
        return len(self.replay.requests)


def pick(client: TestClient, on: bool = True) -> None:
    assert client.patch("/api/admin/settings", json={"food.off_enabled": True}).status_code == 200
    assert client.patch("/api/me/settings", json={"food.off_consent": on}).status_code == 200


def add(client: TestClient, **fields) -> dict:
    made = client.post("/api/pantry", json={"name": "Shake", **fields})
    assert made.status_code == 201, made.text
    return made.json()


def item(client: TestClient, item_id: int) -> dict:
    return next(i for i in client.get("/api/pantry").json()["items"] if i["id"] == item_id)


def picture(client: TestClient, photo_id: str) -> bytes | None:
    got = client.get("/api/pantry/photos", params={"ids": photo_id})
    assert got.status_code == 200, got.text
    text = got.json()["photos"].get(photo_id)
    return None if text is None else base64.b64decode(text)


def test_a_photo_is_added_shown_replaced_and_removed(client: TestClient) -> None:
    it = add(client)
    assert it["photo"] is None
    put = client.put(f"/api/pantry/{it['id']}/photo", json={"jpeg": b64(jpeg(exif=b"Exif\x00\x00Secret Camera"))})
    assert put.status_code == 200, put.text
    first = put.json()["photo"]
    assert first["source"] == "own" and first["url"] is None and item(client, it["id"])["photo"] == first
    kept = picture(client, first["id"])
    assert kept.startswith(b"\xff\xd8\xff") and b"Secret Camera" not in kept  # nothing but the picture is kept
    second = client.put(f"/api/pantry/{it['id']}/photo", json={"jpeg": b64(jpeg(10))}).json()["photo"]
    assert second["id"] != first["id"] and picture(client, first["id"]) is None
    changed = client.put(f"/api/pantry/{it['id']}", json={"name": "Shake", "packs": 3}).json()
    assert changed["photo"] == second  # changing the item keeps its photo
    assert client.delete(f"/api/pantry/{it['id']}/photo").json() == {"photo": None}
    assert item(client, it["id"])["photo"] is None and picture(client, second["id"]) is None


@pytest.mark.parametrize("body, status", [
    ({"jpeg": "not base64!"}, 422), ({"jpeg": b64(b"\x89PNG....")}, 415), ({"jpeg": b64(jpeg()[:200])}, 422),
    ({"jpeg": b64(b"\xff\xd8\xff" + b"0" * pantry_photos.MAX_PHOTO_BYTES)}, 413), ({}, 400), ({"jpeg": "x", "url": "https://example.org"}, 400),
])
def test_what_is_not_a_small_jpeg_is_refused(client: TestClient, body: dict, status: int) -> None:
    it = add(client)
    assert client.put(f"/api/pantry/{it['id']}/photo", json=body).status_code == status
    assert item(client, it["id"])["photo"] is None


def test_someone_elses_photo_is_not_found(two_clients: tuple[TestClient, TestClient]) -> None:
    owner, other = two_clients
    it = add(owner)
    photo = owner.put(f"/api/pantry/{it['id']}/photo", json={"jpeg": b64(jpeg())}).json()["photo"]
    assert picture(other, photo["id"]) is None
    assert other.put(f"/api/pantry/{it['id']}/photo", json={"jpeg": b64(jpeg())}).status_code == 404
    assert other.delete(f"/api/pantry/{it['id']}/photo").status_code == 404
    assert other.get("/api/pantry/photos/foods").json() == {"foods": []}
    assert picture(owner, photo["id"]) is not None


def test_a_photo_goes_with_its_item(client: TestClient, settings) -> None:
    it = add(client)
    client.put(f"/api/pantry/{it['id']}/photo", json={"jpeg": b64(jpeg())})
    client.delete(f"/api/pantry/{it['id']}")
    conn = db.connect(settings.db_path)
    assert conn.execute("SELECT COUNT(*) FROM pantry_photos").fetchone()[0] == 0
    conn.close()


def test_open_food_facts_is_never_asked_or_shown_unless_picked(client: TestClient, monkeypatch) -> None:
    shelf = Shelf(monkeypatch, **{f"c{SHAKE}": jpeg()})
    it = add(client, barcode=SHAKE[1:])
    assert client.get("/api/pantry").json()["photos_wanted"] == 0
    assert client.post("/api/pantry/photos/find", json={}).json() == {"found": 0, "more": False, "wait": 0}
    pick(client, on=False)
    assert client.post("/api/pantry/photos/find", json={}).json()["found"] == 0
    assert shelf.asked == 0

    pick(client)
    assert client.get("/api/pantry").json()["photos_wanted"] == 1
    assert client.post("/api/pantry/photos/find", json={}).json() == {"found": 1, "more": False, "wait": 0}
    photo = item(client, it["id"])["photo"]
    assert photo["source"] == "off" and photo["url"] == f"https://world.openfoodfacts.org/product/{SHAKE}"
    assert picture(client, photo["id"]) is not None and shelf.asked == 2  # the address, then the picture

    pick(client, on=False)  # turned off again: gone from every answer
    assert item(client, it["id"])["photo"] is None and picture(client, photo["id"]) is None


def test_each_product_is_asked_about_once(client: TestClient, monkeypatch) -> None:
    shelf = Shelf(monkeypatch, **{f"c{SHAKE}": jpeg()})
    pick(client)
    add(client, barcode=SHAKE)
    add(client, name="Another box", barcode=SHAKE[1:])
    nothing = add(client, name="Chips", barcode=CHIPS)
    add(client, name="Deli ham", barcode="0212345678903")  # an in-store code is nobody's product
    assert client.get("/api/pantry").json()["photos_wanted"] == 2
    assert client.post("/api/pantry/photos/find", json={}).json()["found"] == 1
    assert client.get("/api/pantry").json()["photos_wanted"] == 0 and shelf.asked == 3
    client.post("/api/pantry/photos/find", json={})
    assert shelf.asked == 3 and item(client, nothing["id"])["photo"] is None
    now = clock.now()
    monkeypatch.setattr(clock, "now", lambda: now + pantry_photos.ASK_AGAIN)
    assert pantry_photos._stale({"status": "none", "fetched_at": clock.iso(now)})  # a month later the chips may have one


def test_your_own_photo_wins_and_the_products_can_be_hidden(client: TestClient, monkeypatch) -> None:
    Shelf(monkeypatch, **{f"c{SHAKE}": jpeg()})
    pick(client)
    it = add(client, barcode=SHAKE)
    client.post("/api/pantry/photos/find", json={})
    url = f"/api/pantry/{it['id']}/photo"
    assert client.put(url, json={"jpeg": b64(jpeg(10))}).json()["photo"]["source"] == "own"
    assert client.delete(url).json()["photo"]["source"] == "off"  # back to the product's
    assert client.delete(url).json()["photo"] is None
    assert item(client, it["id"])["photo"] is None and client.get("/api/pantry").json()["photos_wanted"] == 0
    assert client.put(url, json={"jpeg": b64(jpeg(10))}).json()["photo"]["source"] == "own"


@pytest.mark.parametrize("address", [
    "http://images.openfoodfacts.org/images/products/064/front_en.1.400.jpg", "https://images.openfoodfacts.org.example.org/images/products/0/a.jpg",
    "https://127.0.0.1/images/products/064/front_en.1.400.jpg", "https://a@images.openfoodfacts.org/images/products/064/front_en.1.400.jpg",
    "https://images.openfoodfacts.org:8443/images/products/064/front_en.1.400.jpg", "https://images.openfoodfacts.org/images/products/../x.jpg",
    "https://images.openfoodfacts.org/images/products/064/front_en.1.400.jpg?x=1", "https://[::1", None, 7,
])
def test_only_open_food_facts_own_photos_are_fetched(client: TestClient, monkeypatch, address) -> None:
    assert off.is_photo_address(ADDRESS, off.DEFAULT_BASE_URL) and not off.is_photo_address(address, off.DEFAULT_BASE_URL)
    shelf = Shelf(monkeypatch, **{f"c{SHAKE}": jpeg()})
    shelf.address = address
    pick(client)
    add(client, barcode=SHAKE)
    assert client.post("/api/pantry/photos/find", json={}).json()["found"] == 0
    assert shelf.asked == 1  # the address was not followed


@pytest.mark.parametrize("bad", [b"<html>", jpeg(size=(400, 40)), b"\xff\xd8\xff" + b"0" * (pantry_photos.MAX_PHOTO_BYTES + 1)])
def test_a_product_photo_that_fails_the_checks_is_not_used(client: TestClient, monkeypatch, bad: bytes) -> None:
    Shelf(monkeypatch, **{f"c{SHAKE}": bad})
    pick(client)
    it = add(client, barcode=SHAKE)
    assert client.post("/api/pantry/photos/find", json={}).json()["found"] == 0
    assert item(client, it["id"])["photo"] is None and client.get("/api/pantry").json()["photos_wanted"] == 0


def test_when_open_food_facts_fails_it_is_left_alone(client: TestClient, monkeypatch) -> None:
    shelf = Shelf(monkeypatch, **{f"c{SHAKE}": jpeg()})
    shelf.status = 500
    pick(client)
    add(client, barcode=SHAKE)
    assert client.post("/api/pantry/photos/find", json={}).json() == {"found": 0, "more": False, "wait": 0}
    shelf.status = 200
    asked = shelf.asked
    client.post("/api/pantry/photos/find", json={})
    assert shelf.asked == asked
    assert client.get("/api/pantry").json()["photos_wanted"] == 1  # and asked about later


def test_a_scan_never_waits_for_photos() -> None:
    bucket = off.TokenBucket(5, clock=lambda: 0.0)
    assert [bucket.take_spare(3) for _ in range(3)] == [True, True, False]
    assert [bucket.take() for _ in range(3)] == [0, 0, 0]
    assert off.TokenBucket(1, clock=lambda: 0.0).take_spare(3)  # a server set to one lookup a minute still gets photos


def test_foods_elsewhere_have_the_photo(client: TestClient, monkeypatch) -> None:
    shelf = Shelf(monkeypatch, **{f"c{SHAKE}": jpeg()})
    pick(client)

    def food(name: str, code: str | None = None) -> int:
        made = client.post("/api/foods", json={"name": name, "category": "other", "serving_desc": "1 serving", "serving_g": 100,
                                               "nutrients": {"calories_kcal": 100}, **({"gtin": code} if code else {})})
        assert made.status_code == 201, made.text
        return int(made.json()["id"])

    oats, shake = food("Oats"), food("Costco shake", SHAKE)
    it = add(client, name="Oats", food_id=oats)
    own = client.put(f"/api/pantry/{it['id']}/photo", json={"jpeg": b64(jpeg(10))}).json()["photo"]["id"]
    assert client.get("/api/pantry/photos/foods").json()["foods"] == [{"food_id": oats, "name": "Oats", "photo": own}]
    assert client.post("/api/pantry/photos/find", json={"food_id": oats}).json()["found"] == 0  # no barcode
    assert client.post("/api/pantry/photos/find", json={"food_id": 999999}).json()["found"] == 0
    assert shelf.asked == 0
    assert client.post("/api/pantry/photos/find", json={"food_id": shake}).json()["found"] == 1  # scanned, not in the pantry
    foods = {f["food_id"]: f["photo"] for f in client.get("/api/pantry/photos/foods").json()["foods"]}
    assert set(foods) == {oats, shake} and picture(client, foods[shake]) is not None


def test_many_photos_come_in_parts(client: TestClient) -> None:
    assert client.get("/api/pantry/photos", params={"ids": "x"}).status_code == 400
    ids = []
    for n in range(3):
        it = add(client, name=f"Item {n}")
        ids.append(client.put(f"/api/pantry/{it['id']}/photo", json={"jpeg": b64(jpeg(n * 40))}).json()["photo"]["id"])
    assert set(client.get("/api/pantry/photos", params={"ids": ",".join([*ids, "0" * 16])}).json()["photos"]) == set(ids)


def test_step_69_adds_the_tables_and_can_run_twice(tmp_path) -> None:
    assert migrations.steps()[68].name == "m069_pantry_photos"
    conn = db.connect(tmp_path / "kidney.db")
    db.migrate(conn, migrations.steps()[:68])
    insert_users(conn, [(1, "admin"), (2, "sam")])
    assert 69 in db.migrate(conn)
    m069.migrate(conn)
    for n in (1, 2):
        conn.execute("INSERT INTO pantry_items (id, user_id, name, place, created_at, updated_at) VALUES (?, ?, 'Oats', 'cupboard', ?, ?)", (n, n, NOW, NOW))
        conn.execute("INSERT INTO pantry_photos (item_id, jpeg, photo_id, updated_at) VALUES (?, x'ff', 'a', ?)", (n, NOW))
    conn.execute("DELETE FROM users WHERE id = 2")
    assert [r[0] for r in conn.execute("SELECT item_id FROM pantry_photos")] == [1]
    conn.close()


def test_the_page_keeps_a_photo_when_it_should() -> None:
    result = subprocess.run(["node", "--test", str(Path(__file__).parent / "js" / "pics.test.mjs")], capture_output=True, text=True, timeout=60)
    assert result.returncode == 0, result.stdout + result.stderr
