import os
from pathlib import Path


def get_output_dir():
    override = os.environ.get("XHS_DOWNLOAD_DIR") or os.environ.get("XHS_OUTPUT_DIR")
    path = Path(override).expanduser() if override else Path.cwd() / "xhs-download"
    path.mkdir(parents=True, exist_ok=True)
    return path


DEFAULT_OUTPUT_DIR = get_output_dir()
