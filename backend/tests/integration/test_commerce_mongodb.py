"""Exercise the actual REST checkout and MongoDB transactions."""

import asyncio
import os
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from secrets import token_urlsafe
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from pymongo import MongoClient

from app.core.config import Settings
from app.core.errors import ApiError
from app.core.security import token_digest
from app.main import create_app
from app.services.commerce import CommerceService
from app.services.commerce_models import OrderView
from scripts.seed import DATA_DIR, load_dataset, seed_catalog


@dataclass
class ManualClock:
    instant: datetime

    def now(self) -> datetime:
        return self.instant


async def concurrent_place(
    service: CommerceService, user_id: str, confirmation_id: str, total: int
) -> list[OrderView | BaseException]:
    return await asyncio.gather(
        *(service.place(user_id, confirmation_id, total) for _ in range(20)),
        return_exceptions=True,
    )


@pytest.mark.integration
def test_commerce_checkout_ownership_and_concurrent_confirmation() -> None:
    uri = os.environ.get("TEST_AUTH_MONGODB_URI")
    name = os.environ.get("TEST_AUTH_MONGODB_DB")
    if not uri or not name:
        pytest.skip("Configure TEST_AUTH_MONGODB_URI and TEST_AUTH_MONGODB_DB for commerce")
    settings = Settings(
        _env_file=None,
        env="test",
        jwt_secret=token_urlsafe(64),
        mongodb_uri=uri,
        mongodb_db=name,
        trusted_hosts=["testserver"],
        public_base_url="https://testserver",
        enforce_open_hours=False,
        delivery_fee=0,
        tax_percent=0,
        high_value_threshold=2000,
        confirmation_ttl_seconds=60,
        sim_time_scale=1,
        max_cart_item_quantity=50,
    )
    emails = [f"twiggy-commerce-{uuid4().hex}@example.com" for _ in range(2)]
    test_data = load_dataset(DATA_DIR)
    parents = {row["_id"]: row for row in test_data.restaurants}
    dishes = [
        item
        for item in test_data.dishes
        if parents[item["restaurant_id"]]["is_open"]
        and parents[item["restaurant_id"]]["city"] == "Bengaluru"
    ]
    allergy_restaurants = {
        item["restaurant_id"]
        for item in dishes
        if item["veg_type"] == "veg" and "peanut" in item["allergens"]
    }
    safe = next(
        item
        for item in dishes
        if item["veg_type"] == "veg"
        and "peanut" not in item["allergens"]
        and item["restaurant_id"] in allergy_restaurants
    )
    allergen = next(
        item
        for item in dishes
        if item["restaurant_id"] == safe["restaurant_id"]
        and item["veg_type"] == "veg"
        and "peanut" in item["allergens"]
    )
    other = next(
        item
        for item in dishes
        if item["veg_type"] == "veg"
        and "peanut" not in item["allergens"]
        and item["restaurant_id"] != safe["restaurant_id"]
    )
    closed_parent = next(
        row for row in test_data.restaurants if row["city"] == "Bengaluru" and not row["is_open"]
    )
    closed = next(
        row
        for row in test_data.dishes
        if row["restaurant_id"] == closed_parent["_id"]
        and row["veg_type"] == "veg"
        and "peanut" not in row["allergens"]
    )

    with (
        MongoClient(uri, tz_aware=True) as client_db,
        TestClient(
            create_app(settings),
            base_url=settings.public_base_url,
            client=(f"commerce-{uuid4().hex}", 50000),
        ) as client,
    ):
        database = client_db[name]
        portal = client.portal
        assert portal is not None
        service = client.app.state.commerce
        clock = ManualClock(datetime.now(UTC) + timedelta(minutes=2))
        service.clock = clock
        if not database.restaurants.find_one({}, {"_id": 1}):
            portal.call(seed_catalog, service.repo.database, test_data)
        try:
            profiles = []
            for email in emails:
                signup = client.post(
                    "/api/auth/signup",
                    json={
                        "name": "Commerce Integration",
                        "email": email,
                        "password": token_urlsafe(24),
                    },
                )
                assert signup.status_code == 201
                profiles.append({"Authorization": "Bearer " + signup.json()["access_token"]})
            owner, stranger = profiles
            profile = {
                "city": "Bengaluru",
                "diet": "veg",
                "allergens": ["peanut", "fish"],
                "address": {"line": "Test address", "lat": 12.97, "lng": 77.59},
                "default_budget": safe["price"],
            }
            saved = client.put("/api/profile", json=profile, headers=owner)
            assert saved.status_code == 200
            user_id = saved.json()["id"]
            assert client.put("/api/profile", json=profile, headers=stranger).status_code == 200

            default_search = client.get("/api/restaurants?limit=2&veg=true", headers=owner)
            assert default_search.status_code == 200
            found = default_search.json()
            assert len(found["restaurants"]) == 2 and found["next_cursor"]
            assert found["unverifiable_allergies"] == ["fish"]
            for row in found["restaurants"]:
                assert row["restaurant"]["city"] == "Bengaluru" and row["open_now"]
                assert all(
                    dish["dish"]["veg_type"] == "veg" and "peanut" not in dish["dish"]["allergens"]
                    for dish in row["matching_dishes"]
                )
            page = client.get(
                "/api/restaurants",
                params={"limit": 2, "veg": True, "cursor": found["next_cursor"]},
                headers=owner,
            )
            assert page.status_code == 200
            assert {row["restaurant"]["id"] for row in page.json()["restaurants"]}.isdisjoint(
                row["restaurant"]["id"] for row in found["restaurants"]
            )
            menu = client.get(f"/api/restaurants/{allergen['restaurant_id']}/menu", headers=owner)
            assert menu.status_code == 200
            marked = next(
                row for row in menu.json()["dishes"] if row["dish"]["id"] == allergen["_id"]
            )
            assert not marked["allowed"]
            assert all(
                "description_raw" not in row for row in (menu.json(), menu.json()["restaurant"])
            )

            def add(item: dict, **kwargs: object):
                return client.post(
                    "/api/cart/items", json={"dish_id": item["_id"], **kwargs}, headers=owner
                )

            def code(response) -> str:
                return response.json()["error"]["code"]

            def preview(**kwargs: object):
                return client.post("/api/orders/preview", json=kwargs, headers=owner)

            def place(confirmation: str, **kwargs: object):
                return client.post(
                    "/api/orders",
                    json={"confirmation_id": confirmation, **kwargs},
                    headers=owner,
                )

            assert code(place("invalid")) == "CONFIRMATION_INVALID"
            assert code(add(allergen)) == "ALLERGEN_BLOCKED"
            assert code(add(closed)) == "RESTAURANT_CLOSED"
            no_match = client.post(
                "/api/restaurants/search",
                headers=owner,
                json={"dish_query": uuid4().hex, "constraints": {"max_total": safe["price"]}},
            )
            assert no_match.status_code == 200 and not no_match.json()["restaurants"]
            assert (
                client.post(
                    "/api/restaurants/search",
                    headers=owner,
                    json={"constraints": {"max_total": safe["price"] * 2}},
                ).status_code
                == 200
            )
            first = add(safe)
            assert first.json()["contract"]["max_total"] == safe["price"]
            assert first.status_code == 200
            assert first.json()["total"] == safe["price"]
            assert client.get("/api/cart/items", headers=stranger).json()["items"] == []
            assert code(add(other)) == "CART_RESTAURANT_CONFLICT"
            assert (
                code(
                    client.patch(
                        f"/api/cart/items/{safe['_id']}",
                        json={"quantity": 2},
                        headers=owner,
                    )
                )
                == "CONSTRAINT_VIOLATION"
            )
            assert code(add(allergen, replace_dish_id=safe["_id"])) == "ALLERGEN_BLOCKED"
            assert (
                client.get("/api/cart/items", headers=owner).json()["items"]
                == first.json()["items"]
            )
            assert (
                client.delete("/api/cart/constraints/max_total", headers=owner).status_code == 200
            )
            assert code(preview()) == "ACK_REQUIRED"
            old = preview(acknowledge_unverifiable=True).json()["confirmation_id"]
            latest = preview(acknowledge_unverifiable=True).json()["confirmation_id"]
            assert code(place(old)) == "CONFIRMATION_STALE"
            assert client.put("/api/profile", json=profile, headers=owner).status_code == 200
            assert code(place(latest)) == "CONFIRMATION_STALE"
            expired = preview(acknowledge_unverifiable=True).json()["confirmation_id"]
            clock.instant += timedelta(seconds=61)
            assert code(place(expired)) == "CONFIRMATION_EXPIRED"
            confirmed = preview(acknowledge_unverifiable=True).json()["confirmation_id"]
            assert (
                client.post(
                    "/api/orders", json={"confirmation_id": confirmed}, headers=stranger
                ).status_code
                == 404
            )
            assert add(safe, mode="set", quantity=2).status_code == 200
            assert code(place(confirmed)) == "CONFIRMATION_STALE"

            count = settings.high_value_threshold // safe["price"] + 1
            assert add(safe, mode="set", quantity=count).status_code == 200
            before_fee_change = preview(acknowledge_unverifiable=True).json()["confirmation_id"]
            previous_options = service.options
            service.options = replace(previous_options, delivery_fee=1)
            try:
                assert code(place(before_fee_change)) == "CONFIRMATION_STALE"
            finally:
                service.options = previous_options
            high = preview(acknowledge_unverifiable=True)
            assert high.status_code == 200 and high.json()["requires_ack"]
            confirmation, total = high.json()["confirmation_id"], high.json()["total"]
            assert (
                database.confirmations.find_one(
                    {"user_id": user_id, "id_hash": token_digest(confirmation)}, {"_id": 1}
                )
                is not None
            )
            assert code(place(confirmation)) == "ACK_REQUIRED"
            assert code(place(confirmation, acknowledged_total=total - 1)) == "ACK_REQUIRED"
            results = portal.call(concurrent_place, service, user_id, confirmation, total)
            orders = [item for item in results if isinstance(item, OrderView)]
            errors = [item for item in results if isinstance(item, ApiError)]
            assert len(orders) == 1
            assert len(errors) == 19 and {item.code for item in errors} == {
                "CONFIRMATION_ALREADY_USED"
            }
            order_id = orders[0].order_id
            assert database.orders.count_documents({"user_id": user_id}) == 1
            assert code(place(confirmation)) == "CONFIRMATION_ALREADY_USED"
            assert client.get("/api/cart/items", headers=owner).json()["items"] == []
            assert client.get(f"/api/orders/{order_id}", headers=stranger).status_code == 404
            assert (
                client.post(f"/api/orders/{order_id}/cancel", headers=stranger).status_code == 404
            )
            cancelled = client.post(f"/api/orders/{order_id}/cancel", headers=owner)
            assert cancelled.status_code == 200 and cancelled.json()["status"] == "CANCELLED"

            assert add(safe).status_code == 200
            current = preview(acknowledge_unverifiable=True).json()["confirmation_id"]
            checkout = place(current)
            assert checkout.status_code == 201 and checkout.json()["simulated"]
            pending = checkout.json()["order_id"]
            schedule = database.orders.find_one({"_id": pending})["schedule"]
            clock.instant = schedule["preparing_at"]
            tracked = client.get(f"/api/orders/{pending}", headers=owner)
            assert tracked.status_code == 200 and tracked.json()["status"] == "PREPARING"
            assert (
                code(client.post(f"/api/orders/{pending}/cancel", headers=owner))
                == "NOT_CANCELLABLE"
            )
            summary = client.get("/api/orders?limit=1", headers=owner).json()
            second_page = client.get(
                "/api/orders",
                params={"cursor": summary["next_cursor"]},
                headers=owner,
            ).json()
            assert len(summary["items"]) == len(second_page["items"]) == 1
            assert second_page["items"][0]["order_id"] != summary["items"][0]["order_id"]
            assert (
                database.audit_events.count_documents(
                    {"user_id": user_id, "rule": "ALLERGEN_BLOCKED"}
                )
                >= 1
            )
        finally:
            ids = [
                row["_id"] for row in database.users.find({"email": {"$in": emails}}, {"_id": 1})
            ]
            for collection in ("carts", "orders", "confirmations", "access_tokens", "audit_events"):
                database[collection].delete_many({"user_id": {"$in": ids}})
            database.users.delete_many({"_id": {"$in": ids}})
