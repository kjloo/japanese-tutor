import os
import sys

from dotenv import load_dotenv


def main() -> None:
    env_file, *command = sys.argv[1:]
    load_dotenv(env_file, override=False)
    host = os.environ.setdefault("MONGO_HOST", "127.0.0.1")
    port = os.environ.setdefault("MONGO_PORT", "27017")
    os.environ.setdefault("MONGO_USER", "")
    os.environ.setdefault("MONGO_PASSWORD", "")

    if command == ["--probe"]:
        command = [
            "mongosh",
            "--quiet",
            "--host",
            host,
            "--port",
            port,
            "--eval",
            "db.adminCommand({ping: 1})",
        ]

    try:
        os.execvp(command[0], command)
    except OSError as exc:
        raise SystemExit(str(exc)) from exc


if __name__ == "__main__":
    main()
