"""Subtitle track filtering and one-per-language selection."""

import re
from dataclasses import dataclass
from typing import List, Optional, Sequence

from .naming import normalize_lang, normalize_track_lang
from .probe import Track


_COMMENTARY_TITLE_RE = re.compile(r"\bcommentary\b", re.IGNORECASE)
# São faixas complementares, não necessariamente inúteis: mantenha uma se for a única opção.
_SIGNS_SONGS_TITLE_RE = re.compile(r"\b(?:signs?|songs?|lyrics?|music|karaoke)\b", re.IGNORECASE)


@dataclass
class SelectionConfig:
    wanted_langs: Optional[Sequence[str]] = None
    include_forced: bool = True
    include_sdh: bool = True
    ignore_vobsub: bool = False
    unknown_lang: str = "skip"
    ignore_commentary: bool = False
    ignore_signs_songs: bool = False


@dataclass
class Decision:
    track: Track
    selected: bool
    reason: str


def _priority(track: Track):
    supplemental_title = bool(
        _COMMENTARY_TITLE_RE.search(track.title or "")
        or _SIGNS_SONGS_TITLE_RE.search(track.title or "")
    )
    # False vem primeiro. O título só desempata após SDH, forced, default e formato do codec.
    return (track.sdh, track.forced, not track.default, not track.is_text, supplemental_title, track.index)


def select_tracks(tracks: Sequence[Track], cfg: SelectionConfig) -> List[Decision]:
    """Return a decision for every stream, selecting one eligible stream per language."""
    wanted = None
    if cfg.wanted_langs is not None:
        wanted = {normalize_lang(lang) for lang in cfg.wanted_langs}

    decisions = {}
    eligible = {}
    for track in tracks:
        lang = normalize_track_lang(track.language, track.title)
        reason = ""
        # As flags de ignorar são filtros rígidos; a preferência por título em _priority não remove faixas.
        if cfg.ignore_vobsub and track.codec.lower() == "dvd_subtitle":
            reason = "vobsub ignorado"
        elif cfg.ignore_commentary and _COMMENTARY_TITLE_RE.search(track.title or ""):
            reason = "comentário ignorado"
        elif cfg.ignore_signs_songs and _SIGNS_SONGS_TITLE_RE.search(track.title or ""):
            reason = "faixa de sinais/músicas ignorada"
        elif track.forced and not cfg.include_forced:
            reason = "forced excluída"
        elif track.sdh and not cfg.include_sdh:
            reason = "SDH excluída"
        elif lang == "und" and cfg.unknown_lang == "skip":
            reason = "idioma desconhecido ignorado"
        elif wanted is not None and lang not in wanted:
            reason = "idioma fora da lista"
        if reason:
            decisions[track.index] = Decision(track, False, reason)
        else:
            eligible.setdefault(lang, []).append(track)

    for lang, candidates in eligible.items():
        winner = min(candidates, key=_priority)
        for track in candidates:
            if track is winner:
                decisions[track.index] = Decision(track, True, "selecionada")
            else:
                decisions[track.index] = Decision(track, False, "duplicata; venceu faixa {}".format(winner.index))

    return sorted(decisions.values(), key=lambda decision: decision.track.index)
