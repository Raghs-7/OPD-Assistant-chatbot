"""Run explicitly with a writable model volume. The speech server never downloads."""

import argparse
from pathlib import Path
from shutil import copyfileobj
from tempfile import NamedTemporaryFile, TemporaryDirectory
from urllib.request import urlopen
from zipfile import ZipFile

from app.model import (
    HASHES,
    HINDI_DIR,
    HINDI_FILES,
    HINDI_NAME,
    HINDI_SHA256,
    MODEL_DIR,
    REVISION,
    hindi_verified,
    verified,
)

SOURCE = f"https://huggingface.co/Systran/faster-whisper-base/resolve/{REVISION}"


def provision(directory: Path) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    for name, expected in HASHES.items():
        target = directory / name
        if verified(target, expected):
            continue
        with NamedTemporaryFile(dir=directory, delete=False) as output:
            temporary = Path(output.name)
        try:
            print(f"Fetching {name}")
            with urlopen(f"{SOURCE}/{name}", timeout=120) as source, temporary.open("wb") as dest:
                copyfileobj(source, dest)
            if not verified(temporary, expected):
                raise ValueError(f"Unexpected checksum for {name}")
            temporary.chmod(0o644)
            temporary.replace(target)
        finally:
            temporary.unlink(missing_ok=True)
    print(f"Verified model in {directory}")


def provision_hindi(directory: Path) -> None:
    """Install only the pinned files and publish them together, on the same volume."""
    if hindi_verified(directory):
        print(f"Verified Hindi model in {directory}")
        return
    if directory.exists() or directory.is_symlink():
        raise ValueError("Unexpected existing Hindi model directory. Inspect it before replacing.")
    directory.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=directory.parent) as work:
        archive = Path(work) / "hi.zip"
        url = f"https://alphacephei.com/vosk/models/{HINDI_NAME}.zip"
        with urlopen(url, timeout=120) as response, archive.open("wb") as output:
            while chunk := response.read(1024 * 1024):
                if output.tell() + len(chunk) > 48 * 1024 * 1024:
                    raise ValueError("Hindi model exceeds the download limit.")
                output.write(chunk)
        if not verified(archive, HINDI_SHA256):
            raise ValueError("Unexpected Hindi archive checksum.")
        stage = Path(work) / "hi"
        with ZipFile(archive) as files:
            # Output paths always come from our manifest, never from the downloaded archive.
            for name in HINDI_FILES:
                target = stage / name
                target.parent.mkdir(parents=True, exist_ok=True)
                with files.open(f"{HINDI_NAME}/{name}") as source, target.open("xb") as output:
                    copyfileobj(source, output)
                target.chmod(0o644)
        if not hindi_verified(stage):
            raise ValueError("Unexpected Hindi model contents.")
        for path in (stage, *stage.rglob("*")):
            if path.is_dir():
                path.chmod(0o755)
        stage.rename(directory)
    print(f"Verified Hindi model in {directory}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--hindi", action="store_true", help="Install only the optional Hindi model."
    )
    if parser.parse_args().hindi:
        provision_hindi(HINDI_DIR)
    else:
        provision(MODEL_DIR)
