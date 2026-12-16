"""Language normalization and output filename construction."""

import re
from typing import Optional


# A tabela inclui os códigos ISO 639-2/B (por exemplo, "por") e 639-2/T.
# Mantê-la local evita uma dependência externa apenas para normalizar metadados.
_ISO_639_2_TO_1 = {
    "aar": "aa", "abk": "ab", "afr": "af", "aka": "ak",
    "alb": "sq", "amh": "am", "ara": "ar", "arg": "an",
    "arm": "hy", "asm": "as", "ava": "av", "ave": "ae",
    "aym": "ay", "aze": "az", "bak": "ba", "bam": "bm",
    "baq": "eu", "bel": "be", "ben": "bn", "bih": "bh",
    "bis": "bi", "bod": "bo", "bos": "bs", "bre": "br",
    "bul": "bg", "bur": "my", "cat": "ca", "ces": "cs",
    "cha": "ch", "che": "ce", "chi": "zh", "chu": "cu",
    "chv": "cv", "cor": "kw", "cos": "co", "cre": "cr",
    "cym": "cy", "cze": "cs", "dan": "da", "deu": "de",
    "div": "dv", "dut": "nl", "dzo": "dz", "ell": "el",
    "eng": "en", "epo": "eo", "est": "et", "eus": "eu",
    "ewe": "ee", "fao": "fo", "fas": "fa", "fij": "fj",
    "fin": "fi", "fra": "fr", "fre": "fr", "fry": "fy",
    "ful": "ff", "geo": "ka", "ger": "de", "gla": "gd",
    "gle": "ga", "glg": "gl", "glv": "gv", "gre": "el",
    "grn": "gn", "guj": "gu", "hat": "ht", "hau": "ha",
    "heb": "he", "her": "hz", "hin": "hi", "hmo": "ho",
    "hrv": "hr", "hun": "hu", "hye": "hy", "ibo": "ig",
    "ice": "is", "ido": "io", "iii": "ii", "iku": "iu",
    "ile": "ie", "ina": "ia", "ind": "id", "ipk": "ik",
    "isl": "is", "ita": "it", "jav": "jv", "jpn": "ja",
    "kal": "kl", "kan": "kn", "kas": "ks", "kat": "ka",
    "kau": "kr", "kaz": "kk", "khm": "km", "kik": "ki",
    "kin": "rw", "kir": "ky", "kom": "kv", "kon": "kg",
    "kor": "ko", "kua": "kj", "kur": "ku", "lao": "lo",
    "lat": "la", "lav": "lv", "lim": "li", "lin": "ln",
    "lit": "lt", "ltz": "lb", "lub": "lu", "lug": "lg",
    "mac": "mk", "mah": "mh", "mal": "ml", "mao": "mi",
    "mar": "mr", "may": "ms", "mkd": "mk", "mlg": "mg",
    "mlt": "mt", "mon": "mn", "mri": "mi", "msa": "ms",
    "mya": "my", "nau": "na", "nav": "nv", "nbl": "nr",
    "nde": "nd", "ndo": "ng", "nep": "ne", "nld": "nl",
    "nno": "nn", "nob": "nb", "nor": "no", "nya": "ny",
    "oci": "oc", "oji": "oj", "ori": "or", "orm": "om",
    "oss": "os", "pan": "pa", "per": "fa", "pli": "pi",
    "pol": "pl", "por": "pt", "pus": "ps", "que": "qu",
    "roh": "rm", "ron": "ro", "rum": "ro", "run": "rn",
    "rus": "ru", "sag": "sg", "san": "sa", "sin": "si",
    "slk": "sk", "slo": "sk", "slv": "sl", "sme": "se",
    "smo": "sm", "sna": "sn", "snd": "sd", "som": "so",
    "sot": "st", "spa": "es", "sqi": "sq", "srd": "sc",
    "srp": "sr", "ssw": "ss", "sun": "su", "swa": "sw",
    "swe": "sv", "tah": "ty", "tam": "ta", "tat": "tt",
    "tel": "te", "tgk": "tg", "tgl": "tl", "tha": "th",
    "tib": "bo", "tir": "ti", "ton": "to", "tsn": "tn",
    "tso": "ts", "tuk": "tk", "tur": "tr", "twi": "tw",
    "uig": "ug", "ukr": "uk", "urd": "ur", "uzb": "uz",
    "ven": "ve", "vie": "vi", "vol": "vo", "wel": "cy",
    "wln": "wa", "wol": "wo", "xho": "xh", "yid": "yi",
    "yor": "yo", "zha": "za", "zho": "zh", "zul": "zu",
}
_UNKNOWN = {"", "und", "zxx", "mis", "mul"}
_UNSAFE_FILENAME = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
# Títulos de releases podem indicar a região quando o contêiner só informa "por" ou "chi".
# Essas pistas só são usadas para tags genéricas; uma região BCP 47 explícita prevalece.
_PT_BR_TITLE_RE = re.compile(
    r"\b(?:brazil|brazilian|brasil|brasileir[oa])\b|"
    r"\[\s*br\s*\]|\(\s*br\s*\)|(?<![a-z0-9])pt[-_]br(?![a-z0-9])",
    re.IGNORECASE,
)
_PT_PT_TITLE_RE = re.compile(
    r"\b(?:portugal|european|iberian|europeu|europeia)\b|"
    r"(?<![a-z0-9])pt[-_]pt(?![a-z0-9])",
    re.IGNORECASE,
)
_ZH_SIMPLIFIED_TITLE_RE = re.compile(r"(?<![a-z])simplified(?![a-z])|简体", re.IGNORECASE)
_ZH_TRADITIONAL_TITLE_RE = re.compile(r"(?<![a-z])traditional(?![a-z])|繁體|繁体", re.IGNORECASE)
_ZH_TW_TITLE_RE = re.compile(r"\b(?:taiwan|hong\s+kong|macau|macao)\b", re.IGNORECASE)
_ZH_CN_TITLE_RE = re.compile(r"\b(?:mainland|china|singapore|malaysia)\b", re.IGNORECASE)


