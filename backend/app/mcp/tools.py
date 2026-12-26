"""The eight tools are adapters over shared browse and commerce services."""

from collections.abc import Awaitable, Callable
from functools import partial
from typing import Any

from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.server.mcpserver.tools import Tool
from mcp.server.mcpserver.utilities.func_metadata import FuncMetadata
from mcp.types import CallToolResult, TextContent, ToolAnnotations
from pydantic import BaseModel, ValidationError
from pymongo.errors import PyMongoError

from app.core.errors import ApiError, ErrorDetail, ErrorEnvelope
from app.domain.catalog import Dish
from app.domain.rules import AllergenRules
from app.domain.search import SearchFilters
from app.mcp.schemas import (
    AddInput,
    CancelInput,
    EmptyInput,
    MenuInput,
    MenuItem,
    MenuOutput,
    OrderResult,
    PlaceInput,
    PreviewInput,
    PublicDish,
    RestaurantHit,
    SearchInput,
    SearchOutput,
    ToolInput,
    TrackingResult,
    TrackInput,
)
from app.services.browse import BrowseQuery, BrowseService
from app.services.commerce import CommerceService
from app.services.commerce_models import CartView, Preview


def _error(code: str, message: str, details: dict[str, Any] | None = None) -> CallToolResult:
    envelope = ErrorEnvelope(error=ErrorDetail(code=code, message=message, details=details or {}))
    return CallToolResult(
        content=[TextContent(type="text", text=envelope.model_dump_json())],
        structured_content=envelope.model_dump(mode="json"),
        is_error=True,
    )


def _tool[Input: ToolInput, Output: BaseModel](
    name: str,
    description: str,
    input_model: type[Input],
    output_model: type[Output],
    handler: Callable[[CommerceService, str, Input], Awaitable[Output]],
    service: Callable[[], CommerceService | None],
    *,
    read_only: bool,
    destructive: bool = False,
    idempotent: bool = False,
) -> Tool:
    async def run(**kwargs: Any) -> CallToolResult:
        token = get_access_token()
        if token is None or token.subject is None or "mcp" not in token.scopes:
            return _error("UNAUTHORIZED", "A valid MCP bearer is required.")
        commerce = service()
        if commerce is None:
            return _error("NOT_READY", "Commerce storage is unavailable.")
        try:
            output = await handler(commerce, token.subject, input_model.model_validate(kwargs))
        except ApiError as exc:
            return _error(exc.code, exc.message, exc.details)
        except ValidationError:
            return _error(
                "VALIDATION", "Check the tool arguments for invalid or conflicting values."
            )
        except PyMongoError:
            return _error("NOT_READY", "Commerce storage is temporarily unavailable.")
        return CallToolResult(
            content=[TextContent(type="text", text=output.model_dump_json())],
            structured_content=output.model_dump(mode="json"),
        )

    return Tool(
        name=name,
        description=description,
        fn=run,
        is_async=True,
        parameters=input_model.model_json_schema(),
        fn_metadata=FuncMetadata(arg_model=input_model, output_model=output_model),
        annotations=ToolAnnotations(
            read_only_hint=read_only,
            destructive_hint=destructive,
            idempotent_hint=idempotent,
            open_world_hint=False,
        ),
    )


def _dish(dish: Dish, eta_minutes: int) -> PublicDish:
    return PublicDish(
        id=dish.id,
        name=dish.name,
        price=dish.price,
        veg_type=dish.veg_type,
        jain_friendly=dish.jain_friendly,
        spice_level=dish.spice_level,
        allergens=dish.allergens,
        eta_minutes=eta_minutes,
    )


async def _search(
    commerce: CommerceService, user_id: str, payload: SearchInput, *, rules: AllergenRules
) -> SearchOutput:
    filters = SearchFilters(
        quantity=payload.quantity,
        light=payload.light,
        cuisine=payload.cuisine,
        max_price=payload.max_price,
        min_rating=payload.min_rating,
        max_eta_minutes=payload.max_eta_minutes,
        min_spice=payload.min_spice,
        max_spice=payload.max_spice,
    )
    output = await BrowseService(commerce).restaurants(
        user_id,
        BrowseQuery(
            filters=filters,
            constraints=payload.constraints.contract(rules) if payload.constraints else None,
            query=payload.query,
            dish_query=payload.dish_query,
            veg_only=payload.veg_only,
            open_only=payload.open_only,
            limit=payload.limit,
        ),
    )
    return SearchOutput(
        budget_hint=output.budget_hint,
        restaurants=[
            RestaurantHit(
                id=row.restaurant.id,
                name=row.restaurant.name,
                city=row.restaurant.city,
                cuisine=row.restaurant.cuisine,
                rating=row.restaurant.rating,
                is_open=row.open_now,
                matching_dishes=[
                    _dish(match.dish, match.eta_minutes) for match in row.matching_dishes
                ],
            )
            for row in output.restaurants
        ],
        assumptions=output.assumptions,
        blocked_by=output.blocked_by,
        unverifiable_allergies=output.unverifiable_allergies,
    )


