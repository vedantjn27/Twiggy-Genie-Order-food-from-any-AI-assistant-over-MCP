"""Application factory. Run with uvicorn app.main:create_app --factory."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from pydantic import ValidationError
from starlette.middleware.cors import CORSMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.agent.consent import ConsentRules
from app.api.auth import eval_router
from app.api.auth import router as auth_router
from app.api.chat import router as chat_router
from app.api.commerce import router as commerce_router
from app.api.groups import router as groups_router
from app.api.health import router as health_router
from app.api.oauth import oauth_routes
from app.api.oauth import router as oauth_router
from app.api.tracking import router as tracking_router
from app.api.voice import router as voice_router
from app.core.clock import SystemClock
from app.core.config import Settings
from app.core.errors import register_error_handlers
from app.core.logging import configure_logging
from app.core.middleware import RequestBoundaryMiddleware
from app.core.security import Passwords
from app.db.accounts import AccountsRepository
from app.db.catalog import CatalogRepository
from app.db.chat import Chats
from app.db.client import MongoConnection
from app.db.commerce import CommerceRepository
from app.domain.rules import CONFIG_DIR, AllergenRules, CatalogRules, language_rules, load_rules
from app.llm.router import Router
from app.mcp.server import create_transport
from app.services.auth import AuthService
from app.services.commerce import CommerceService
from app.services.oauth import OAuthProvider


def create_app(settings: Settings | None = None) -> FastAPI:
    if settings is None:
        try:
            settings = Settings()
        except ValidationError as exc:
            # Do not print the values or contexts attached to a Pydantic error.
            fields = sorted({".".join(map(str, error["loc"])) for error in exc.errors()})
            raise RuntimeError(
                f"Invalid backend settings: {', '.join(fields)}. Check .env."
            ) from None
    configure_logging(settings.log_level)
    database = MongoConnection(settings)
    clock = SystemClock()
    allergen_rules = load_rules(CONFIG_DIR / "allergens.yaml", AllergenRules)
    language_rules()

    def auth_service() -> AuthService | None:
        service: AuthService | None = app.state.auth
        return service

    def commerce_service() -> CommerceService | None:
        service: CommerceService | None = app.state.commerce
        return service

    mcp, mcp_route = create_transport(settings, auth_service, commerce_service, allergen_rules)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        await database.open()
        try:
            if database.client is not None:
                store = database.client[database.settings.mongodb_db]
                catalog = CatalogRepository(store)
                app.state.chats = Chats(
                    store,
                    clock,
                    database.settings.chat_turn_timeout_seconds,
                    database.settings.jwt_secret.get_secret_value(),
                )
                app.state.llm = Router(store, clock, database.settings)
                app.state.consent = load_rules(CONFIG_DIR / "consent.yaml", ConsentRules)
                passwords = Passwords(database.settings.password_hash_concurrency)
                await passwords.initialize()
                app.state.auth = AuthService(
                    AccountsRepository(store),
                    catalog,
                    database.settings,
                    clock,
                    allergen_rules,
                    passwords,
                )
                app.state.commerce = CommerceService(
                    CommerceRepository(store),
                    catalog,
                    database.settings,
                    clock,
                    load_rules(CONFIG_DIR / "catalog.yaml", CatalogRules),
                )
            async with mcp.session_manager.run():
                yield
        finally:
            if app.state.llm is not None:
                await app.state.llm.close()
            app.state.llm = None
            app.state.auth = None
            app.state.commerce = None
            await database.close()

    app = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        lifespan=lifespan,
        docs_url="/docs" if settings.api_docs_enabled else None,
        redoc_url=None,
        openapi_url="/openapi.json" if settings.api_docs_enabled else None,
    )
    app.state.settings = settings
    app.state.database = database
    app.state.clock = clock
    app.state.auth = None
    app.state.llm = None
    app.state.commerce = None
    register_error_handlers(app)
    app.include_router(health_router)
    app.include_router(auth_router)
    app.include_router(commerce_router)
    app.include_router(chat_router)
    app.include_router(groups_router)
    app.include_router(tracking_router)
    app.include_router(voice_router)
    if settings.oauth_clients:
        app.state.oauth = OAuthProvider(settings, auth_service)
        app.include_router(oauth_router)
        app.router.routes.extend(oauth_routes(app.state.oauth))
    if settings.eval_endpoint_enabled:
        app.include_router(eval_router)
    app.router.routes.append(mcp_route)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=settings.trusted_hosts)
    app.add_middleware(RequestBoundaryMiddleware, max_body_bytes=settings.max_request_body_bytes)
    # Outermost user middleware ensures allowed origins also receive error responses.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=settings.cors_origins != ["*"],
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=[
            "Authorization",
            "Content-Type",
            "Last-Event-ID",
            "Mcp-Session-Id",
            "Mcp-Protocol-Version",
            "Mcp-Method",
            "Mcp-Name",
        ],
        expose_headers=["X-Request-ID", "Mcp-Session-Id"],
    )
    return app
