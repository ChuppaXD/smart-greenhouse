from sqlalchemy import select

from infrastructure.db import SessionLocal
from infrastructure.persistence.models import DeviceRow


def ensure_device(
    db,
    name: str,
    protocol: str,
):
    device = db.scalar(
        select(DeviceRow)
        .where(
            DeviceRow.display_name == name
        )
        .limit(1)
    )

    if device is None:
        device = DeviceRow(
            device_type="moisture_sensor",
            role="sensor",
            device_family="edge",
            display_name=name,
            default_config={
                "protocol": protocol,
                "unit": "vwc",
            },
            sampling_interval_seconds=30,
            tracking_enabled=True,
        )

        db.add(device)

    db.commit()
    db.refresh(device)

    print(
        f"{protocol.upper()} demo sensor:",
        device.id,
    )


def main():
    with SessionLocal() as db:
        ensure_device(
            db,
            "Phase 12 HTTP demo sensor",
            "http",
        )

        ensure_device(
            db,
            "Phase 12 MQTT demo sensor",
            "mqtt",
        )


if __name__ == "__main__":
    main()