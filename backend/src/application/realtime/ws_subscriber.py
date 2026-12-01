import asyncio
import logging
from dataclasses import asdict

from fastapi.encoders import jsonable_encoder

from application.realtime.connection_manager import (
    ConnectionManager,
)
from domain.events.events import (
    ActuatorStateChanged,
    AlertCreated,
    ReadingCreated,
)


logger = logging.getLogger(__name__)


class DashboardWebSocketSubscriber:
    def __init__(
        self,
        manager: ConnectionManager,
    ) -> None:
        self._manager = manager
        self._loop: asyncio.AbstractEventLoop | None = (
            None
        )

    def attach_loop(
        self,
        loop: asyncio.AbstractEventLoop,
    ) -> None:
        self._loop = loop

    def _forward(
        self,
        event_type: str,
        event: object,
    ) -> None:
        loop = self._loop

        if loop is None or not loop.is_running():
            return

        message = {
            "type": event_type,
            "payload": jsonable_encoder(
                asdict(event)
            ),
        }

        def schedule_broadcast() -> None:
            asyncio.create_task(
                self._manager.broadcast(
                    message
                )
            )

        try:
            loop.call_soon_threadsafe(
                schedule_broadcast
            )
        except RuntimeError:
            logger.debug(
                "WebSocket event loop is stopping"
            )

    def on_reading(
        self,
        event: ReadingCreated,
    ) -> None:
        self._forward(
            "reading.created",
            event,
        )

    def on_state(
        self,
        event: ActuatorStateChanged,
    ) -> None:
        self._forward(
            "actuator.state_changed",
            event,
        )

    def on_alert(
        self,
        event: AlertCreated,
    ) -> None:
        self._forward(
            "alert.created",
            event,
        )