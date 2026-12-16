"""Subtitle stream extraction and OCR orchestration."""

import logging
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import List

from .naming import normalize_track_lang, output_filename
from .ocr import VobSubConverterNotFoundError, find_vobsub_converter, pgs_to_srt, vobsub_to_srt
from .progress import mkvextract_progress, run_with_progress
from .probe import Track
from .selector import Decision, SelectionConfig


logger = logging.getLogger(__name__)


@dataclass
class ExtractResult:
    track: Track
    output: Path
    ok: bool
    message: str


def _raw_extension(codec: str) -> str:
    codec = codec.lower()
    if codec == "hdmv_pgs_subtitle":
        return ".sup"
    if codec == "dvd_subtitle":
        return ".idx"
    if codec in {"ass", "ssa"}:
        return ".ass"
    if codec == "webvtt":
        return ".vtt"
    return ".srt"


def _extract_raw(video: Path, track: Track, dest: Path) -> None:
    """Extract one raw subtitle stream, preferring mkvextract for MKV files.
    
    Args:
        video: Path to the media file.
        track: Track information with index to extract.
        dest: Destination path for the extracted subtitle file.
    
    Raises:
        RuntimeError: If extraction fails and no data is written to dest.
    """
    video = Path(video)
    dest = Path(dest)
    if video.suffix.lower() == ".mkv" and shutil.which("mkvextract"):
        result = run_with_progress(
            ["mkvextract", "--gui-mode", str(video), "tracks", "{}:{}".format(track.index, str(dest))],
            "Extração da faixa idx={}".format(track.index),
            logger,
            progress_parser=mkvextract_progress,
        )
        if result.returncode == 0 and dest.is_file():
            logger.info("Extração da faixa idx=%s: 100%% concluída", track.index)
            return
        # Se o mkvextract falhar, ainda tentamos extrair a faixa com FFmpeg.
        logger.warning("mkvextract falhou para faixa %s de %s; tentando ffmpeg", track.index, video)
        dest.unlink(missing_ok=True)

    duration = _video_duration(video)
    ffmpeg_progress = _ffmpeg_progress_parser(duration)
    result = run_with_progress(
        [
            "ffmpeg", "-y", "-v", "error", "-nostats", "-progress", "pipe:1", "-i", str(video),
            "-map", "0:{}".format(track.index), "-c:s", "copy", str(dest),
        ],
        "Extração FFmpeg da faixa idx={} (tempo do vídeo)".format(track.index),
        logger,
        progress_parser=ffmpeg_progress,
    )
    if result.returncode != 0 or not dest.is_file():
        raise RuntimeError("ffmpeg falhou ao extrair faixa {}: {}".format(track.index, (result.stdout or "").strip()))
    logger.info("Extração FFmpeg da faixa idx=%s: 100%% concluída", track.index)


def _video_duration(video: Path):
    """Return the container duration in seconds when ffprobe can read it."""
    if not shutil.which("ffprobe"):
        return None
    try:
        result = subprocess.run(
            [
                "ffprobe", "-v", "error", "-show_entries", "format=duration", "-of",
                "default=noprint_wrappers=1:nokey=1", str(video),
            ],
            capture_output=True,
            text=True,
            check=False,
            timeout=15,
        )
        stdout = (result.stdout or "").strip()
        if not stdout:
            return None
        duration = float(stdout)
        return duration if duration > 0 else None
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return None


def _ffmpeg_progress_parser(duration):
    """Translate FFmpeg's output timestamp into approximate media-time progress."""
    def parse(line):
        if line.startswith("progress=end"):
            return 100.0
        if duration:
            for prefix in ("out_time_us=", "out_time_ms="):
                if line.startswith(prefix):
                    try:
                        elapsed = int(line[len(prefix):]) / 1_000_000
                    except ValueError:
                        return None
                    return min(99.0, max(0.0, elapsed * 100 / duration))
        return None

    return parse


