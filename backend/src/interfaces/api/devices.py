import logging
from typing import Literal
from uuid import UUID

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Query,
    status,
)
from pydantic import BaseModel
from sqlalchemy.orm import Session

from application.devices.dto import (
    ActuatorTransitionRequestDto,
    DeviceDto,
)
from application.devices.family_service import (
    DeviceFamilyService,
)
from application.devices.mappers import (
    devices_to_dtos,
)
from application.devices.state_service import (
    ActuatorStateService,
)
from application.locations.dto import (
    ZoneAssignmentRequestDto,
)
from application.locations.zone_assignment_service import (
    ZoneAssignmentService,
)
from application.readings.dto import (
    ReadingDto,
    SamplingDto,
    SamplingUpdateDto,
)
from application.readings.service import (
    ReadingIngest,
)
from domain.actuators.state import (
    IllegalTransitionError,
)
from infrastructure.adapters.sensors.mqtt import (
    MqttSensorAdapter,
)
from infrastructure.adapters.sensors.selector import (
    SensorAdapterSelector,
)
from infrastructure.db import get_db
from infrastructure.mqtt.subscriber import (
    publish_sampling_config,
)
from infrastructure.observer_wiring import event_bus
from infrastructure.persistence.actuator_state_repository import (
    ActuatorStateRepository,
)
from infrastructure.persistence.device_repository import (
    DeviceRepository,
)
from infrastructure.persistence.reading_repository import (
    ReadingRepository,
)


router = APIRouter(
    prefix="/api/devices",
    tags=["devices"],
)

logger = logging.getLogger(__name__)


class DeviceSamplingResponse(BaseModel):
    sampling_interval_seconds: int
    tracking_enabled: bool


class DeviceHttpReadingRequest(BaseModel):
    value: float
    unit: str


def get_device_family_service(
    db: Session = Depends(get_db),
) -> DeviceFamilyService:
    repository = DeviceRepository(db)

    return DeviceFamilyService(
        repository
    )


def get_zone_assignment_service(
    db: Session = Depends(get_db),
) -> ZoneAssignmentService:
    repository = DeviceRepository(db)

    return ZoneAssignmentService(
        repository
    )


def get_actuator_state_service(
    db: Session = Depends(get_db),
) -> ActuatorStateService:
    return ActuatorStateService(
        device_repository=(
            DeviceRepository(db)
        ),
        state_repository=(
            ActuatorStateRepository(db)
        ),
        event_bus=event_bus,
    )


@router.get(
    "",
    response_model=list[DeviceDto],
)
def list_devices(
    family: str | None = Query(
        default=None
    ),
    role: (
        Literal["sensor", "actuator"]
        | None
    ) = Query(default=None),
    service: DeviceFamilyService = Depends(
        get_device_family_service
    ),
):
    devices = service.list_devices(
        device_family=family,
        role=role,
    )

    return devices_to_dtos(
        devices
    )


@router.post(
    "/provision",
    response_model=list[DeviceDto],
    status_code=status.HTTP_201_CREATED,
)
def provision_devices(
    family: str = Query(...),
    service: DeviceFamilyService = Depends(
        get_device_family_service
    ),
):
    try:
        devices = service.provision_family(
            family
        )

    except ValueError as exc:
        raise HTTPException(
            status_code=(
                status.HTTP_400_BAD_REQUEST
            ),
            detail=str(exc),
        ) from exc

    return devices_to_dtos(
        devices
    )


@router.patch(
    "/{device_id}/zone",
    status_code=status.HTTP_204_NO_CONTENT,
)
def assign_device_to_zone(
    device_id: UUID,
    request: ZoneAssignmentRequestDto,
    service: ZoneAssignmentService = Depends(
        get_zone_assignment_service
    ),
):
    try:
        service.assign(
            device_id,
            request.zone_id,
        )

    except LookupError as exc:
        raise HTTPException(
            status_code=(
                status.HTTP_404_NOT_FOUND
            ),
            detail=str(exc),
        ) from exc

    return None


