import pytest

from lab.env import LabError, load_api_key, redact


def test_load_api_key_reads_and_trims_value(tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text("# comment\nOTHER=1\nROBOFLOW_API_KEY=  abc123  \n")
    assert load_api_key(env_file) == "abc123"


def test_load_api_key_raises_when_value_is_empty(tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text("ROBOFLOW_API_KEY=\n")
    with pytest.raises(LabError, match="ROBOFLOW_API_KEY is empty"):
        load_api_key(env_file)


def test_load_api_key_raises_when_file_is_missing(tmp_path):
    with pytest.raises(LabError, match="not found"):
        load_api_key(tmp_path / ".env")


def test_redact_replaces_every_copy_of_the_secret():
    text = "url?api_key=abc123 and Bearer abc123"
    assert redact(text, "abc123") == "url?api_key=<redacted> and Bearer <redacted>"


def test_redact_keeps_text_when_secret_is_empty():
    assert redact("abc", "") == "abc"


@pytest.mark.parametrize(
    "text, expected",
    [
        ("512MiB", 536.870912),
        ("1.5GiB", 1610.612736),
        ("900MB", 900.0),
        ("2GB", 2000.0),
    ],
)
def test_parse_size_mb(text, expected):
    from lab.server import parse_size_mb

    assert parse_size_mb(text) == pytest.approx(expected)
