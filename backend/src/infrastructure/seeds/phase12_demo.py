from sqlalchemy import select

from infrastructure.db import SessionLocal
from infrastructure.persistence.models import (
    DeviceRow,
    ZoneRow,
)


DEMO_NAME = "Phase 12 live moisture sensor"


def seed() -> None:
    with SessionLocal() as db:
        device = db.scalar(
            select(DeviceRow).where(
                DeviceRow.display_name == DEMO_NAME
            )
            .limit(1)
        )

        # Prefer Bench 1, if it already exists.
        zone = db.scalar(
            select(ZoneRow)
            .where(ZoneRow.name == "Bench 1")
            .limit(1)
        )

        if device is None:
            device = DeviceRow(
                device_type="moisture_sensor",
                role="sensor",
                device_family="simulation",
                display_name=DEMO_NAME,
                default_config={
                    "protocol": "simulation",
                    "unit": "vwc",
                    "mode": "simulated",
                },
                sampling_interval_seconds=5,
                tracking_enabled=True,
                zone_id=(
                    zone.id if zone else None
                ),
                location_id=(
                    zone.location_id
                    if zone else None
                ),
            )
            db.add(device)

        else:
            device.sampling_interval_seconds = 5
            device.tracking_enabled = True

            config = dict(
                device.default_config or {}
            )
            config["protocol"] = "simulation"
            device.default_config = config

        db.commit()
        db.refresh(device)

        print(
            "Phase 12 demo sensor:",
            device.id,
        )
        print(
            "Sampling interval:",
            device.sampling_interval_seconds,
        )
        print(
            "Tracking enabled:",
            device.tracking_enabled,
        )
        print(
            "Zone:",
            device.zone_id,
        )


if __name__ == "__main__":
    seed()