"""Update check seam: updater.check against a JSON manifest (the non-GitHub update source)."""
import json
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from updater import check  # noqa: E402


@pytest.mark.parametrize("current, newest, available", [
    ("1.5.0-rc.1", "1.5.0", True),        # a release candidate's tester is offered the release
    ("1.5.0-rc.1", "1.5.0-rc.2", True),
    ("1.5.0", "1.5.0-rc.2", False),       # never back to a candidate
    ("1.4.0", "1.5.0", True),
    ("1.5.0", "1.5.0", False),
])
def test_newer_release_is_offered(tmp_path, current, newest, available):
    manifest = tmp_path / "latest.json"
    manifest.write_text(json.dumps({"version": newest}))

    got = check(manifest.as_uri(), current, "windows", "test")

    assert (got["error"], got["available"]) == ("", available)
