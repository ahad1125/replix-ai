import asyncio
import json
import logging
import secrets
import time
import uuid

import redis.asyncio as aioredis
from fastapi import APIRouter, Depends, Query, WebSocket, WebSocketDisconnect

from app.api.deps import get_cache_client, get_current_business, get_current_user
from app.core.cache import CacheClient
from app.core.config import settings
from app.core.websocket_manager import manager
from app.db.session import AsyncSessionLocal
from app.models.business import Business
from app.models.user import User
from app.repositories.membership_repository import MembershipRepository

router = APIRouter()
logger = logging.getLogger("app.websocket")

WS_TICKET_TTL_SECONDS = 30
MEMBERSHIP_RECHECK_SECONDS = 60.0


@router.post("/ws/ticket")
async def create_ws_ticket(
    current_user: User = Depends(get_current_user),
    business: Business = Depends(get_current_business),
    cache: CacheClient = Depends(get_cache_client),
):
    """Issue a short-lived, single-use ticket so JWTs never appear in WS URLs."""
    ticket = secrets.token_urlsafe(32)
    payload = {
        "user_id": str(current_user.id),
        "business_id": str(business.id),
        "exp": time.time() + WS_TICKET_TTL_SECONDS,
    }
    await cache.set_json(f"ws_ticket:{ticket}", payload, ttl_seconds=WS_TICKET_TTL_SECONDS)
    return {"ticket": ticket, "expires_in": WS_TICKET_TTL_SECONDS}


async def _consume_ws_ticket(ticket: str) -> dict | None:
    """Atomically read and delete a single-use WS ticket from Redis."""
    client = aioredis.from_url(settings.redis_url, decode_responses=True)
    try:
        raw = await client.getdel(f"ws_ticket:{ticket}")
        return json.loads(raw) if raw else None
    finally:
        await client.aclose()


async def _has_membership(user_id: uuid.UUID, business_id: uuid.UUID) -> bool:
    async with AsyncSessionLocal() as db:
        membership = await MembershipRepository(db).get_membership(user_id, business_id)
        return membership is not None


@router.websocket("/ws/{business_id}")
async def business_websocket(
    websocket: WebSocket,
    business_id: str,
    ticket: str = Query(...),
):
    ticket_data = await _consume_ws_ticket(ticket)
    if not ticket_data or time.time() >= ticket_data["exp"]:
        await websocket.close(code=4401)
        return

    if ticket_data["business_id"] != business_id:
        await websocket.close(code=4403)
        return

    try:
        business_uuid = uuid.UUID(business_id)
        user_uuid = uuid.UUID(ticket_data["user_id"])
    except ValueError:
        await websocket.close(code=4400)
        return

    if not await _has_membership(user_uuid, business_uuid):
        await websocket.close(code=4403)
        return

    await manager.connect(business_id, websocket)
    last_membership_check = time.monotonic()

    try:
        while True:
            if time.monotonic() - last_membership_check >= MEMBERSHIP_RECHECK_SECONDS:
                if not await _has_membership(user_uuid, business_uuid):
                    await websocket.close(code=4403)
                    break
                last_membership_check = time.monotonic()

            try:
                msg = await asyncio.wait_for(websocket.receive_text(), timeout=30.0)
                if msg == "ping":
                    await websocket.send_text("pong")
            except asyncio.TimeoutError:
                await websocket.send_json({"event": "heartbeat", "business_id": business_id})
    except WebSocketDisconnect:
        manager.disconnect(business_id, websocket)