def process_video(
    video: Path,
    decisions: List[Decision],
    cfg: SelectionConfig,
    overwrite: bool,
    video_number: int = 1,
    video_total: int = 1,
) -> List[ExtractResult]:
    """Extract each selected track; a failure on one track does not stop others.
    
    Args:
        video: Path to the media file.
        decisions: List of track selection decisions.
        cfg: Selection configuration (unused after selection is performed by caller).
        overwrite: Whether to overwrite existing subtitle files.
        video_number: Current video number for progress logging.
        video_total: Total number of videos being processed.
    
    Returns:
        List of ExtractResult objects, one per selected track.
    
    Raises:
        RuntimeError: May raise for individual tracks but processing continues;
            failures are captured in ExtractResult.ok field.
    """
    results = []
    video = Path(video)
    selected = [decision for decision in decisions if decision.selected]
    selected_total = len(selected)
    for track_number, decision in enumerate(selected, start=1):
        track = decision.track
        output_lang = normalize_track_lang(track.language, track.title)
        codec = track.codec.lower()
        final_path = video.parent / output_filename(
            video.stem,
            output_lang,
            sdh=track.sdh,
            forced=track.forced,
        )
        if final_path.exists() and not overwrite:
            results.append(ExtractResult(track, final_path, True, "já existe"))
            continue

        vobsub_idx = video.parent / output_filename(
            video.stem,
            output_lang,
            sdh=track.sdh,
            forced=track.forced,
            ext=".idx",
        )
        vobsub_sub = vobsub_idx.with_suffix(".sub")
        pair_exists = codec == "dvd_subtitle" and vobsub_idx.is_file() and vobsub_sub.is_file()
        converter_available = bool(find_vobsub_converter()) if codec == "dvd_subtitle" else False

        if pair_exists and not converter_available and not overwrite:
            results.append(ExtractResult(track, vobsub_idx, True, "IDX/SUB já existem; conversor OCR indisponível"))
            continue

        # Reuse a previously extracted pair when OCR becomes available on a later run.
        reuse_vobsub_pair = pair_exists and converter_available

        logger.info(
            "[vídeo %d/%d | faixa %d/%d] extraindo idx=%s codec=%s lang=%s title=%s",
            video_number,
            video_total,
            track_number,
            selected_total,
            track.index,
            track.codec,
            output_lang,
            track.title,
        )
        workdir = Path(tempfile.mkdtemp(prefix="subex_"))
        try:
            raw_stem = "track{}".format(track.index)
            if codec == "hdmv_pgs_subtitle":
                # A CLI atual do pgsrip lê o idioma do nome do arquivo SUP.
                raw_stem += "." + output_lang
            raw = workdir / (raw_stem + _raw_extension(track.codec))
            if not reuse_vobsub_pair:
                _extract_raw(video, track, raw)
            if codec == "hdmv_pgs_subtitle":
                # O SRT temporário evita deixar um sidecar antigo se o OCR falhar.
                converted = workdir / "converted.srt"
                pgs_to_srt(raw, converted, lang=output_lang)
                shutil.move(str(converted), str(final_path))
            elif codec == "dvd_subtitle":
                converted = workdir / "converted.srt"
                idx_input = vobsub_idx if reuse_vobsub_pair else raw
                sub_input = vobsub_sub if reuse_vobsub_pair else raw.with_suffix(".sub")
                try:
                    vobsub_to_srt(idx_input, sub_input, converted, lang=output_lang)
                except VobSubConverterNotFoundError:
                    if not raw.is_file() or not raw.with_suffix(".sub").is_file():
                        raise RuntimeError("a extração VobSub não gerou o par IDX/SUB completo")
                    # Preserve o par original como sidecar para uso direto ou conversão futura.
                    shutil.move(str(raw), str(vobsub_idx))
                    shutil.move(str(raw.with_suffix(".sub")), str(vobsub_sub))
                    results.append(
                        ExtractResult(track, vobsub_idx, True, "OCR indisponível; arquivos IDX/SUB extraídos")
                    )
                    continue
                shutil.move(str(converted), str(final_path))
            else:
                shutil.move(str(raw), str(final_path))
            results.append(ExtractResult(track, final_path, True, "extraída"))
        except (RuntimeError, OSError, ValueError, subprocess.CalledProcessError) as exc:
            logger.error("Erro ao extrair faixa %s de %s: %s", track.index, video, exc)
            results.append(ExtractResult(track, final_path, False, str(exc)))
        finally:
            # Os arquivos SUP/IDX/SUB são temporários; o vídeo de origem não é alterado.
            shutil.rmtree(str(workdir), ignore_errors=True)
    return results
