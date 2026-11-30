from fastapi import Depends

from app.db.mongo import get_db
from app.repositories.mongo_device_repository import MongoDeviceRepository
from app.repositories.protocols import DeviceRepository
from app.services.device_service import DeviceService


def get_repository() -> DeviceRepository:
    return MongoDeviceRepository(get_db())


def get_device_service(
    repository: DeviceRepository = Depends(get_repository),
) -> DeviceService:
    return DeviceService(repository)
