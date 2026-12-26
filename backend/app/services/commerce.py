"""Shared cart, checkout, and order services for REST and MCP."""

import hashlib
import json
import logging
import secrets
from collections.abc import Awaitable, Callable
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta
from uuid import uuid4

from pydantic import ValidationError
from pymongo.asynchronous.client_session import AsyncClientSession
from pymongo.errors import PyMongoError

from app.core.clock import Clock
from app.core.config import Settings
from app.core.errors import ApiError
from app.core.security import token_digest
from app.db.catalog import CatalogRepository
from app.db.commerce import CommerceRepository
from app.domain.catalog import CatalogRestaurant
from app.domain.constraints import Allergies, IntentContract, tighten
from app.domain.eta import Coordinates, resolve_destination
from app.domain.lifecycle import OrderStatus, can_cancel, create_schedule, status_at
from app.domain.policy import (
    Assessment,
    CartLine,
    PolicyOptions,
    Subject,
    assess_cart,
    price_cart,
)
from app.domain.receipt import SafetyReceipt, build_receipt
from app.domain.rules import CatalogRules
from app.services.accounts import Account
from app.services.commerce_models import (
    AddItem,
    ApprovalDecision,
    CartItem,
    CartState,
    CartView,
    CheckoutSnapshot,
    Confirmation,
    ConstraintKey,
    Money,
    OrderAddress,
    OrderPage,
    OrderView,
    PendingApproval,
    Preview,
    StoredOrder,
    TimelineEvent,
)

logger = logging.getLogger("twiggy.commerce")


@dataclass(frozen=True)
class AtTime:
    instant: datetime

    def now(self) -> datetime:
        return self.instant


@dataclass(frozen=True)
class DeliveryContext:
    account: Account
    subject: Subject
    restaurants: list[CatalogRestaurant]


@dataclass(frozen=True)
class CheckedCart:
    context: DeliveryContext
    items: list[CartItem]
    assessment: Assessment
    receipt: SafetyReceipt


