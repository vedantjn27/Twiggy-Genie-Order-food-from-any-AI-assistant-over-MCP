"""Owner-scoped REST catalog, cart, checkout, and tracking routes."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, Response
from pydantic import ValidationError

from app.api.auth import WebUser
from app.core.errors import ApiError
from app.domain.catalog import DishId, RestaurantId
from app.domain.search import SearchFilters
from app.services.browse import BrowseQuery, BrowseService, CatalogSort, SearchRequest
from app.services.commerce import CommerceService
from app.services.commerce_models import (
    AddItem,
    ApprovalDecision,
    CartView,
    ConstraintKey,
    Menu,
    OrderPage,
    OrderView,
    PendingApproval,
    PlaceRequest,
    Preview,
    PreviewRequest,
    PublicId,
    RestaurantPage,
    SetQuantity,
)
from app.services.preferences import Preferences, Rebuilt, Reorder, Usual

router = APIRouter(prefix="/api")


def get_commerce(request: Request) -> CommerceService:
    service: CommerceService | None = request.app.state.commerce
    if service is None:
        raise ApiError(503, "NOT_READY", "Commerce storage is unavailable.")
    return service


type Commerce = Annotated[CommerceService, Depends(get_commerce)]
type SearchTerm = Annotated[str, Query(min_length=1, max_length=120)]


@router.get("/preferences/usuals", tags=["preferences"])
async def usuals(
    principal: WebUser, service: Commerce, limit: Annotated[int, Query(ge=1, le=50)] = 20
) -> list[Usual]:
    return await Preferences(service).usuals(principal.user_id, limit)


@router.post("/preferences/usuals/reorder", tags=["preferences"])
async def reorder(payload: Reorder, principal: WebUser, service: Commerce) -> Rebuilt:
    return await Preferences(service).rebuild(principal.user_id, payload)


@router.get("/restaurants", tags=["catalog"])
async def restaurants(
    principal: WebUser,
    service: Commerce,
    q: SearchTerm | None = None,
    dish_query: SearchTerm | None = None,
    cuisine: SearchTerm | None = None,
    veg: bool = False,
    max_price: Annotated[int | None, Query(gt=0)] = None,
    min_rating: Annotated[float | None, Query(ge=0, le=5)] = None,
    max_eta: Annotated[int | None, Query(gt=0)] = None,
    min_spice: Annotated[int | None, Query(ge=0, le=5)] = None,
    max_spice: Annotated[int | None, Query(ge=0, le=5)] = None,
    light: bool = False,
    open_only: bool = True,
    sort: CatalogSort = "recommended",
    cursor: RestaurantId | None = None,
    limit: Annotated[int, Query(ge=1, le=10)] = 10,
) -> RestaurantPage:
    try:
        filters = SearchFilters(
            cuisine=cuisine,
            max_price=max_price,
            min_rating=min_rating,
            max_eta_minutes=max_eta,
            min_spice=min_spice,
            max_spice=max_spice,
            light=light,
        )
    except ValidationError:
        raise ApiError(422, "VALIDATION", "The search filters conflict.") from None
    return await BrowseService(service).restaurants(
        principal.user_id,
        BrowseQuery(
            filters=filters,
            query=q,
            dish_query=dish_query,
            veg_only=veg,
            open_only=open_only,
            sort=sort,
            cursor=cursor,
            limit=limit,
        ),
    )


@router.post("/restaurants/search", tags=["catalog"])
async def search_with_contract(
    payload: SearchRequest, principal: WebUser, service: Commerce
) -> RestaurantPage:
    filters = SearchFilters.model_validate(
        payload.model_dump(include=set(SearchFilters.model_fields))
    )
    return await BrowseService(service).restaurants(
        principal.user_id,
        BrowseQuery(
            filters=filters,
            constraints=payload.constraints,
            query=payload.q,
            dish_query=payload.dish_query,
            veg_only=payload.veg,
            open_only=payload.open_only,
            sort=payload.sort,
            cursor=payload.cursor,
            limit=payload.limit,
        ),
    )


@router.get("/restaurants/{restaurant_id}/menu", tags=["catalog"])
async def menu(
    restaurant_id: RestaurantId,
    principal: WebUser,
    service: Commerce,
    dish_query: SearchTerm | None = None,
    include_blocked: bool = True,
) -> Menu:
    return await BrowseService(service).menu(
        principal.user_id, restaurant_id, dish_query=dish_query, include_blocked=include_blocked
    )


@router.get("/cart/items", tags=["cart"])
async def view_cart(principal: WebUser, service: Commerce) -> CartView:
    return await service.view_cart(principal.user_id)


@router.post("/cart/items", tags=["cart"])
async def add_item(payload: AddItem, principal: WebUser, service: Commerce) -> CartView:
    return await service.change_item(principal.user_id, payload)


@router.patch("/cart/items/{dish_id}", tags=["cart"])
async def set_item(
    dish_id: DishId, payload: SetQuantity, principal: WebUser, service: Commerce
) -> CartView:
    return await service.change_item(
        principal.user_id,
        AddItem(dish_id=dish_id, quantity=payload.quantity, mode="set"),
        existing_only=True,
    )


@router.delete("/cart/items/{dish_id}", tags=["cart"])
async def remove_item(dish_id: DishId, principal: WebUser, service: Commerce) -> CartView:
    return await service.change_item(
        principal.user_id, AddItem(dish_id=dish_id, quantity=0, mode="set"), existing_only=True
    )


@router.delete("/cart", tags=["cart"])
async def clear_cart(principal: WebUser, service: Commerce) -> CartView:
    return await service.clear_cart(principal.user_id)


@router.delete("/cart/constraints/{key}", tags=["cart"])
async def clear_constraint(key: ConstraintKey, principal: WebUser, service: Commerce) -> CartView:
    return await service.clear_constraint(principal.user_id, key)


@router.post("/orders/preview", tags=["orders"])
async def preview_order(
    principal: WebUser, service: Commerce, payload: PreviewRequest | None = None
) -> Preview:
    return await service.preview(
        principal.user_id,
        acknowledge_unverifiable=payload.acknowledge_unverifiable if payload else False,
    )


@router.post("/orders", status_code=201, tags=["orders"])
async def place_order(payload: PlaceRequest, principal: WebUser, service: Commerce) -> OrderView:
    return await service.place(
        principal.user_id, payload.confirmation_id, payload.acknowledged_total
    )


@router.get("/approvals", tags=["approvals"])
async def approvals(principal: WebUser, service: Commerce) -> list[PendingApproval]:
    return await service.approvals(principal.user_id)


@router.post("/approvals/{approval_id}/approve", status_code=201, tags=["approvals"])
async def approve(
    approval_id: PublicId, payload: ApprovalDecision, principal: WebUser, service: Commerce
) -> OrderView:
    return await service.approve(principal.user_id, approval_id, payload)


@router.post("/approvals/{approval_id}/reject", status_code=204, tags=["approvals"])
async def reject(approval_id: PublicId, principal: WebUser, service: Commerce) -> Response:
    await service.reject(principal.user_id, approval_id)
    return Response(status_code=204)


@router.get("/orders", tags=["orders"])
async def order_history(
    principal: WebUser,
    service: Commerce,
    cursor: PublicId | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
) -> OrderPage:
    return await service.orders(principal.user_id, before=cursor, limit=limit)


@router.get("/orders/{order_id}", tags=["orders"])
async def track_order(order_id: PublicId, principal: WebUser, service: Commerce) -> OrderView:
    return await service.track(principal.user_id, order_id)


@router.post("/orders/{order_id}/cancel", tags=["orders"])
async def cancel_order(order_id: PublicId, principal: WebUser, service: Commerce) -> OrderView:
    return await service.cancel(principal.user_id, order_id)
