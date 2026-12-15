"""End-to-end CLI tests covering exit codes, flags, and output formats."""

from __future__ import annotations

import json
from pathlib import Path

from feed_opml_curate.cli import main

FEED_A_XML = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0">
  <channel>
    <title>Alpha Tech</title>
    <item>
      <title>Building Reliable SQLite Sync Engines</title>
      <link>https://alpha.example.com/sqlite-sync</link>
      <pubDate>Tue, 15 Dec 2026 09:00:00 +0000</pubDate>
      <description>Practical patterns for local-first storage.</description>
    </item>
  </channel>
</rss>
"""

FEED_B_XML = """<?xml version="1.0" encoding="utf-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <title>Beta Mirror</title>
  <entry>
    <id>beta-1</id>
    <title>Reliable SQLite Sync Engines: Building Guide</title>
    <link rel="alternate" href="https://beta.example.org/sqlite-sync-guide"/>
    <published>2026-12-15T08:00:00Z</published>
    <summary>Cross-posted overview of local-first SQLite sync.</summary>
  </entry>
  <entry>
    <id>beta-2</id>
    <title>Writing Zero-Dependency Python CLIs</title>
    <link rel="alternate" href="https://beta.example.org/zero-dep-cli"/>
    <published>2026-12-15T10:00:00Z</published>
    <summary>Why stdlib argparse and dataclasses keep CLI tools fast.</summary>
  </entry>
</feed>
"""


def _write_offline_workspace(tmp_path: Path) -> tuple[Path, Path, Path]:
    feed_a = tmp_path / "alpha.xml"
    feed_b = tmp_path / "beta.xml"
    feed_a.write_text(FEED_A_XML, encoding="utf-8")
    feed_b.write_text(FEED_B_XML, encoding="utf-8")

    opml_path = tmp_path / "subs.opml"
    opml_path.write_text(
        f"""<?xml version="1.0" encoding="UTF-8"?>
<opml version="2.0">
  <head><title>Offline Subs</title></head>
  <body>
    <outline text="Engineering" title="Engineering">
      <outline type="rss" text="Alpha Tech" xmlUrl="{feed_a.as_uri()}"/>
      <outline type="atom" text="Beta Mirror" xmlUrl="{feed_b.as_uri()}"/>
      <outline type="rss" text="Alpha Duplicate" xmlUrl="{feed_a.as_uri()}"/>
    </outline>
  </body>
</opml>
""",
        encoding="utf-8",
    )
    return opml_path, feed_a, feed_b


def test_cli_audit_json_strict_and_export_clean(tmp_path: Path, capsys: object) -> None:
    opml_path, _, _ = _write_offline_workspace(tmp_path)
    clean_out = tmp_path / "clean.opml"

    rc = main(
        [
            "audit",
            str(opml_path),
            "--check-urls",
            "--format",
            "json",
            "--export-clean",
            str(clean_out),
        ]
    )
    captured = capsys.readouterr()  # type: ignore[attr-defined]
    assert rc == 0
    report = json.loads(captured.out)
    assert report["ok"] is True
    assert report["total_feeds"] == 3
    assert report["unique_feeds"] == 2
    assert len(report["probe_results"]) == 2
    assert clean_out.exists()

    # --strict returns 1 because there is a duplicate warning in the original OPML
    rc_strict = main(["audit", str(opml_path), "--strict"])
    assert rc_strict == 1

    # Auditing the exported clean OPML passes even in --strict mode
    rc_clean = main(["audit", str(clean_out), "--strict"])
    assert rc_clean == 0


def test_cli_groups_text_and_json(tmp_path: Path, capsys: object) -> None:
    opml_path, _, _ = _write_offline_workspace(tmp_path)

    assert main(["groups", str(opml_path)]) == 0
    text_out = capsys.readouterr().out  # type: ignore[attr-defined]
    assert "Engineering (3)" in text_out

    assert main(["groups", str(opml_path), "--format", "json"]) == 0
    json_out = json.loads(capsys.readouterr().out)  # type: ignore[attr-defined]
    assert "Engineering" in json_out
    assert len(json_out["Engineering"]) == 3


def test_cli_compile_markdown_html_and_json(tmp_path: Path, capsys: object) -> None:
    opml_path, _, _ = _write_offline_workspace(tmp_path)
    html_out = tmp_path / "digest.html"

    rc_md = main(
        [
            "compile",
            "--opml",
            str(opml_path),
            "--keyword",
            "sqlite=3.0",
            "--similarity",
            "0.55",
            "--show-scores",
            "--title",
            "Daily Engineering Briefing",
        ]
    )
    md = capsys.readouterr().out  # type: ignore[attr-defined]
    assert rc_md == 0
    assert "# Daily Engineering Briefing" in md
    assert "Also covered by:" in md

    rc_html = main(
        [
            "compile",
            "--opml",
            str(opml_path),
            "--format",
            "html",
            "--flat",
            "--output",
            str(html_out),
        ]
    )
    assert rc_html == 0
    html_text = html_out.read_text(encoding="utf-8")
    assert "<!DOCTYPE html>" in html_text
    assert "Writing Zero-Dependency Python CLIs" in html_text

    rc_json = main(["compile", "--opml", str(opml_path), "--format", "json"])
    assert rc_json == 0
    payload = json.loads(capsys.readouterr().out)  # type: ignore[attr-defined]
    assert payload["total_fetched"] == 4  # 3 feeds in OPML (alpha appears twice) -> 1+2+1
    assert payload["total_collapsed"] >= 1


def test_cli_error_exit_codes(tmp_path: Path, capsys: object) -> None:
    # Missing both --opml and --feed -> exit 2
    assert main(["compile"]) == 2

    # Invalid --keyword syntax -> exit 1
    _, feed_a, _ = _write_offline_workspace(tmp_path)
    assert main(["compile", "--feed", str(feed_a), "--keyword", "broken_without_equals"]) == 1

    # Nonexistent feed only -> exit 1
    assert main(["compile", "--feed", str(tmp_path / "nope.xml")]) == 1
    captured = capsys.readouterr()  # type: ignore[attr-defined]
    assert "nope.xml" in captured.out
