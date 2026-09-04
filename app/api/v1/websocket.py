import uuid
import logging
from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Query
from jose import JWTError
from app.core.security import decode_token
from app.core.websocket_manager import manager
from app.db.session import AsyncSessionLocal
from app.repositories.membership_repository import MembershipRepository

router = APIRouter()
logger = logging.getLogger("app.websocket")

@router.websocket("/ws/{business_id}")
async def business_websocket(
    websocket: WebSocket,
    business_id: str, 
    token: str = Query(...),
):
    try:
        payload = decode_token(token)
        if payload.get("type") != "access":
            await websocket.close(code=4401)
            return
        user_id = payload.get("sub")
    except JWTError:
        await websocket.close(code=4401)
        return
    
    async with AsyncSessionLocal() as db:
        try:
            business_uuid = uuid.UUID(business_id)
            user_uuid = uuid.UUID(user_id)
        except ValueError:
            await websocket.close(code=4400)
            return
        
        
        membership = await MembershipRepository(db).get_membership(user_uuid, business_uuid)
        if membership is None:
            await websocket.close(code=4403)
            return
        
    
    await manager.connect(business_id, websocket)
    
    try:
        while True:
            
            
            await websocket.receive_text()
            
    except WebSocketDisconnect:
        manager.disconnect(business_id, websocket)