from io import BytesIO
from struct import unpack

import pytest

from app.service.speech.avatar import MAX_UPLOAD_BYTES, prepare_avatar


@pytest.mark.parametrize(
    ("size", "expected"),
    [
        ((200, 100), (200, 100)),
        ((512, 512), (512, 512)),
        ((1200, 800), (512, 341)),
        ((20, 1500), (7, 512)),
    ],
)
def test_prepare_avatar_caps_stored_dimensions_proportionally(png, size, expected):
    result = prepare_avatar(BytesIO(png(*size)))
    assert result.startswith(b"\x89PNG\r\n\x1a\n")
    assert unpack(">II", result[16:24]) == expected


def test_prepare_avatar_rejects_invalid_and_unsafe_uploads(png):
    with pytest.raises(ValueError, match="PNG, JPEG, WebP, or GIF"):
        prepare_avatar(BytesIO(b"<svg></svg>"))
    with pytest.raises(ValueError, match="5 MiB"):
        prepare_avatar(BytesIO(b"x" * (MAX_UPLOAD_BYTES + 1)))
    with pytest.raises(ValueError, match="8192"):
        prepare_avatar(BytesIO(png(9000, 8, pixels=False)))
    with pytest.raises(ValueError, match="32 megapixels"):
        prepare_avatar(BytesIO(png(8000, 8000, pixels=False)))
    with pytest.raises(ValueError, match="Could not read the image"):
        prepare_avatar(BytesIO(png(100, 100, pixels=False)))
