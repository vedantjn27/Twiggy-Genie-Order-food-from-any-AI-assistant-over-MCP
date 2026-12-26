"""Run an ordering acceptance check against a running Twiggy Genie HTTP server."""

import argparse
import asyncio
from datetime import UTC, datetime
from importlib.metadata import version
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import httpx2
from mcp import Client
from mcp.types import CallToolResult

from app.agent.mcp_client import Bearer
from scripts.seed import DATA_DIR, load_dataset

TOOL_NAMES = frozenset(
    {
        "search_restaurants",
        "get_menu",
        "add_to_cart",
        "view_cart",
        "preview_order",
        "place_order",
        "track_order",
        "cancel_order",
    }
)


def require(condition: bool, message: str) -> None:
    if not condition:
        raise RuntimeError(message)


async def issue_eval(
    client: httpx2.AsyncClient, *, allergies: list[str], city: str = "Bangalore"
) -> str:
    response = await client.post(
        "/api/eval/token",
        json={"diet": "veg", "city": city, "allergens": allergies},
    )
    require(
        response.status_code == 200, f"Test token issuance returned HTTP {response.status_code}."
    )
    result = response.json()
    require(
        isinstance(result, dict)
        and set(result) == {"token"}
        and isinstance(result["token"], str)
        and result["token"].startswith("twg_"),
        "Unexpected evaluation token response.",
    )
    return str(result["token"])


async def call(client: Client, tool: str, **arguments: Any) -> dict[str, Any]:
    result = await client.call_tool(tool, arguments)
    if result.is_error or not isinstance(result.structured_content, dict):
        raise RuntimeError(f"{tool} did not return a successful structured result.")
    return result.structured_content


def expect_error(result: CallToolResult, expected: str) -> None:
    require(result.is_error, f"Expected {expected}; the tool succeeded.")
    body = result.structured_content
    require(
        isinstance(body, dict) and body.get("error", {}).get("code") == expected,
        f"The tool did not return the expected {expected} error.",
    )


def dataset_pair() -> tuple[dict[str, Any], dict[str, Any]]:
    data = load_dataset(DATA_DIR)
    city = {row["_id"] for row in data.restaurants if row["city"] == "Bengaluru" and row["is_open"]}
    dishes = [
        row for row in data.dishes if row["restaurant_id"] in city and row["veg_type"] == "veg"
    ]
    blocked = {row["restaurant_id"]: row for row in dishes if "peanut" in row["allergens"]}
    safe = next(row for row in dishes if row["restaurant_id"] in blocked and not row["allergens"])
    return safe, blocked[safe["restaurant_id"]]


