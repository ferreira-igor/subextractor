"""OCR adapters for bitmap subtitle formats."""

import logging
import shutil
import subprocess
from functools import lru_cache
from pathlib import Path
from typing import Optional

from .naming import normalize_lang
from .progress import run_with_progress


logger = logging.getLogger(__name__)

_TESS_LANG = {
    "pt": "por", "pt-BR": "por", "pt-PT": "por", "en": "eng", "es": "spa",
    "fr": "fra", "de": "deu", "it": "ita", "ja": "jpn", "ko": "kor",
    "zh": "chi_sim", "zh-CN": "chi_sim", "zh-TW": "chi_tra", "ru": "rus",
    "ar": "ara", "nl": "nld", "pl": "pol", "tr": "tur", "sv": "swe",
    "da": "dan", "no": "nor", "fi": "fin", "el": "ell", "he": "heb",
    "cs": "ces", "ro": "ron", "hu": "hun", "uk": "ukr", "id": "ind",
    "ms": "msa", "th": "tha", "vi": "vie", "hi": "hin",
}


class VobSubConverterNotFoundError(RuntimeError):
    """Raised when neither supported VobSub-to-SRT executable is available."""


def find_vobsub_converter() -> Optional[str]:
    """Return the supported VobSub converter executable, if installed."""
    return shutil.which("VobSub2SRT") or shutil.which("vobsub2srt")


@lru_cache(maxsize=4)
def _vobsub_supports_explicit_output(binary: str) -> bool:
    """Detect converter variants that accept an explicit --output path."""
    try:
        result = subprocess.run(
            [binary, "--help"], capture_output=True, text=True, check=False, timeout=10
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    help_text = (result.stdout or "") + (result.stderr or "")
    return "--output" in help_text


@lru_cache(maxsize=4)
def _pgsrip_uses_subcommands(binary: str) -> bool:
    """Distinguish the current `pgsrip rip` CLI from its older `-o` CLI."""
    try:
        result = subprocess.run(
            [binary, "--help"], capture_output=True, text=True, check=False, timeout=10
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    help_text = (result.stdout or "") + (result.stderr or "")
    return "Commands:" in help_text and "rip" in help_text


def _tesseract_language(lang: Optional[str]) -> str:
    normalized = normalize_lang(lang)
    code = _TESS_LANG.get(normalized)
    if code is None:
        logger.warning("Sem idioma Tesseract para %s; usando eng", normalized)
        return "eng"
    return code


def _validate_srt(out: Path, returncode: int, stderr: str, tool: str) -> None:
    if returncode != 0:
        raise RuntimeError("{} falhou (código {}): {}".format(tool, returncode, stderr.strip()))
    if not out.is_file() or out.stat().st_size == 0:
        raise RuntimeError("{} não gerou um SRT válido em {}".format(tool, out))


def pgs_to_srt(sup: Path, out: Path, lang: Optional[str] = None) -> None:
    """Convert a PGS SUP file to SRT using pgsrip's automatic language packs."""
    binary = shutil.which("pgsrip")
    if not binary:
        raise RuntimeError("pgsrip não encontrado no PATH")
    if not shutil.which("tesseract"):
        raise RuntimeError("tesseract não encontrado no PATH")
    out = Path(out)
    sup = Path(sup)
    if _pgsrip_uses_subcommands(binary):
        # A CLI atual infere o idioma do nome do SUP e grava o SRT ao lado dele.
        generated = sup.with_suffix(".srt")
        command = [binary, "rip", "--all", "--format", "srt", "--force"]
        normalized_lang = normalize_lang(lang)
        if normalized_lang != "und":
            command.extend(["--language", normalized_lang])
        command.append(str(sup))
        result = run_with_progress(command, "OCR PGS", logger, capture_output=False)
        _validate_srt(generated, result.returncode, result.stderr or "", "pgsrip")
        if generated != out:
            shutil.move(str(generated), str(out))
    else:
        # Compatibilidade com versões antigas, que recebem o destino com -o.
        result = run_with_progress(
            [binary, "-o", str(out), str(sup)], "OCR PGS", logger, capture_output=False
        )
        _validate_srt(out, result.returncode, result.stderr or "", "pgsrip")


def vobsub_to_srt(idx: Path, sub: Path, out: Path, lang: Optional[str] = None) -> None:
    """Convert a VobSub pair to SRT with the requested Tesseract language."""
    binary = find_vobsub_converter()
    if not binary:
        raise VobSubConverterNotFoundError("VobSub2SRT/vobsub2srt não encontrado no PATH")
    idx = Path(idx)
    sub = Path(sub)
    out = Path(out)
    # --tesseract-lang escolhe o idioma do OCR; as duas variantes recebem formatos de entrada diferentes.
    command = [binary, "--tesseract-lang", _tesseract_language(lang)]
    if _vobsub_supports_explicit_output(binary):
        generated = out
        command.extend(["--output", str(out), str(idx)])
    else:
        # O VobSub2SRT compilado deste projeto recebe o nome-base sem extensão e grava <base>.srt.
        generated = idx.with_suffix(".srt")
        command.append(str(idx.with_suffix("")))
    result = run_with_progress(
        command,
        "OCR VobSub",
        logger,
        capture_output=False,
    )
    _validate_srt(generated, result.returncode, result.stderr or result.stdout or "", "VobSub2SRT")
    if generated != out:
        shutil.move(str(generated), str(out))
    # Este helper só remove o par após validar o SRT; process_video limpa a pasta temporária ao final.
    idx.unlink(missing_ok=True)
    sub.unlink(missing_ok=True)
