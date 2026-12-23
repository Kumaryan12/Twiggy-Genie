"""Authenticated REST endpoints for minimal shared group ordering."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Body, Depends, HTTPException, Query, Request, Response

from .cart_api import DeleteParams, Key
from .checkout import Placed, Preview
from .db import settings
from .group_service import (
    GroupApprovalDecision,
    GroupCreated,
    GroupDecisionResult,
    GroupInvite,
    GroupItemAdd,
    GroupItemUpdate,
    GroupJoin,
    GroupMutation,
    GroupService,
    GroupSummaryView,
    GroupView,
)
from .order_api import Placement
from .schemas import Input
from .security import DB, Current

router = APIRouter(prefix="/api/groups", tags=["Groups"])


def _origin_check(request: Request):
    if "origin" in request.headers and (
        len(request.headers.getlist("origin")) != 1
        or request.headers["origin"] not in settings.cors_origins
    ):
        raise HTTPException(403, "untrusted_origin")


def _service(request: Request, db: DB, user: Current):
    _origin_check(request)
    return GroupService(db, user)


Service = Annotated[GroupService, Depends(_service)]


optional_input = Body(default_factory=Input)
optional_mutation = Body(default_factory=GroupMutation)


@router.get("")
def list_groups(service: Service) -> list[GroupSummaryView]:
    return service.list_groups()


@router.post("", status_code=201)
def create_group(service: Service, body: Input = optional_input) -> GroupCreated:
    return service.create_group()


@router.post("/join")
def join_group(data: GroupJoin, service: Service) -> GroupView:
    return service.join_group(data.token)


@router.get("/{group_id}")
def get_group(group_id: UUID, service: Service) -> GroupView:
    return service.get_group(group_id)


@router.post("/{group_id}/invite/rotate")
def rotate_invite(group_id: UUID, service: Service) -> GroupInvite:
    return service.rotate_invite(group_id)


@router.post("/{group_id}/invite/revoke")
def revoke_invite(group_id: UUID, service: Service) -> GroupInvite:
    return service.revoke_invite(group_id)


@router.post("/{group_id}/items")
def add_item(group_id: UUID, data: GroupItemAdd, service: Service) -> GroupView:
    return service.add_item(group_id, data)


@router.patch("/{group_id}/items/{item_id}")
def update_item(
    group_id: UUID, item_id: UUID, data: GroupItemUpdate, service: Service
) -> GroupView:
    return service.update_item(group_id, item_id, data)


@router.delete("/{group_id}/items/{item_id}")
def remove_item(
    group_id: UUID,
    item_id: UUID,
    service: Service,
    data: Annotated[DeleteParams, Query()],
) -> GroupView:
    return service.remove_item(group_id, item_id, data.expected_version)


@router.post("/{group_id}/finalize")
def finalize_group(
    group_id: UUID, service: Service, data: GroupMutation = optional_mutation
) -> GroupView:
    return service.finalize(group_id, data.expected_version)


@router.post("/{group_id}/reopen")
def reopen_group(
    group_id: UUID, service: Service, data: GroupMutation = optional_mutation
) -> GroupView:
    return service.reopen(group_id, data.expected_version)


@router.post("/{group_id}/cancel")
def cancel_group(
    group_id: UUID, service: Service, data: GroupMutation = optional_mutation
) -> GroupView:
    return service.cancel(group_id, data.expected_version)


@router.post("/{group_id}/preview")
def preview_group(
    group_id: UUID,
    service: Service,
    request: Request,
    data: GroupMutation = optional_mutation,
) -> Preview:
    checkout, result = service.preview_order(group_id, data.expected_version)
    request.state.checkout = checkout
    return result


@router.post("/{group_id}/place", responses={202: {"model": Preview}})
def place_group(
    group_id: UUID,
    data: Placement,
    service: Service,
    request: Request,
    response: Response,
    key: Key = None,
) -> Placed | Preview:
    checkout, result = service.place_order(group_id, data.confirmation_id, key)
    request.state.checkout = checkout
    if isinstance(result, Preview):
        response.status_code = 202
    response.headers["Idempotency-Replayed"] = str(checkout.replayed).lower()
    if checkout.validation_ms is not None:
        response.headers["Server-Timing"] = f"validation;dur={checkout.validation_ms}"
    return result


@router.post("/{group_id}/review")
def review_group(
    group_id: UUID, service: Service, data: GroupMutation = optional_mutation
) -> GroupView:
    return service.review(group_id, data.expected_version)


@router.post("/{group_id}/approvals/{approval_id}/decision")
def decide_group(
    group_id: UUID,
    approval_id: UUID,
    data: GroupApprovalDecision,
    service: Service,
) -> GroupDecisionResult:
    return service.decide(group_id, approval_id, data.decision)
