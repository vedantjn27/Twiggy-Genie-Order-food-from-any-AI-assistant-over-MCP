"""Indexes from the persistence contract, applied explicitly by the seed command."""

from pymongo import ASCENDING, DESCENDING, GEOSPHERE, IndexModel
from pymongo.asynchronous.database import AsyncDatabase

from app.db.catalog import Document

INDEXES = {
    "restaurants": [
        IndexModel([("city", ASCENDING), ("cuisine", ASCENDING)], name="city_cuisine"),
        IndexModel([("location", GEOSPHERE)], name="location_geo"),
    ],
    "dishes": [
        IndexModel(
            [("city", ASCENDING), ("veg_type", ASCENDING), ("price", ASCENDING)],
            name="city_diet_price",
        ),
        IndexModel([("restaurant_id", ASCENDING), ("_id", ASCENDING)], name="restaurant_menu"),
    ],
    "users": [
        IndexModel("email", name="email_unique", unique=True, sparse=True),
        IndexModel("expires_at", name="expires_at_ttl", expireAfterSeconds=0),
    ],
    "access_tokens": [
        IndexModel("oauth_refresh_hash", name="oauth_refresh_unique", unique=True, sparse=True),
        IndexModel("token_hash", name="token_hash_unique", unique=True),
        IndexModel("expires_at", name="expires_at_ttl", expireAfterSeconds=0),
        IndexModel(
            [("user_id", ASCENDING), ("kind", ASCENDING), ("_id", DESCENDING)],
            name="user_token_list",
        ),
    ],
    "rate_limits": [IndexModel("expires_at", name="rate_limit_ttl", expireAfterSeconds=0)],
    "oauth_requests": [IndexModel("expires_at", name="oauth_request_ttl", expireAfterSeconds=0)],
    "carts": [
        IndexModel("user_id", name="user_cart_unique", unique=True),
        IndexModel("expires_at", name="expires_at_ttl", expireAfterSeconds=0),
    ],
    "confirmations": [
        IndexModel("id_hash", name="confirmation_hash_unique", unique=True),
        IndexModel([("user_id", ASCENDING), ("approval_id", ASCENDING)], name="user_approval"),
        IndexModel("expires_at", name="expired_confirmation_ttl", expireAfterSeconds=86400),
    ],
    "orders": [
        IndexModel("expires_at", name="expires_at_ttl", expireAfterSeconds=0),
        IndexModel([("user_id", ASCENDING), ("placed_at", DESCENDING)], name="user_orders"),
        IndexModel("confirmation_id_hash", name="order_confirmation_unique", unique=True),
    ],
    "chat_sessions": [
        IndexModel("expires_at", name="expires_at_ttl", expireAfterSeconds=0),
        IndexModel([("user_id", ASCENDING), ("updated_at", DESCENDING)], name="user_sessions"),
    ],
    "groups": [
        IndexModel("code_hash", name="group_code_unique", unique=True),
        IndexModel("expires_at", name="expires_at_ttl", expireAfterSeconds=0),
    ],
    "llm_usage": [IndexModel("expires_at", name="expires_at_ttl", expireAfterSeconds=0)],
    "audit_events": [
        IndexModel([("user_id", ASCENDING), ("ts", DESCENDING)], name="user_audit"),
        IndexModel("expires_at", name="expires_at_ttl", expireAfterSeconds=0),
    ],
}


async def ensure_indexes(database: AsyncDatabase[Document]) -> None:
    for collection, indexes in INDEXES.items():
        await database[collection].create_indexes(indexes)
