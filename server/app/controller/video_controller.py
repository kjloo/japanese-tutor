from collections.abc import Iterator
from contextlib import ExitStack
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import Response

from app.form.frequency.process_settings import ProcessSettings
from app.gateway.storage.mining_storage_gateway import MiningStorageGateway
from app.module.file_module import get_mining_storage
from app.serde.json_response import CustomJSONResponse
from app.service import video_service

video_routes = APIRouter(prefix="/api/video", tags=["video"])


def _video_stream_scope() -> Iterator[ExitStack]:
    with ExitStack() as stack:
        yield stack


@video_routes.get("/stream/{source}")
def serve_video(
    source: str,
    request: Request,
    storage: Annotated[MiningStorageGateway, Depends(get_mining_storage)],
    stream_scope: Annotated[ExitStack, Depends(_video_stream_scope, scope="request")],
) -> Response:
    """
    Serve a video file using the generate method from video_service.
    """
    try:
        return video_service.generate(
            source,
            request.headers.get("range"),
            stream_scope=stream_scope,
            storage=storage,
        )
    except FileNotFoundError:
        raise HTTPException(404, "Video file not found")


@video_routes.post("/subtitles/{source}")
def get_subtitles(
    source: str,
    storage: Annotated[MiningStorageGateway, Depends(get_mining_storage)],
    payload: dict | None = None,
) -> Response:
    """
    Serve subtitles for a video file using the generate method from video_service.
    Handle errors gracefully.
    """
    if not payload:
        raise HTTPException(400, "Invalid request: JSON body is required")

    process_settings = ProcessSettings.from_json(payload)

    # Generate subtitles using the video_service
    subtitles = video_service.generate_subtitles(
        source, process_settings, storage=storage
    )
    return CustomJSONResponse(
        content={
            "content": {
                word: entry.to_dict(storage.audio_label)
                for word, entry in subtitles["content"].items()
            },
            "subtitles": subtitles["subtitles"],
        }
    )
