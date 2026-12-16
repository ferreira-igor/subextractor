from src.probe import Track
from src.selector import SelectionConfig, select_tracks


def track(index, language, codec="subrip", *, sdh=False, forced=False, default=False):
    return Track(index, codec, language, "", forced, sdh, default, codec not in {"hdmv_pgs_subtitle", "dvd_subtitle"}, {})


def selected(decisions):
    return {decision.track.index for decision in decisions if decision.selected}


def test_regional_groups_and_language_aliases():
    decisions = select_tracks(
        [track(0, "pt"), track(1, "pt-BR"), track(2, "en"), track(3, "en-US")],
        SelectionConfig(),
    )
    assert selected(decisions) == {0, 1, 2}
    assert all(decision.reason for decision in decisions)


def test_chinese_script_groups():
    decisions = select_tracks(
        [track(0, "zh-Hans"), track(1, "zh-CN"), track(2, "zh-Hant"), track(3, "zh"), track(4, "zh-TW")],
        SelectionConfig(),
    )
    assert selected(decisions) == {0, 2, 3}


def test_priority_order_non_sdh_forced_default_text_index():
    candidates = [
        track(8, "en", "hdmv_pgs_subtitle", default=True),
        track(7, "en", default=True, sdh=True),
        track(6, "en", forced=True, default=True),
        track(5, "en", default=False),
        track(4, "en", default=True),
        track(3, "en", default=True),
    ]
    assert selected(select_tracks(candidates, SelectionConfig())) == {3}


def test_filters_and_unknown_language_behavior():
    tracks = [
        track(0, "en"),
        track(1, "fr"),
        track(2, "en", forced=True),
        track(3, "en", sdh=True),
        track(4, "en", "dvd_subtitle"),
        track(5, "und"),
    ]
    decisions = select_tracks(
        tracks,
        SelectionConfig(wanted_langs=["en"], include_forced=False, include_sdh=False, ignore_vobsub=True),
    )
    assert selected(decisions) == {0}
    assert all(decision.reason for decision in decisions)
    unknown = select_tracks([track(5, "und")], SelectionConfig(unknown_lang="extract"))
    assert selected(unknown) == {5}
