import os

import pytest

from app.gateway.s3.local_s3_gateway import LocalS3Gateway
from app.gateway.s3.s3_object_not_found_error import S3ObjectNotFoundError


def test_local_object_round_trip(tmp_path):
    gateway = LocalS3Gateway(tmp_path / "media")
    key = "profile/mood/reference.wav"
    assert not gateway.object_exists(key)
    with pytest.raises(S3ObjectNotFoundError):
        gateway.get_object(key)
    with pytest.raises(S3ObjectNotFoundError):
        gateway.object_path(key)
    gateway.put_object(key, b"", content_type="audio/wav")
    assert gateway.object_exists(key)
    assert gateway.get_object(key) == b""
    assert gateway.object_path(key) == tmp_path / "media" / key
    gateway.delete_object(key)
    gateway.delete_object(key)
    assert not gateway.object_exists(key)


def test_put_is_atomic_when_replace_fails(tmp_path, monkeypatch):
    gateway = LocalS3Gateway(tmp_path)
    key = "profile/avatar.png"
    gateway.put_object(key, b"old")

    def fail_replace(source, target):
        assert source.parent == target.parent
        assert target.read_bytes() == b"old"
        assert source.read_bytes() == b"new"
        raise OSError("replace failed")

    monkeypatch.setattr(os, "replace", fail_replace)
    with pytest.raises(OSError, match="replace failed"):
        gateway.put_object(key, b"new")
    assert gateway.get_object(key) == b"old"
    assert list((tmp_path / "profile").iterdir()) == [gateway.object_path(key)]


def test_put_replaces_symlink_without_overwriting_its_target(tmp_path):
    gateway = LocalS3Gateway(tmp_path)
    gateway.put_object("original.wav", b"original")
    reference = tmp_path / "reference.wav"
    reference.symlink_to("original.wav")

    gateway.put_object("reference.wav", b"edited")

    assert not reference.is_symlink()
    assert gateway.get_object("reference.wav") == b"edited"
    assert gateway.get_object("original.wav") == b"original"


def test_delete_removes_symlink_without_deleting_its_target(tmp_path):
    gateway = LocalS3Gateway(tmp_path)
    gateway.put_object("original.wav", b"original")
    reference = tmp_path / "reference.wav"
    reference.symlink_to("original.wav")

    gateway.delete_object("reference.wav")

    assert not reference.is_symlink()
    assert gateway.get_object("original.wav") == b"original"


def test_object_keys_cannot_escape_root(tmp_path):
    root = tmp_path / "media"
    root.mkdir()
    (root / "link").symlink_to(tmp_path, target_is_directory=True)
    gateway = LocalS3Gateway(root)
    for key in ("../outside", str(tmp_path / "outside"), "link/outside", ""):
        for operation in (
            gateway.get_object,
            gateway.delete_object,
            gateway.object_exists,
            gateway.object_path,
        ):
            with pytest.raises(ValueError):
                operation(key)
        with pytest.raises(ValueError):
            gateway.put_object(key, b"data")
    assert not (tmp_path / "outside").exists()
