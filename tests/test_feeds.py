"""Tests for RSS 1.0/2.0 and Atom 1.0 parsing, date parsing, offline and HTTP fetching."""

from __future__ import annotations

from datetime import timezone
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
import threading

import pytest

from feed_opml_curate.feeds import (
    clean_html_text,
    load_feeds,
    parse_datetime,
    parse_feed_xml,
    probe_feed_source,
)
from feed_opml_curate.models import OPMLFeed

RSS_20_XML = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:dc="http://purl.org/dc/elements/1.1/">
  <channel>
    <title>Systems Weekly</title>
    <link>https://systems.example.com</link>
    <item>
      <title>SQLite WAL Internals Explained</title>
      <link>https://systems.example.com/sqlite-wal</link>
      <pubDate>Tue, 15 Dec 2026 10:00:00 +0000</pubDate>
      <dc:creator>Ada Lovelace</dc:creator>
      <category>databases</category>
      <category>sqlite</category>
      <description><![CDATA[
        <p>Deep dive into <b>write-ahead logging</b> &amp; checkpoints.</p>
        <script>alert(1)</script>
      ]]></description>
    </item>
  </channel>
</rss>
"""

ATOM_10_XML = """<?xml version="1.0" encoding="utf-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <title>Kernel Notes</title>
  <entry>
    <id>urn:uuid:1234</id>
    <title>Linux io_uring Buffer Rings</title>
    <link rel="self" href="https://kernel.example.org/self"/>
    <link rel="alternate" href="https://kernel.example.org/io-uring"/>
    <published>2026-12-15T08:30:00Z</published>
    <author><name>Grace Hopper</name></author>
    <category term="linux"/>
    <summary type="html">&lt;div&gt;Zero-copy ring buffers in modern kernels.&lt;/div&gt;</summary>
  </entry>
</feed>
"""

RSS_10_RDF_XML = """<?xml version="1.0" encoding="utf-8"?>
<rdf:RDF
  xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#"
  xmlns="http://purl.org/rss/1.0/"
  xmlns:dc="http://purl.org/dc/elements/1.1/">
  <channel rdf:about="https://rdf.example.net">
    <title>RDF Wire</title>
    <link>https://rdf.example.net</link>
  </channel>
  <item rdf:about="https://rdf.example.net/post-1">
    <title>Deterministic Builds in Python</title>
    <link>https://rdf.example.net/post-1</link>
    <dc:date>2026-12-14T18:00:00+00:00</dc:date>
    <description>Reproducible wheels with pure stdlib tooling.</description>
  </item>
</rdf:RDF>
"""


def test_parse_rss_20_strips_html_and_scripts() -> None:
    feed_title, items = parse_feed_xml(
        RSS_20_XML, feed_url="https://systems.example.com/rss", category="Systems"
    )
    assert feed_title == "Systems Weekly"
    assert len(items) == 1
    item = items[0]
    assert item.title == "SQLite WAL Internals Explained"
    assert item.author == "Ada Lovelace"
    assert item.tags == ["databases", "sqlite"]
    assert "write-ahead logging & checkpoints." in item.summary
    assert "alert(1)" not in item.summary
    assert item.published is not None
    assert item.published.tzinfo == timezone.utc


def test_parse_atom_10_prefers_alternate_link() -> None:
    feed_title, items = parse_feed_xml(ATOM_10_XML, feed_url="https://kernel.example.org/atom.xml")
    assert feed_title == "Kernel Notes"
    assert len(items) == 1
    assert items[0].link == "https://kernel.example.org/io-uring"
    assert items[0].author == "Grace Hopper"
    assert items[0].tags == ["linux"]
    assert items[0].summary == "Zero-copy ring buffers in modern kernels."


def test_parse_rss_10_rdf_items() -> None:
    feed_title, items = parse_feed_xml(RSS_10_RDF_XML)
    assert feed_title == "RDF Wire"
    assert len(items) == 1
    assert items[0].title == "Deterministic Builds in Python"
    assert items[0].published is not None


def test_parse_feed_xml_rejects_invalid_and_unsupported() -> None:
    with pytest.raises(ValueError, match="empty"):
        parse_feed_xml("   ")
    with pytest.raises(ValueError, match="Malformed feed XML"):
        parse_feed_xml("<rss><channel><item></rss>")
    with pytest.raises(ValueError, match="Unsupported feed root element"):
        parse_feed_xml("<html><body>not a feed</body></html>")


def test_parse_datetime_variants_and_clean_html_truncation() -> None:
    assert parse_datetime("2026-12-15T12:00:00Z") is not None
    assert parse_datetime("Tue, 15 Dec 2026 12:00:00 -0500") is not None
    assert parse_datetime("2026-12-15") is not None
    assert parse_datetime("not a date") is None

    long_html = "<p>" + ("word " * 100) + "</p>"
    summary = clean_html_text(long_html, max_chars=50)
    assert len(summary) <= 50
    assert summary.endswith("...")


def test_load_feeds_offline_files_and_errors(tmp_path: Path) -> None:
    rss_file = tmp_path / "systems.xml"
    rss_file.write_text(RSS_20_XML, encoding="utf-8")

    feeds = [
        OPMLFeed(title="Systems", xml_url=rss_file.as_uri(), category="Engineering"),
        OPMLFeed(
            title="Missing", xml_url=str(tmp_path / "does-not-exist.xml"), category="Engineering"
        ),
    ]
    items, errors = load_feeds(feeds, max_workers=2)
    assert len(items) == 1
    assert items[0].category == "Engineering"
    assert len(errors) == 1
    assert "does-not-exist.xml" in errors[0]


def test_http_fetch_and_probe_against_local_server() -> None:
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802
            if self.path == "/feed.xml":
                body = ATOM_10_XML.encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/atom+xml")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            elif self.path == "/bad.xml":
                body = b"<html>broken</html>"
                self.send_response(200)
                self.send_header("Content-Type", "text/html")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            else:
                self.send_response(404)
                self.end_headers()

        def log_message(self, format: str, *args: object) -> None:
            return

    server = HTTPServer(("127.0.0.1", 0), Handler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    try:
        good_url = f"http://127.0.0.1:{port}/feed.xml"
        bad_xml_url = f"http://127.0.0.1:{port}/bad.xml"
        missing_url = f"http://127.0.0.1:{port}/missing.xml"

        good_probe = probe_feed_source(good_url, timeout=5.0)
        assert good_probe.ok is True
        assert good_probe.status_code == 200
        assert good_probe.item_count == 1

        bad_probe = probe_feed_source(bad_xml_url, timeout=5.0)
        assert bad_probe.ok is False
        assert "Unsupported feed root element" in bad_probe.error

        missing_probe = probe_feed_source(missing_url, timeout=5.0)
        assert missing_probe.ok is False
        assert missing_probe.status_code == 404

        items, errors = load_feeds(
            [OPMLFeed(title="Local HTTP", xml_url=good_url, category="Kernel")]
        )
        assert len(items) == 1
        assert errors == []
    finally:
        server.shutdown()
        server.server_close()
