import asyncio
from datetime import datetime, timezone
from types import SimpleNamespace
from uuid import uuid4

from application.realtime.ws_subscriber import (
    DashboardWebSocketSubscriber,
)
from domain.events.bus import EventBus
from domain.events.events import ReadingCreated
from infrastructure.adapters.sensors.mqtt import (
    MqttSensorAdapter,
)


def test_existing_mqtt_translation_still_works():
    device = SimpleNamespace(id=uuid4())

    reading = MqttSensorAdapter().translate(
        device,
        {"value": 0.41, "unit": "vwc"},
    )

    assert reading.device_id == device.id
    assert reading.value == 0.41
    assert reading.unit == "vwc"
    assert reading.source == "mqtt"


def test_http_uses_same_translator():
    device = SimpleNamespace(id=uuid4())

    reading = MqttSensorAdapter().translate(
        device,
        {"value": 0.35, "unit": "vwc"},
        source="http",
    )

    assert reading.source == "http"
    assert reading.value == 0.35


def test_invalid_transport_rejected():
    device = SimpleNamespace(id=uuid4())

    try:
        MqttSensorAdapter().translate(
            device,
            {"value": 0.41, "unit": "vwc"},
            source="unknown",
        )
    except ValueError:
        pass
    else:
        raise AssertionError(
            "Unknown source should be rejected"
        )


def test_event_bus_forwards_reading_to_ws():
    class FakeManager:
        def __init__(self):
            self.messages = []

        async def broadcast(self, message):
            self.messages.append(message)

    async def exercise():
        manager = FakeManager()
        bus = EventBus()

        subscriber = DashboardWebSocketSubscriber(
            manager
        )

        subscriber.attach_loop(
            asyncio.get_running_loop()
        )

        bus.subscribe(
            ReadingCreated,
            subscriber.on_reading,
        )

        device_id = uuid4()
        zone_id = uuid4()

        bus.publish(
            ReadingCreated(
                device_id=device_id,
                value=0.42,
                unit="vwc",
                source="simulation",
                recorded_at=datetime.now(
                    timezone.utc
                ),
                location_id=uuid4(),
                zone_id=zone_id,
            )
        )

        # Allow the scheduled broadcast to execute.
        for _ in range(5):
            await asyncio.sleep(0)

        assert len(manager.messages) == 1

        message = manager.messages[0]

        assert message["type"] == (
            "reading.created"
        )

        assert message["payload"]["device_id"] == (
            str(device_id)
        )

        assert message["payload"]["zone_id"] == (
            str(zone_id)
        )

    asyncio.run(exercise())