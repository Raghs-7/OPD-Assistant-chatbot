"""Immutable sources for the separately provisioned multilingual CPU model."""

import os
from hashlib import file_digest
from pathlib import Path

MODEL_DIR = Path(os.getenv("SPEECH_MODEL_DIR", "/models/base"))
REVISION = "ebe41f70d5b6dfa9166e2c581c45c9c0cfc57b66"
HASHES = {
    "config.json": "56a6d8110d311f19c8f0471e562832c7527f146b567275bfca59fcf7c184da9a",
    "model.bin": "d01c3014881c9c6f3133c182f3d2887eb6ca1c789a7538c5c007196857a0a6a9",
    "tokenizer.json": "fb7b63191e9bb045082c79fd742a3106a12c99513ab30df4a0d47fa6cb6fd0ab",
    "vocabulary.txt": "34ce3fe1c5041027b3f8d42912270993f986dbc4bb34cf27f951e34a1e453913",
}


def verified(path: Path, checksum: str) -> bool:
    if not path.is_file():
        return False
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest() == checksum


HINDI_DIR = Path(os.getenv("SPEECH_HINDI_DIR", "/models/hi"))
HINDI_NAME = "vosk-model-small-hi-0.22"
HINDI_SHA256 = "7c50a10866889f0ac21d912c20537a055a597ed09fc1d3e5bcd798f9f0017e48"
HINDI_FILES = {
    "README": "9ffae7d857a7671a0a53b9f6f432e7c312459fde02ca1f139d808fffc3d2644a",
    "am/final.mdl": "c5d7ea51a074bc64430137a74fc8a0a06097df485a3d356cf37d2d78ef6bd712",
    "conf/mfcc.conf": "31dab8bb1dea9b33e039988ac079dfe5d50ebaa4a94826b9f9adc8fe84b147c6",
    "conf/model.conf": "d8d91d310a9659fed2d89f8ea4996af6163a43c3ab008cd278e4264120551712",
    "graph/Gr.fst": "9b219e22fc7d3033ba1b175757a700d8f02139d75d7f57cc12bc318d53038ccf",
    "graph/HCLr.fst": "4f36aad2566853473603abc66fac3985eff0860229c465540b348c22fcbbb4f5",
    "graph/disambig_tid.int": "3f87fd5a92742b3827d2da31dae0874c4077e9f0011e507423b6f876d743e37b",
    "graph/phones/word_boundary.int": "b8f981d84d8765fb15003ac54ec0f9599efa65a00d6d4d60086e5969ad45ff01",
    "ivector/final.dubm": "e495541a7e99e78a42cd098adfd94a72b6118a8c0d3c5ea8fe17436b578c55d4",
    "ivector/final.ie": "89d91ca6e99e7e4f067b3ef8ac1faa9ba73276c225d927aaa296492a03a639b7",
    "ivector/final.mat": "3009aea21b59ad36f86c89d68dd152264aa3a784260dbdace823d991f3ff71b4",
    "ivector/global_cmvn.stats": "a056b7592116d4a5e5fc6f872f8398190878bb6690bf486827fa79dabaf33f97",
    "ivector/online_cmvn.conf": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
    "ivector/splice.conf": "9f0c5f7c82d18eaf25d8bce470efa9f7741f88411fe428774bc0a9bb69a24756",
}


def hindi_verified(directory: Path) -> bool:
    if directory.is_symlink() or not directory.is_dir():
        return False
    # Native decoders can load additional configuration files from this directory.
    for path in directory.rglob("*"):
        if path.is_symlink() or (
            not path.is_dir() and str(path.relative_to(directory)) not in HINDI_FILES
        ):
            return False
    return all(verified(directory / name, digest) for name, digest in HINDI_FILES.items())
