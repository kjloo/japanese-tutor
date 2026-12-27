from io import BytesIO
from struct import unpack_from
from typing import BinaryIO

import av

MAX_UPLOAD_BYTES = 5 * 1024 * 1024
MAX_INPUT_SIDE = 8192
MAX_INPUT_PIXELS = 32_000_000
MAX_STORED_SIDE = 512
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


def _image_format(data: bytes) -> str:
    if data.startswith(PNG_SIGNATURE):
        return "png_pipe"
    if data.startswith(b"\xff\xd8\xff"):
        return "jpeg_pipe"
    if data.startswith((b"GIF87a", b"GIF89a")):
        return "gif"
    if data.startswith(b"RIFF") and data[8:12] == b"WEBP":
        return "webp_pipe"
    raise ValueError("Upload a valid PNG, JPEG, WebP, or GIF image.")


def _validate_size(width: int, height: int) -> None:
    if width < 1 or height < 1:
        raise ValueError("Could not read the image dimensions.")
    if max(width, height) > MAX_INPUT_SIDE or width * height > MAX_INPUT_PIXELS:
        raise ValueError("Image input must fit within 8192 × 8192 and 32 megapixels.")


def prepare_avatar(source: BinaryIO) -> bytes:
    data = source.read(MAX_UPLOAD_BYTES + 1)
    if len(data) > MAX_UPLOAD_BYTES:
        raise ValueError("Upload an image no larger than 5 MiB.")
    image_format = _image_format(data)
    if image_format == "png_pipe" and len(data) >= 24 and data[12:16] == b"IHDR":
        _validate_size(*unpack_from(">II", data, 16))
    elif image_format == "gif" and len(data) >= 10:
        _validate_size(*unpack_from("<HH", data, 6))

    try:
        with av.open(
            BytesIO(data),
            format=image_format,
            options={
                "max_pixels": str(MAX_INPUT_PIXELS),
                "err_detect": "explode",
                "threads": "1",
            },
        ) as image:
            stream = image.streams.video[0]
            _validate_size(stream.width, stream.height)
            stream.codec_context.options = {
                "max_pixels": str(MAX_INPUT_PIXELS),
                "err_detect": "explode",
            }
            stream.codec_context.thread_count = 1
            frame = next(image.decode(stream))
            _validate_size(frame.width, frame.height)
            scale = min(1, MAX_STORED_SIDE / max(frame.width, frame.height))
            width, height = (
                max(1, round(side * scale)) for side in (frame.width, frame.height)
            )
            frame = frame.reformat(width=width, height=height, format="rgba")

        encoder = av.CodecContext.create("png", "w")
        encoder.width = width
        encoder.height = height
        encoder.pix_fmt = "rgba"
        frame.pts = None
        result = b"".join(
            bytes(packet) for packet in encoder.encode(frame) + encoder.encode(None)
        )
    except (av.FFmpegError, IndexError, StopIteration) as exc:
        raise ValueError(
            "Could not read the image. Upload a valid PNG, JPEG, WebP, or GIF."
        ) from exc

    if not result.startswith(PNG_SIGNATURE) or result[16:24] != (
        width.to_bytes(4, "big") + height.to_bytes(4, "big")
    ):
        raise ValueError("Could not save the image within 512 × 512 pixels.")
    return result
