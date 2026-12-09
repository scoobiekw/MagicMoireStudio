"""Update check seam: updater.check against a JSON manifest (the non-GitHub update source)."""
import json
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import updater  # noqa: E402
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


def _release(tag, prerelease=False, draft=False):
    """A release as GitHub's list endpoint gives it, with a Windows exe and its digest."""
    return {"tag_name": tag, "prerelease": prerelease, "draft": draft, "body": f"notes {tag}",
            "html_url": f"https://github.com/o/r/releases/tag/{tag}",
            "assets": [{"name": "MagicMoireStudio.exe", "digest": "sha256:" + "ab" * 32,
                        "browser_download_url": f"https://example.test/{tag}/MagicMoireStudio.exe"}]}


def _github(monkeypatch, releases):
    """Answer the release list request with these releases (newest first, as GitHub sorts them)."""
    asked = []

    def get(url, user_agent):
        asked.append(url)
        return json.dumps(releases).encode()
    monkeypatch.setattr(updater, "_get", get)
    return asked


def test_github_picks_newest_full_release_of_ours(monkeypatch):
    # MagicLumenSynth's old releases are here too (scoobiekw/MagicLumenSynth now): its releases, prerelease or not, and our own
    # candidates and drafts are never offered; v1.6.0 is.
    asked = _github(monkeypatch, [
        _release("magiclumensynth-v0.2.0", prerelease=True),
        _release("magiclumensynth-v0.1.0"),
        _release("v1.7.0", draft=True),
        _release("v1.6.1-rc.1", prerelease=True),
        _release("v1.6.0"),
        _release("v1.5.0"),
    ])

    got = check("github:o/r", "1.5.0", "windows", "test")

    assert asked[0].startswith("https://api.github.com/repos/o/r/releases?")
    assert (got["error"], got["available"], got["version"]) == ("", True, "1.6.0")
    assert got["notes"] == "notes v1.6.0"
    assert got["url"] == "https://example.test/v1.6.0/MagicMoireStudio.exe"
    assert got["sha256"] == "ab" * 32


def test_github_up_to_date_when_only_other_products_are_newer(monkeypatch):
    _github(monkeypatch, [_release("magiclumensynth-v2.0.0"), _release("v1.6.0")])

    got = check("github:o/r", "1.6.0", "windows", "test")

    assert (got["error"], got["available"], got["version"]) == ("", False, "1.6.0")


def test_github_without_a_release_of_ours_reports_it(monkeypatch):
    _github(monkeypatch, [_release("magiclumensynth-v0.1.0", prerelease=True)])

    got = check("github:o/r", "1.6.0", "windows", "test")

    assert got["available"] is False
    assert "no Magic Moire Studio release" in got["error"]
