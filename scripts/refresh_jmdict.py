"""Build the bundled plain-text JMdict from the pinned Yomitan release."""

import argparse
import hashlib
import json
import re
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
SOURCE_SHA = "01688fec760bd08da6927d0710db382a4e93061fcdf8160d5f30ed1b8491550e"
PRIOR_SHA = "2583ad84ffc446122230aace230a8c5979751aaf19b28593ab7853c04a48e4f5"
NOTICE_FILES = (
    "JMDICT_ATTRIBUTION.md",
    "JMDICT_CC_BY_SA_4.0.txt",
    "JMDICT_EDRDG_LICENCE.html",
    "JMDICT_YOMITAN_MIT.txt",
)


def verify_source(path: Path, expected: str) -> None:
    with path.open("rb") as handle:
        checksum = hashlib.file_digest(handle, "sha256").hexdigest()
    if checksum != expected:
        raise ValueError(f"{path}: expected SHA-256 {expected}, got {checksum}")


def load_banks(archive: ZipFile):
    for name in archive.namelist():
        if re.fullmatch(r"term_bank_\d+\.json", name):
            yield json.loads(archive.read(name))


def term_key(row: list) -> tuple:
    return row[6], row[0], row[1] or row[0]


def refresh(source: Path, prior: Path, output: Path) -> None:
    verify_source(source, SOURCE_SHA)
    verify_source(prior, PRIOR_SHA)
    priorities: dict[tuple, int] = {}
    with ZipFile(prior) as archive:
        for bank in load_banks(archive):
            for row in bank:
                key = term_key(row)
                priorities[key] = max(priorities.get(key, row[4]), row[4])

    with ZipFile(source) as archive:
        metadata = json.loads(archive.read("index.json"))
        metadata["isUpdatable"] = False
        metadata.pop("indexUrl", None)
        metadata.pop("downloadUrl", None)
        rows = []
        for bank in load_banks(archive):
            for row in bank:
                glosses = [gloss for gloss in row[5] if isinstance(gloss, str)]
                if glosses:
                    row[4] = priorities.get(term_key(row), 0)
                    row[5] = glosses
                    rows.append(row)
        tags = {
            name: archive.read(name)
            for name in archive.namelist()
            if re.fullmatch(r"tag_bank_\d+\.json", name)
        }

    rows.sort(key=lambda row: -row[4])
    with ZipFile(output, "w") as archive:
        write_json(archive, "index.json", metadata)
        for start in range(0, len(rows), 10_000):
            name = f"term_bank_{start // 10_000 + 1}.json"
            write_json(archive, name, rows[start : start + 10_000])
        for name, data in tags.items():
            write_member(archive, name, data)
        for name in NOTICE_FILES:
            write_member(archive, name, (ROOT / "dictionaries" / name).read_bytes())


def write_json(archive: ZipFile, name: str, data: object) -> None:
    encoded = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    write_member(archive, name, encoded.encode("utf-8"))


def write_member(archive: ZipFile, name: str, data: bytes) -> None:
    archive.writestr(ZipInfo(name), data, ZIP_DEFLATED, compresslevel=9)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="Pinned Yomitan legacy ZIP")
    parser.add_argument("prior", type=Path, help="Pinned former app dictionary ZIP")
    parser.add_argument(
        "--output", type=Path, default=ROOT / "dictionaries/jmdict_english.zip"
    )
    args = parser.parse_args()
    refresh(args.source, args.prior, args.output)
