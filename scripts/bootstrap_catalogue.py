"""Import the reviewed official v1 archive using the release image."""

import argparse
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import httpx
from app.db import engine

from scripts.inspect_dataset import LIMIT
from scripts.seed_database import seed

URL = "https://d2ufls9ug2ki79.cloudfront.net/uploaded/1797832421911-twiggy_genie_v1.zip"
DIGEST = "c05d33d4d9099778d618b759b38c6c995690047e83b50cb12ba56ad35ce5c68f"


def download(path):
    size = 0
    with httpx.stream("GET", URL, timeout=30, follow_redirects=False) as response:
        response.raise_for_status()
        with path.open("wb") as target:
            for chunk in response.iter_bytes():
                size += len(chunk)
                if size > LIMIT:
                    raise ValueError("Official archive exceeds size limit")
                target.write(chunk)


def bootstrap(bind, archive=None):
    with TemporaryDirectory() as tmp:
        path = archive or Path(tmp) / "twiggy.zip"
        if archive is None:
            download(path)
        if (
            path.stat().st_size > LIMIT
            or hashlib.sha256(path.read_bytes()).hexdigest() != DIGEST
        ):
            raise ValueError("Official archive checksum mismatch")
        return seed(bind, path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--archive", type=Path)
    source.add_argument("--download-official", action="store_true")
    args = parser.parse_args()
    if engine is None:
        parser.error("Configure DATABASE_URL")
    print(json.dumps(bootstrap(engine, args.archive)))


if __name__ == "__main__":
    main()