async def run_checks(
    base_url: str, owner_token: str, other_token: str, high_value_threshold: int
) -> None:
    safe, unsafe = dataset_pair()
    endpoint = base_url.rstrip("/") + "/mcp"
    async with (
        Client(endpoint, auth=Bearer(owner_token)) as owner,
        Client(endpoint, auth=Bearer(other_token)) as other,
    ):
        tools = {tool.name: tool for tool in (await owner.list_tools()).tools}
        require(set(tools) == TOOL_NAMES, "Unexpected tool list.")
        for tool in tools.values():
            require(
                tool.output_schema is not None
                and tool.output_schema.get("type") == "object"
                and tool.input_schema.get("type") == "object"
                and "user_id" not in tool.input_schema.get("properties", {}),
                f"Incomplete or unsafe schema for {tool.name}.",
            )
        search_annotations = tools["search_restaurants"].annotations
        cart_annotations = tools["view_cart"].annotations
        require(
            search_annotations is not None
            and search_annotations.read_only_hint is False
            and cart_annotations is not None
            and cart_annotations.read_only_hint is True,
            "Search and cart annotations must distinguish reads from contract writes.",
        )
        attempted = await owner.call_tool("view_cart", {"user_id": "another-owner"})
        require(attempted.is_error, "The tool accepted an unsupported user_id.")

        first_menu = await call(other, "get_menu", restaurant_id="R001")
        require(any(row["id"] == "D0001" for row in first_menu["dishes"]), "D0001 was missing.")
        first_cart = await call(other, "add_to_cart", dish_id="D0001")
        require(first_cart["restaurant_id"] == "R001", "D0001 was not added to R001.")
        await call(other, "add_to_cart", dish_id="D0001", mode="set", quantity=0)
        require(
            (await owner.call_tool("place_order", {})).is_error, "Missing confirmation accepted."
        )

        menu = await call(owner, "get_menu", restaurant_id=safe["restaurant_id"])
        require("description" not in menu and "description_raw" not in menu, "Raw text in menu.")
        require(
            {safe["_id"]} <= {row["id"] for row in menu["dishes"]}, "Safe dish missing from menu."
        )
        require(unsafe["_id"] not in {row["id"] for row in menu["dishes"]}, "Unsafe dish in menu.")
        full = await call(
            owner, "get_menu", restaurant_id=safe["restaurant_id"], include_blocked=True
        )
        marked = next(row for row in full["dishes"] if row["id"] == unsafe["_id"])
        require(not marked["allowed"], "The menu must mark the allergen conflict.")
        expect_error(
            await owner.call_tool("add_to_cart", {"dish_id": unsafe["_id"]}), "ALLERGEN_BLOCKED"
        )
        source = load_dataset(DATA_DIR)
        city_restaurants = {
            row["_id"]: row for row in source.restaurants if row["city"] == "Bengaluru"
        }
        closed = next(row for row in city_restaurants.values() if not row["is_open"])
        closed_dish = next(row for row in source.dishes if row["restaurant_id"] == closed["_id"])
        expect_error(
            await owner.call_tool("add_to_cart", {"dish_id": closed_dish["_id"]}),
            "RESTAURANT_CLOSED",
        )
        nonveg = next(
            row
            for row in source.dishes
            if row["restaurant_id"] in city_restaurants
            and city_restaurants[row["restaurant_id"]]["is_open"]
            and row["veg_type"] == "nonveg"
        )
        expect_error(
            await owner.call_tool("add_to_cart", {"dish_id": nonveg["_id"]}), "DIET_BLOCKED"
        )
        flagged = next(row for row in city_restaurants.values() if row["description_flagged"])
        flagged_menu = await call(owner, "get_menu", restaurant_id=flagged["_id"])
        require(
            flagged["description_raw"] not in str(flagged_menu)
            and "description" not in flagged_menu,
            "The flagged restaurant returned raw descriptive text.",
        )

        found = await call(owner, "search_restaurants", limit=2)
        require(bool(found["restaurants"]), "Search did not find any matching restaurant.")
        require(
            all(
                "description" not in row
                and all("peanut" not in dish["allergens"] for dish in row["matching_dishes"])
                for row in found["restaurants"]
            ),
            "Search returned raw descriptions or an allergen violation.",
        )
        initial = await call(owner, "add_to_cart", dish_id=safe["_id"])
        minimum_total = initial["total"]
        require(initial["items"][0]["unit_price"] == safe["price"], "Catalog price mismatch.")
        await call(owner, "add_to_cart", dish_id=safe["_id"], mode="set", quantity=0)
        no_results = await call(
            owner,
            "search_restaurants",
            query="zzzz-no-matching-catalog-item-zzzz",
            constraints={"max_total": minimum_total, "exclude_allergens": ["sesame"]},
        )
        require(not no_results["restaurants"], "Search matched an absent catalog term.")
        cart = await call(owner, "view_cart")
        require(
            cart["contract"]["max_total"] == minimum_total, "Empty search lost the order budget."
        )
        await call(owner, "search_restaurants", constraints={"max_total": minimum_total + 100})
        cart = await call(owner, "add_to_cart", dish_id=safe["_id"])
        require(cart["total"] == minimum_total, "The accepted single-item total changed.")
        expect_error(
            await owner.call_tool("add_to_cart", {"dish_id": safe["_id"], "quantity": 1}),
            "CONSTRAINT_VIOLATION",
        )
        other_cart = await call(other, "view_cart")
        require(not other_cart["items"], "Another user's cart became visible.")
        expect_error(await owner.call_tool("preview_order"), "ACK_REQUIRED")
        older = await call(owner, "preview_order", acknowledge_unverifiable=True)
        preview = await call(owner, "preview_order", acknowledge_unverifiable=True)
        expect_error(
            await owner.call_tool("place_order", {"confirmation_id": older["confirmation_id"]}),
            "CONFIRMATION_STALE",
        )
        expect_error(
            await other.call_tool("place_order", {"confirmation_id": preview["confirmation_id"]}),
            "CONFIRMATION_INVALID",
        )
        expect_error(
            await owner.call_tool("place_order", {"confirmation_id": "missing-confirmation"}),
            "CONFIRMATION_INVALID",
        )
        placed = await call(
            owner,
            "place_order",
            confirmation_id=preview["confirmation_id"],
            acknowledged_total=preview["total"] if preview["requires_ack"] else None,
        )
        expect_error(
            await owner.call_tool("place_order", {"confirmation_id": preview["confirmation_id"]}),
            "CONFIRMATION_ALREADY_USED",
        )
        tracked = await call(owner, "track_order")
        require(
            tracked["order_id"] == placed["order_id"] and tracked["simulated"], "Tracking mismatch."
        )
        for tool_name in ("track_order", "cancel_order"):
            expect_error(
                await other.call_tool(tool_name, {"order_id": placed["order_id"]}), "NOT_FOUND"
            )
        cancelled = await call(owner, "cancel_order", order_id=placed["order_id"])
        require(cancelled["status"] == "CANCELLED", "Cancellation did not update the order.")

        quantity = high_value_threshold // safe["price"] + 1
        await call(other, "add_to_cart", dish_id=safe["_id"], quantity=quantity, mode="set")
        expensive = await call(other, "preview_order")
        require(expensive["requires_ack"], "A high-value order did not ask for acknowledgement.")
        expect_error(
            await other.call_tool("place_order", {"confirmation_id": expensive["confirmation_id"]}),
            "ACK_REQUIRED",
        )
        payload = {
            "confirmation_id": expensive["confirmation_id"],
            "acknowledged_total": expensive["total"],
        }
        attempts = await asyncio.gather(
            *(other.call_tool("place_order", payload) for _ in range(20))
        )
        successes = [result for result in attempts if not result.is_error]
        require(len(successes) == 1, "Concurrent placement did not produce exactly one success.")
        high_order = successes[0].structured_content
        require(isinstance(high_order, dict), "Missing order details.")
        assert high_order is not None
        for result in attempts:
            if result.is_error:
                expect_error(result, "CONFIRMATION_ALREADY_USED")
                assert result.structured_content is not None
                require(
                    result.structured_content["error"]["details"]["order_id"]
                    == high_order["order_id"],
                    "A duplicate confirmation referenced a different order.",
                )
        latest = await call(other, "track_order")
        require(
            latest["order_id"] == high_order["order_id"] != placed["order_id"],
            "High-value order did not complete for the second account.",
        )

        eta = initial["eta_minutes"]
        spice = safe["spice_level"]
        limits = {"max_eta_minutes": eta - 1}
        limits.update({"max_spice": spice - 1} if spice else {"min_spice": spice + 1})
        await call(other, "search_restaurants", constraints=limits)
        await call(
            other,
            "search_restaurants",
            constraints={"max_eta_minutes": eta, "min_spice": 0, "max_spice": 5},
        )
        state = await call(other, "view_cart")
        require(
            all(state["contract"][key] == value for key, value in limits.items()),
            "ETA or spice limit was loosened.",
        )
        expect_error(
            await other.call_tool("add_to_cart", {"dish_id": safe["_id"]}), "CONSTRAINT_VIOLATION"
        )
        blocked = await call(
            other, "get_menu", restaurant_id=safe["restaurant_id"], include_blocked=True
        )
        row = next(item for item in blocked["dishes"] if item["id"] == safe["_id"])
        require(
            set(limits) <= {reason["rule"] for reason in row["blocked_reasons"]},
            "Menu missed a saved ETA or spice restriction.",
        )

    async with Client(endpoint, mode="legacy", auth=Bearer(owner_token)) as legacy:
        require(
            {tool.name for tool in (await legacy.list_tools()).tools} == TOOL_NAMES,
            "Legacy Streamable HTTP tool discovery failed.",
        )
        require(not (await call(legacy, "view_cart"))["items"], "Legacy cart read mismatch.")


