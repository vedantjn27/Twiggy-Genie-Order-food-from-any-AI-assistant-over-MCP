"""Exercise real group transactions, scoped access, preferences and tracking."""

import os
from datetime import UTC, datetime, timedelta
from secrets import token_urlsafe
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from pymongo import MongoClient

from app.core.config import Settings
from app.db.indexes import ensure_indexes
from app.main import create_app
from scripts.seed import DATA_DIR, load_dataset, seed_catalog


@pytest.mark.integration
def test_group_checkout_preference_and_tracking() -> None:
    uri, name = os.getenv("TEST_AUTH_MONGODB_URI"), os.getenv("TEST_AUTH_MONGODB_DB")
    if not uri or not name:
        pytest.skip("Configure test MongoDB.")
    settings = Settings(
        _env_file=None,
        env="test",
        jwt_secret=token_urlsafe(64),
        mongodb_uri=uri,
        mongodb_db=name,
        trusted_hosts=["testserver"],
        public_base_url="https://testserver",
        sim_time_scale=1,
        high_value_threshold=1,
        delivery_fee=11,
        tax_percent=5,
        group_max_members=2,
    )
    app = create_app(settings)
    data = load_dataset(DATA_DIR)
    restaurant = next(
        r
        for r in data.restaurants
        if r["is_open"]
        and any(
            d["restaurant_id"] == r["_id"] and d["veg_type"] == "veg" and d["allergens"]
            for d in data.dishes
        )
    )
    menu = [
        d for d in data.dishes if d["restaurant_id"] == restaurant["_id"] and d["veg_type"] == "veg"
    ]
    shared = next(
        d
        for d in menu
        if d["allergens"] and any(d["allergens"][0] not in other["allergens"] for other in menu)
    )
    allergen = shared["allergens"][0]
    safe = next(d for d in menu if allergen not in d["allergens"])
    ids: list[str] = []
    with (
        MongoClient(uri, tz_aware=True) as mongo,
        TestClient(
            app, base_url=settings.public_base_url, client=(f"phase8-{uuid4().hex}", 50000)
        ) as client,
    ):
        db = mongo[name]
        portal = client.portal
        assert portal
        if not db.restaurants.find_one({}):
            portal.call(seed_catalog, app.state.commerce.repo.database, data)
        else:
            portal.call(ensure_indexes, app.state.commerce.repo.database)
        profile = {
            "name": "Host",
            "city": restaurant["city"],
            "diet": "veg",
            "allergens": [],
            "address": {"line": "Test address"},
        }

        def user() -> dict[str, str]:
            account = client.post(
                "/api/auth/signup",
                json={
                    "email": f"{uuid4().hex}@example.com",
                    "name": "Host",
                    "password": token_urlsafe(24),
                },
            )
            headers = {"Authorization": "Bearer " + account.json()["access_token"]}
            saved = client.put("/api/profile", json=profile, headers=headers)
            assert saved.status_code == 200
            ids.append(saved.json()["id"])
            return headers

        try:
            owner, stranger = user(), user()
            assert client.get("/api/preferences/usuals", headers=owner).json() == []
            created = client.post(
                "/api/groups", headers=owner, json={"restaurant_id": restaurant["_id"]}
            )
            assert created.status_code == 201
            group = created.json()["group"]
            path = "/api/groups/" + group["id"]
            assert client.get(path, headers=stranger).status_code == 404

            def change(action: str, headers: dict[str, str], **fields: object) -> dict:
                nonlocal group
                method = client.put if action == "items" else client.post
                response = method(
                    path + "/" + action,
                    headers=headers,
                    json={"expected_version": group["version"], **fields},
                )
                assert response.status_code == 200, response.text
                group = response.json()
                return group

            change("items", owner, dish_id=shared["_id"], quantity=1, shared=True)
            join = {
                "code": created.json()["code"],
                "name": "Guest",
                "diet": "veg",
                "allergens": [allergen],
            }
            joined = client.post("/api/groups/join", json=join)
            assert joined.status_code == 201
            group = joined.json()["group"]
            guest = {"Authorization": "Bearer " + joined.json()["token"]}
            assert group["conflicts"][0]["code"] == "ALLERGEN_BLOCKED"
            assert client.post("/api/groups/join", json=join).status_code == 409
            assert client.get("/api/profile", headers=guest).status_code == 401
            assert client.get("/api/orders", headers=guest).status_code == 401
            stored = db.groups.find_one({"_id": group["id"]})
            assert stored and created.json()["code"] not in str(stored)
            assert joined.json()["token"] not in str(stored)
            choices = client.get(path + "/menu", headers=guest).json()["items"]
            assert shared["_id"] not in {d["dish_id"] for d in choices}
            assert safe["_id"] in {d["dish_id"] for d in choices}
            assert (
                client.post(
                    path + "/lock", headers=guest, json={"expected_version": group["version"]}
                ).status_code
                == 403
            )
            change("lock", owner)

            def preview(headers: dict[str, str]):
                return client.post(
                    path + "/preview", headers=headers, json={"expected_version": group["version"]}
                )

            assert preview(owner).json()["error"]["code"] == "GROUP_CONFLICT"
            assert db.audit_events.find_one(
                {"user_id": ids[0], "detail": "group_preview", "rule": "GROUP_CONFLICT"}
            )
            assert preview(guest).status_code == 403
            change("unlock", owner)
            change("items", owner, dish_id=shared["_id"], quantity=0, shared=True)
            change("items", owner, dish_id=shared["_id"], quantity=2)
            change("items", guest, dish_id=safe["_id"], quantity=1, shared=True)
            assert (
                client.put(
                    path + "/items",
                    headers=guest,
                    json={
                        "dish_id": shared["_id"],
                        "quantity": 1,
                        "expected_version": group["version"],
                    },
                ).status_code
                == 409
            )
            assert (
                client.put(
                    path + "/items",
                    headers=guest,
                    json={"dish_id": safe["_id"], "quantity": 1, "expected_version": 0},
                ).status_code
                == 409
            )
            change("lock", owner)
            first = preview(owner).json()
            assert sum(m["amount"] for m in first["split"]) == first["total"]
            assert first["requires_ack"]

            def confirm(headers: dict[str, str], p: dict, amount: int | None):
                return client.post(
                    path + "/confirm",
                    headers=headers,
                    json={"confirmation_id": p["confirmation_id"], "acknowledged_total": amount},
                )

            assert confirm(guest, first, first["total"]).status_code == 403
            assert confirm(owner, first, None).status_code == 409
            change("unlock", owner)
            change("lock", owner)
            assert confirm(owner, first, first["total"]).status_code == 409
            current = preview(owner).json()
            placed = confirm(owner, current, current["total"])
            assert placed.status_code == 201, placed.text
            assert confirm(owner, current, current["total"]).status_code == 409
            order = placed.json()
            assert db.orders.count_documents({"user_id": ids[0]}) == 1
            assert client.get("/api/preferences/usuals", headers=stranger).json() == []
            usuals = client.get("/api/preferences/usuals", headers=owner).json()
            assert len(usuals) == 1 and usuals[0]["item"]["dish_id"] == shared["_id"]
            assert usuals[0]["item"]["quantity"] == 2
            reorder = {"dish_id": shared["_id"], "expected_version": 0}
            assert (
                client.post(
                    "/api/preferences/usuals/reorder", json=reorder, headers=stranger
                ).status_code
                == 404
            )
            assert (
                client.put(
                    "/api/profile", headers=owner, json={**profile, "allergens": [allergen]}
                ).status_code
                == 200
            )
            assert (
                client.post(
                    "/api/preferences/usuals/reorder", json=reorder, headers=owner
                ).status_code
                == 409
            )
            assert client.put("/api/profile", headers=owner, json=profile).status_code == 200
            rebuilt = client.post("/api/preferences/usuals/reorder", json=reorder, headers=owner)
            assert (
                rebuilt.status_code == 200 and rebuilt.json()["cart"]["items"][0]["quantity"] == 2
            )
            events = "/api/orders/" + order["order_id"] + "/events"
            assert client.get(events, headers=stranger).status_code == 404
            db.orders.update_one(
                {"_id": order["order_id"]}, {"$set": {"cancelled_at": datetime.now(UTC)}}
            )
            result = client.get(events, headers=owner)
            assert result.status_code == 200 and "CANCELLED" in result.text
            assert (
                client.get(
                    events, headers={**owner, "Last-Event-ID": order["order_id"] + ":CANCELLED"}
                ).text
                == ""
            )
            assert client.get("/api/preferences/usuals", headers=owner).json() == []
            db.groups.update_one(
                {"_id": group["id"]},
                {"$set": {"expires_at": datetime.now(UTC) - timedelta(minutes=1)}},
            )
            assert client.get(path, headers=guest).status_code == 404
            assert client.post("/api/groups/join", json=join).status_code == 404
        finally:
            db.groups.delete_many({"host_user_id": {"$in": ids}})
            for collection in (
                "carts",
                "orders",
                "confirmations",
                "access_tokens",
                "audit_events",
                "chat_sessions",
            ):
                db[collection].delete_many({"user_id": {"$in": ids}})
            db.users.delete_many({"_id": {"$in": ids}})
