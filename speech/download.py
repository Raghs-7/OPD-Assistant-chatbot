"""Run explicitly with a writable model volume. The speech server never downloads."""

from pathlib import Path
from shutil import copyfileobj
from tempfile import NamedTemporaryFile
from urllib.request import urlopen

from app.model import HASHES, MODEL_DIR, REVISION, verified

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


if __name__ == "__main__":
    provision(MODEL_DIR)
