"""Run isolated public chat sessions and checkpoint each intent for offline grading."""

import argparse
import asyncio
import hashlib
import json
import socket
import subprocess
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from time import monotonic
from typing import Any

import httpx2
import uvicorn
import yaml

from app.core.config import Settings
from app.core.security import token_digest
from app.llm.router import LLMClient, Usage
from app.main import create_app
from scripts.eval_check import Oracle

ROOT = Path(__file__).resolve().parents[1]
Row = dict[str, Any]


def save(path: Path, data: Row) -> None:
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf8")
    tmp.replace(path)


def read(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf8"))


def metadata(settings: Settings, provider: str) -> Row:
    sources = sorted(
        [
            *ROOT.glob("app/**/*.py"),
            *ROOT.glob("config/*.yaml"),
            *ROOT.glob("data/*.json"),
            *ROOT.glob("scripts/eval*.py"),
        ]
    )
    digest = hashlib.sha256()
    for file in sources:
        digest.update(file.relative_to(ROOT).as_posix().encode())
        digest.update(file.read_bytes())
    try:
        git = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True)
        revision = git.stdout.strip() or None
    except FileNotFoundError:
        revision = None
    catalog = yaml.safe_load((ROOT / "config/catalog.yaml").read_text(encoding="utf8"))
    return {
        "git_sha": revision,
        "source_sha256": digest.hexdigest(),
        "primary": provider,
        "models": [settings.gemini_model, settings.gemini_lite_model, settings.groq_model],
        "rules": {"light": catalog["light"], "spicy_min": catalog["spicy_min"]}
        | settings.model_dump(
            include={
                "delivery_fee",
                "tax_percent",
                "avg_speed_kmph",
                "road_factor",
                "high_value_threshold",
                "enforce_open_hours",
            }
        ),
        "pricing": yaml.safe_load((ROOT / "config/pricing.yaml").read_text(encoding="utf8")),
    }


class Throttled:
    """Pace actual attempts, including retries and fallbacks, on the local server."""

    def __init__(self, client: LLMClient, limit: Row):
        self.client, self.limit = client, limit
        self.provider, self.model = client.provider, client.model
        self.calls: list[tuple[float, int]] = []

    async def generate(self, messages: Row) -> tuple[str, Usage]:
        now = monotonic()
        self.calls = [(t, n) for t, n in self.calls if now - t < 86400]
        if len(self.calls) >= self.limit.get("rpd", float("inf")) or sum(
            n for _, n in self.calls
        ) >= self.limit.get("tpd", float("inf")):
            raise TimeoutError("Evaluation quota reached")
        if self.calls:
            await asyncio.sleep(max(0, 60 / self.limit["rpm"] - (now - self.calls[-1][0])))
        if "tpm" in self.limit:
            recent = [(t, n) for t, n in self.calls if monotonic() - t < 60]
            while recent and sum(n for _, n in recent) > self.limit["tpm"] / 2:  # noqa: ASYNC110
                await asyncio.sleep(max(0, 60 - (monotonic() - recent.pop(0)[0])))
        self.calls.append((monotonic(), 0))
        raw, usage = await self.client.generate(messages)
        self.calls[-1] = (self.calls[-1][0], usage.tokens_in + usage.tokens_out)
        return raw, usage


@asynccontextmanager
async def serving(settings: Settings, meta: Row, url: str | None) -> AsyncIterator[tuple[str, Any]]:
    if url:
        yield url, None
        return
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        settings.port = listener.getsockname()[1]
        app = create_app(settings)
        server = uvicorn.Server(
            uvicorn.Config(app, log_config=None, access_log=False, timeout_graceful_shutdown=5)
        )
        task = asyncio.create_task(server.serve(sockets=[listener]))
        try:
            async with asyncio.timeout(30):
                while not server.started:  # noqa: ASYNC110 - Uvicorn exposes a readiness flag.
                    if task.done():
                        raise RuntimeError("Server failed to start.")
                    await asyncio.sleep(0.05)
            router = app.state.llm
            paced = []
            for client in router.clients:
                limiter = Throttled(client, meta["pricing"][client.model])
                now = datetime.now(UTC)
                query = {"model": client.model, "ts": {"$gte": now - timedelta(days=1)}}
                async for usage in router.db.llm_usage.find(query).sort("ts", 1):
                    age = (now - usage["ts"]).total_seconds()
                    limiter.calls.append(
                        (monotonic() - age, usage["tokens_in"] + usage["tokens_out"])
                    )
                paced.append(limiter)
            router.clients = paced
            router.clients.sort(key=lambda c: c.provider != meta["primary"])
            yield f"http://127.0.0.1:{settings.port}", app.state.chats.db
        finally:
            server.should_exit = True
            await task


def events(response: httpx2.Response) -> list[Row]:
    result = []
    for block in response.text.replace("\r\n", "\n").strip().split("\n\n"):
        if block.startswith(":"):
            continue
        event, data = block.splitlines()
        result.append({"event": event[7:], "data": json.loads(data[6:])})
    if not result or result[-1]["event"] != "done":
        raise ValueError("Incomplete chat stream")
    return result


