from typing import Annotated

from fastapi import APIRouter, Depends

from app.gateway.storage.mining_storage_gateway import MiningStorageGateway
from app.module.file_module import get_mining_storage
from app.service import io_service

io_routes = APIRouter(prefix="/api/io", tags=["io"])


@io_routes.get("/inputs")
def get_inputs(
    storage: Annotated[MiningStorageGateway, Depends(get_mining_storage)],
) -> dict:
    return {"inputs": io_service.get_inputs(storage=storage)}
