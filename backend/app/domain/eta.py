"""Distance and preparation estimates for a single restaurant."""

from collections.abc import Iterable
from dataclasses import dataclass
from math import asin, ceil, cos, radians, sin, sqrt
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.domain.catalog import Restaurant

EARTH_RADIUS_KM = 6371.0088


class Coordinates(BaseModel):
    model_config = ConfigDict(frozen=True, strict=True)

    lat: float = Field(ge=-90, le=90)
    lng: float = Field(ge=-180, le=180)


@dataclass(frozen=True, slots=True)
class Destination:
    coordinates: Coordinates
    source: Literal["user_coordinates", "city_centroid"]


@dataclass(frozen=True, slots=True)
class DeliveryEstimate:
    prep_minutes: int
    travel_minutes: int
    approximate: bool

    @property
    def total_minutes(self) -> int:
        return self.prep_minutes + self.travel_minutes


def resolve_destination(
    city: str, coordinates: Coordinates | None, restaurants: Iterable[Restaurant]
) -> Destination:
    if coordinates is not None:
        return Destination(coordinates, "user_coordinates")
    locations = [restaurant for restaurant in restaurants if restaurant.city == city]
    if not locations:
        raise ValueError("No restaurant locations are available for this delivery city.")
    return Destination(
        Coordinates(
            lat=sum(row.lat for row in locations) / len(locations),
            lng=sum(row.lng for row in locations) / len(locations),
        ),
        "city_centroid",
    )


def haversine_km(start: Coordinates, end: Coordinates) -> float:
    lat1, lat2 = radians(start.lat), radians(end.lat)
    half_lng_delta = radians(end.lng - start.lng) / 2
    value = sin((lat2 - lat1) / 2) ** 2 + cos(lat1) * cos(lat2) * sin(half_lng_delta) ** 2
    return 2 * EARTH_RADIUS_KM * asin(sqrt(min(1.0, max(0.0, value))))


def estimate_delivery(
    restaurant: Restaurant,
    destination: Destination,
    prep_minutes: int,
    *,
    road_factor: float,
    avg_speed_kmph: float,
) -> DeliveryEstimate:
    distance_km = haversine_km(
        Coordinates(lat=restaurant.lat, lng=restaurant.lng), destination.coordinates
    )
    travel = ceil(distance_km * road_factor / avg_speed_kmph * 60)
    return DeliveryEstimate(prep_minutes, travel, destination.source == "city_centroid")
