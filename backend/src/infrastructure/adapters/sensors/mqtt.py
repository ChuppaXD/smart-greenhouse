from datetime import datetime, timezone

from domain.devices.entity import Device
from domain.sensors.reading import Reading


class MqttSensorAdapter:
    def translate(
        self,
        device: Device,
        payload: dict,
        source: str = "mqtt",
    ) -> Reading:
        if device.id is None:
            raise ValueError(
                "Cannot translate data for "
                "an unpersisted device."
            )

        if not isinstance(payload, dict):
            raise ValueError(
                "Payload must be a dictionary."
            )

        if "value" not in payload:
            raise ValueError(
                "Payload is missing 'value'."
            )

        if "unit" not in payload:
            raise ValueError(
                "Payload is missing 'unit'."
            )

        if source not in {"mqtt", "http"}:
            raise ValueError(
                f"Unsupported transport source: {source}"
            )

        try:
            value = float(payload["value"])
        except (TypeError, ValueError) as exc:
            raise ValueError(
                "Reading value must be numeric."
            ) from exc

        unit = str(payload["unit"])

        if not unit.strip():
            raise ValueError(
                "Reading unit must not be empty."
            )

        return Reading(
            device_id=device.id,
            value=value,
            unit=unit,
            source=source,
            recorded_at=datetime.now(timezone.utc),
        )