"""Rows the iPhone app kept from before it was paired are taken once, whichever device sends them (``app/phone_rows.py``, schema step 78)."""
from __future__ import annotations

import pytest

from conftest import find_food

ONE = "0f8fad5b-d9cb-469f-a165-70867728950e"
TWO = "1f8fad5b-d9cb-469f-a165-70867728950e"


def _bodies(client):
    food = find_food(client, "Banana")["id"]
    return [("/api/pantry", "items", {"name": "Rice", "packs": 1}),
            ("/api/batches", "batches", {"name": "Soup", "items": [{"food_id": food, "servings": 1}], "total_g": 500}),
            ("/api/preps", "preps", {"name": "Jars", "items": [{"food_id": food, "servings": 1}], "containers": 3}),
            ("/api/cooks", "cooks", {"name": "Stew", "items": [{"food_id": food, "servings": 1}]}),
            ("/api/shopping-lists", "lists", {"name": "Lake"})]


def test_a_row_sent_twice_is_there_once(client):
    for path, key, body in _bodies(client):
        before = len(client.get(path).json()[key])
        made = client.post(path, json={**body, "client_id": ONE})
        assert made.status_code == 201, (path, made.text)
        again = client.post(path, json={**body, "client_id": ONE})
        assert again.status_code == 409, path
        assert again.json() == {"detail": "This is on your server already.", "reason": "already_here", "id": made.json()["id"]}
        assert len(client.get(path).json()[key]) == before + 1, path
        assert client.post(path, json={**body, "client_id": TWO}).status_code == 201  # another row of the same name is another row
        assert client.post(path, json=body).status_code == 201  # and the web app names none


def test_an_item_of_a_list_is_taken_once_and_a_deleted_row_stays_deleted(client):
    lists = client.get("/api/shopping-lists").json()["lists"]
    items = f"/api/shopping-lists/{lists[0]['id']}/items"
    first = client.post(items, json={"name": "Milk", "amount": "1 l", "client_id": ONE}).json()["item"]
    assert client.post(items, json={"name": "Milk", "amount": "1 l", "client_id": ONE}).json()["id"] == first["id"]
    assert [i["amount"] for i in client.get(f"/api/shopping-lists/{lists[0]['id']}").json()["items"]] == ["1 l"]  # not "1 l + 1 l"
    assert client.delete(f"{items}/{first['id']}").status_code == 204
    assert client.post(items, json={"name": "Milk", "client_id": ONE}).status_code == 409
    assert client.get(f"/api/shopping-lists/{lists[0]['id']}").json()["items"] == []


def test_a_refused_row_is_not_marked(client):
    for path, _, body in _bodies(client)[:4]:
        assert client.post(path, json={**body, "name": "", "client_id": ONE}).status_code == 400
        assert client.post(path, json={**body, "client_id": ONE}).status_code == 201, path


@pytest.mark.safety
def test_the_marks_are_per_person(two_clients):
    client, other = two_clients
    for path, _, body in _bodies(client):
        assert client.post(path, json={**body, "client_id": ONE}).status_code == 201
        mine = other.post(path, json={**body, "client_id": ONE})
        assert mine.status_code == 201, (path, mine.text)
        assert "id" in mine.json()
