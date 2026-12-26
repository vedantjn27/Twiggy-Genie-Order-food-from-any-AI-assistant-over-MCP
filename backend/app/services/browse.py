"""Catalog browsing and search over the shared ordering policy."""

from dataclasses import dataclass
from typing import Annotated, Literal

from pydantic import Field

from app.core.errors import ApiError
from app.domain.catalog import CatalogText, RestaurantId
from app.domain.constraints import IntentContract
from app.domain.policy import CartLine, assess_cart, restaurant_is_open
from app.domain.sanitize import display_text
from app.domain.search import SearchCandidate, SearchFilters, search
from app.services.commerce import AtTime, CommerceService
from app.services.commerce_models import (
    DishMatch,
    Menu,
    MenuDish,
    RestaurantMatch,
    RestaurantPage,
)
from app.services.preferences import Preferences

type CatalogSort = Literal["recommended", "rating", "price", "eta"]


class SearchRequest(SearchFilters):
    q: CatalogText | None = None
    dish_query: CatalogText | None = None
    veg: bool = False
    open_only: bool = True
    sort: CatalogSort = "recommended"
    cursor: RestaurantId | None = None
    limit: Annotated[int, Field(strict=True, ge=1, le=10)] = 10
    constraints: IntentContract | None = None


@dataclass(frozen=True)
class BrowseQuery:
    filters: SearchFilters
    constraints: IntentContract | None = None
    query: str | None = None
    dish_query: str | None = None
    veg_only: bool = False
    open_only: bool = True
    sort: CatalogSort = "recommended"
    cursor: str | None = None
    limit: int = 10


def _term(value: str | None) -> str:
    return display_text(value).casefold() if value else ""


