"""Offline and HTTP RSS 1.0/2.0 and Atom 1.0 feed parser."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import html
from html.parser import HTMLParser
from pathlib import Path
import re
from urllib.error import HTTPError, URLError
from urllib.parse import unquote, urlparse
from urllib.request import Request, urlopen
import xml.etree.ElementTree as ET

from feed_opml_curate.models import FeedItem, FeedProbeResult, OPMLFeed

DEFAULT_USER_AGENT = "feed-opml-curate/0.1.0 (+https://github.com/amanhammadK/feed-opml-curate)"
_WHITESPACE_RE = re.compile(r"\s+")


class _HTMLTextExtractor(HTMLParser):
    """Lightweight stdlib HTML-to-plain-text converter."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._parts: list[str] = []
        self._skip_depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        lower = tag.lower()
        if lower in {"script", "style"}:
            self._skip_depth += 1
        elif lower in {"p", "br", "li", "div", "tr", "h1", "h2", "h3", "h4"}:
            self._parts.append(" ")

    def handle_endtag(self, tag: str) -> None:
        lower = tag.lower()
        if lower in {"script", "style"} and self._skip_depth > 0:
            self._skip_depth -= 1
        elif lower in {"p", "li", "div", "tr"}:
            self._parts.append(" ")

    def handle_data(self, data: str) -> None:
        if self._skip_depth == 0:
            self._parts.append(data)

    def get_text(self) -> str:
        return _WHITESPACE_RE.sub(" ", "".join(self._parts)).strip()


def clean_html_text(raw: str, *, max_chars: int = 320) -> str:
    """Strip HTML tags, unescape entities, normalize whitespace, and truncate cleanly."""
    if not raw:
        return ""
    parser = _HTMLTextExtractor()
    parser.feed(raw)
    parser.close()
    text = html.unescape(parser.get_text())
    text = _WHITESPACE_RE.sub(" ", text).strip()
    if max_chars > 0 and len(text) > max_chars:
        cutoff = text[: max_chars - 3].rsplit(" ", 1)[0].strip()
        if not cutoff:
            cutoff = text[: max_chars - 3]
        return cutoff + "..."
    return text


def parse_datetime(raw: str | None) -> datetime | None:
    """Parse RFC 2822 or ISO 8601 date strings into timezone-aware UTC datetimes."""
    if not raw:
        return None
    value = raw.strip()
    if not value:
        return None

    # ISO 8601 path (Atom, RSS 1.0 dc:date)
    iso_candidate = value[:-1] + "+00:00" if value.endswith(("Z", "z")) else value
    try:
        dt = datetime.fromisoformat(iso_candidate)
        if dt.tzinfo is None:
            return dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except ValueError:
        pass

    # RFC 2822 path (RSS 2.0 pubDate)
    try:
        dt = parsedate_to_datetime(value)
        if dt.tzinfo is None:
            return dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except (TypeError, ValueError):
        pass

    # Common date-only or slash formats
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d", "%Y/%m/%d %H:%M:%S", "%Y/%m/%d"):
        try:
            return datetime.strptime(value, fmt).replace(tzinfo=timezone.utc)
        except ValueError:
            continue

    return None


def _local_tag(tag: str) -> str:
    if "}" in tag:
        return tag.rsplit("}", 1)[1].lower()
    return tag.lower()


def _child_text(elem: ET.Element, *local_names: str) -> str:
    targets = {name.lower() for name in local_names}
    for child in elem:
        if _local_tag(child.tag) in targets:
            text = "".join(child.itertext()).strip()
            if text:
                return text
    return ""


