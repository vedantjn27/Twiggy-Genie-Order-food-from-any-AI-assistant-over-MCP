"""Real clients over TCP, with isolated test accounts in the configured database."""

import asyncio
import json
import os
import socket
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from secrets import token_urlsafe

import httpx2
import pytest
import uvicorn
from fastapi import FastAPI
from mcp import Client
from pymongo import AsyncMongoClient

from app.core.config import Settings
from app.core.security import token_digest
from app.main import create_app
from scripts.check_mcp import (
    TOOL_NAMES,
    Bearer,
    call,
    dataset_pair,
    expect_error,
    issue_eval,
    run_checks,
)
from scripts.seed import DATA_DIR, load_dataset, seed_catalog


@asynccontextmanager
async def serving(app: FastAPI) -> AsyncIterator[str]:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
        server = uvicorn.Server(
            uvicorn.Config(app, log_config=None, access_log=False, timeout_graceful_shutdown=5)
        )
        task = asyncio.create_task(server.serve(sockets=[listener]))
        try:
            async with asyncio.timeout(15):
                while not server.started:
                    if task.done():
                        await task
                        raise RuntimeError("Uvicorn did not start.")
                    await asyncio.sleep(0.01)
            yield f"http://127.0.0.1:{port}"
        finally:
            server.should_exit = True
            await task


@dataclass
class FixedClock:
    instant: datetime

    def now(self) -> datetime:
        return self.instant


def client_environment() -> dict[str, str]:
    allowed = {
        "PATH",
        "SYSTEMROOT",
        "COMSPEC",
        "PATHEXT",
        "USERPROFILE",
        "APPDATA",
        "LOCALAPPDATA",
        "TEMP",
        "TMP",
        "HOME",
    }
    return {name: value for name, value in os.environ.items() if name.upper() in allowed}