class BrowseService:
    def __init__(self, commerce: CommerceService) -> None:
        self.commerce = commerce

    async def restaurants(self, user_id: str, query: BrowseQuery) -> RestaurantPage:
        commerce = self.commerce
        if query.filters.quantity > commerce.settings.max_cart_item_quantity:
            raise ApiError(422, "QUANTITY_LIMIT", "Choose a smaller quantity.")
        if query.constraints is not None:
            await commerce.store_constraints(user_id, query.constraints)
        instant = commerce.clock.now()
        context = await commerce.delivery_context(user_id, instant)
        cart = await commerce.repo.cart(user_id)
        restaurants = {restaurant.id: restaurant for restaurant in context.restaurants}
        dishes = await commerce.catalog.dishes_for_restaurants(list(restaurants))
        dish_records = {dish.id: dish for dish in dishes}
        history = await Preferences(commerce).history(user_id, 50)
        frequency = {r["_id"]["dish"]: r["count"] for r in history}
        maximum = max(frequency.values(), default=1)
        q, dish_query = _term(query.query), _term(query.dish_query)
        candidates = [
            SearchCandidate(
                dish, restaurants[dish.restaurant_id], frequency.get(dish.id, 0) / maximum
            )
            for dish in dishes
            if (not query.veg_only or dish.veg_type == "veg")
            and (
                not dish_query
                or dish_query in dish.name.casefold()
                or dish_query in dish.base_name.casefold()
            )
            and (
                not q
                or q in dish.name.casefold()
                or q in restaurants[dish.restaurant_id].name.casefold()
                or q in restaurants[dish.restaurant_id].cuisine.casefold()
            )
        ]
        result = search(
            candidates,
            context.subject,
            cart.contract,
            query.filters,
            AtTime(instant),
            commerce.options,
            commerce.rules,
        )
        rows: dict[str, RestaurantMatch] = {}
        matches = result.matches
        if query.sort == "price":
            matches = tuple(
                sorted(matches, key=lambda row: (row.candidate.dish.price, row.candidate.dish.id))
            )
        elif query.sort == "eta":
            matches = tuple(
                sorted(matches, key=lambda row: (row.eta_minutes, row.candidate.dish.id))
            )
        for match in matches:
            restaurant = restaurants[match.candidate.restaurant.id]
            row = rows.setdefault(
                restaurant.id,
                RestaurantMatch(restaurant=restaurant, open_now=True, matching_dishes=[]),
            )
            if len(row.matching_dishes) < 3:
                row.matching_dishes.append(
                    DishMatch(
                        dish=dish_records[match.candidate.dish.id], eta_minutes=match.eta_minutes
                    )
                )
        if (
            not query.open_only
            and not query.veg_only
            and not dish_query
            and all(
                getattr(query.filters, key) is None
                for key in ("max_price", "max_eta_minutes", "min_spice", "max_spice")
            )
            and not query.filters.light
        ):
            for restaurant in context.restaurants:
                if (
                    not restaurant_is_open(
                        restaurant, instant, enforce_hours=commerce.options.enforce_open_hours
                    )
                    and (
                        not q
                        or q in restaurant.name.casefold()
                        or q in restaurant.cuisine.casefold()
                    )
                    and (
                        not query.filters.cuisine
                        or _term(query.filters.cuisine) == restaurant.cuisine.casefold()
                    )
                    and (
                        query.filters.min_rating is None
                        or restaurant.rating >= query.filters.min_rating
                    )
                ):
                    rows[restaurant.id] = RestaurantMatch(
                        restaurant=restaurant, open_now=False, matching_dishes=[]
                    )
        ordered = list(rows.values())
        if query.sort == "rating":
            ordered.sort(key=lambda row: (-row.restaurant.rating, row.restaurant.id))
        elif query.sort == "price":
            ordered.sort(
                key=lambda row: (
                    min((match.dish.price for match in row.matching_dishes), default=float("inf")),
                    row.restaurant.id,
                )
            )
        elif query.sort == "eta":
            ordered.sort(
                key=lambda row: (
                    min((match.eta_minutes for match in row.matching_dishes), default=float("inf")),
                    row.restaurant.id,
                )
            )
        if query.cursor is not None:
            offset = next(
                (
                    index + 1
                    for index, row in enumerate(ordered)
                    if row.restaurant.id == query.cursor
                ),
                None,
            )
            if offset is None:
                raise ApiError(422, "INVALID_CURSOR", "Restart the search to get a fresh page.")
            ordered = ordered[offset:]
        page = ordered[: query.limit]
        return RestaurantPage(
            restaurants=page,
            budget_hint=result.budget_hint,
            next_cursor=page[-1].restaurant.id if len(ordered) > query.limit else None,
            assumptions=list(result.assumptions),
            blocked_by=list(result.blocked_by),
            unverifiable_allergies=list(result.unverifiable_allergies),
        )

    async def menu(
        self, user_id: str, restaurant_id: str, *, dish_query: str | None, include_blocked: bool
    ) -> Menu:
        commerce = self.commerce
        instant = commerce.clock.now()
        context = await commerce.delivery_context(user_id, instant)
        restaurant = next((row for row in context.restaurants if row.id == restaurant_id), None)
        if restaurant is None:
            raise ApiError(404, "NOT_FOUND", "Restaurant was not found.")
        cart = await commerce.repo.cart(user_id)
        subject = context.subject
        term = _term(dish_query)
        rows = []
        for dish in await commerce.catalog.menu(restaurant_id):
            if term and term not in dish.name.casefold() and term not in dish.base_name.casefold():
                continue
            assessment = assess_cart(
                [CartLine(dish=dish, quantity=1)],
                restaurant,
                subject,
                cart.contract,
                AtTime(instant),
                commerce.options,
            )
            if (assessment.violations and not include_blocked) or assessment.estimate is None:
                continue
            rows.append(
                MenuDish(
                    dish=dish,
                    allowed=not assessment.violations,
                    blocked_reasons=list(assessment.violations),
                    eta_minutes=assessment.estimate.total_minutes,
                )
            )
        return Menu(
            restaurant=restaurant,
            dishes=rows,
            approximate_eta=subject.destination.source == "city_centroid",
            unverifiable_allergies=sorted(
                subject.allergies.unverifiable | cart.contract.unverifiable_allergies
            ),
        )