def _snapshot_hash(snapshot: CheckoutSnapshot) -> str:
    encoded = json.dumps(snapshot.model_dump(mode="json"), sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(encoded.encode()).hexdigest()


def _enforce(checked: CheckedCart) -> None:
    if checked.assessment.violations:
        failure = checked.assessment.violations[0]
        raise ApiError(
            409,
            failure.code,
            failure.detail,
            details={"violations": [asdict(item) for item in checked.assessment.violations]},
        )


class CommerceService:
    def __init__(
        self,
        repo: CommerceRepository,
        catalog: CatalogRepository,
        settings: Settings,
        clock: Clock,
        rules: CatalogRules,
    ) -> None:
        self.repo = repo
        self.catalog = catalog
        self.settings = settings
        self.clock = clock
        self.rules = rules
        self.options = PolicyOptions.from_settings(settings)

    async def audit_block(self, user_id: str, action: str, code: str) -> None:
        now = self.clock.now()
        try:
            await self.repo.audit_block(
                user_id,
                action,
                code,
                now,
                now + timedelta(days=self.settings.audit_event_ttl_days),
            )
        except PyMongoError as exc:
            logger.warning("commerce_audit_unavailable", extra={"error_type": type(exc).__name__})

    async def _write[T](
        self,
        user_id: str,
        action: str,
        callback: Callable[[AsyncClientSession], Awaitable[T]],
    ) -> T:
        try:
            return await self.repo.transact(callback)
        except ApiError as error:
            await self.audit_block(user_id, action, error.code)
            raise

    async def delivery_context(
        self,
        user_id: str,
        instant: datetime,
        session: AsyncClientSession | None = None,
        *,
        lock_profile: bool = False,
    ) -> DeliveryContext:
        account = await self.repo.account(user_id, instant, session, lock_profile=lock_profile)
        if account is None:
            raise ApiError(401, "UNAUTHORIZED", "An active account is required.")
        if account.city is None or account.diet is None:
            raise ApiError(409, "PROFILE_INCOMPLETE", "Set a city and diet in your profile first.")
        restaurants = await self.catalog.restaurants_in_city(account.city, session=session)
        address = account.address
        coordinates = (
            Coordinates(lat=address.lat, lng=address.lng)
            if address is not None and address.lat is not None and address.lng is not None
            else None
        )
        try:
            destination = resolve_destination(account.city, coordinates, restaurants)
        except ValueError:
            raise ApiError(
                409, "OUT_OF_CITY", "The catalog has no locations in this city."
            ) from None
        subject = Subject(
            account.city,
            account.diet,
            destination,
            Allergies(frozenset(account.allergens), frozenset(account.unverifiable_allergies)),
            account.default_budget,
        )
        return DeliveryContext(account, subject, restaurants)

    async def _inspect(
        self,
        cart: CartState,
        context: DeliveryContext,
        now: datetime,
        session: AsyncClientSession | None = None,
    ) -> CheckedCart:
        if cart.restaurant_id is None or not cart.items:
            raise ApiError(409, "CART_EMPTY", "Add a dish before continuing.")
        restaurant = next(
            (row for row in context.restaurants if row.id == cart.restaurant_id), None
        )
        if restaurant is None:
            restaurant = await self.catalog.get_restaurant(cart.restaurant_id, session=session)
        if restaurant is None:
            raise ApiError(409, "CATALOG_CHANGED", "This restaurant is no longer available.")
        dishes = await self.catalog.dishes_by_ids(list(cart.items), session=session)
        if set(dishes) != set(cart.items):
            raise ApiError(409, "CATALOG_CHANGED", "Remove dishes that are no longer available.")
        lines = [
            CartLine(dish=dishes[dish_id], quantity=quantity)
            for dish_id, quantity in sorted(cart.items.items())
        ]
        items = [
            CartItem(
                dish_id=line.dish.id,
                name=line.dish.name,
                unit_price=line.dish.price,
                quantity=line.quantity,
                line_total=line.dish.price * line.quantity,
            )
            for line in lines
        ]
        assessment = assess_cart(
            lines, restaurant, context.subject, cart.contract, AtTime(now), self.options
        )
        return CheckedCart(
            context,
            items,
            assessment,
            build_receipt(lines, context.subject, cart.contract, assessment),
        )

    def _view(self, cart: CartState, checked: CheckedCart | None = None) -> CartView:
        assessment = checked.assessment if checked else None
        totals = assessment.totals if assessment else price_cart([], self.options)
        estimate = assessment.estimate if assessment else None
        return CartView(
            restaurant_id=cart.restaurant_id,
            items=checked.items if checked else [],
            totals=Money(**asdict(totals), total=totals.total),
            total=totals.total,
            eta_minutes=estimate.total_minutes if estimate else None,
            approximate_eta=estimate.approximate if estimate else False,
            version=cart.version,
            contract=cart.contract,
            warnings=list(checked.receipt.warnings) if checked else [],
            blocked_reasons=list(assessment.violations) if assessment else [],
        )

    async def view_cart(self, user_id: str) -> CartView:
        cart = await self.repo.cart(user_id)
        if not cart.items:
            return self._view(cart)
        now = self.clock.now()
        context = await self.delivery_context(user_id, now)
        return self._view(cart, await self._inspect(cart, context, now))

    @staticmethod
    def _merge_contract(
        current: IntentContract, requested: IntentContract | None
    ) -> IntentContract:
        if requested is None:
            return current
        try:
            return tighten(current, requested)
        except ValidationError:
            raise ApiError(
                422, "CONSTRAINT_CONFLICT", "The spice limits conflict. Which limit should apply?"
            ) from None

    async def store_constraints(self, user_id: str, requested: IntentContract) -> IntentContract:
        """Record an explicit order contract before a search, even if there are no results."""
        await self.repo.ensure_cart(user_id)

        async def write(session: AsyncClientSession) -> IntentContract:
            cart = await self.repo.cart(user_id, session)
            contract = self._merge_contract(cart.contract, requested)
            if contract != cart.contract:
                cart.contract = contract
                cart.version += 1
                cart.active_confirmation = None
                await self.repo.save_cart(cart, session)
            return contract

        return await self._write(user_id, "store_constraints", write)

    async def change_item(
        self, user_id: str, payload: AddItem, *, existing_only: bool = False
    ) -> CartView:
        await self.repo.ensure_cart(user_id)

        async def write(session: AsyncClientSession) -> CartView:
            cart = await self.repo.cart(user_id, session)
            contract = self._merge_contract(cart.contract, payload.constraints)
            if payload.expected_version is not None and cart.version != payload.expected_version:
                raise ApiError(409, "CART_CHANGED", "The cart changed. Review it before editing.")
            items = dict(cart.items)
            previous = items.get(payload.dish_id)
            if existing_only and previous is None:
                raise ApiError(404, "NOT_FOUND", "Cart item was not found.")
            if payload.replace_dish_id is not None and payload.replace_dish_id not in items:
                raise ApiError(404, "NOT_FOUND", "The cart item to replace was not found.")
            restaurant_id = cart.restaurant_id
            if payload.quantity == 0:
                items.pop(payload.dish_id, None)
            else:
                dish = await self.catalog.get_dish(payload.dish_id, session=session)
                if dish is None:
                    raise ApiError(404, "NOT_FOUND", "Dish was not found.")
                if items and dish.restaurant_id != restaurant_id:
                    if not payload.replace_cart:
                        raise ApiError(
                            409,
                            "CART_RESTAURANT_CONFLICT",
                            "Choose whether to replace the current restaurant cart.",
                        )
                if payload.replace_cart:
                    items.clear()
                restaurant_id = dish.restaurant_id
                if payload.replace_dish_id is not None:
                    items.pop(payload.replace_dish_id)
                quantity = payload.quantity + (
                    items.get(payload.dish_id, 0) if payload.mode == "add" else 0
                )
                if quantity > self.settings.max_cart_item_quantity:
                    raise ApiError(
                        422, "QUANTITY_LIMIT", "Quantity exceeds the per-item cart limit."
                    )
                items[payload.dish_id] = quantity
            if len(items) > self.settings.max_cart_lines:
                raise ApiError(422, "CART_LIMIT", "The cart has too many different dishes.")

            changed = items != cart.items or contract != cart.contract
            recovery = (
                payload.replace_dish_id is None
                and not payload.replace_cart
                and contract == cart.contract
                and all(
                    quantity <= cart.items.get(dish_id, 0) for dish_id, quantity in items.items()
                )
            )
            cart.items = items
            cart.restaurant_id = restaurant_id if items else None
            cart.contract = contract
            checked = None
            if items:
                now = self.clock.now()
                context = await self.delivery_context(
                    user_id, now, session, lock_profile=changed and not recovery
                )
                checked = await self._inspect(cart, context, now, session)
                if not recovery:
                    _enforce(checked)
            if changed:
                cart.version += 1
                cart.active_confirmation = None
                await self.repo.save_cart(cart, session)
            return self._view(cart, checked)

        return await self._write(user_id, "change_cart", write)

    async def clear_cart(self, user_id: str) -> CartView:
        await self.repo.ensure_cart(user_id)

        async def write(session: AsyncClientSession) -> CartView:
            cart = await self.repo.cart(user_id, session)
            empty = CartState(user_id=user_id, version=cart.version + 1)
            await self.repo.save_cart(empty, session)
            return self._view(empty)

        return await self.repo.transact(write)

    async def clear_constraint(self, user_id: str, key: ConstraintKey) -> CartView:
        """Web-only action. Other transports may tighten the contract or clear the cart."""
        await self.repo.ensure_cart(user_id)

        async def write(session: AsyncClientSession) -> None:
            cart = await self.repo.cart(user_id, session)
            excluded: set[str] = {key}
            contract = IntentContract.model_validate(cart.contract.model_dump(exclude=excluded))
            if contract != cart.contract:
                cart.contract = contract
                cart.version += 1
                cart.active_confirmation = None
                await self.repo.save_cart(cart, session)

        await self.repo.transact(write)
        return await self.view_cart(user_id)

    @staticmethod
    def _snapshot(cart: CartState, checked: CheckedCart) -> CheckoutSnapshot:
        account, subject = checked.context.account, checked.context.subject
        if account.address is None and not account.is_eval:
            raise ApiError(409, "ADDRESS_REQUIRED", "Set a delivery address before checkout.")
        estimate = checked.assessment.estimate
        if estimate is None or cart.restaurant_id is None:
            raise ApiError(409, "CART_EMPTY", "Add a dish before checking out.")
        destination = subject.destination
        totals = checked.assessment.totals
        return CheckoutSnapshot(
            restaurant_id=cart.restaurant_id,
            items=checked.items,
            totals=Money(**asdict(totals), total=totals.total),
            address=OrderAddress(
                city=subject.city,
                line=account.address.line if account.address else None,
                lat=destination.coordinates.lat,
                lng=destination.coordinates.lng,
                source=destination.source,
            ),
            eta_minutes=estimate.total_minutes,
            prep_minutes=estimate.prep_minutes,
            travel_minutes=estimate.travel_minutes,
            approximate_eta=estimate.approximate,
        )

    async def preview(
        self,
        user_id: str,
        *,
        acknowledge_unverifiable: bool = False,
        expected_version: int | None = None,
    ) -> Preview:
        await self.repo.ensure_cart(user_id)
        token = secrets.token_urlsafe(24)
        digest = token_digest(token)

        async def write(session: AsyncClientSession) -> Preview:
            now = self.clock.now()
            context = await self.delivery_context(user_id, now, session, lock_profile=True)
            cart = await self.repo.cart(user_id, session)
            if expected_version is not None and cart.version != expected_version:
                raise ApiError(
                    409, "CART_CHANGED", "The cart changed. Review it before previewing."
                )
            checked = await self._inspect(cart, context, now, session)
            _enforce(checked)
            snapshot = self._snapshot(cart, checked)
            if checked.assessment.requires_allergy_ack and not acknowledge_unverifiable:
                raise ApiError(
                    409,
                    "ACK_REQUIRED",
                    "Acknowledge the allergies the catalog cannot verify.",
                    details={"receipt": asdict(checked.receipt)},
                )
            expires = now + timedelta(seconds=self.settings.confirmation_ttl_seconds)
            confirmation = Confirmation(
                user_id=user_id,
                cart_version=cart.version,
                profile_version=context.account.profile_version,
                snapshot=snapshot,
                snapshot_hash=_snapshot_hash(snapshot),
                expires_at=expires,
                requires_ack=checked.assessment.requires_high_value_ack,
                acknowledged_unverifiable=acknowledge_unverifiable,
                receipt=checked.receipt,
            )
            cart.active_confirmation = digest
            await self.repo.save_cart(cart, session)
            await self.repo.create_confirmation(digest, confirmation, session)
            return Preview(
                **snapshot.model_dump(),
                confirmation_id=token,
                expires_at=expires,
                total=snapshot.totals.total,
                requires_ack=confirmation.requires_ack,
                receipt=checked.receipt,
            )

        return await self._write(user_id, "preview_order", write)

    async def approvals(self, user_id: str) -> list[PendingApproval]:
        now = self.clock.now()
        cart = await self.repo.cart(user_id)
        if not cart.active_confirmation:
            return []
        confirmation = await self.repo.confirmation(user_id, cart.active_confirmation, None)
        if not confirmation or not confirmation.approval_id or not confirmation.approval_grant_id:
            return []
        account = await self.repo.account(user_id, now)
        if (
            not account
            or not account.settings.phone_approval
            or account.profile_version != confirmation.profile_version
            or cart.version != confirmation.cart_version
            or confirmation.expires_at <= now
            or confirmation.used_at
            or not confirmation.receipt
        ):
            return []
        label = await self.repo.approval_grant(user_id, confirmation.approval_grant_id, now)
        if not label:
            return []
        return [
            PendingApproval(
                approval_id=confirmation.approval_id,
                snapshot=confirmation.snapshot,
                receipt=confirmation.receipt,
                expires_at=confirmation.expires_at,
                requires_ack=confirmation.requires_ack,
                total=confirmation.snapshot.totals.total,
                client_label=label,
            )
        ]

    async def reject(self, user_id: str, approval_id: str) -> None:
        async def write(session: AsyncClientSession) -> None:
            digest = await self.repo.approval_digest(user_id, approval_id, session)
            cart = await self.repo.cart(user_id, session)
            if cart.active_confirmation != digest:
                raise ApiError(409, "CONFIRMATION_STALE", "The approval is no longer active.")
            cart.active_confirmation = None
            cart.version += 1
            await self.repo.save_cart(cart, session)

        await self.repo.transact(write)

    async def approve(
        self, user_id: str, approval_id: str, decision: ApprovalDecision
    ) -> OrderView:
        return await self.place(
            user_id,
            "",
            decision.acknowledged_total,
            approval_id=approval_id,
            acknowledge_unverifiable=decision.acknowledge_unverifiable,
        )

    async def place(
        self,
        user_id: str,
        confirmation_id: str,
        acknowledged_total: int | None = None,
        *,
        external_grant_id: str | None = None,
        approval_id: str | None = None,
        acknowledge_unverifiable: bool = False,
    ) -> OrderView:
        order_id = uuid4().hex
        request_id = uuid4().hex

        async def write(session: AsyncClientSession) -> OrderView | str:
            now = self.clock.now()
            digest = (
                await self.repo.approval_digest(user_id, approval_id, session)
                if approval_id
                else token_digest(confirmation_id)
            )
            confirmation = await self.repo.confirmation(user_id, digest, session)
            if confirmation is None:
                raise ApiError(404, "CONFIRMATION_INVALID", "Confirmation was not found.")
            if confirmation.used_at is not None:
                raise ApiError(
                    409,
                    "CONFIRMATION_ALREADY_USED",
                    "This confirmation already placed an order.",
                    details={"order_id": confirmation.order_id},
                )
            if confirmation.expires_at <= now:
                raise ApiError(409, "CONFIRMATION_EXPIRED", "Preview the cart again.")
            context = await self.delivery_context(user_id, now, session, lock_profile=True)
            cart = await self.repo.cart(user_id, session)
            stale = ApiError(
                409, "CONFIRMATION_STALE", "The preview changed. Preview the cart again."
            )
            if (
                cart.active_confirmation != digest
                or cart.version != confirmation.cart_version
                or context.account.profile_version != confirmation.profile_version
            ):
                raise stale
            checked = await self._inspect(cart, context, now, session)
            snapshot = self._snapshot(cart, checked)
            if _snapshot_hash(snapshot) != confirmation.snapshot_hash:
                raise stale
            _enforce(checked)
            if (
                checked.assessment.requires_allergy_ack
                and not confirmation.acknowledged_unverifiable
            ):
                raise stale
            if (
                confirmation.requires_ack or checked.assessment.requires_high_value_ack
            ) and acknowledged_total != snapshot.totals.total:
                raise ApiError(
                    409,
                    "ACK_REQUIRED",
                    "Confirm the exact total before placing this order.",
                    details={"total": snapshot.totals.total},
                )
            estimate = checked.assessment.estimate
            if estimate is None:
                raise stale
            if approval_id:
                if (
                    not context.account.settings.phone_approval
                    or not confirmation.approval_grant_id
                ):
                    raise stale
                if not await self.repo.approval_grant(
                    user_id, confirmation.approval_grant_id, now, session
                ):
                    raise stale
                if checked.assessment.requires_allergy_ack and not acknowledge_unverifiable:
                    raise ApiError(409, "ACK_REQUIRED", "Review the unverified allergies first.")
            elif confirmation.approval_id:
                return confirmation.approval_id
            elif external_grant_id and context.account.settings.phone_approval:
                if confirmation.receipt is None:
                    raise stale
                if not await self.repo.approval_grant(user_id, external_grant_id, now, session):
                    raise stale
                await self.repo.request_approval(
                    user_id, digest, request_id, external_grant_id, session
                )
                return request_id
            schedule = create_schedule(
                AtTime(now),
                estimate,
                time_scale=self.settings.sim_time_scale,
                rules=self.rules.lifecycle,
            )
            order = StoredOrder(
                id=order_id,
                user_id=user_id,
                snapshot=snapshot,
                schedule=schedule,
                receipt=checked.receipt,
            )
            await self.repo.use_confirmation(user_id, digest, order_id, now, session)
            await self.repo.insert_order(
                order, digest, session, expires_at=context.account.expires_at
            )
            await self.repo.save_cart(CartState(user_id=user_id, version=cart.version + 1), session)
            return order_view(order, now)

        result = await self._write(user_id, "place_order", write)
        if isinstance(result, str):
            raise ApiError(
                409,
                "APPROVAL_PENDING",
                "Review this order in the authenticated web app.",
                details={"approval_id": result},
            )
        return result

    async def track(self, user_id: str, order_id: str | None = None) -> OrderView:
        order = await self.repo.order(user_id, order_id)
        if order is None:
            raise ApiError(404, "NOT_FOUND", "Order was not found.")
        return order_view(order, self.clock.now())

    async def orders(self, user_id: str, *, before: str | None, limit: int) -> OrderPage:
        cursor = await self.repo.order(user_id, before) if before is not None else None
        if before is not None and cursor is None:
            raise ApiError(404, "NOT_FOUND", "Order cursor was not found.")
        rows = await self.repo.orders(user_id, before=cursor, limit=limit + 1)
        now = self.clock.now()
        items = [order_view(row, now) for row in rows[:limit]]
        return OrderPage(items=items, next_cursor=items[-1].order_id if len(rows) > limit else None)

    async def cancel(self, user_id: str, order_id: str) -> OrderView:
        now = self.clock.now()
        order = await self.repo.cancel(user_id, order_id, now)
        if order is None:
            if await self.repo.order(user_id, order_id) is None:
                error = ApiError(404, "NOT_FOUND", "Order was not found.")
            else:
                error = ApiError(
                    409, "NOT_CANCELLABLE", "Only placed or accepted orders can be cancelled."
                )
            await self.audit_block(user_id, "cancel_order", error.code)
            raise error
        return order_view(order, now)


def order_view(order: StoredOrder, now: datetime) -> OrderView:
    cancelled_at = order.cancelled_at
    timeline = [
        TimelineEvent(status=status, at=instant, reached=instant <= now)
        for status, instant in order.schedule.transitions()
        if cancelled_at is None or instant <= cancelled_at
    ]
    if cancelled_at is not None:
        timeline.append(
            TimelineEvent(
                status=OrderStatus.CANCELLED, at=cancelled_at, reached=cancelled_at <= now
            )
        )
    snapshot = order.snapshot
    return OrderView(
        order_id=order.id,
        status=status_at(order.schedule, now, cancelled_at=cancelled_at),
        restaurant_id=snapshot.restaurant_id,
        items=snapshot.items,
        totals=snapshot.totals,
        total=snapshot.totals.total,
        address=snapshot.address,
        placed_at=order.schedule.placed_at,
        eta_minutes=snapshot.eta_minutes,
        approximate_eta=snapshot.approximate_eta,
        timeline=timeline,
        receipt=order.receipt,
        cancellable=can_cancel(order.schedule, now, cancelled_at=cancelled_at),
    )
