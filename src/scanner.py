"""Video file discovery."""

from pathlib import Path
from typing import List, Union


VIDEO_EXTS = {
    ".mkv",
    ".mp4",
    ".avi",
    ".mov",
    ".m4v",
    ".webm",
    ".ts",
    ".m2ts",
    ".mpg",
    ".mpeg",
}


def collect_videos(path: Union[str, Path]) -> List[Path]:
    """Return one input file or all supported videos below a directory."""
    path = Path(path)
    if path.is_file():
        return [path]
    if not path.is_dir():
        return []
    # Aceita extensões sem diferenciar maiúsculas; a ordenação abaixo também estabiliza os caminhos.
    videos = [p for p in path.rglob("*") if p.is_file() and p.suffix.lower() in VIDEO_EXTS]
    return sorted(videos, key=lambda p: str(p).lower())
