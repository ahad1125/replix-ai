import logging
from fastapi import WebSocket

import asyncio
import json
from datetime import datetime, timezone
import redis.asyncio as aioredis
from app.core.config import settings

logger = logging.getLogger("app.websocket")

WS_CHANNEL_PREFIX = "ws:business:"



class ConnectionManager:
    
    
    def __init__(self):
        
        self._connections: dict[str,list[WebSocket]] = {}
        self._listener_task: asyncio.Task | None = None
        self._pubsub_redis: aioredis.Redis | None = None
        
        
    async def connect(self, business_id: str, websocket: WebSocket) -> None:
        await websocket.accept()
        self._connections.setdefault(business_id, []).append(websocket)
        logger.info(f"Websocket connected for business {business_id}")
        
    def disconnect(self, business_id: str, websocket: WebSocket) -> None:
        if business_id in self._connections:
            if websocket in self._connections[business_id]:
                self._connections[business_id].remove(websocket)
            if not self._connections[business_id]:
                del self._connections[business_id]
        logger.info(f"Websocket disconnected for business {business_id}")
        
    async def _send_local(self, business_id: str, payload: dict) -> None:
        connections = list(self._connections.get(business_id,[]))    
        stale = []
        for ws in connections:
            try:
                await ws.send_json(payload)
            except Exception:
                stale.append(ws)
        for ws in stale:
            self.disconnect(business_id, ws)
            
    
    async def broadcast(self, business_id: str, event: str, data: dict) -> None:
        
        envelope = {
            "event": event,
            "business_id": str(business_id),
            "data": data,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
        channel = f"{WS_CHANNEL_PREFIX}{business_id}"
        client = aioredis.from_url(settings.redis_url, decode_responses=True)
        try:
            await client.publish(channel, json.dumps(envelope))
        except Exception as e:
            logger.warning(f"Redis WS publish falied ({e}), falling back to local send")
            
            await self._send_local(str(business_id), envelope)
        finally:
            await client.aclose()
        
    async def _listen_loop(self) -> None:
        self._pubsub_redis = aioredis.from_url(settings.redis_url, decode_responses = True)
        pubsub = self._pubsub_redis.pubsub()
        
        await pubsub.psubscribe(f"{WS_CHANNEL_PREFIX}*")
        logger.info("Redis WebSocket Pub/Sub listener started")
        
        try:
            async for message in pubsub.listen():
                if message.get("type") != "pmessage":
                    continue
                channel: str = message["channel"]
                business_id = channel.removeprefix(WS_CHANNEL_PREFIX)
                try:
                    payload = json.loads(message["data"])
                except (json.JSONDecodeError, TypeError):
                    continue
                await self._send_local(business_id, payload)
        except asyncio.CancelledError:
            pass
        finally:
            await pubsub.punsubscribe(f"{WS_CHANNEL_PREFIX}*")
            await pubsub.aclose()
            await self._pubsub_redis.aclose()

    async def start_listener(self) -> None:
        if self._listener_task is None or self._listener_task.done():
            self._listener_task = asyncio.create_task(self._listen_loop())

    async def stop_listener(self) -> None:
        if self._listener_task and not self._listener_task.done():
            self._listener_task.cancel()
            try:
                await asyncio.wait_for(
                    asyncio.shield(self._listener_task),
                    timeout=2.0,
                )
            except (asyncio.CancelledError, asyncio.TimeoutError):
                pass
            finally:
                self._listener_task = None
            
                
     

manager = ConnectionManager()