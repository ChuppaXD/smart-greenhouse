import json
import logging
import os
from urllib.parse import urlparse
from uuid import UUID

import paho.mqtt.client as mqtt

from application.readings.service import ReadingIngest
from infrastructure.adapters.sensors.mqtt import (
    MqttSensorAdapter,
)
from infrastructure.adapters.sensors.selector import (
    SensorAdapterSelector,
)
from infrastructure.db import SessionLocal
from infrastructure.observer_wiring import event_bus
from infrastructure.persistence.device_repository import (
    DeviceRepository,
)
from infrastructure.persistence.reading_repository import (
    ReadingRepository,
)


logger = logging.getLogger(__name__)

_client: mqtt.Client | None = None


def mqtt_broker_configured() -> bool:
    return bool(
        os.getenv(
            "MQTT_BROKER_URL",
            "",
        ).strip()
    )


def _handle_reading(
    topic: str,
    data: bytes,
) -> None:
    parts = topic.split("/")

    if (
        len(parts) != 4
        or parts[0] != "greenhouse"
        or parts[1] != "devices"
        or parts[3] != "reading"
    ):
        logger.warning(
            "Ignoring invalid MQTT topic: %s",
            topic,
        )
        return

    try:
        device_id = UUID(parts[2])
        payload = json.loads(
            data.decode("utf-8")
        )

        if not isinstance(payload, dict):
            raise ValueError(
                "MQTT reading must be a JSON object."
            )

    except (ValueError, UnicodeError):
        logger.warning(
            "Ignoring invalid MQTT reading: %s",
            topic,
        )
        return

    with SessionLocal() as db:
        device_repository = DeviceRepository(db)

        device = device_repository.get_device(
            device_id
        )

        if (
            device is None
            or device.role != "sensor"
        ):
            logger.warning(
                "MQTT reading dropped: "
                "unknown sensor %s",
                device_id,
            )
            return

        protocol = (
            device.default_config or {}
        ).get("protocol")

        if protocol != "mqtt":
            logger.warning(
                "MQTT reading dropped: "
                "device %s is not protocol=mqtt",
                device_id,
            )
            return

        try:
            # Existing Phase 5 translator.
            reading = MqttSensorAdapter().translate(
                device,
                payload,
                source="mqtt",
            )

            # Existing Phase 5 ingest + Phase 11 bus.
            ingest = ReadingIngest(
                device_repository=device_repository,
                reading_repository=ReadingRepository(
                    db
                ),
                adapter_selector=SensorAdapterSelector(),
                event_bus=event_bus,
            )

            ingest.record(
                device_id,
                reading,
            )

        except Exception:
            logger.exception(
                "Failed MQTT ingest for device %s",
                device_id,
            )


def _on_connect(
    client,
    userdata,
    flags,
    reason_code,
    properties,
):
    if reason_code != 0:
        logger.error(
            "MQTT connection refused: %s",
            reason_code,
        )
        return

    logger.info(
        "MQTT connected"
    )

    client.subscribe(
        "greenhouse/devices/+/reading",
        qos=1,
    )


def _on_message(
    client,
    userdata,
    message,
):
    _handle_reading(
        message.topic,
        message.payload,
    )


def start_mqtt_subscriber() -> None:
    global _client

    broker_url = os.getenv(
        "MQTT_BROKER_URL",
        "",
    ).strip()

    if not broker_url:
        logger.info(
            "MQTT disabled: MQTT_BROKER_URL unset"
        )
        return

    if _client is not None:
        return

    parsed = urlparse(broker_url)

    if parsed.scheme not in {
        "mqtt",
        "tcp",
    }:
        raise ValueError(
            "MQTT_BROKER_URL must use mqtt://"
        )

    if not parsed.hostname:
        raise ValueError(
            "MQTT_BROKER_URL has no hostname"
        )

    client = mqtt.Client(
        mqtt.CallbackAPIVersion.VERSION2
    )

    client.on_connect = _on_connect
    client.on_message = _on_message

    if parsed.username:
        client.username_pw_set(
            parsed.username,
            parsed.password,
        )

    client.connect_async(
        parsed.hostname,
        parsed.port or 1883,
        keepalive=60,
    )

    client.loop_start()
    _client = client

    logger.info(
        "MQTT subscriber started for %s",
        broker_url,
    )


def publish_sampling_config(
    device,
) -> None:
    if not mqtt_broker_configured():
        return

    protocol = (
        device.default_config or {}
    ).get("protocol")

    if protocol != "mqtt":
        return

    if _client is None:
        logger.warning(
            "MQTT config not sent: "
            "subscriber not started"
        )
        return

    topic = (
        f"greenhouse/devices/"
        f"{device.id}/config"
    )

    payload = json.dumps({
        "sampling_interval_seconds": (
            device.sampling_interval_seconds
        ),
        "tracking_enabled": (
            device.tracking_enabled
        ),
    })

    result = _client.publish(
        topic,
        payload,
        qos=1,
        retain=True,
    )

    if result.rc != mqtt.MQTT_ERR_SUCCESS:
        logger.warning(
            "MQTT config publication failed: %s",
            result.rc,
        )


def stop_mqtt_subscriber() -> None:
    global _client

    if _client is None:
        return

    _client.disconnect()
    _client.loop_stop()
    _client = None