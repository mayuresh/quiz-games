"""The example quiz in examples/ is what new users copy, so it must always be valid."""

from pathlib import Path

import pytest

from content.validate import all_warnings, validate_file

EXAMPLES = sorted((Path(__file__).resolve().parents[2] / "examples").glob("*.json"))


def test_there_is_an_example():
    assert EXAMPLES


@pytest.mark.parametrize("path", EXAMPLES, ids=lambda p: p.name)
def test_example_quiz_is_valid_without_warnings(path):
    import json

    assert validate_file(path) == []
    assert all_warnings(json.loads(path.read_text(encoding="utf-8"))) == []
