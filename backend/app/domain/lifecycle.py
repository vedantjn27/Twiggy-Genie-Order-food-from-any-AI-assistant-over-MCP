"""Compute simulated order status from a persisted UTC schedule."""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from math import isfinite

from app.core.clock import Clock
from app.domain.eta import DeliveryEstimate
from app.domain.rules import LifecycleRules


class OrderStatus(StrEnum):
    PLACED = "PLACED"
    ACCEPTED = "ACCEPTED"
    PREPARING = "PREPARING"
    OUT_FOR_DELIVERY = "OUT_FOR_DELIVERY"
    DELIVERED = "DELIVERED"
    CANCELLED = "CANCELLED"


@dataclass(frozen=True, slots=True)
class OrderSchedule:
    placed_at: datetime
    accepted_at: datetime
    preparing_at: datetime
    out_for_delivery_at: datetime
    delivered_at: datetime

    def transitions(self) -> tuple[tuple[OrderStatus, datetime], ...]:
        return (
            (OrderStatus.PLACED, self.placed_at),
            (OrderStatus.ACCEPTED, self.accepted_at),
            (OrderStatus.PREPARING, self.preparing_at),
            (OrderStatus.OUT_FOR_DELIVERY, self.out_for_delivery_at),
            (OrderStatus.DELIVERED, self.delivered_at),
        )


def create_schedule(
    clock: Clock, estimate: DeliveryEstimate, *, time_scale: float, rules: LifecycleRules
) -> OrderSchedule:
    instant = clock.now()
    if instant.utcoffset() is None:
        raise ValueError("Order placement requires a timezone-aware instant.")
    if not isfinite(time_scale) or time_scale <= 0:
        raise ValueError("The simulation time scale must be positive and finite.")
    if estimate.prep_minutes <= 0 or estimate.travel_minutes < 0:
        raise ValueError("Preparation must be positive and travel cannot be negative.")
    placed = instant.astimezone(UTC)
    prep = timedelta(minutes=estimate.prep_minutes / time_scale)
    travel = timedelta(minutes=estimate.travel_minutes / time_scale)
    return OrderSchedule(
        placed_at=placed,
        accepted_at=placed + prep * rules.accepted_prep_fraction,
        preparing_at=placed + prep * rules.preparing_prep_fraction,
        out_for_delivery_at=placed + prep,
        delivered_at=placed + prep + travel,
    )


def status_at(
    schedule: OrderSchedule, instant: datetime, *, cancelled_at: datetime | None = None
) -> OrderStatus:
    if cancelled_at is not None and cancelled_at <= instant:
        return OrderStatus.CANCELLED
    return next(
        (status for status, start in reversed(schedule.transitions()) if start <= instant),
        OrderStatus.PLACED,
    )


def can_cancel(
    schedule: OrderSchedule, instant: datetime, *, cancelled_at: datetime | None = None
) -> bool:
    return (
        cancelled_at is None
        and schedule.placed_at <= instant
        and status_at(schedule, instant) in {OrderStatus.PLACED, OrderStatus.ACCEPTED}
    )
