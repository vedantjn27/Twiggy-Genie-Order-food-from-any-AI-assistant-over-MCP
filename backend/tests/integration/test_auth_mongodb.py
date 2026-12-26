"""Exercise the real HTTP and MongoDB account boundaries against a test target."""

import asyncio
import os
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from secrets import token_urlsafe
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from pymongo import MongoClient

from app.api.auth import REFRESH_COOKIE
from app.core.config import Settings
from app.core.errors import ApiError
from app.core.security import token_digest
from app.db.indexes import ensure_indexes
from app.main import create_app
from app.services.auth import AuthService, BrowserSession
from scripts.seed import DATA_DIR, load_dataset, seed_catalog

ORIGIN = "https://testserver"


def authorization(value: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {value}"}


@dataclass(frozen=True)
class FixedClock:
    instant: datetime

    def now(self) -> datetime:
        return self.instant


async def rotate_twice(service: AuthService, raw: str) -> list[BrowserSession | BaseException]:
    return await asyncio.gather(service.refresh(raw), service.refresh(raw), return_exceptions=True)


@pytest.mark.integration
def test_account_lifecycle_and_scope_isolation() -> None:
    uri = os.environ.get("TEST_AUTH_MONGODB_URI")
    name = os.environ.get("TEST_AUTH_MONGODB_DB")
    if not uri or not name:
        pytest.skip("Configure TEST_AUTH_MONGODB_URI and TEST_AUTH_MONGODB_DB for auth integration")
    settings = Settings(
        _env_file=None,
        env="test",
        jwt_secret=token_urlsafe(64),
        mongodb_uri=uri,
        mongodb_db=name,
        trusted_hosts=["testserver"],
        public_base_url=ORIGIN,
        eval_rate_limit=2,
    )
    emails = [f"twiggy-check-{uuid4().hex}@example.com" for _ in range(2)]
    eval_hashes: list[str] = []
    eval_ids: list[str] = []
    password = token_urlsafe(24)
    with (
        MongoClient(uri, tz_aware=True) as mongo,
        TestClient(
            create_app(settings), base_url=ORIGIN, client=(f"test-{uuid4().hex}", 50000)
        ) as client,
    ):
        db = mongo[name]
        portal = client.portal
        assert portal is not None
        service = client.app.state.auth
        instant = datetime.now(UTC) + timedelta(minutes=1)
        service.clock = FixedClock(instant)
        store = service.repo.database
        if db.restaurants.count_documents({}) == 0:
            portal.call(seed_catalog, store, load_dataset(DATA_DIR))
        else:
            portal.call(ensure_indexes, store)

        try:
            origin = {"Origin": ORIGIN}
            bad = {"Origin": "https://untrusted.example"}
            signup = {"name": "Integration Check", "email": emails[0], "password": password}
            assert client.post("/api/auth/signup", json=signup, headers=bad).status_code == 403
            created = client.post("/api/auth/signup", json=signup, headers=origin)
            assert created.status_code == 201
            cookie = created.headers["set-cookie"].lower()
            assert all(
                key in cookie for key in ("httponly", "secure", "samesite=none", "path=/api/auth")
            )
            first_web = created.json()["access_token"]
            first_headers = authorization(first_web)
            assert client.post("/api/auth/signup", json=signup, headers=origin).status_code == 409
            row = db.users.find_one({"email": emails[0]})
            assert row is not None and row["password_hash"].startswith("$argon2id$")
            assert (
                client.post(
                    "/api/auth/login",
                    json={"email": emails[0], "password": "wrong"},
                    headers=origin,
                ).status_code
                == 401
            )
            assert client.get("/api/profile", headers=first_headers).json()["profile_version"] == 0

            profile = {
                "name": "Owner One",
                "city": "BANGALORE",
                "diet": "jain",
                "allergens": ["milk", "seafood", "sesame"],
                "address": {"line": "Integration check", "lat": 12.9, "lng": 77.6},
                "default_budget": 450,
            }
            saved = client.put("/api/profile", json=profile, headers=first_headers)
            assert saved.status_code == 200
            assert saved.json()["profile_version"] == 1
            assert saved.json()["city"] == "Bengaluru"
            assert saved.json()["allergens"] == ["dairy", "shellfish"]
            assert saved.json()["unverifiable_allergies"] == ["fish", "sesame"]
            assert saved.json()["address"]["source"] == "user_coordinates"
            assert "password_hash" not in saved.json()
            assert (
                client.put(
                    "/api/profile", json={**profile, "id": "another-user"}, headers=first_headers
                ).status_code
                == 422
            )

            issued = client.post(
                "/api/tokens", json={"label": "Integration MCP"}, headers=first_headers
            )
            assert issued.status_code == 201
            token, token_id = issued.json()["token"], issued.json()["id"]
            assert token.startswith("twg_")
            stored = db.access_tokens.find_one({"_id": token_id})
            assert stored is not None and stored["token_hash"] == token_digest(token)
            assert token not in stored.values()
            assert portal.call(service.authenticate, token, "mcp").user_id == row["_id"]
            with pytest.raises(ApiError):
                portal.call(service.authenticate, token, "chat")
            with pytest.raises(ApiError):
                portal.call(service.authenticate, first_web, "mcp")
            assert client.get("/api/profile", headers=authorization(token)).status_code == 401
            listed = client.get("/api/tokens", headers=first_headers).json()["items"]
            assert [item["id"] for item in listed] == [token_id]
            assert "token" not in listed[0] and "token_hash" not in listed[0]

            second = client.post(
                "/api/auth/signup", json={**signup, "email": emails[1]}, headers=origin
            )
            assert second.status_code == 201
            second_headers = authorization(second.json()["access_token"])
            assert client.get("/api/tokens", headers=second_headers).json()["items"] == []
            assert (
                client.request(
                    "DELETE", "/api/tokens", headers=second_headers, json={"id": token_id}
                ).status_code
                == 404
            )
            assert client.get("/api/profile", headers=second_headers).json()["profile_version"] == 0
            assert (
                client.request(
                    "DELETE", "/api/tokens", headers=first_headers, json={"id": token_id}
                ).status_code
                == 204
            )
            with pytest.raises(ApiError):
                portal.call(service.authenticate, token, "mcp")

            log_in = client.post(
                "/api/auth/login",
                json={"email": emails[0].upper(), "password": password},
                headers=origin,
            )
            assert log_in.status_code == 200
            assert client.post("/api/auth/refresh", headers=bad).status_code == 403
            assert client.post("/api/auth/refresh").status_code == 403
            old_cookie = client.cookies.get(REFRESH_COOKIE)
            assert old_cookie is not None
            rotated = client.post("/api/auth/refresh", headers=origin)
            assert rotated.status_code == 200
            refresh_token = client.cookies.get(REFRESH_COOKIE)
            assert refresh_token is not None and refresh_token != old_cookie
            assert (
                client.post(
                    "/api/auth/refresh",
                    headers={**origin, "Cookie": f"{REFRESH_COOKIE}={old_cookie}"},
                ).status_code
                == 401
            )
            outcomes = portal.call(rotate_twice, service, refresh_token)
            assert sum(isinstance(result, ApiError) for result in outcomes) == 1
            winner = next(result for result in outcomes if isinstance(result, BrowserSession))
            assert (
                client.post(
                    "/api/auth/logout",
                    headers={**origin, "Cookie": f"{REFRESH_COOKIE}={winner.refresh_token}"},
                ).status_code
                == 204
            )
            assert (
                client.get(
                    "/api/profile", headers=authorization(rotated.json()["access_token"])
                ).status_code
                == 401
            )

            eval_payload = {"diet": "veg", "city": "bangalore"}
            first_eval = client.post("/api/eval/token", json=eval_payload)
            assert first_eval.status_code == 200 and set(first_eval.json()) == {"token"}
            raw = first_eval.json()["token"]
            eval_hashes.append(token_digest(raw))
            principal = portal.call(service.authenticate, raw, "chat")
            eval_ids.append(principal.user_id)
            assert principal.is_eval
            assert portal.call(service.authenticate, raw, "mcp") == principal
            for path in ("/api/profile", "/api/tokens"):
                assert client.get(path, headers=authorization(raw)).status_code == 401
            assert (
                client.put("/api/profile", json=profile, headers=authorization(raw)).status_code
                == 401
            )
            second_eval = client.post("/api/eval/token", json={**eval_payload, "budget": 500})
            assert second_eval.status_code == 200
            second_raw = second_eval.json()["token"]
            eval_hashes.append(token_digest(second_raw))
            eval_ids.append(portal.call(service.authenticate, second_raw, "mcp").user_id)
            assert eval_ids[0] != eval_ids[1]
            limited = client.post("/api/eval/token", json=eval_payload)
            assert limited.status_code == 429 and int(limited.headers["retry-after"]) > 0
            db.access_tokens.update_one(
                {"token_hash": eval_hashes[0]},
                {"$set": {"expires_at": instant - timedelta(seconds=1)}},
            )
            with pytest.raises(ApiError):
                portal.call(service.authenticate, raw, "mcp")
            assert "Bengaluru" in client.get("/api/meta").json()["cities"]
        finally:
            account_ids = [
                row["_id"] for row in db.users.find({"email": {"$in": emails}}, {"_id": 1})
            ]
            eval_ids.extend(
                row["user_id"]
                for row in db.access_tokens.find(
                    {"token_hash": {"$in": eval_hashes}, "kind": "eval"}, {"user_id": 1}
                )
            )
            db.access_tokens.delete_many({"user_id": {"$in": [*account_ids, *eval_ids]}})
            db.users.delete_many({"_id": {"$in": [*account_ids, *eval_ids]}})