async def _menu(commerce: CommerceService, user_id: str, payload: MenuInput) -> MenuOutput:
    output = await BrowseService(commerce).menu(
        user_id,
        payload.restaurant_id,
        dish_query=payload.dish_query,
        include_blocked=payload.include_blocked,
    )
    return MenuOutput(
        restaurant_id=output.restaurant.id,
        name=output.restaurant.name,
        dishes=[
            MenuItem(
                **_dish(row.dish, row.eta_minutes).model_dump(),
                allowed=row.allowed,
                blocked_reasons=row.blocked_reasons,
            )
            for row in output.dishes
        ],
        approximate_eta=output.approximate_eta,
        unverifiable_allergies=output.unverifiable_allergies,
    )


async def _add(
    commerce: CommerceService, user_id: str, payload: AddInput, *, rules: AllergenRules
) -> CartView:
    return await commerce.change_item(user_id, payload.change(rules))


async def _cart(commerce: CommerceService, user_id: str, payload: EmptyInput) -> CartView:
    return await commerce.view_cart(user_id)


async def _preview(commerce: CommerceService, user_id: str, payload: PreviewInput) -> Preview:
    return await commerce.preview(
        user_id,
        acknowledge_unverifiable=payload.acknowledge_unverifiable,
        expected_version=payload.expected_version,
    )


async def _place(commerce: CommerceService, user_id: str, payload: PlaceInput) -> OrderResult:
    token = get_access_token()
    grant_id = (token.claims or {}).get("external_grant_id") if token else None
    return OrderResult.from_order(
        await commerce.place(
            user_id, payload.confirmation_id, payload.acknowledged_total, external_grant_id=grant_id
        )
    )


async def _track(commerce: CommerceService, user_id: str, payload: TrackInput) -> TrackingResult:
    order = await commerce.track(user_id, payload.order_id)
    return TrackingResult(
        **OrderResult.from_order(order).model_dump(),
        timeline=order.timeline,
        cancellable=order.cancellable,
    )


async def _cancel(commerce: CommerceService, user_id: str, payload: CancelInput) -> OrderResult:
    return OrderResult.from_order(await commerce.cancel(user_id, payload.order_id))


def commerce_tools(
    service: Callable[[], CommerceService | None], rules: AllergenRules
) -> list[Tool]:
    return [
        _tool(
            "search_restaurants",
            "Find safe catalog matches in your city. max_price is per dish. "
            "quantity checks the total for that many portions. "
            "Use constraints.max_total for a whole-order budget. Passing constraints "
            "tightens and saves the cart contract even when no results match.",
            SearchInput,
            SearchOutput,
            partial(_search, rules=rules),
            service,
            read_only=False,
            idempotent=True,
        ),
        _tool(
            "get_menu",
            "Read a restaurant menu and optionally include policy-blocked dishes.",
            MenuInput,
            MenuOutput,
            _menu,
            service,
            read_only=True,
            idempotent=True,
        ),
        _tool(
            "add_to_cart",
            "Add or set the quantity for a dish. Set quantity to zero to remove it. "
            "Use replace_dish_id for an atomic swap. Confirm before replacing an entire cart.",
            AddInput,
            CartView,
            partial(_add, rules=rules),
            service,
            read_only=False,
            destructive=True,
        ),
        _tool(
            "view_cart",
            "Read your current cart, totals, ETA, warnings, and ordering limits.",
            EmptyInput,
            CartView,
            _cart,
            service,
            read_only=True,
            idempotent=True,
        ),
        _tool(
            "preview_order",
            "Preview your current cart. Creates a short-lived confirmation ID and invalidates "
            "the previous preview. Show the receipt and ask the user before placing the order.",
            PreviewInput,
            Preview,
            _preview,
            service,
            read_only=False,
            destructive=True,
        ),
        _tool(
            "place_order",
            "Place one order using your latest preview and explicit consent. "
            "For a high-value order ask again and send the exact acknowledged_total.",
            PlaceInput,
            OrderResult,
            _place,
            service,
            read_only=False,
            destructive=True,
            idempotent=True,
        ),
        _tool(
            "track_order",
            "Read the simulated tracking timeline for an owned order or your latest.",
            TrackInput,
            TrackingResult,
            _track,
            service,
            read_only=True,
            idempotent=True,
        ),
        _tool(
            "cancel_order",
            "Cancel an owned order before preparation starts.",
            CancelInput,
            OrderResult,
            _cancel,
            service,
            read_only=False,
            destructive=True,
            idempotent=True,
        ),
    ]
