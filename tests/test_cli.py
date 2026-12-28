import pytest

from ai_accountant.cli import parse_args


def test_timeout_default_is_none():
    args = parse_args([])
    assert args.timeout is None


def test_timeout_accepts_positive_seconds():
    args = parse_args(["--timeout", "60.5"])
    assert args.timeout == 60.5


def test_no_timeout_flag():
    args = parse_args(["--no-timeout"])
    assert args.no_timeout is True
    assert args.timeout is None


def test_timeout_and_no_timeout_are_mutually_exclusive():
    with pytest.raises(SystemExit):
        parse_args(["--timeout", "60", "--no-timeout"])


@pytest.mark.parametrize("value", ["0", "-1", "abc"])
def test_timeout_rejects_invalid_values(value):
    with pytest.raises(SystemExit):
        parse_args(["--timeout", value])
