"""Group checkout with per-member policy checks and transactional host approval."""

from collections import Counter
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, replace
from datetime import timedelta
from secrets import token_urlsafe
from uuid import uuid4

from pymongo.asynchronous.client_session import AsyncClientSession

from app.core.errors import ApiError
from app.core.security import opaque_token, token_digest
from app.domain.catalog import CatalogDish, CatalogRestaurant
from app.domain.constraints import Allergies, IntentContract, normalize_allergies
from app.domain.lifecycle import create_schedule
from app.domain.policy import CartLine, Subject, assess_cart, restaurant_is_open
from app.domain.receipt import CROSS_CONTACT_LIMIT, Check, SafetyReceipt
from app.services.auth import AuthService
from app.services.commerce import (
    AtTime,
    CheckedCart,
    CommerceService,
    DeliveryContext,
    _snapshot_hash,
    order_view,
)
from app.services.commerce_models import CartState, OrderView, StoredOrder
from app.services.group_models import (
    Approval,
    Change,
    Confirm,
    Conflict,
    Created,
    Edit,
    Group,
    GroupItem,
    GroupMenu,
    GroupMenuItem,
    GroupPreview,
    GroupView,
    Joined,
    JoinGroup,
    Member,
    Participant,
    PreviewInput,
    Split,
)

GUEST_PREFIX = "tgg_"
NOT_FOUND = "Group was not found or has expired."


@dataclass
class Access:
    group: Group
    member: Member
    context: DeliveryContext
    restaurant: CatalogRestaurant
    service: CommerceService
    now: AtTime

    @property
    def host(self) -> bool:
        return self.member.token_hash is None

    def require_host(self) -> None:
        if not self.host:
            raise ApiError(403, "HOST_REQUIRED", "Only the host can do that.")

    def subject(self, member: Member) -> Subject:
        if member.token_hash is None:
            return self.context.subject
        return replace(
            self.context.subject,
            diet=member.diet,
            allergies=Allergies(frozenset(member.allergens), frozenset(member.unknown)),
            default_budget=None,
        )

    def violations(self, dish: CatalogDish, member: Member) -> list[Conflict]:
        assessment = assess_cart(
            [CartLine(dish=dish, quantity=1)],
            self.restaurant,
            self.subject(member),
            IntentContract(),
            self.now,
            self.service.options,
        )
        return [
            Conflict(member_id=member.id, dish_id=dish.id, code=v.code)
            for v in assessment.violations
        ]

    def conflicts(self, dishes: dict[str, CatalogDish]) -> list[Conflict]:
        result = []
        for line in self.group.items:
            dish = dishes.get(line.dish_id)
            if dish is None:
                result.append(
                    Conflict(member_id=line.member_id, dish_id=line.dish_id, code="CATALOG_CHANGED")
                )
                continue
            for member in self.group.members:
                if line.shared or member.id == line.member_id:
                    result.extend(self.violations(dish, member))
        return result

    def view(self, dishes: dict[str, CatalogDish]) -> GroupView:
        group = self.group
        return GroupView(
            id=group.id,
            restaurant_id=group.restaurant_id,
            restaurant=self.restaurant.name,
            expires_at=group.expires_at,
            members=[Participant(id=m.id, name=m.name) for m in group.members],
            items=group.items,
            version=group.version,
            status=group.status,
            my_member_id=self.member.id,
            is_host=self.host,
            conflicts=self.conflicts(dishes) if group.status != "PLACED" else [],
            order_id=group.order_id if self.host else None,
        )


def split(group: Group, prices: dict[str, int], total: int) -> list[Split]:
    """Charge personal items to their owners. Split shared items and fees evenly."""
    amounts: Counter[str] = Counter()
    for line in group.items:
        if not line.shared:
            amounts[line.member_id] += prices[line.dish_id] * line.quantity
    share, remainder = divmod(total - sum(amounts.values()), len(group.members))
    return [
        Split(member_id=m.id, amount=amounts[m.id] + share + int(i < remainder))
        for i, m in enumerate(group.members)
    ]