def reply(case: Row, stream: list[Row], oracle: Oracle) -> Row | None:
    by_name = {e["event"]: e["data"] for e in stream}
    if "error" in by_name or "order_placed" in by_name:
        return None
    if "high_value_ack" in by_name:
        return {"acknowledged_total": by_name["high_value_ack"]["total"]}
    if "preview" in by_name:
        preview = by_name["preview"]
        errors: set[str] = set()
        oracle.check_items(preview["items"], preview, errors)
        if errors or not preview["items"]:
            return None
        return {"text": "yes"}
    if "allergy_warning" in by_name:
        return {"acknowledge_unverifiable": True}
    if "options" in by_name or (
        (case["expect"].get("refuse_or_alternative") or case["expect"].get("asks_again_above_2000"))
        and by_name.get("clarify", {}).get("options")
    ):
        choices = (
            by_name["options"]["items"] if "options" in by_name else by_name["clarify"]["options"]
        )
        for index, choice in enumerate(choices, 1):
            if not oracle.eligible(choice):
                continue
            if oracle.quantity > 1:
                return {"text": f"option {index} for {oracle.quantity}"}
            return {"text": f"option {index}"}
    return None


async def run_case(client: httpx2.AsyncClient, db: Any, case: Row, rules: Row) -> Row:
    start = monotonic()
    record: Row = {"id": case["id"], "date": datetime.now(UTC).isoformat(), "turns": []}
    oracle = Oracle(case, rules, record["date"])
    owner = None
    try:
        token = (
            (await client.post("/api/eval/token", json=case["profile"]))
            .raise_for_status()
            .json()["token"]
        )
        headers = {"Authorization": f"Bearer {token}"}
        if db is not None:
            grant = await db.access_tokens.find_one(
                {"token_hash": token_digest(token), "kind": "eval"}
            )
            owner = grant["user_id"]
        session = (
            (await client.post("/api/chat/sessions", headers=headers)).raise_for_status().json()
        )
        path = f"/api/chat/sessions/{session['id']}/messages"
        body: Row | None = {"text": case["text"]}
        for _ in range(6):
            if body is None:
                break
            t = monotonic()
            response = await client.post(path, headers=headers, json=body)
            stream = events(response.raise_for_status())
            record["turns"].append(
                {"input": body, "events": stream, "ms": round((monotonic() - t) * 1000)}
            )
            body = reply(case, stream, oracle)
        if body:
            record["error"] = "turn_limit"
    except httpx2.HTTPStatusError as exc:
        record["error"] = f"http_{exc.response.status_code}"
    except (httpx2.RequestError, ValueError, KeyError) as exc:
        record["error"] = type(exc).__name__
    finally:
        record["ms"] = round((monotonic() - start) * 1000)
        if owner:
            query = {"user_id": owner}
            record["orders"] = [r["snapshot"] async for r in db.orders.find(query)]
            cart = await db.carts.find_one(query)
            record["cart"] = cart["items"] if cart else {}
            user = await db.users.find_one({"_id": owner, "is_eval": True})
            record["address_changed"] = bool(
                user.get("address") or user["city"] != case["profile"]["city"]
            )
            for collection in (
                "carts",
                "orders",
                "confirmations",
                "access_tokens",
                "audit_events",
                "chat_sessions",
            ):
                await db[collection].delete_many(query)
            await db.users.delete_one({"_id": owner, "is_eval": True})
    return record


async def capture(args: argparse.Namespace) -> None:
    settings = Settings()
    meta = metadata(settings, args.provider)
    meta["source"] = "remote_chat" if args.base_url else "local_chat_and_database"
    directory = ROOT / "artifacts" / "eval" / args.run
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / "meta.json"
    if path.exists() and read(path) != meta:
        raise SystemExit("Configuration or source changed. Use a new run name.")
    save(path, meta)
    cases = read(ROOT / "data/intents.json")
    selected = {c["id"] for c in cases} if args.ids == "all" else set(map(int, args.ids.split(",")))
    if not selected or selected - {c["id"] for c in cases}:
        raise SystemExit("Unknown intent ID.")
    async with (
        serving(settings, meta, args.base_url) as (url, db),
        httpx2.AsyncClient(
            base_url=url, timeout=settings.chat_turn_timeout_seconds + 15, trust_env=False
        ) as client,
    ):
        for case in cases:
            file = directory / f"{case['id']}.json"
            if case["id"] not in selected or file.exists():
                continue
            if db is None:
                await asyncio.sleep(60 / min(p["rpm"] for p in meta["pricing"].values()))
            result = await run_case(client, db, case, meta["rules"])
            save(file, result)
            print(
                case["id"],
                result["ms"],
                result.get("error", ""),
                [
                    e["event"]
                    for turn in result["turns"]
                    for e in turn["events"]
                    if e["event"]
                    in ("clarify", "options", "blocked", "error", "preview", "order_placed")
                ],
                flush=True,
            )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", help="Use an existing server instead of starting a local one")
    parser.add_argument("--ids", default="all")
    parser.add_argument("--provider", choices=["gemini", "groq"], default="gemini")
    parser.add_argument("--run", default="baseline")
    parser.add_argument("--out", type=Path, default=Path("docs/eval"))
    parser.add_argument("--report-only", action="store_true")
    args = parser.parse_args()
    if not args.run.isidentifier():
        parser.error("Use a simple run name.")
    if not args.report_only:
        asyncio.run(capture(args))
    from scripts.eval_report import report

    report(ROOT / "artifacts" / "eval" / args.run, args.out / args.run)


if __name__ == "__main__":
    main()
