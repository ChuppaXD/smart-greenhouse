import asyncio
import logging

from fastapi import WebSocket


logger = logging.getLogger(__name__)


class ConnectionManager:
    def __init__(self) -> None:
        self._clients: set[WebSocket] = set()
        self._send_lock = asyncio.Lock()

    async def connect(
        self,
        websocket: WebSocket,
    ) -> None:
        await websocket.accept()
        self._clients.add(websocket)

    def disconnect(
        self,
        websocket: WebSocket,
    ) -> None:
        self._clients.discard(websocket)

    async def broadcast(
        self,
        message: dict,
    ) -> None:
        async with self._send_lock:
            for websocket in tuple(
                self._clients
            ):
                try:
                    await websocket.send_json(
                        message
                    )
                except Exception:
                    logger.exception(
                        "WebSocket client disconnected "
                        "during broadcast"
                    )
                    self.disconnect(websocket)


connection_manager = ConnectionManager()