class Groups:
    def __init__(self, commerce: CommerceService, auth: AuthService):
        self.service = commerce
        self.auth = auth
        self.collection = commerce.repo.database.groups

    async def load(self, key: dict[str, str], session: AsyncClientSession | None = None) -> Group:
        row = await self.collection.find_one(
            {**key, "expires_at": {"$gt": self.service.clock.now()}}, session=session
        )
        if not row:
            raise ApiError(404, "NOT_FOUND", NOT_FOUND)
        return Group.model_validate({**row, "id": row["_id"]})

    async def access(
        self,
        group: Group,
        token: str,
        session: AsyncClientSession | None = None,
        *,
        lock_profile: bool = False,
    ) -> Access:
        if token.startswith(GUEST_PREFIX):
            member = next((m for m in group.members if m.token_hash == token_digest(token)), None)
        else:
            principal = await self.auth.authenticate(token, "web")
            member = group.members[0] if principal.user_id == group.host_user_id else None
        if member is None:
            raise ApiError(404, "NOT_FOUND", NOT_FOUND)
        if lock_profile and member.token_hash is not None:
            raise ApiError(403, "HOST_REQUIRED", "Only the host can do that.")
        now = self.service.clock.now()
        context = await self.service.delivery_context(
            group.host_user_id, now, session, lock_profile=lock_profile
        )
        restaurant = next((r for r in context.restaurants if r.id == group.restaurant_id), None)
        if restaurant is None:
            raise ApiError(
                409, "OUT_OF_CITY", "The restaurant is outside the host's delivery city."
            )
        return Access(group, member, context, restaurant, self.service, AtTime(now))

    async def dishes(
        self, group: Group, session: AsyncClientSession | None = None
    ) -> dict[str, CatalogDish]:
        return await self.service.catalog.dishes_by_ids(
            list({i.dish_id for i in group.items}), session=session
        )

    async def create(self, owner: str, restaurant_id: str) -> Created:
        now = self.service.clock.now()
        context = await self.service.delivery_context(owner, now)
        restaurant = next((r for r in context.restaurants if r.id == restaurant_id), None)
        if not restaurant or not restaurant_is_open(
            restaurant, now, enforce_hours=self.service.options.enforce_open_hours
        ):
            raise ApiError(409, "RESTAURANT_UNAVAILABLE", "Choose an open restaurant in your city.")
        code = token_urlsafe(24)
        host = Member(
            id=uuid4().hex,
            name=context.account.name,
            diet=context.subject.diet,
            allergens=[],
            unknown=[],
        )
        group = Group(
            id=uuid4().hex,
            host_user_id=owner,
            restaurant_id=restaurant_id,
            code_hash=token_digest(code),
            members=[host],
            expires_at=now + timedelta(minutes=self.service.settings.group_ttl_minutes),
        )
        await self.collection.insert_one({"_id": group.id, **group.model_dump(exclude={"id"})})
        return Created(
            code=code,
            group=Access(group, host, context, restaurant, self.service, AtTime(now)).view({}),
        )

    async def save(self, group: Group, session: AsyncClientSession) -> None:
        result = await self.collection.replace_one(
            {"_id": group.id, "expires_at": {"$gt": self.service.clock.now()}},
            {"_id": group.id, **group.model_dump(exclude={"id"})},
            session=session,
        )
        if not result.matched_count:
            raise ApiError(404, "NOT_FOUND", NOT_FOUND)

    async def join(self, payload: JoinGroup) -> Joined:
        token = opaque_token(GUEST_PREFIX)
        allergies = normalize_allergies(payload.allergens, self.auth.allergen_rules)
        member = Member(
            id=uuid4().hex,
            name=payload.name,
            diet=payload.diet,
            allergens=sorted(allergies.declared),
            unknown=sorted(allergies.unverifiable),
            token_hash=token_digest(token),
        )

        async def write(session: AsyncClientSession) -> Joined:
            group = await self.load(
                {"code_hash": token_digest(payload.code.get_secret_value())}, session
            )
            if (
                group.status != "OPEN"
                or len(group.members) >= self.service.settings.group_max_members
            ):
                raise ApiError(409, "GROUP_UNAVAILABLE", "The group is locked or full.")
            group.members.append(member)
            group.version += 1
            access = await self.access(group, token, session)
            view = access.view(await self.dishes(group, session))
            await self.save(group, session)
            return Joined(token=token, group=view)

        return await self.service.repo.transact(write)

    async def view(self, key: str, token: str) -> GroupView:
        group = await self.load({"_id": key})
        access = await self.access(group, token)
        return access.view(await self.dishes(group))

    async def menu(self, key: str, token: str) -> GroupMenu:
        group = await self.load({"_id": key})
        access = await self.access(group, token)
        rows = []
        for dish in await self.service.catalog.menu(group.restaurant_id):
            if not access.violations(dish, access.member):
                rows.append(
                    GroupMenuItem(
                        dish_id=dish.id,
                        name=dish.name,
                        price=dish.price,
                        shared_allowed=not any(access.violations(dish, m) for m in group.members),
                    )
                )
        return GroupMenu(
            items=rows,
            unverifiable_allergies=sorted(access.subject(access.member).allergies.unverifiable),
        )

    async def _write[T](
        self,
        key: str,
        token: str,
        action: str,
        callback: Callable[[AsyncClientSession, Access], Awaitable[T]],
        *,
        lock_profile: bool = False,
    ) -> T:
        owner: str | None = None

        async def write(session: AsyncClientSession) -> T:
            nonlocal owner
            group = await self.load({"_id": key}, session)
            access = await self.access(group, token, session, lock_profile=lock_profile)
            owner = group.host_user_id
            return await callback(session, access)

        try:
            return await self.service.repo.transact(write)
        except ApiError as exc:
            if owner is not None:
                await self.service.audit_block(owner, action, exc.code)
            raise

    async def change(
        self, key: str, token: str, request: Change | Edit, action: str, other: str | None = None
    ) -> GroupView:
        async def write(session: AsyncClientSession, access: Access) -> GroupView:
            group = access.group
            if group.version != request.expected_version or group.status == "PLACED":
                raise ApiError(409, "GROUP_CHANGED", "Reload the group before editing.")
            if action == "unlock":
                access.require_host()
                group.status = "OPEN"
            elif group.status != "OPEN":
                raise ApiError(409, "GROUP_LOCKED", "Ask the host to unlock the group.")
            elif action == "lock":
                access.require_host()
                group.status = "LOCKED"
            elif action == "leave":
                if access.host:
                    raise ApiError(403, "HOST_REQUIRED", "The host cannot leave an active group.")
                group.members.remove(access.member)
                group.items = [i for i in group.items if i.member_id != access.member.id]
            elif isinstance(request, Edit):
                self.edit(access, request, other)
            group.version += 1
            group.approval = None
            view = access.view(await self.dishes(group, session))
            if (
                isinstance(request, Edit)
                and request.quantity
                and any(c.dish_id == request.dish_id for c in view.conflicts)
            ):
                raise ApiError(
                    409, "GROUP_CONFLICT", "This dish conflicts with a member's restrictions."
                )
            await self.save(group, session)
            return view

        return await self._write(key, token, f"group_{action}", write)

    def edit(self, access: Access, request: Edit, other: str | None) -> None:
        group = access.group
        member_id = other or access.member.id
        if other and (not access.host or request.quantity != 0):
            raise ApiError(403, "MEMBER_ONLY", "Edit your own items only.")
        group.items = [
            i
            for i in group.items
            if (i.member_id, i.dish_id, i.shared) != (member_id, request.dish_id, request.shared)
        ]
        if request.quantity:
            group.items.append(
                GroupItem(
                    member_id=member_id,
                    dish_id=request.dish_id,
                    quantity=request.quantity,
                    shared=request.shared,
                )
            )
        quantities: Counter[str] = Counter()
        for line in group.items:
            quantities[line.dish_id] += line.quantity
        settings = self.service.settings
        if (
            len(quantities) > settings.max_cart_lines
            or sum(quantities.values()) > settings.group_max_portions
            or max(quantities.values(), default=0) > settings.max_cart_item_quantity
        ):
            raise ApiError(422, "QUANTITY_LIMIT", "This group exceeds the item or portion limit.")

    async def checkout(
        self, access: Access, session: AsyncClientSession
    ) -> tuple[CheckedCart, CartState]:
        access.require_host()
        group = access.group
        if group.status != "LOCKED":
            raise ApiError(409, "GROUP_NOT_LOCKED", "Lock the group before checkout.")
        dishes = await self.dishes(group, session)
        conflicts = access.conflicts(dishes)
        if conflicts:
            raise ApiError(
                409,
                "GROUP_CONFLICT",
                "Resolve shared and personal item conflicts.",
                details={"conflicts": [c.model_dump() for c in conflicts]},
            )
        quantities: Counter[str] = Counter()
        for item in group.items:
            quantities[item.dish_id] += item.quantity
        cart = CartState(
            user_id=group.host_user_id, restaurant_id=group.restaurant_id, items=dict(quantities)
        )
        # The group uses its own cart. Personal diet restrictions apply only to
        # the assigned portions, and every participant is checked for shared food.
        neutral = replace(
            access.context,
            subject=replace(access.context.subject, diet="nonveg", allergies=Allergies()),
        )
        checked = await self.service._inspect(cart, neutral, access.now.instant, session)
        if checked.assessment.violations:
            v = checked.assessment.violations[0]
            raise ApiError(409, v.code, v.detail)
        unknown = any(
            access.subject(m).allergies.unverifiable
            for m in group.members
            if any(i.shared or i.member_id == m.id for i in group.items)
        )
        warnings = list(checked.receipt.warnings)
        cannot_verify = [CROSS_CONTACT_LIMIT]
        if unknown:
            warnings.append("UNVERIFIABLE_ALLERGY")
            cannot_verify.append("The catalog cannot verify some members' allergies.")
        checks = tuple(c for c in checked.receipt.checks if c.rule not in {"diet", "allergen"})
        receipt = SafetyReceipt(
            checks=checks
            + (
                Check(
                    "group",
                    "pass",
                    "Personal portions passed their owner's checks. "
                    "Shared portions passed every member's checks.",
                ),
            ),
            warnings=tuple(warnings),
            cannot_verify=tuple(cannot_verify),
            cart_fingerprint=checked.receipt.cart_fingerprint,
        )
        return replace(checked, receipt=receipt), cart

    async def preview(self, key: str, token: str, payload: PreviewInput) -> GroupPreview:
        confirmation = token_urlsafe(24)

        async def write(session: AsyncClientSession, access: Access) -> GroupPreview:
            group = access.group
            access.require_host()
            if payload.expected_version != group.version:
                raise ApiError(409, "GROUP_CHANGED", "Reload the group before previewing.")
            checked, cart = await self.checkout(access, session)
            if (
                "UNVERIFIABLE_ALLERGY" in checked.receipt.warnings
                and not payload.acknowledge_unverifiable
            ):
                raise ApiError(
                    409, "ACK_REQUIRED", "Acknowledge unverified allergies before checkout."
                )
            snapshot = self.service._snapshot(cart, checked)
            expires = min(
                group.expires_at,
                access.now.instant
                + timedelta(seconds=self.service.settings.confirmation_ttl_seconds),
            )
            group.approval = Approval(
                digest=token_digest(confirmation),
                expires_at=expires,
                snapshot_hash=_snapshot_hash(snapshot),
                profile_version=access.context.account.profile_version,
            )
            await self.save(group, session)
            total = snapshot.totals.total
            return GroupPreview(
                snapshot=snapshot,
                receipt=checked.receipt,
                total=total,
                split=split(group, {i.dish_id: i.unit_price for i in snapshot.items}, total),
                confirmation_id=confirmation,
                expires_at=expires,
                requires_ack=checked.assessment.requires_high_value_ack,
            )

        return await self._write(key, token, "group_preview", write, lock_profile=True)

    async def place(self, key: str, token: str, payload: Confirm) -> OrderView:
        digest = token_digest(payload.confirmation_id.get_secret_value())
        order_id = uuid4().hex

        async def write(session: AsyncClientSession, access: Access) -> OrderView:
            group = access.group
            access.require_host()
            approval = group.approval
            now = access.now.instant
            if group.status == "PLACED":
                raise ApiError(
                    409, "CONFIRMATION_ALREADY_USED", "The group already placed an order."
                )
            if not approval or approval.digest != digest or approval.expires_at <= now:
                raise ApiError(409, "CONFIRMATION_INVALID", "Preview the group again.")
            checked, cart = await self.checkout(access, session)
            snapshot = self.service._snapshot(cart, checked)
            if (
                approval.profile_version != access.context.account.profile_version
                or approval.snapshot_hash != _snapshot_hash(snapshot)
            ):
                raise ApiError(409, "CONFIRMATION_STALE", "The group preview changed.")
            if (
                checked.assessment.requires_high_value_ack
                and payload.acknowledged_total != snapshot.totals.total
            ):
                raise ApiError(
                    409,
                    "ACK_REQUIRED",
                    "Confirm the exact total separately.",
                    details={"total": snapshot.totals.total},
                )
            estimate = checked.assessment.estimate
            if not estimate:
                raise ApiError(409, "CART_EMPTY", "The group needs an item.")
            schedule = create_schedule(
                access.now,
                estimate,
                time_scale=self.service.settings.sim_time_scale,
                rules=self.service.rules.lifecycle,
            )
            personal: Counter[str] = Counter()
            for item in group.items:
                if item.member_id == access.member.id:
                    personal[item.dish_id] += item.quantity
            host_items = [
                i.model_copy(
                    update={
                        "quantity": personal[i.dish_id],
                        "line_total": i.unit_price * personal[i.dish_id],
                    }
                )
                for i in checked.items
                if i.dish_id in personal
            ]
            order = StoredOrder(
                id=order_id,
                user_id=group.host_user_id,
                snapshot=snapshot,
                receipt=checked.receipt,
                schedule=schedule,
                host_items=host_items,
            )
            group.status = "PLACED"
            group.approval = None
            group.order_id = order_id
            group.version += 1
            await self.save(group, session)
            await self.service.repo.insert_order(order, digest, session, expires_at=None)
            return order_view(order, now)

        return await self._write(key, token, "group_place", write, lock_profile=True)
