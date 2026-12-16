"""Subtitle stream probing through ffprobe."""

import json
import logging
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List


logger = logging.getLogger(__name__)
# Nem todo contêiner marca as disposições de acessibilidade; por isso também lemos rótulos comuns do título.
_SDH_TITLE_RE = re.compile(
    r"\b(?:sdh|hoh|cc|deaf)\b"
    r"|\bclosed[-_\s]+captions?\b"
    r"|\bhearing[-_\s]+impaired\b"
    r"|\bhard[-_\s]+of[-_\s]+hearing\b",
    re.IGNORECASE,
)

TEXT_CODECS = {
    "ass",
    "ssa",
    "subrip",
    "srt",
    "webvtt",
    "mov_text",
    "text",
    "microdvd",
    "sami",
    "realtext",
    "jacosub",
    "mpl2",
    "vplayer",
    "pjs",
}
IMAGE_CODECS = {"hdmv_pgs_subtitle", "dvd_subtitle"}


@dataclass
class Track:
    index: int
    codec: str
    language: str
    title: str
    forced: bool
    sdh: bool
    default: bool
    is_text: bool
    raw: Dict[str, Any]


def _disposition_flag(disposition: Dict[str, Any], name: str) -> bool:
    # O ffprobe normalmente emite 0/1; wrappers também podem fornecer booleanos ou strings.
    value = disposition.get(name, False)
    return value is True or value == 1 or str(value).lower() in {"true", "yes"}


def probe_tracks(video: Path) -> List[Track]:
    """Read subtitle streams and their metadata from a media file.
    
    Args:
        video: Path to the media file to probe.
    
    Returns:
        List of Track objects. Returns an empty list if ffprobe is not available
        or fails to read the file, with errors logged.
    
    Raises:
        No exceptions are raised; errors are logged and an empty list is returned.
    """
    command = [
        "ffprobe",
        "-v",
        "error",
        "-select_streams",
        "s",
        "-show_entries",
        "stream=index,codec_name,disposition:stream_tags=language,title",
        "-of",
        "json",
        str(video),
    ]
    try:
        result = subprocess.run(command, capture_output=True, text=True, check=False)
        if result.returncode != 0:
            logger.error("ffprobe falhou para %s: %s", video, (result.stderr or "").strip())
            return []
        payload = json.loads(result.stdout or "{}")
    except (OSError, json.JSONDecodeError) as exc:
        logger.error("Não foi possível sondar %s com ffprobe: %s", video, exc)
        return []

    tracks = []
    for stream in payload.get("streams", []):
        tags = stream.get("tags") or {}
        disposition = stream.get("disposition") or {}
        codec = str(stream.get("codec_name") or "unknown").lower()
        title = str(tags.get("title") or "")
        # Os marcadores do título complementam as disposições forced/SDH do ffprobe.
        title_forced = re.search(r"\bforced\b", title, re.IGNORECASE)
        title_sdh = _SDH_TITLE_RE.search(title)
        tracks.append(
            Track(
                index=int(stream.get("index", 0)),
                codec=codec,
                language=str(tags.get("language") or "und"),
                title=title,
                forced=_disposition_flag(disposition, "forced") or bool(title_forced),
                sdh=(
                    _disposition_flag(disposition, "hearing_impaired")
                    or _disposition_flag(disposition, "captions")
                    or bool(title_sdh)
                ),
                default=_disposition_flag(disposition, "default"),
                # Só codecs bitmap conhecidos são imagem; codecs desconhecidos continuam tratados como texto.
                is_text=codec in TEXT_CODECS or codec not in IMAGE_CODECS,
                raw=stream,
            )
        )
    return tracks