def _parse_rss_channel(
    root: ET.Element,
    *,
    feed_url: str,
    category: str,
    fallback_title: str,
) -> tuple[str, list[FeedItem]]:
    channel = None
    for child in root:
        if _local_tag(child.tag) == "channel":
            channel = child
            break

    if channel is None:
        raise ValueError("RSS feed is missing a <channel> element.")

    feed_title = clean_html_text(_child_text(channel, "title"), max_chars=0) or fallback_title

    # RSS 2.0 puts <item> inside <channel>; RSS 1.0 (RDF) puts <item> as sibling under <rdf:RDF>.
    item_elems = [child for child in channel if _local_tag(child.tag) == "item"]
    if not item_elems:
        item_elems = [child for child in root if _local_tag(child.tag) == "item"]

    items: list[FeedItem] = []
    for elem in item_elems:
        title = clean_html_text(_child_text(elem, "title"), max_chars=0)
        link = _child_text(elem, "link")
        if not title and not link:
            continue

        raw_summary = _child_text(elem, "description", "encoded", "summary")
        summary = clean_html_text(raw_summary)
        published = parse_datetime(_child_text(elem, "pubdate", "date", "published", "updated"))
        author = clean_html_text(_child_text(elem, "author", "creator"), max_chars=120)
        guid = _child_text(elem, "guid") or link

        tags: list[str] = []
        for child in elem:
            if _local_tag(child.tag) == "category":
                tag_text = (child.text or "").strip()
                if tag_text and tag_text not in tags:
                    tags.append(tag_text)

        items.append(
            FeedItem(
                title=title or link,
                link=link,
                published=published,
                summary=summary,
                author=author,
                feed_title=feed_title,
                feed_url=feed_url,
                category=category,
                guid=guid,
                tags=tags,
            )
        )

    return feed_title, items


def _extract_atom_link(entry: ET.Element) -> str:
    fallback = ""
    for child in entry:
        if _local_tag(child.tag) != "link":
            continue
        href = (child.attrib.get("href") or "").strip()
        if not href:
            href = (child.text or "").strip()
        if not href:
            continue
        rel = (child.attrib.get("rel") or "alternate").lower()
        if rel == "alternate":
            return href
        if not fallback:
            fallback = href
    return fallback


def _extract_atom_author(entry: ET.Element) -> str:
    for child in entry:
        if _local_tag(child.tag) == "author":
            name = _child_text(child, "name")
            if name:
                return clean_html_text(name, max_chars=120)
            raw = "".join(child.itertext()).strip()
            if raw:
                return clean_html_text(raw, max_chars=120)
    return ""


def _parse_atom_feed(
    root: ET.Element,
    *,
    feed_url: str,
    category: str,
    fallback_title: str,
) -> tuple[str, list[FeedItem]]:
    feed_title = clean_html_text(_child_text(root, "title"), max_chars=0) or fallback_title
    items: list[FeedItem] = []

    for elem in root:
        if _local_tag(elem.tag) != "entry":
            continue
        title = clean_html_text(_child_text(elem, "title"), max_chars=0)
        link = _extract_atom_link(elem)
        if not title and not link:
            continue

        raw_summary = _child_text(elem, "summary", "content")
        summary = clean_html_text(raw_summary)
        published = parse_datetime(_child_text(elem, "published", "updated"))
        author = _extract_atom_author(elem)
        guid = _child_text(elem, "id") or link

        tags: list[str] = []
        for child in elem:
            if _local_tag(child.tag) == "category":
                term = (child.attrib.get("term") or child.attrib.get("label") or "").strip()
                if term and term not in tags:
                    tags.append(term)

        items.append(
            FeedItem(
                title=title or link,
                link=link,
                published=published,
                summary=summary,
                author=author,
                feed_title=feed_title,
                feed_url=feed_url,
                category=category,
                guid=guid,
                tags=tags,
            )
        )

    return feed_title, items


def parse_feed_xml(
    xml_data: bytes | str,
    *,
    feed_url: str = "",
    category: str = "Uncategorized",
    fallback_title: str = "",
) -> tuple[str, list[FeedItem]]:
    """Parse RSS 2.0, RSS 1.0/RDF, or Atom 1.0 XML into normalized FeedItem entries."""
    if isinstance(xml_data, bytes):
        text = xml_data.decode("utf-8-sig", errors="replace").strip()
    else:
        text = xml_data.lstrip("\ufeff").strip()

    if not text:
        raise ValueError("Feed XML content is empty.")

    try:
        root = ET.fromstring(text)
    except ET.ParseError as exc:
        raise ValueError(f"Malformed feed XML: {exc}") from exc

    root_tag = _local_tag(root.tag)
    if root_tag in {"rss", "rdf"}:
        return _parse_rss_channel(
            root, feed_url=feed_url, category=category, fallback_title=fallback_title
        )
    if root_tag == "feed":
        return _parse_atom_feed(
            root, feed_url=feed_url, category=category, fallback_title=fallback_title
        )

    raise ValueError(f"Unsupported feed root element <{root.tag}> (expected rss, rdf, or feed).")


