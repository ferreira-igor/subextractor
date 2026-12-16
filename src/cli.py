"""SubExtractor command-line interface."""

import argparse
import logging
import shutil
from pathlib import Path
from typing import List, Optional, Sequence

from .extractor import process_video
from .logging_setup import setup_logging
from .naming import normalize_track_lang
from .ocr import find_vobsub_converter
from .probe import probe_tracks
from .scanner import collect_videos
from .selector import SelectionConfig, select_tracks


logger = logging.getLogger(__name__)

DESCRIPTION = """SubExtractor localiza arquivos de vídeo, consulta suas faixas de legenda e escolhe
no máximo uma faixa por idioma normalizado. A seleção prioriza faixas não-SDH,
não-forçadas, marcadas como padrão e de texto antes das imagens; em empate,
prefere títulos sem Commentary, Signs, Songs, Lyrics, Music ou Karaoke.
As faixas selecionadas são extraídas ao lado do vídeo; PGS e VobSub passam por
OCR para gerar SRT. Português e chinês preservam as distinções regionais úteis
nos nomes, usando também indicações do título quando a tag do idioma é genérica.
Outros idiomas são agrupados pelo código de idioma base."""

EPILOG = """Exemplos:
  python subextractor.py /media/filme.mkv
  python subextractor.py /media/filmes --langs pt,pt-BR,en --dry-run y
  python subextractor.py /media/filmes --overwrite y --include-sdh n --include-forced y

Opções booleanas recebem y (sim) ou n (não). Se omitidas, usam o valor padrão
mostrado na ajuda de cada opção.

Dependências externas opcionais, conforme as faixas presentes: ffprobe, ffmpeg,
mkvextract, pgsrip, tesseract (com os language packs necessários) e VobSub2SRT.
Sem VobSub2SRT/vobsub2srt, faixas VobSub são salvas como pares .idx/.sub, sem OCR.
"""


def _parse_yes_no(value: str) -> bool:
    """Parse one explicit y/n value for a boolean CLI option."""
    normalized = value.strip().lower()
    if normalized == "y":
        return True
    if normalized == "n":
        return False
    raise argparse.ArgumentTypeError("use 'y' para sim ou 'n' para não")


def _add_yes_no_argument(parser, name: str, default: bool, help_text: str) -> None:
    parser.add_argument(
        name,
        type=_parse_yes_no,
        metavar="{y,n}",
        default=default,
        help="{} (padrão: {})".format(help_text, "y" if default else "n"),
    )


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=DESCRIPTION,
        epilog=EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("path", type=Path, help="arquivo de vídeo ou pasta para varrer")

    selection = parser.add_argument_group("Seleção de faixas")
    selection.add_argument("--langs", metavar="LISTA", help="idiomas permitidos, separados por vírgula")
    _add_yes_no_argument(selection, "--include-forced", True, "incluir faixas forced")
    _add_yes_no_argument(selection, "--include-sdh", True, "incluir faixas SDH/HOH")
    _add_yes_no_argument(selection, "--ignore-vobsub", False, "ignorar faixas VobSub")
    _add_yes_no_argument(selection, "--ignore-commentary", False, "ignorar títulos com Commentary")
    _add_yes_no_argument(
        selection,
        "--ignore-signs-songs",
        False,
        "ignorar títulos com Signs, Songs, Lyrics, Music ou Karaoke",
    )
    selection.add_argument("--unknown-lang", choices=("skip", "extract"), default="skip")

    execution = parser.add_argument_group("Execução")
    _add_yes_no_argument(execution, "--overwrite", False, "substituir arquivos de legenda existentes")
    _add_yes_no_argument(execution, "--dry-run", False, "mostrar decisões sem extrair")

    parser.add_argument(
        "--log-level", choices=("DEBUG", "INFO", "WARNING", "ERROR"), default="INFO"
    )
    return parser


def _preflight_dependencies() -> None:
    candidates = ["ffprobe", "ffmpeg", "mkvextract", "pgsrip", "tesseract"]
    missing = []
    for binary in candidates:
        if not shutil.which(binary):
            missing.append(binary)
    if missing:
        logger.warning("Binários externos ausentes no PATH: %s", ", ".join(missing))
    if not find_vobsub_converter():
        logger.warning(
            "VobSub2SRT/vobsub2srt ausente; faixas VobSub serão salvas como .idx/.sub sem OCR."
        )


def _parse_langs(value: Optional[str]):
    if value is None:
        return None
    return [lang.strip() for lang in value.split(",") if lang.strip()]


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = _parser()
    args = parser.parse_args(argv)
    setup_logging(args.log_level)
    if not args.path.exists():
        logger.error("Caminho não existe: %s. Consulte --help para ver o uso.", args.path)
        return 1

    # No modo de inspeção, omitimos avisos de dependências; o ffprobe ainda lê as faixas.
    if not args.dry_run:
        _preflight_dependencies()
    videos = collect_videos(args.path)
    if not args.dry_run:
        logger.info("Encontrados %d vídeo(s) para processar.", len(videos))
    cfg = SelectionConfig(
        wanted_langs=_parse_langs(args.langs),
        include_forced=args.include_forced,
        include_sdh=args.include_sdh,
        ignore_vobsub=args.ignore_vobsub,
        unknown_lang=args.unknown_lang,
        ignore_commentary=args.ignore_commentary,
        ignore_signs_songs=args.ignore_signs_songs,
    )
    failed = False
    completed_tracks = 0
    failed_tracks = 0
    for video_number, video in enumerate(videos, start=1):
        if not args.dry_run:
            logger.info("[vídeo %d/%d] sondando %s", video_number, len(videos), video)
        tracks = probe_tracks(video)
        if args.dry_run and not tracks:
            logger.info("%s: nenhuma faixa de legenda encontrada", video)
        decisions = select_tracks(tracks, cfg)
        for decision in decisions:
            track = decision.track
            logger.info(
                "video=%s faixa idx=%s codec=%s lang=%s lang_tag=%s title=%s forced=%s sdh=%s default=%s texto=%s selecionada=%s motivo=%s",
                video,
                track.index,
                track.codec,
                normalize_track_lang(track.language, track.title),
                track.language,
                track.title,
                track.forced,
                track.sdh,
                track.default,
                track.is_text,
                decision.selected,
                decision.reason,
            )
        if args.dry_run:
            # A inspeção termina aqui, antes de process_video poder criar arquivos sidecar.
            continue
        results = process_video(
            video,
            decisions,
            cfg,
            args.overwrite,
            video_number=video_number,
            video_total=len(videos),
        )
        completed_tracks += len(results)
        failed_tracks += sum(not result.ok for result in results)
        for result in results:
            if result.ok:
                logger.info("%s: %s", result.message, result.output)
            else:
                failed = True
    if not args.dry_run:
        logger.info(
            "Processamento concluído: vídeos=%d faixas=%d falhas=%d",
            len(videos),
            completed_tracks,
            failed_tracks,
        )
    return 2 if failed else 0
