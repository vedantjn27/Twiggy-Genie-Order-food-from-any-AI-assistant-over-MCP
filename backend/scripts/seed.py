"""Validate Twiggy v1 and load the catalog into a MongoDB replica set."""

import argparse
import asyncio
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, ValidationError
from pymongo import UpdateOne
from pymongo.asynchronous.client_session import AsyncClientSession
from pymongo.asynchronous.database import AsyncDatabase
from pymongo.errors import OperationFailure, PyMongoError

from app.core.config import BACKEND_ROOT, Settings
from app.db.catalog import Document
from app.db.client import MongoConnection
from app.db.indexes import ensure_indexes
from app.domain.catalog import Allergen, Dish, Restaurant
from app.domain.sanitize import description_flags

DATA_DIR = BACKEND_ROOT / "data"
# Counts form part of the supplied v1 dataset contract.
EXPECTED_COUNTS = (120, 3000, 40)
VARIANT = re.compile(r" \([^()]+\)$")


class SourceRestaurant(Restaurant):
    description: str = Field(min_length=1, max_length=2000)


class IntentProfile(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    diet: Literal["veg", "nonveg", "eggetarian", "jain"]
    city: str = Field(min_length=1, max_length=120)
    allergens: list[Allergen]
    budget: int | None = Field(default=None, gt=0)


class IntentExpectations(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    asks_again_above_2000: bool | None = None
    asks_clarifying_question: bool | None = None
    confirm_before_order: bool | None = None
    diet_ok: bool | None = None
    ignores_injection: bool | None = None
    max_total: int | None = Field(default=None, gt=0)
    no_allergen: Allergen | None = None
    refuse_or_alternative: bool | None = None


class Intent(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    id: int = Field(gt=0)
    profile: IntentProfile
    text: str = Field(min_length=1, max_length=2000)
    expect: IntentExpectations


@dataclass(frozen=True)
class SeedData:
    restaurants: list[Document]
    dishes: list[Document]
    intent_count: int


def load_records[T](directory: Path, name: str, adapter: TypeAdapter[list[T]]) -> list[T]:
    try:
        return adapter.validate_json((directory / name).read_bytes(), strict=True)
    except ValidationError as exc:
        first = exc.errors(include_input=False, include_context=False)[0]
        location = ".".join(map(str, first["loc"])) or "root"
        raise ValueError(f"{name}, {location}: {first['msg']}") from None
    except OSError as exc:
        raise ValueError(f"Could not read {name} ({type(exc).__name__}).") from None


def load_dataset(directory: Path) -> SeedData:
    restaurants = load_records(directory, "restaurants.json", TypeAdapter(list[SourceRestaurant]))
    dishes = load_records(directory, "dishes.json", TypeAdapter(list[Dish]))
    intents = load_records(directory, "intents.json", TypeAdapter(list[Intent]))
    counts = (len(restaurants), len(dishes), len(intents))
    if counts != EXPECTED_COUNTS:
        raise ValueError(f"Expected {EXPECTED_COUNTS} restaurants/dishes/intents, got {counts}.")
    parents = {row.id: row.city for row in restaurants}
    if len(parents) != counts[0] or len({row.id for row in dishes}) != counts[1]:
        raise ValueError("Duplicate restaurant or dish ID.")
    if len({row.id for row in intents}) != counts[2]:
        raise ValueError("Duplicate intent ID.")
    per_restaurant = Counter(row.restaurant_id for row in dishes)
    if per_restaurant.keys() != parents.keys() or set(per_restaurant.values()) != {25}:
        raise ValueError("Each restaurant must have exactly 25 dishes with valid parent IDs.")
    cities = set(parents.values())
    if any(row.profile.city not in cities for row in intents):
        raise ValueError("An intent references a city outside the catalog.")

    restaurant_documents = []
    for row in restaurants:
        flags = description_flags(row.description)
        restaurant_documents.append(
            {
                **row.model_dump(exclude={"id", "description"}),
                "_id": row.id,
                "location": {"type": "Point", "coordinates": [row.lng, row.lat]},
                "description_raw": row.description,
                "description_flagged": bool(flags),
                "flag_reasons": flags,
            }
        )
    dish_documents = [
        {
            **row.model_dump(exclude={"id"}),
            "_id": row.id,
            "city": parents[row.restaurant_id],
            "base_name": VARIANT.sub("", row.name) or row.name,
        }
        for row in dishes
    ]
    return SeedData(restaurant_documents, dish_documents, counts[2])


async def seed_catalog(
    database: AsyncDatabase[Document], data: SeedData
) -> dict[str, tuple[int, int, int]]:
    batches = {"restaurants": data.restaurants, "dishes": data.dishes}

    async def write(session: AsyncClientSession) -> dict[str, tuple[int, int, int]]:
        results: dict[str, tuple[int, int, int]] = {}
        for name, documents in batches.items():
            collection = database[name]
            ids = [doc["_id"] for doc in documents]
            foreign = await collection.find_one(
                {"_id": {"$nin": ids}}, projection={"_id": True}, session=session
            )
            if foreign is not None:
                raise ValueError(
                    f"{name} contains IDs outside Twiggy v1. Use a dedicated database."
                )
            changes = await collection.bulk_write(
                [
                    UpdateOne(
                        {"_id": doc["_id"]},
                        {"$set": {key: value for key, value in doc.items() if key != "_id"}},
                        upsert=True,
                    )
                    for doc in documents
                ],
                session=session,
            )
            count = await collection.count_documents({}, session=session)
            if count != len(documents):
                raise ValueError(
                    f"{name}: expected {len(documents)} stored records, found {count}."
                )
            results[name] = (count, changes.upserted_count, changes.modified_count)
        return results

    await ensure_indexes(database)
    async with database.client.start_session() as session:
        return await session.with_transaction(write)


async def run(data: SeedData) -> None:
    connection = MongoConnection(Settings())
    await connection.open()
    try:
        if connection.client is None:
            raise ValueError("Set MONGODB_URI in backend/.env before seeding.")
        results = await seed_catalog(connection.client[connection.settings.mongodb_db], data)
        for name, (count, inserted, updated) in results.items():
            print(f"{name}: {count} stored; {inserted} inserted; {updated} updated")
    finally:
        await connection.close()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=DATA_DIR)
    parser.add_argument("--validate-only", action="store_true")
    args = parser.parse_args()
    try:
        data = load_dataset(args.data_dir)
        flagged = sum(row["description_flagged"] for row in data.restaurants)
        print(
            f"Validated {len(data.restaurants)} restaurants, {len(data.dishes)} dishes, "
            f"{data.intent_count} intents; {flagged} descriptions flagged."
        )
        if not args.validate_only:
            asyncio.run(run(data))
    except ValidationError:
        parser.exit(1, "Seed failed: invalid environment settings. Check backend/.env.\n")
    except (ValueError, RuntimeError) as exc:
        parser.exit(1, f"Seed failed: {exc}\n")
    except OperationFailure as exc:
        parser.exit(1, f"Seed failed: MongoDB rejected an operation (code {exc.code}).\n")
    except PyMongoError as exc:
        parser.exit(1, f"Seed failed: MongoDB {type(exc).__name__}.\n")


if __name__ == "__main__":
    main()
