"""Every test runs against a small sample library, never the real one.

QUIZ_LIBRARY points at tests/fixtures/library (a logo, no quizzes), so the tests
pass whatever is in library/, including when it has been deleted. Tests that need
quizzes make them in a temporary folder.
"""

import os
from pathlib import Path

FIXTURE_LIBRARY = Path(__file__).resolve().parent / "fixtures" / "library"


def pytest_configure(config):
    os.environ["QUIZ_LIBRARY"] = str(FIXTURE_LIBRARY)
