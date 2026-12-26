"""Validated catalog records and read queries that exclude raw descriptions."""

from typing import Any

from pymongo.asynchronous.client_session import AsyncClientSession
from pymongo.asynchronous.database import AsyncDatabase

from app.domain.catalog import CatalogDish, CatalogRestaurant

type Document = dict[str, Any]

# Inclusion projections keep raw descriptions and future private fields out of callers' results.
RESTAURANT_FIELDS = {
    key: 1 for key in CatalogRestaurant.model_fields if key not in {"id", "content_flagged"}
} | {"description_flagged": 1}
DISH_FIELDS = {key: 1 for key in CatalogDish.model_fields if key != "id"}


def restaurant_record(document: Document) -> CatalogRestaurant:
    identifier = document.pop("_id")
    flagged = document.pop("description_flagged")
    return CatalogRestaurant.model_validate(
        {**document, "id": identifier, "content_flagged": flagged}
    )


def dish_record(document: Document) -> CatalogDish:
    identifier = document.pop("_id")
    return CatalogDish.model_validate({**document, "id": identifier})


class CatalogRepository:
    def __init__(self, database: AsyncDatabase[Document]) -> None:
        self.database = database

    async def cities(self) -> list[str]:
        return sorted(await self.database.restaurants.distinct("city"))

    async def cuisines(self) -> list[str]:
        return sorted(await self.database.restaurants.distinct("cuisine"))

    async def get_restaurant(
        self, restaurant_id: str, *, session: AsyncClientSession | None = None
    ) -> CatalogRestaurant | None:
        item = await self.database.restaurants.find_one(
            {"_id": restaurant_id}, RESTAURANT_FIELDS, session=session
        )
        return restaurant_record(item) if item is not None else None

    async def get_dish(
        self, dish_id: str, *, session: AsyncClientSession | None = None
    ) -> CatalogDish | None:
        item = await self.database.dishes.find_one({"_id": dish_id}, DISH_FIELDS, session=session)
        return dish_record(item) if item is not None else None

    async def restaurants_in_city(
        self, city: str, *, cuisine: str | None = None, session: AsyncClientSession | None = None
    ) -> list[CatalogRestaurant]:
        query = {"city": city}
        if cuisine is not None:
            query["cuisine"] = cuisine
        cursor = self.database.restaurants.find(query, RESTAURANT_FIELDS, session=session).sort(
            "_id"
        )
        return [restaurant_record(item) async for item in cursor]

    async def menu(self, restaurant_id: str) -> list[CatalogDish]:
        cursor = self.database.dishes.find({"restaurant_id": restaurant_id}, DISH_FIELDS).sort(
            "_id"
        )
        return [dish_record(item) async for item in cursor]

    async def dishes_for_restaurants(self, restaurant_ids: list[str]) -> list[CatalogDish]:
        cursor = self.database.dishes.find({"restaurant_id": {"$in": restaurant_ids}}, DISH_FIELDS)
        return [dish_record(item) async for item in cursor]

    async def dishes_by_ids(
        self, dish_ids: list[str], *, session: AsyncClientSession | None = None
    ) -> dict[str, CatalogDish]:
        cursor = self.database.dishes.find({"_id": {"$in": dish_ids}}, DISH_FIELDS, session=session)
        return {dish.id: dish async for dish in (dish_record(row) async for row in cursor)}
