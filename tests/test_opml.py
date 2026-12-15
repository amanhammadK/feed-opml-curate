"""Tests for OPML 1.0/2.0 parsing, validation, canonicalization, auditing, and export."""

from __future__ import annotations

from pathlib import Path

import pytest

from feed_opml_curate.models import FeedProbeResult
from feed_opml_curate.opml import audit_opml, canonicalize_url, parse_opml, write_opml

SAMPLE_OPML_20 = """<?xml version="1.0" encoding="UTF-8"?>
<opml version="2.0">
  <head>
    <title>Engineering Reading List</title>
    <ownerName>Aman Hammad</ownerName>
  </head>
  <body>
    <outline text="Engineering" title="Engineering">
      <outline text="Systems" title="Systems">
        <outline type="rss" text="LWN" title="LWN" xmlUrl="https://lwn.net/Headlines/rss" htmlUrl="https://lwn.net"/>
        <outline type="rss" text="LWN Dup" title="LWN Dup" xmlUrl="http://LWN.NET:80/Headlines/rss/?utm_source=feed&amp;ref=share"/>
      </outline>
      <outline type="atom" text="Lobsters" title="Lobsters" xmlUrl="https://lobste.rs/rss"/>
    </outline>
    <outline type="rss" text="Plain HTTP Blog" xmlUrl="http://example.org/feed.xml"/>
  </body>
</opml>
"""

SAMPLE_OPML_10 = """<?xml version="1.0"?>
<opml version="1.0">
  <head><title>Legacy OPML</title></head>
  <body>
    <outline
      text="Python Insider"
      xmlUrl="https://blog.python.org/feeds/posts/default"
      category="/Python/Core"/>
  </body>
</opml>
"""


def test_parse_opml_20_nested_categories_and_metadata() -> None:
    doc = parse_opml(SAMPLE_OPML_20, is_xml_text=True)
    assert doc.version == "2.0"
    assert doc.title == "Engineering Reading List"
    assert doc.owner_name == "Aman Hammad"
    assert len(doc.feeds) == 4
    assert doc.feeds[0].category == "Engineering / Systems"
    assert doc.feeds[2].category == "Engineering"
    assert doc.feeds[3].category == "Uncategorized"


def test_parse_opml_10_inline_category() -> None:
    doc = parse_opml(SAMPLE_OPML_10, is_xml_text=True)
    assert doc.version == "1.0"
    assert len(doc.feeds) == 1
    assert doc.feeds[0].category == "Python / Core"


def test_parse_opml_rejects_malformed_and_wrong_root() -> None:
    with pytest.raises(ValueError, match="Malformed OPML XML"):
        parse_opml("<opml><body><outline>", is_xml_text=True)

    with pytest.raises(ValueError, match="Expected <opml>"):
        parse_opml("<rss><channel/></rss>", is_xml_text=True)


def test_canonicalize_url_strips_tracking_and_normalizes_scheme_host() -> None:
    a = canonicalize_url("https://Example.COM:443/feed/?utm_source=x&b=2&a=1", ignore_scheme=True)
    b = canonicalize_url("http://example.com:80/feed?a=1&b=2&fbclid=abc", ignore_scheme=True)
    assert a == b == "//example.com/feed?a=1&b=2"


def test_audit_detects_duplicates_http_warning_and_ungrouped_info() -> None:
    doc = parse_opml(SAMPLE_OPML_20, is_xml_text=True)
    report = audit_opml(doc, source="sample.opml")

    assert report.ok is True
    assert report.total_feeds == 4
    assert report.unique_feeds == 3
    assert len(report.duplicate_groups) == 1
    codes = {issue.code for issue in report.issues}
    assert "DUPLICATE_URL" in codes
    assert "INSECURE_SCHEME" in codes
    assert "UNGROUPED_FEED" in codes


def test_audit_detects_structural_and_invalid_url_errors() -> None:
    broken_opml = """<?xml version="1.0"?>
    <opml>
      <body>
        <outline text="Broken Leaf Without URL"/>
        <outline text="Bad URL" xmlUrl="not-a-valid-url"/>
      </body>
    </opml>
    """
    doc = parse_opml(broken_opml, is_xml_text=True)
    report = audit_opml(doc, source="broken.opml")

    assert report.ok is False
    codes = {issue.code for issue in report.issues}
    assert "MISSING_OPML_VERSION" in codes
    assert "MISSING_HEAD" in codes
    assert "MISSING_XML_URL" in codes
    assert "INVALID_URL" in codes


def test_audit_with_url_probe_flags_broken_feeds() -> None:
    doc = parse_opml(SAMPLE_OPML_20, is_xml_text=True)

    def fake_probe(url: str, timeout: float) -> FeedProbeResult:
        if "example.org" in url:
            return FeedProbeResult(url=url, ok=False, status_code=404, error="HTTP 404: Not Found")
        return FeedProbeResult(url=url, ok=True, status_code=200, item_count=5)

    report = audit_opml(doc, source="sample.opml", check_urls=True, probe_fn=fake_probe)
    assert report.ok is False
    assert len(report.probe_results) == 3
    assert any(
        issue.code == "BROKEN_FEED" and "example.org" in issue.feed_url for issue in report.issues
    )


def test_write_opml_deduplicates_and_roundtrips(tmp_path: Path) -> None:
    doc = parse_opml(SAMPLE_OPML_20, is_xml_text=True)
    clean_xml = write_opml(doc, deduplicate=True)
    out_file = tmp_path / "clean.opml"
    out_file.write_text(clean_xml, encoding="utf-8")

    reparsed = parse_opml(out_file)
    assert reparsed.version == "2.0"
    assert len(reparsed.feeds) == 3
    assert len(audit_opml(reparsed).duplicate_groups) == 0
