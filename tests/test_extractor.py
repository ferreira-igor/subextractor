from pathlib import Path
from unittest.mock import patch

from src.extractor import process_video
from src.naming import normalize_lang
from src.probe import Track
from src.selector import Decision, SelectionConfig


def make_track(index, codec, language="en"):
    is_text = codec not in {"hdmv_pgs_subtitle", "dvd_subtitle"}
    return Track(index, codec, language, "", False, False, True, is_text, {})


def test_existing_output_is_skipped_without_overwrite(tmp_path):
    video = tmp_path / "movie.mkv"
    video.touch()
    output = tmp_path / "movie.en.srt"
    output.write_text("existing")
    track = make_track(2, "subrip")
    with patch("src.extractor._extract_raw") as extract:
        results = process_video(video, [Decision(track, True, "selecionada")], SelectionConfig(), False)
    extract.assert_not_called()
    assert len(results) == 1 and results[0].ok and results[0].message == "já existe"


def test_text_track_is_extracted(tmp_path):
    video = tmp_path / "movie.mp4"
    video.touch()
    track = make_track(3, "subrip")

    def fake_extract(_video, _track, dest):
        Path(dest).write_text("1\n00:00:01,000 --> 00:00:02,000\nHello\n")

    with patch("src.extractor._extract_raw", side_effect=fake_extract):
        results = process_video(video, [Decision(track, True, "selecionada")], SelectionConfig(), False)
    assert results[0].ok
    assert (tmp_path / "movie.en.srt").read_text().endswith("Hello\n")


def test_pgs_uses_normalized_language(tmp_path):
    video = tmp_path / "movie.mkv"
    video.touch()
    track = make_track(4, "hdmv_pgs_subtitle", "eng")

    def fake_extract(_video, _track, dest):
        Path(dest).write_bytes(b"sup")

    def fake_convert(_sup, out, lang=None):
        Path(out).write_text("converted")

    with patch("src.extractor._extract_raw", side_effect=fake_extract), patch(
        "src.extractor.pgs_to_srt", side_effect=fake_convert
    ) as convert:
        results = process_video(video, [Decision(track, True, "selecionada")], SelectionConfig(), False)
    assert results[0].ok
    convert.assert_called_once()
    assert convert.call_args.kwargs["lang"] == normalize_lang("eng")


def test_vobsub_uses_normalized_language(tmp_path):
    video = tmp_path / "movie.mkv"
    video.touch()
    track = make_track(5, "dvd_subtitle", "por")

    def fake_extract(_video, _track, dest):
        Path(dest).write_bytes(b"idx")
        Path(dest).with_suffix(".sub").write_bytes(b"sub")

    def fake_convert(_idx, _sub, out, lang=None):
        Path(out).write_text("converted")

    with patch("src.extractor._extract_raw", side_effect=fake_extract), patch(
        "src.extractor.vobsub_to_srt", side_effect=fake_convert
    ) as convert:
        results = process_video(video, [Decision(track, True, "selecionada")], SelectionConfig(), False)
    assert results[0].ok
    convert.assert_called_once()
    assert convert.call_args.kwargs["lang"] == normalize_lang("por")


def test_no_selected_tracks_returns_empty(tmp_path):
    video = tmp_path / "movie.mkv"
    video.touch()
    assert process_video(video, [Decision(make_track(0, "subrip"), False, "duplicata")], SelectionConfig(), False) == []
