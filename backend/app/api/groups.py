"""Host and group-scoped guest HTTP handlers."""

from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response
from fastapi.security import HTTPAuthorizationCredentials

from app.api.auth import Auth, WebUser, bearer_scheme
from app.api.commerce import Commerce
from app.core.errors import ApiError
from app.services.commerce_models import OrderView, PublicId
from app.services.group_models import (
    Change,
    Confirm,
    Created,
    CreateGroup,
    Edit,
    GroupMenu,
    GroupPreview,
    GroupView,
    Joined,
    JoinGroup,
    PreviewInput,
)
from app.services.groups import Groups

router = APIRouter(prefix="/api/groups", tags=["groups"])


def groups(service: Commerce, auth: Auth) -> Groups:
    return Groups(service, auth)


def bearer(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
) -> str:
    if not credentials or len(credentials.credentials) > 2048:
        raise ApiError(401, "UNAUTHORIZED", "Use your account or group access token.")
    return credentials.credentials


type Access = Annotated[str, Depends(bearer)]
type Service = Annotated[Groups, Depends(groups)]


@router.post("", status_code=201)
async def create(payload: CreateGroup, principal: WebUser, service: Service) -> Created:
    return await service.create(principal.user_id, payload.restaurant_id)


@router.post("/join", status_code=201)
async def join(payload: JoinGroup, request: Request, auth: Auth, service: Service) -> Joined:
    peer = request.client.host if request.client else "unknown"
    await auth.rate_limit("group_join", peer, auth.settings.auth_rate_limit)
    return await service.join(payload)


@router.get("/{group_id}")
async def view(group_id: PublicId, token: Access, service: Service) -> GroupView:
    return await service.view(group_id, token)


@router.get("/{group_id}/menu")
async def menu(group_id: PublicId, token: Access, service: Service) -> GroupMenu:
    return await service.menu(group_id, token)


@router.put("/{group_id}/items")
async def edit(group_id: PublicId, payload: Edit, token: Access, service: Service) -> GroupView:
    return await service.change(group_id, token, payload, "edit")


@router.put("/{group_id}/members/{member_id}/items")
async def remove(
    group_id: PublicId, member_id: PublicId, payload: Edit, token: Access, service: Service
) -> GroupView:
    return await service.change(group_id, token, payload, "edit", member_id)


@router.post("/{group_id}/leave", status_code=204)
async def leave(group_id: PublicId, payload: Change, token: Access, service: Service) -> Response:
    await service.change(group_id, token, payload, "leave")
    return Response(status_code=204)


@router.post("/{group_id}/lock")
async def lock(group_id: PublicId, payload: Change, token: Access, service: Service) -> GroupView:
    return await service.change(group_id, token, payload, "lock")


@router.post("/{group_id}/unlock")
async def unlock(group_id: PublicId, payload: Change, token: Access, service: Service) -> GroupView:
    return await service.change(group_id, token, payload, "unlock")


@router.post("/{group_id}/preview")
async def preview(
    group_id: PublicId, payload: PreviewInput, token: Access, service: Service
) -> GroupPreview:
    return await service.preview(group_id, token, payload)


@router.post("/{group_id}/confirm", status_code=201)
async def confirm(
    group_id: PublicId, payload: Confirm, token: Access, service: Service
) -> OrderView:
    return await service.place(group_id, token, payload)
