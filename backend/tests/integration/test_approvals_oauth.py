"""End-to-end authorization and out-of-band approval over the actual MCP transport."""

import base64
import hashlib
import os
from secrets import token_urlsafe
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

import httpx2
import pytest
from mcp import Client
from test_mcp_http import serving

from app.core.config import Settings
from app.db.indexes import ensure_indexes
from app.main import create_app
from scripts.check_mcp import Bearer, call, dataset_pair, expect_error, issue_eval
from scripts.seed import DATA_DIR, load_dataset, seed_catalog


@pytest.mark.integration
async def test_approved_external_checkout_and_oauth() -> None:
    uri, name = os.getenv("TEST_AUTH_MONGODB_URI"), os.getenv("TEST_AUTH_MONGODB_DB")
    if not uri or not name:
        pytest.skip("Configure MongoDB integration settings.")
    client_id = uuid4().hex
    callback = "http://127.0.0.1:9000/callback"
    settings = Settings(
        _env_file=None,
        env="test",
        log_level="WARNING",
        jwt_secret=token_urlsafe(64),
        mongodb_uri=uri,
        mongodb_db=name,
        trusted_hosts=["127.0.0.1"],
        mcp_allowed_hosts=["127.0.0.1:*"],
        public_base_url="http://127.0.0.1:8000",
        cors_origins=["https://frontend.example"],
        oauth_consent_url="https://frontend.example/consent",
        oauth_clients={client_id: [callback]},
        auth_rate_limit=60,
        high_value_threshold=1,
    )
    app = create_app(settings)
    owners: list[str] = []
    async with serving(app) as url, httpx2.AsyncClient(base_url=url, timeout=20) as client:
        db = app.state.commerce.repo.database
        if not await db.restaurants.find_one({}):
            await seed_catalog(db, load_dataset(DATA_DIR))
        else:
            await ensure_indexes(db)

        async def browser() -> dict[str, str]:
            signup = await client.post(
                "/api/auth/signup",
                json={
                    "email": f"{uuid4().hex}@example.com",
                    "password": token_urlsafe(24),
                    "name": "Owner",
                },
            )
            assert signup.status_code == 201
            headers = {"Authorization": "Bearer " + signup.json()["access_token"]}
            saved = await client.put(
                "/api/profile",
                headers=headers,
                json={"city": "Bengaluru", "diet": "veg", "address": {"line": "Test address"}},
            )
            owners.append(saved.json()["id"])
            assert saved.json()["settings"]["phone_approval"] is False
            return headers

        try:
            owner, other = await browser(), await browser()
            eval_bearer = await issue_eval(client, allergies=[])
            grant = await db.access_tokens.find_one(
                {"token_hash": hashlib.sha256(eval_bearer.encode()).hexdigest()}
            )
            owners.append(grant["user_id"])
            evaluation = {"Authorization": "Bearer " + eval_bearer}
            resource = settings.public_base_url + "/mcp"
            unauthorized = await client.get("/mcp")
            assert unauthorized.status_code == 401
            assert "oauth-protected-resource/mcp" in unauthorized.headers["www-authenticate"]
            metadata = await client.get("/.well-known/oauth-protected-resource/mcp")
            assert metadata.json()["resource"] == resource
            issuer = await client.get("/.well-known/oauth-authorization-server")
            assert issuer.json()["code_challenge_methods_supported"] == ["S256"]
            verifier = token_urlsafe(48)
            challenge = (
                base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest())
                .decode()
                .rstrip("=")
            )
            params = {
                "client_id": client_id,
                "response_type": "code",
                "redirect_uri": callback,
                "resource": resource,
                "scope": "mcp",
                "state": uuid4().hex,
                "code_challenge": challenge,
                "code_challenge_method": "S256",
            }
            assert (
                await client.get(
                    "/authorize", params={**params, "redirect_uri": callback + "/extra"}
                )
            ).status_code == 400
            assert (
                await client.get("/authorize", params={**params, "code_challenge_method": "plain"})
            ).status_code == 400
            start = await client.get("/authorize", params=params)
            assert start.status_code == 302
            location = urlsplit(start.headers["location"])
            assert location.hostname == "frontend.example"
            request_id = parse_qs(location.query)["request_id"][0]
            path = "/api/oauth/requests/" + request_id
            assert (await client.get(path, headers=evaluation)).status_code == 401
            assert (await client.get(path, headers=owner)).json()["client_id"] == client_id
            decision = await client.post(path, headers=owner, json={"allow": True})
            assert decision.status_code == 200
            redirect = urlsplit(decision.json()["redirect_uri"])
            query = parse_qs(redirect.query)
            assert query["state"] == [params["state"]]
            code = query["code"][0]
            assert code not in str(await db.oauth_requests.find_one({"_id": request_id}))
            exchange = {
                "grant_type": "authorization_code",
                "code": code,
                "code_verifier": verifier,
                "redirect_uri": callback,
                "client_id": client_id,
                "resource": resource,
            }
            assert (
                await client.post("/token", data={**exchange, "resource": resource + "/other"})
            ).status_code == 400
            assert (
                await client.post("/token", data={**exchange, "code_verifier": token_urlsafe(48)})
            ).status_code == 400
            token = await client.post("/token", data=exchange)
            assert token.status_code == 200, token.status_code
            assert (await client.post("/token", data=exchange)).status_code == 400
            credentials = token.json()
            first = credentials["access_token"]
            refresh = {
                "grant_type": "refresh_token",
                "refresh_token": credentials["refresh_token"],
                "resource": resource,
                "client_id": client_id,
            }
            renewed = await client.post("/token", data=refresh)
            assert renewed.status_code == 200
            assert (await client.post("/token", data=refresh)).status_code == 400
            assert (
                await client.get("/mcp", headers={"Authorization": "Bearer " + first})
            ).status_code == 401
            access = renewed.json()["access_token"]
            mcp_headers = {"Authorization": "Bearer " + access}
            assert (await client.get("/api/approvals", headers=mcp_headers)).status_code == 401
            assert (
                await client.put(
                    "/api/profile/phone-approval", headers=evaluation, json={"phone_approval": True}
                )
            ).status_code == 401
            toggle = await client.put(
                "/api/profile/phone-approval", headers=owner, json={"phone_approval": True}
            )
            assert toggle.json()["settings"]["phone_approval"]
            safe, _ = dataset_pair()
            async with Client(url + "/mcp", auth=Bearer(access)) as mcp:
                await call(mcp, "add_to_cart", dish_id=safe["_id"])

                async def pending() -> tuple[str, int]:
                    preview = await call(mcp, "preview_order")
                    args = {
                        "confirmation_id": preview["confirmation_id"],
                        "acknowledged_total": preview["total"],
                    }
                    result = await mcp.call_tool("place_order", args)
                    expect_error(result, "APPROVAL_PENDING")
                    assert result.structured_content
                    aid = result.structured_content["error"]["details"]["approval_id"]
                    replay = await mcp.call_tool("place_order", args)
                    assert replay.structured_content == result.structured_content
                    listed = await client.get("/api/approvals", headers=owner)
                    assert listed.json()[0]["approval_id"] == aid
                    assert preview["confirmation_id"] not in listed.text
                    return "/api/approvals/" + aid, preview["total"]

                path, total = await pending()
                assert (
                    await client.post(path + "/approve", headers=mcp_headers, json={})
                ).status_code == 401
                assert (
                    await client.post(path + "/approve", headers=other, json={})
                ).status_code == 404
                assert (await client.post(path + "/reject", headers=owner)).status_code == 204
                assert (
                    await client.post(
                        path + "/approve", headers=owner, json={"acknowledged_total": total}
                    )
                ).status_code == 409
                path, total = await pending()
                assert (
                    await client.post(path + "/approve", headers=owner, json={})
                ).status_code == 409
                assert await db.orders.count_documents({"user_id": owners[0]}) == 0
                decision_body = {"acknowledged_total": total}
                placed = await client.post(path + "/approve", headers=owner, json=decision_body)
                assert placed.status_code == 201
                assert (
                    await client.post(path + "/approve", headers=owner, json=decision_body)
                ).status_code == 409
                assert await db.orders.count_documents({"user_id": owners[0]}) == 1
                await call(mcp, "add_to_cart", dish_id=safe["_id"])
                path, total = await pending()
            revoked = await client.post("/revoke", data={"client_id": client_id, "token": access})
            assert revoked.status_code == 200
            assert (await client.get("/mcp", headers=mcp_headers)).status_code == 401
            assert (
                await client.post(
                    path + "/approve", headers=owner, json={"acknowledged_total": total}
                )
            ).status_code == 409
            assert (await client.get("/api/approvals", headers=owner)).json() == []
        finally:
            await db.oauth_requests.delete_many({"client_id": client_id})
            for col in (
                "carts",
                "orders",
                "confirmations",
                "access_tokens",
                "audit_events",
                "chat_sessions",
            ):
                await db[col].delete_many({"user_id": {"$in": owners}})
            await db.users.delete_many({"_id": {"$in": owners}})
