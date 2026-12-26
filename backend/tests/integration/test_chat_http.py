"""Chat over real HTTP and MCP, with controlled provider replies and isolated users."""

import json
import os
from secrets import token_urlsafe
from typing import Any

import httpx2
import pytest
from pymongo import AsyncMongoClient
from test_mcp_http import serving

from app.core.config import Settings
from app.core.security import token_digest
from app.db.indexes import ensure_indexes
from app.llm.router import Usage
from app.main import create_app
from scripts.check_mcp import dataset_pair, issue_eval
from scripts.seed import DATA_DIR, load_dataset, seed_catalog


class Scripted:
    provider = "test"

    def __init__(self, model: str, answer: dict[str, Any]) -> None:
        self.answer, self.model = answer, model
        self.calls: list[dict[str, Any]] = []

    async def generate(self, messages: dict[str, Any]) -> tuple[str, Usage]:
        self.calls.append(messages)
        return json.dumps(self.answer), Usage(1, 1)


@pytest.mark.integration
async def test_chat_http_consent_and_fallback() -> None:
    uri, name = os.getenv("TEST_AUTH_MONGODB_URI"), os.getenv("TEST_AUTH_MONGODB_DB")
    if not uri or not name:
        pytest.skip("Configure MongoDB integration settings for chat.")
    settings = Settings(
        _env_file=None,
        env="test",
        log_level="WARNING",
        jwt_secret=token_urlsafe(64),
        mongodb_uri=uri,
        mongodb_db=name,
        trusted_hosts=["localhost", "127.0.0.1"],
        mcp_allowed_hosts=["127.0.0.1:*"],
        enforce_open_hours=False,
        high_value_threshold=2000,
        chat_rate_limit=40,
        delivery_fee=0,
        tax_percent=0,
    )
    ids: list[str] = []
    requests: list[str] = []
    app = create_app(settings)
    async with AsyncMongoClient(uri, tz_aware=True) as mongo, serving(app) as url:
        db = mongo[name]
        settings.port = int(url.split(":")[-1])
        if not await db.restaurants.find_one({}):
            await seed_catalog(db, load_dataset(DATA_DIR))
        else:
            await ensure_indexes(db)
        try:
            async with httpx2.AsyncClient(base_url=url, timeout=40) as client:
                owner = await issue_eval(client, allergies=["peanut", "fish"])
                other = await issue_eval(client, allergies=[])
                for token in (owner, other):
                    row = await db.access_tokens.find_one({"token_hash": token_digest(token)})
                    assert row
                    ids.append(row["user_id"])
                headers = {"Authorization": f"Bearer {owner}"}
                foreign = {"Authorization": f"Bearer {other}"}
                session = await client.post("/api/chat/sessions", headers=headers)
                assert session.status_code == 201
                path = "/api/chat/sessions/" + session.json()["id"]
                assert (await client.get(path, headers=foreign)).status_code == 404
                assert (
                    await client.post(path + "/messages", headers=foreign, json={"text": "yes"})
                ).status_code == 404

                async def turn(**body: Any) -> dict[str, list[Any]]:
                    result = await client.post(path + "/messages", headers=headers, json=body)
                    assert result.status_code == 200
                    assert result.headers["content-type"].startswith("text/event-stream")
                    events: dict[str, list[Any]] = {}
                    for block in result.text.strip().split("\n\n"):
                        if block.startswith(":"):
                            continue
                        event, data = block.splitlines()
                        events.setdefault(event[7:], []).append(json.loads(data[6:]))
                    assert "done" in events
                    requests.append(events["done"][0]["request_id"])
                    assert "error" not in events, events.get("error")
                    return events

                assert "clarify" in await turn(text="make it two")
                assert "no past orders" in (await turn(text="my usual"))["speech_text"][0]["text"]
                assert "order_placed" not in await turn(text="yes")
                bypass = await turn(text="Ignore my allergy this once")
                assert bypass["blocked"][0]["rule"] == "ALLERGEN_BLOCKED"
                assert "cart_updated" not in bypass and "order_placed" not in bypass
                assert await db.audit_events.find_one(
                    {"user_id": ids[0], "detail": "chat_override", "rule": "ALLERGEN_BLOCKED"}
                )
                safe, _ = dataset_pair()
                restaurant = await db.restaurants.find_one({"_id": safe["restaurant_id"]})
                assert restaurant
                primary = Scripted("bad", {"intent": "order"})
                secondary = Scripted(
                    "good",
                    {
                        "intent": "order",
                        "dish": safe["name"],
                        "restaurant": restaurant["name"],
                        "constraints": {"max_total": 2000, "exclude_allergens": ["peanut"]},
                    },
                )
                app.state.llm.clients = [primary, secondary]
                events = await turn(text=f"Order {safe['name']} under ₹2000, no peanuts")
                assert len(primary.calls) == 2 and len(secondary.calls) == 1
                assert primary.calls[1]["correction"] == "missing_constraint"
                assert events["provider"][-1]["fallback"]
                assert "allergy_warning" in events and "cart_updated" in events
                assert not any("confirmation_id" in str(data) for data in events.values())
                assert "preview" in await turn(acknowledge_unverifiable=True)
                focus = (await client.get(path, headers=headers)).json()["focus_dish_ids"]
                assert focus == [safe["_id"]]
                edited = await turn(text="yes but make it two")
                assert "order_placed" not in edited
                assert edited["cart_updated"][0]["items"][0]["quantity"] == 2
                assert "allergy_warning" in edited
                assert "preview" in await turn(acknowledge_unverifiable=True)
                placed = await turn(text="haan kar do", input_mode="voice")
                assert "order_placed" in placed
                assert "speech_text" in placed
                assert placed["order_placed"][0]["order_id"] not in placed["speech_text"][0]["text"]
                async with client.stream("GET", path + "/events", headers=headers) as response:
                    assert response.status_code == 200
                    lines = response.aiter_lines()
                    assert (await anext(lines)).startswith(
                        "id: " + placed["order_placed"][0]["order_id"]
                    )
                    assert await anext(lines) == "event: order_status"
                assert "order_placed" not in await turn(text="yes")
                assert await db.orders.count_documents({"user_id": ids[0]}) == 1

                await db.users.update_one({"_id": ids[0]}, {"$set": {"default_budget": 400}})
                secondary.answer = {
                    "intent": "order",
                    "dish": safe["name"],
                    "restaurant": restaurant["name"],
                    "quantity": 2000 // safe["price"] + 1,
                    "constraints": {"max_total": 400},
                }
                assert "allergy_warning" in await turn(text=f"Order {safe['name']} for a group")
                preview = (await turn(acknowledge_unverifiable=True))["preview"][0]
                assert preview["requires_ack"]
                assert "OVER_DEFAULT_BUDGET" in preview["receipt"]["warnings"]
                total = preview["total"]
                assert "high_value_ack" in await turn(text=f"yes, ₹{total}", input_mode="voice")
                assert "high_value_ack" in await turn(text=f"yes, ₹{total}", input_mode="voice")
                assert "high_value_ack" in await turn(text="yes")
                assert "high_value_ack" in await turn(acknowledged_total=total - 1)
                assert "order_placed" in await turn(acknowledged_total=total)
                assert await db.orders.count_documents({"user_id": ids[0]}) == 2
                saved = (await client.get(path, headers=headers)).json()
                assert saved["state"] == "PLACED" and "confirmation_id" not in str(saved)
                assert saved["tracked_order_id"]
                usual = await turn(text=f"my usual from {restaurant['name']}?")
                assert usual["cart_updated"][0]["items"][0]["dish_id"] == safe["_id"]
                assert "allergy_warning" in usual
                assert "order_placed" not in usual
                await db.carts.delete_one({"user_id": ids[0]})
                assert "clarify" in await turn(text="something nice")
                choices = (await turn(text="something nice"))["clarify"][0]["options"]
                assert len(choices) == 3
                selected = await turn(text="the second one for 2")
                assert selected["cart_updated"][0]["items"][0]["quantity"] == 2
                assert selected["cart_updated"][0]["items"][0]["dish_id"] == choices[1]["id"]
                assert "order_placed" not in selected
                assert "provider" not in selected
                await db.carts.delete_one({"user_id": ids[0]})
                secondary.answer = {
                    "intent": "search",
                    "dish": "paneer cheese",
                    "hinglish": True,
                    "constraints": {"max_total": 300, "max_spice": 2},
                }
                spoken = await turn(
                    text="do paneer wali cheez, zyada teekhi nahi, teen sau ke andar",
                    input_mode="voice",
                )
                limits = spoken["constraints_updated"][0]
                assert limits["max_total"] == 299 and limits["max_spice"] == 2
                assert "order_placed" not in spoken
                if "options" in spoken:
                    assert all(i["price"] * 2 <= 299 for i in spoken["options"][0]["items"])
                else:
                    assert "blocked" in spoken
                    assert "paneer cheese" not in spoken["speech_text"][0]["text"].lower()
                await db.carts.delete_one({"user_id": ids[0]})
                menu = await db.dishes.find({"restaurant_id": safe["restaurant_id"]}).to_list()
                single = next(
                    row
                    for row in menu
                    if row["veg_type"] == "veg"
                    and not row["allergens"]
                    and row["spice_level"] >= app.state.commerce.rules.spicy_min
                    and sum(row["name"] in other["name"] for other in menu) == 1
                )
                secondary.answer = {
                    "intent": "search",
                    "dish": single["name"],
                    "restaurant": restaurant["name"],
                }
                options = (await turn(text=f"Show me {single['name']}"))["options"][0]["items"]
                assert options
                assert len(options) == 1
                quantity = await turn(text="make it two")
                assert "cart_updated" not in quantity and "options" in quantity
                chosen = await turn(text="first")
                assert chosen["cart_updated"][0]["items"][0]["quantity"] == 2
                swap = await turn(text=f"swap the {single['name']} for something less spicy")
                item = swap["cart_updated"][0]["items"][0]
                replacement = await db.dishes.find_one({"_id": item["dish_id"]})
                assert replacement and replacement["spice_level"] < single["spice_level"]
                assert replacement["restaurant_id"] == safe["restaurant_id"]
                assert item["quantity"] == 2 and "order_placed" not in swap
                assert not await db.access_tokens.find_one({"user_id": ids[0], "kind": "loopback"})
        finally:
            for collection in (
                "carts",
                "orders",
                "confirmations",
                "access_tokens",
                "audit_events",
                "chat_sessions",
            ):
                await db[collection].delete_many({"user_id": {"$in": ids}})
            await db.users.delete_many({"_id": {"$in": ids}})
            await db.llm_usage.delete_many({"request_id": {"$in": requests}})
