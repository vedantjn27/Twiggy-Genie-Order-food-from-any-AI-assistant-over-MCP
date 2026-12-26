"""Owner-specific order history, current eligibility, and atomic reordering."""

from typing import Annotated

from pydantic import BaseModel, Field
from pymongo.asynchronous.client_session import AsyncClientSession

from app.core.errors import ApiError
from app.db.catalog import Document
from app.domain.catalog import DishId, RestaurantId
from app.services.commerce import CommerceService, _enforce
from app.services.commerce_models import CartItem, CartState, CartView, StrictBody


class Usual(BaseModel):
    restaurant_id: RestaurantId
    restaurant: str | None
    item: CartItem
    count: int
    current_price: int | None
    changes: list[str]
    blocked: list[str]


class Reorder(StrictBody):
    dish_id: DishId
    expected_version: Annotated[int, Field(strict=True, ge=0)]
    replace_cart: bool = False


class Rebuilt(BaseModel):
    cart: CartView
    changes: list[str]


class Preferences:
    def __init__(self, commerce: CommerceService):
        self.commerce = commerce

    async def history(
        self,
        owner: str,
        limit: int,
        dish_id: str | None = None,
        session: AsyncClientSession | None = None,
    ) -> list[Document]:
        match: Document = {"user_id": owner, "cancelled_at": None}
        if dish_id:
            match["snapshot.items.dish_id"] = dish_id
        pipeline: list[Document] = [
            {"$match": match},
            {"$sort": {"placed_at": -1, "_id": -1}},
            {
                "$project": {
                    "snapshot.restaurant_id": 1,
                    "placed_at": 1,
                    "items": {"$ifNull": ["$host_items", "$snapshot.items"]},
                }
            },
            {"$unwind": "$items"},
        ]
        if dish_id:
            pipeline.append({"$match": {"items.dish_id": dish_id}})
        pipeline.extend(
            [
                {
                    "$group": {
                        "_id": {"restaurant": "$snapshot.restaurant_id", "dish": "$items.dish_id"},
                        "count": {"$sum": 1},
                        "last": {"$first": "$items"},
                        "recent": {"$first": "$placed_at"},
                    }
                },
                {"$sort": {"count": -1, "recent": -1, "_id.dish": 1}},
                {"$limit": limit},
            ]
        )
        cursor = await self.commerce.repo.database.orders.aggregate(pipeline, session=session)
        return [row async for row in cursor]

    async def usuals(self, owner: str, limit: int = 20) -> list[Usual]:
        rows = await self.history(owner, limit)
        if not rows:
            return []
        service = self.commerce
        now = service.clock.now()
        context = await service.delivery_context(owner, now)
        cart = await service.repo.cart(owner)
        restaurants = {r.id: r.name for r in context.restaurants}
        results = []
        for row in rows:
            item = CartItem.model_validate(row["last"])
            rid = row["_id"]["restaurant"]
            candidate = CartState(
                user_id=owner,
                restaurant_id=rid,
                items={item.dish_id: item.quantity},
                contract=cart.contract,
            )
            price = None
            changes: list[str] = []
            blocked = []
            try:
                checked = await service._inspect(candidate, context, now)
                price = checked.items[0].unit_price
                changes = changed(item, checked.items[0])
                blocked = [violation.detail for violation in checked.assessment.violations]
                if checked.assessment.requires_allergy_ack:
                    changes.append("Review the unverified allergy warning before checkout.")
            except ApiError as error:
                blocked = [error.message]
            results.append(
                Usual(
                    restaurant_id=rid,
                    restaurant=restaurants.get(rid),
                    item=item,
                    count=row["count"],
                    current_price=price,
                    changes=changes,
                    blocked=blocked,
                )
            )
        return results

    async def rebuild(self, owner: str, request: Reorder) -> Rebuilt:
        service = self.commerce
        await service.repo.ensure_cart(owner)

        async def write(session: AsyncClientSession) -> Rebuilt:
            now = service.clock.now()
            context = await service.delivery_context(owner, now, session, lock_profile=True)
            cart = await service.repo.cart(owner, session)
            if cart.version != request.expected_version or (
                cart.items and not request.replace_cart
            ):
                raise ApiError(409, "CART_CHANGED", "Review the existing cart before replacing it.")
            rows = await self.history(owner, 1, request.dish_id, session)
            if not rows:
                raise ApiError(404, "NO_HISTORY", "That dish is absent from your order history.")
            last = CartItem.model_validate(rows[0]["last"])
            if last.quantity > service.settings.max_cart_item_quantity:
                raise ApiError(409, "QUANTITY_LIMIT", "Choose a smaller quantity.")
            cart.items = {last.dish_id: last.quantity}
            cart.restaurant_id = rows[0]["_id"]["restaurant"]
            cart.version += 1
            cart.active_confirmation = None
            checked = await service._inspect(cart, context, now, session)
            _enforce(checked)
            await service.repo.save_cart(cart, session)
            return Rebuilt(
                cart=service._view(cart, checked), changes=changed(last, checked.items[0])
            )

        return await service._write(owner, "reorder_usual", write)


def changed(old: CartItem, new: CartItem) -> list[str]:
    changes = []
    if old.unit_price != new.unit_price:
        changes.append(f"Price changed from ₹{old.unit_price} to ₹{new.unit_price} per portion.")
    if old.name != new.name:
        changes.append(f"The dish is now named {new.name}.")
    return changes