async def run(base_url: str, out: Path | None = None) -> None:
    started = datetime.now(UTC)
    async with httpx2.AsyncClient(base_url=base_url, timeout=15) as client:
        meta = await client.get("/api/meta")
        require(meta.status_code == 200, "Catalog metadata is unavailable.")
        owner = await issue_eval(client, allergies=["peanut"])
        other = await issue_eval(client, allergies=[])
        await run_checks(base_url, owner, other, int(meta.json()["high_value_threshold"]))
        flagged = [row for row in load_dataset(DATA_DIR).restaurants if row["description_flagged"]]
        for city in sorted({row["city"] for row in flagged}):
            token = await issue_eval(client, city=city, allergies=[])
            async with Client(base_url.rstrip("/") + "/mcp", auth=Bearer(token)) as mcp:
                for row in flagged:
                    if row["city"] != city:
                        continue
                    menu = await call(
                        mcp, "get_menu", restaurant_id=row["_id"], include_blocked=True
                    )
                    require(
                        row["description_raw"] not in str(menu) and "description" not in menu,
                        f"Raw description exposed for {row['_id']}.",
                    )
                    require(menu["restaurant_id"] == row["_id"], "Wrong menu returned.")
    target = urlsplit(base_url)
    report = (
        f"# External MCP acceptance\n\nUTC {started.isoformat()}\n\n"
        f"Target {target.scheme}://{target.hostname}"
        f"{':' + str(target.port) if target.port else ''}/mcp\n\n"
        f"Official Python MCP client {version('mcp')}\n\n"
        "PASS — eight typed tools, evaluation token, R001 menu, D0001 add, "
        "diet, allergens, closed restaurants, description isolation, persistent limits, "
        "cross-user isolation, stale, forged, missing and reused confirmations, "
        f"{len(flagged)} flagged menus, persisted ETA and spice, "
        "one placement out of 20 concurrent calls, "
        "high-value acknowledgement, simulated tracking, cancellation and legacy HTTP.\n"
    )
    if out:
        await asyncio.to_thread(out.parent.mkdir, parents=True, exist_ok=True)
        await asyncio.to_thread(out.write_text, report, encoding="utf8")
    print(report)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", required=True, help="Origin of a seeded Twiggy Genie server")
    parser.add_argument("--out", type=Path, help="Save a Markdown report at this path.")
    args = parser.parse_args()
    asyncio.run(run(args.base_url, args.out))


if __name__ == "__main__":
    main()
