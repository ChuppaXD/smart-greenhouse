from fastapi import (
    APIRouter,
    WebSocket,
    WebSocketDisconnect,
)

from application.realtime.connection_manager import (
    connection_manager,
)


router = APIRouter()


@router.websocket("/api/ws")
async def dashboard_websocket(
    websocket: WebSocket,
) -> None:
    await connection_manager.connect(
        websocket
    )

    try:
        while True:
            await websocket.receive_text()

    except WebSocketDisconnect:
        pass

    finally:
        connection_manager.disconnect(
            websocket
        )