import os
import sys
from unittest.mock import Mock

import pytest

from app.module.config import native_mongo


@pytest.mark.parametrize("source", ["dotenv", "environment"])
def test_blank_endpoint_uses_loopback_defaults(monkeypatch, tmp_path, source):
    monkeypatch.setattr(os, "environ", os.environ.copy())
    monkeypatch.delenv("MONGO_HOST", raising=False)
    monkeypatch.delenv("MONGO_PORT", raising=False)
    env_file = tmp_path / ".env"
    if source == "dotenv":
        env_file.write_text("MONGO_HOST=\nMONGO_PORT=\n")
    else:
        env_file.write_text("MONGO_HOST=db\nMONGO_PORT=27018\n")
        monkeypatch.setenv("MONGO_HOST", "")
        monkeypatch.setenv("MONGO_PORT", "")
    monkeypatch.setattr(sys, "argv", ["native_mongo.py", str(env_file), "--probe"])
    execvp = Mock()
    monkeypatch.setattr(os, "execvp", execvp)

    native_mongo.main()

    assert (os.environ["MONGO_HOST"], os.environ["MONGO_PORT"]) == (
        "127.0.0.1",
        "27017",
    )
    assert execvp.call_args.args[1][2:6] == ["--host", "127.0.0.1", "--port", "27017"]