async def inspector(base_url: str, token: str) -> None:
    root_value = os.environ.get("TWIGGY_INSPECTOR_DIR")
    if not root_value:
        return
    root = Path(root_value)
    node = root / "node_modules/node/bin" / ("node.exe" if os.name == "nt" else "node")
    package = root / "node_modules/@modelcontextprotocol/inspector"
    command = package / "clients/launcher/build/index.js"
    args = [
        str(node),
        str(command),
        "--cli",
        base_url + "/mcp",
        "--transport",
        "http",
        "--method",
        "tools/list",
        "--format",
        "json",
        "--strict",
        "--header",
        f"Authorization: Bearer {token}",
    ]
    proc = await asyncio.create_subprocess_exec(
        *args,
        env=client_environment(),
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    try:
        stdout, stderr = await asyncio.wait_for(proc.communicate(), 30)
    except TimeoutError:
        proc.kill()
        await proc.wait()
        raise AssertionError("MCP Inspector timed out.") from None
    assert proc.returncode == 0, stderr.decode(errors="replace").replace(token, "[redacted]")[:1000]
    output = json.loads(stdout)
    assert {row["name"] for row in output["result"]["tools"]} == TOOL_NAMES
    version = json.loads((package / "package.json").read_text(encoding="utf-8"))["version"]
    print(f"MCP Inspector {version} listed all eight tools over local HTTP.")


async def codex_host(base_url: str, token: str, logs: Path) -> None:
    binary = os.environ.get("TWIGGY_CODEX_BINARY")
    if not binary:
        return
    name = "twiggy_phase5_probe"
    await asyncio.to_thread(logs.mkdir)
    proc = await asyncio.create_subprocess_exec(
        binary,
        "app-server",
        "--stdio",
        "--log-dir",
        str(logs),
        "-c",
        f'mcp_servers.{name}.url="{base_url}/mcp"',
        "-c",
        f'mcp_servers.{name}.bearer_token_env_var="TWIGGY_PHASE5_BEARER"',
        "-c",
        "analytics.enabled=false",
        env={**client_environment(), "TWIGGY_PHASE5_BEARER": token},
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.DEVNULL,
    )
    assert proc.stdin is not None and proc.stdout is not None

    async def send(message: dict) -> None:
        proc.stdin.write(json.dumps(message).encode() + b"\n")
        await proc.stdin.drain()

    async def result(request_id: int) -> dict:
        while line := await proc.stdout.readline():
            packet = json.loads(line)
            if packet.get("id") == request_id:
                assert "error" not in packet, f"Codex app-server request {request_id} failed."
                return packet["result"]
        raise AssertionError(f"Codex app-server closed before request {request_id} completed.")

    try:
        async with asyncio.timeout(35):
            await send(
                {
                    "id": 1,
                    "method": "initialize",
                    "params": {
                        "clientInfo": {"name": "twiggy_phase5_probe", "version": "1.0"},
                        "capabilities": {"experimentalApi": True},
                    },
                }
            )
            await result(1)
            await send({"method": "initialized"})
            await send(
                {
                    "id": 2,
                    "method": "mcpServerStatus/list",
                    "params": {"serverName": name, "detail": "toolsAndAuthOnly"},
                }
            )
            status = await result(2)
            entries = [entry for entry in status["data"] if entry["name"] == name]
            assert len(entries) == 1
            assert set(entries[0]["tools"]) == TOOL_NAMES
            print("Codex app-server discovered all eight tools over local HTTP.")
    finally:
        proc.stdin.close()
        try:
            await asyncio.wait_for(proc.wait(), 5)
        except TimeoutError:
            proc.kill()
            await proc.wait()


@pytest.mark.integration
async def test_full_mcp_http_acceptance(tmp_path: Path) -> None:
    uri, name = os.environ.get("TEST_AUTH_MONGODB_URI"), os.environ.get("TEST_AUTH_MONGODB_DB")
    if not uri or not name:
        pytest.skip("Configure TEST_AUTH_MONGODB_URI and TEST_AUTH_MONGODB_DB for MCP")
    settings = Settings(
        _env_file=None,
        env="test",
        log_level="WARNING",
        jwt_secret=token_urlsafe(64),
        mongodb_uri=uri,
        mongodb_db=name,
        trusted_hosts=["localhost", "127.0.0.1", "blocked.example"],
        mcp_allowed_hosts=["127.0.0.1:*"],
        mcp_allowed_origins=["https://trusted.example"],
        confirmation_ttl_seconds=60,
        delivery_fee=0,
        tax_percent=0,
        high_value_threshold=2000,
        sim_time_scale=1,
        enforce_open_hours=False,
    )
    digests: list[str] = []
    ids: list[str] = []
    app = create_app(settings)
    async with AsyncMongoClient(uri, tz_aware=True) as mongo, serving(app) as base_url:
        db = mongo[name]
        if not await db.restaurants.find_one({}, {"_id": 1}):
            await seed_catalog(db, load_dataset(DATA_DIR))
        try:
            async with httpx2.AsyncClient(base_url=base_url, timeout=10) as rest:
                owner = await issue_eval(rest, allergies=["peanut"])
                other = await issue_eval(rest, allergies=[])
                digests.extend([token_digest(owner), token_digest(other)])
                for digest in digests:
                    row = await db.access_tokens.find_one({"token_hash": digest, "kind": "eval"})
                    assert row is not None
                    ids.append(row["user_id"])
                assert (await rest.get("/mcp")).status_code == 401
                assert (await rest.get("/mcp/mcp")).status_code == 404
                assert (
                    await rest.get("/mcp", headers={"Authorization": "Bearer invalid"})
                ).status_code == 401
                assert (
                    await rest.get(
                        "/mcp",
                        headers={
                            "Authorization": f"Bearer {owner}",
                            "Origin": "https://blocked.example",
                        },
                    )
                ).status_code == 403
                assert (
                    await rest.get(
                        "/mcp",
                        headers={"Authorization": f"Bearer {owner}", "Host": "blocked.example"},
                    )
                ).status_code == 421
                assert (
                    await rest.get("/api/profile", headers={"Authorization": f"Bearer {owner}"})
                ).status_code == 401

            await run_checks(base_url, owner, other, settings.high_value_threshold)
            account = await db.users.find_one({"_id": ids[0]})
            assert account is not None
            for collection in ("carts", "orders"):
                stored = await db[collection].find_one({"user_id": ids[0]})
                assert stored is not None and stored["expires_at"] == account["expires_at"]
            await inspector(base_url, owner)
            await codex_host(base_url, owner, tmp_path / "codex-logs")
            service = app.state.commerce
            clock = FixedClock(datetime.now(UTC))
            service.clock = clock
            dish, _ = dataset_pair()
            async with Client(base_url + "/mcp", auth=Bearer(owner)) as mcp:
                cart = await call(mcp, "add_to_cart", dish_id=dish["_id"])
                service.options = replace(service.options, high_value_threshold=cart["total"])
                preview = await call(mcp, "preview_order")
                assert not preview["requires_ack"]
                service.options = replace(service.options, high_value_threshold=cart["total"] - 1)
                assert (await call(mcp, "preview_order"))["requires_ack"]
                service.options = replace(service.options, high_value_threshold=cart["total"] + 1)
                preview = await call(mcp, "preview_order")
                assert not preview["requires_ack"]
                clock.instant += timedelta(seconds=settings.confirmation_ttl_seconds + 1)
                expect_error(
                    await mcp.call_tool(
                        "place_order", {"confirmation_id": preview["confirmation_id"]}
                    ),
                    "CONFIRMATION_EXPIRED",
                )
                await db.access_tokens.update_one(
                    {"token_hash": digests[0]}, {"$set": {"revoked_at": datetime.now(UTC)}}
                )
            async with httpx2.AsyncClient(base_url=base_url, timeout=10) as rest:
                assert (
                    await rest.get("/mcp", headers={"Authorization": f"Bearer {owner}"})
                ).status_code == 401
        finally:
            for collection in ("carts", "orders", "confirmations", "access_tokens", "audit_events"):
                await db[collection].delete_many({"user_id": {"$in": ids}})
            await db.users.delete_many({"_id": {"$in": ids}})
