import re
from collections.abc import Iterator

from starlette.responses import Response, StreamingResponse

from app.form.frequency.process_settings import ProcessSettings
from app.gateway.storage.mining_storage_gateway import MiningStorageGateway
from app.model.content.media_asset import MediaAsset
from app.model.content.subtitle_response import SubtitleResponse
from app.module.file_module import get_mining_storage
from app.service import frequency_service, subtitle_service

# Map of file extensions to Content-Type
CONTENT_TYPE_MAP = {
    "mp4": "video/mp4",
    "mkv": "video/x-matroska",
}
VIDEO_CHUNK_SIZE = 1024 * 1024


def _read_video_chunks(video: MediaAsset, start: int, length: int) -> Iterator[bytes]:
    with video.open() as stream:
        if start:
            stream.seek(start)
        while length > 0:
            chunk = stream.read(min(length, VIDEO_CHUNK_SIZE))
            if not chunk:
                break
            length -= len(chunk)
            yield chunk


def generate(
    source: str,
    range_header: str | None,
    *,
    storage: MiningStorageGateway | None = None,
) -> Response:
    """
    Generate video file chunks for streaming with support for seeking.
    """
    if storage is None:
        storage = get_mining_storage()
    video = storage.get_video_by_name(source).video
    file_size = video.size()
    file_extension = video.name.rpartition(".")[2].lower()
    content_type = CONTENT_TYPE_MAP.get(file_extension, "application/octet-stream")

    # Handle HTTP Range Requests
    if range_header:
        range_match = re.match(r"bytes=(\d+)-(\d*)", range_header)
        if not range_match:
            return Response("Invalid Range header", status_code=400)

        start = int(range_match.group(1))
        end = range_match.group(2)
        end = int(end) if end else file_size - 1

        if start >= file_size or end >= file_size or end < start:
            return Response("Requested Range Not Satisfiable", status_code=416)

        length = end - start + 1
        return StreamingResponse(
            _read_video_chunks(video, start, length),
            status_code=206,
            media_type=content_type,
            headers={
                "Content-Range": f"bytes {start}-{end}/{file_size}",
                "Accept-Ranges": "bytes",
                "Content-Length": str(length),
            },
        )

    return StreamingResponse(
        _read_video_chunks(video, 0, file_size),
        media_type=content_type,
        headers={
            "Accept-Ranges": "bytes",
            "Content-Length": str(file_size),
        },
    )


def generate_subtitles(
    source: str,
    process_settings: ProcessSettings,
    *,
    storage: MiningStorageGateway | None = None,
) -> SubtitleResponse:
    """
    Serve subtitles for a video file along with the list of ignored words.
    """
    if storage is None:
        storage = get_mining_storage()
    subtitles = storage.get_video_by_name(source).read_subtitles()
    styled_content = subtitle_service.style_subtitles(subtitles)

    return {
        "content": frequency_service.process_video(process_settings, storage=storage),
        "subtitles": styled_content,
    }