def _file_uri_to_path(uri: str) -> Path:
    parsed = urlparse(uri)
    raw_path = unquote(parsed.path)
    if parsed.netloc and parsed.netloc.lower() != "localhost":
        raw_path = f"//{parsed.netloc}{raw_path}"
    # On Windows, file:///C:/path has a leading slash before drive letter.
    if len(raw_path) >= 3 and raw_path[0] == "/" and raw_path[2] == ":":
        raw_path = raw_path[1:]
    return Path(raw_path)


def fetch_feed_bytes(
    source: str,
    *,
    timeout: float = 10.0,
    user_agent: str = DEFAULT_USER_AGENT,
) -> tuple[bytes, int | None, str, str]:
    """Fetch raw feed bytes from an HTTP(S) URL, file:// URI, or local filesystem path."""
    parsed = urlparse(source)
    scheme = parsed.scheme.lower()

    if scheme in {"http", "https"}:
        req = Request(
            source,
            headers={
                "User-Agent": user_agent,
                "Accept": (
                    "application/rss+xml, application/atom+xml, application/xml, text/xml;q=0.9"
                ),
            },
        )
        with urlopen(req, timeout=timeout) as resp:
            status = getattr(resp, "status", resp.getcode())
            final_url = resp.geturl()
            content_type = resp.headers.get("Content-Type", "")
            data = resp.read()
        return data, status, final_url, content_type

    if scheme == "file":
        path = _file_uri_to_path(source)
        data = path.read_bytes()
        return data, 200, path.as_uri(), "application/xml"

    path = Path(source)
    if path.exists() and path.is_file():
        data = path.read_bytes()
        return data, 200, str(path.resolve()), "application/xml"

    raise FileNotFoundError(f"Local feed file not found: {source}")


def probe_feed_source(source: str, timeout: float = 8.0) -> FeedProbeResult:
    """Probe a feed URL or local file to verify reachability and valid RSS/Atom XML."""
    try:
        data, status, final_url, content_type = fetch_feed_bytes(source, timeout=timeout)
        if status is not None and status >= 400:
            return FeedProbeResult(
                url=source,
                ok=False,
                status_code=status,
                final_url=final_url,
                content_type=content_type,
                error=f"HTTP {status}",
            )
        _, items = parse_feed_xml(data, feed_url=source)
        return FeedProbeResult(
            url=source,
            ok=True,
            status_code=status,
            final_url=final_url,
            content_type=content_type,
            item_count=len(items),
        )
    except HTTPError as exc:
        return FeedProbeResult(
            url=source,
            ok=False,
            status_code=exc.code,
            error=f"HTTP {exc.code}: {exc.reason}",
        )
    except URLError as exc:
        return FeedProbeResult(url=source, ok=False, error=f"Network error: {exc.reason}")
    except Exception as exc:
        return FeedProbeResult(url=source, ok=False, error=str(exc))


def load_feeds(
    feeds: list[OPMLFeed],
    *,
    timeout: float = 10.0,
    max_workers: int = 8,
) -> tuple[list[FeedItem], list[str]]:
    """Fetch and parse a list of OPMLFeed entries concurrently, returning items and errors."""
    if not feeds:
        return [], []

    def _load_one(feed: OPMLFeed) -> tuple[list[FeedItem], str | None]:
        try:
            data, status, _, _ = fetch_feed_bytes(feed.xml_url, timeout=timeout)
            if status is not None and status >= 400:
                return [], f"{feed.xml_url}: HTTP {status}"
            _, parsed_items = parse_feed_xml(
                data,
                feed_url=feed.xml_url,
                category=feed.category or "Uncategorized",
                fallback_title=feed.title or feed.xml_url,
            )
            return parsed_items, None
        except Exception as exc:
            return [], f"{feed.xml_url}: {exc}"

    all_items: list[FeedItem] = []
    errors: list[str] = []
    worker_count = max(1, min(max_workers, len(feeds)))

    if worker_count == 1:
        for feed in feeds:
            items, err = _load_one(feed)
            all_items.extend(items)
            if err:
                errors.append(err)
        return all_items, errors

    ordered_results: dict[int, tuple[list[FeedItem], str | None]] = {}
    with ThreadPoolExecutor(max_workers=worker_count) as pool:
        future_map = {pool.submit(_load_one, feed): idx for idx, feed in enumerate(feeds)}
        for future in as_completed(future_map):
            idx = future_map[future]
            ordered_results[idx] = future.result()

    for idx in range(len(feeds)):
        items, err = ordered_results[idx]
        all_items.extend(items)
        if err:
            errors.append(err)

    return all_items, errors
