from src.naming import is_unknown_lang, normalize_lang, output_filename


def test_language_normalization():
    cases = {
        "pt": "pt",
        "pt-PT": "pt-PT",
        "pt-BR": "pt-BR",
        "por": "pt",
        "en-US": "en",
        "en-GB": "en",
        "eng": "en",
        "es-419": "es",
        "es-MX": "es",
        "zh-Hans": "zh-CN",
        "zh-Hant": "zh-TW",
        "zh-HK": "zh-TW",
        "zh-SG": "zh-CN",
        "fr-CA": "fr",
        "en_US": "en",
    }
    for source, expected in cases.items():
        assert normalize_lang(source) == expected
    for source in (None, "", "und", "zxx", "mis", "mul"):
        assert normalize_lang(source) == "und"
        assert is_unknown_lang(source)


def test_output_filename_flags_and_sanitization():
    assert output_filename("Movie", "pt-BR") == "Movie.pt-BR.srt"
    assert output_filename("Movie", "en", sdh=True) == "Movie.en.sdh.srt"
    assert output_filename("Movie", "en", forced=True) == "Movie.en.forced.srt"
    assert output_filename("Movie", "en", sdh=True, forced=True) == "Movie.en.sdh.forced.srt"
    assert output_filename("Bad/Name", "en") == "Bad_Name.en.srt"