def normalize_lang(tag: Optional[str]) -> str:
    """Normalize a BCP 47 or ISO 639-2 language tag for grouping/output."""
    if tag is None:
        return "und"
    value = str(tag).strip().replace("_", "-")
    if value.lower() in _UNKNOWN:
        return "und"
    parts = [part for part in value.split("-") if part]
    if not parts or parts[0].lower() in _UNKNOWN:
        return "und"

        # Converte os aliases de três letras antes de aplicar as regras regionais.
    base = parts[0].lower()
    base = _ISO_639_2_TO_1.get(base, base)
    # Só português e chinês mantêm distinções regionais nos nomes de saída.
    if base in {"pt", "zh"}:
        script = next((p.title() for p in parts[1:] if len(p) == 4 and p.isalpha()), None)
        region = next((p.upper() for p in parts[1:] if (len(p) == 2 and p.isalpha()) or (len(p) == 3 and p.isdigit())), None)
        if base == "pt":
            return "pt-" + region if region else "pt"
        if script == "Hans":
            return "zh-CN"
        if script == "Hant":
            return "zh-TW"
        if region in {"CN", "SG", "MY"}:
            return "zh-CN"
        if region in {"TW", "HK", "MO"}:
            return "zh-TW"
        return "zh"
    return base


def is_unknown_lang(tag: Optional[str]) -> bool:
    return normalize_lang(tag) == "und"


def normalize_track_lang(tag: Optional[str], title: Optional[str]) -> str:
    """Use title hints for region/script only when the language tag is generic."""
    normalized = normalize_lang(tag)
    title = str(title or "")

    if normalized == "pt":
        is_brazilian = bool(_PT_BR_TITLE_RE.search(title))
        is_portuguese = bool(_PT_PT_TITLE_RE.search(title))
        # Se o título indicar as duas regiões, a pista é ambígua e o idioma fica genérico.
        if is_brazilian != is_portuguese:
            return "pt-BR" if is_brazilian else "pt-PT"
        return "pt"

    if normalized == "zh":
        is_simplified = bool(_ZH_SIMPLIFIED_TITLE_RE.search(title))
        is_traditional = bool(_ZH_TRADITIONAL_TITLE_RE.search(title))
        # O nome do sistema de escrita prevalece sobre a região, pois é uma indicação mais direta.
        if is_simplified != is_traditional:
            return "zh-CN" if is_simplified else "zh-TW"
        if is_simplified or is_traditional:
            return "zh"
        if _ZH_TW_TITLE_RE.search(title):
            return "zh-TW"
        if _ZH_CN_TITLE_RE.search(title):
            return "zh-CN"
    return normalized


def output_filename(
    video_basename: str,
    lang_tag: Optional[str],
    sdh: bool = False,
    forced: bool = False,
    ext: str = ".srt",
) -> str:
    """Build a safe sidecar name without exposing an internal stream index."""
    # Substitui caracteres reservados e de controle para manter o sidecar junto ao vídeo.
    basename = _UNSAFE_FILENAME.sub("_", str(video_basename)).strip(" .") or "video"
    lang = _UNSAFE_FILENAME.sub("_", normalize_lang(lang_tag))
    suffix = ".sdh" if sdh else ""
    suffix += ".forced" if forced else ""
    extension = str(ext)
    if not extension.startswith("."):
        extension = "." + extension
    extension = _UNSAFE_FILENAME.sub("_", extension)
    return "{}{}{}{}".format(basename, "." + lang, suffix, extension)
