import logging
from fastapi import WebSocket

logger = logging.getLogger("app.websocket")

class ConnectionManager:
    
    
    def __init__(self):
        
        self._connections: dict[str,list[WebSocket]] = {}
        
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
        
    async def broadcast(self, business_id: str, message: dict) -> None:
        connections = self._connections.get(business_id,[])
        stale = []
        for ws in connections:
            try:
                await ws.send_json(message)
            except Exception:
                stale.append(ws)
                
        for ws in stale:
            self.disconnect(business_id, ws)



manager = ConnectionManager()