@router.patch(
    "/{device_id}/sampling",
    response_model=SamplingDto,
)
def update_sampling(
    device_id: UUID,
    request: SamplingUpdateDto,
    db: Session = Depends(get_db),
):
    if (
        request.sampling_interval_seconds
        < 5
    ):
        raise HTTPException(
            status_code=(
                status.HTTP_400_BAD_REQUEST
            ),
            detail=(
                "sampling_interval_seconds "
                "must be at least 5 seconds."
            ),
        )

    repository = DeviceRepository(db)

    device = repository.update_sampling(
        device_id=device_id,
        sampling_interval_seconds=(
            request.sampling_interval_seconds
        ),
        tracking_enabled=(
            request.tracking_enabled
        ),
    )

    if device is None:
        raise HTTPException(
            status_code=(
                status.HTTP_404_NOT_FOUND
            ),
            detail=(
                f"Device {device_id} "
                "was not found."
            ),
        )

    # Phase 12:
    # Only MQTT devices with a configured broker
    # publish retained configuration.
    publish_sampling_config(
        device
    )

    return SamplingDto(
        device_id=device.id,
        sampling_interval_seconds=(
            device.sampling_interval_seconds
        ),
        tracking_enabled=(
            device.tracking_enabled
        ),
    )


@router.post(
    "/{device_id}/transition",
    response_model=DeviceDto,
)
def transition_actuator(
    device_id: UUID,
    request: ActuatorTransitionRequestDto,
    service: ActuatorStateService = Depends(
        get_actuator_state_service
    ),
):
    try:
        return service.transition(
            device_id=device_id,
            target=request.target,
        )

    except LookupError as exc:
        raise HTTPException(
            status_code=(
                status.HTTP_404_NOT_FOUND
            ),
            detail=str(exc),
        ) from exc

    except IllegalTransitionError as exc:
        raise HTTPException(
            status_code=(
                status.HTTP_409_CONFLICT
            ),
            detail=str(exc),
        ) from exc


@router.get(
    "/{device_id}/sampling",
    response_model=DeviceSamplingResponse,
)
def get_device_sampling(
    device_id: UUID,
    db: Session = Depends(get_db),
):
    repository = DeviceRepository(db)

    device = repository.get_device(
        device_id
    )

    if device is None:
        raise HTTPException(
            status_code=404,
            detail="Device not found.",
        )

    return DeviceSamplingResponse(
        sampling_interval_seconds=(
            device.sampling_interval_seconds
        ),
        tracking_enabled=(
            device.tracking_enabled
        ),
    )


@router.post(
    "/{device_id}/readings",
    response_model=ReadingDto,
    status_code=status.HTTP_201_CREATED,
)
def post_device_reading(
    device_id: UUID,
    request: DeviceHttpReadingRequest,
    db: Session = Depends(get_db),
):
    device_repository = DeviceRepository(
        db
    )

    device = (
        device_repository.get_device(
            device_id
        )
    )

    if device is None:
        raise HTTPException(
            status_code=404,
            detail="Device not found.",
        )

    if device.role != "sensor":
        raise HTTPException(
            status_code=404,
            detail="Sensor device not found.",
        )

    protocol = (
        device.default_config or {}
    ).get("protocol")

    if protocol != "http":
        raise HTTPException(
            status_code=400,
            detail=(
                "This endpoint requires "
                "a protocol=http sensor."
            ),
        )

    # Reuse the Phase 5 translator.
    translator = MqttSensorAdapter()

    try:
        reading = translator.translate(
            device,
            request.model_dump(),
            source="http",
        )

    except ValueError as exc:
        raise HTTPException(
            status_code=400,
            detail=str(exc),
        ) from exc

    # Reuse the Phase 5 ingest pipeline.
    # Phase 11 event publishing happens there.
    ingest = ReadingIngest(
        device_repository=device_repository,
        reading_repository=ReadingRepository(
            db
        ),
        adapter_selector=SensorAdapterSelector(),
        event_bus=event_bus,
    )

    return ingest.record(
        device_id,
        reading,
    )
