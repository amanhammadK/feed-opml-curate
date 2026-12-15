"""OPML 1.0/2.0 parser, structural validator, URL auditor, and writer."""

from __future__ import annotations

from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse
import xml.etree.ElementTree as ET

from feed_opml_curate.feeds import probe_feed_source
from feed_opml_curate.models import (
    AuditIssue,
    AuditReport,
    FeedProbeResult,
    OPMLDocument,
    OPMLFeed,
)

VALID_OPML_VERSIONS = {"1.0", "1.1", "2.0"}
TRACKING_QUERY_PARAMS = {
    "utm_source",
    "utm_medium",
    "utm_campaign",
    "utm_term",
    "utm_content",
    "utm_id",
    "fbclid",
    "gclid",
    "mc_cid",
    "mc_eid",
    "ref",
}


def _strip_bom(text: str) -> str:
    return text.lstrip("\ufeff").strip()


def _attr_ci(elem: ET.Element, *names: str) -> str:
    lowered = {k.lower(): v for k, v in elem.attrib.items()}
    for name in names:
        value = lowered.get(name.lower())
        if value is not None and value.strip():
            return value.strip()
    return ""


def _local_tag(tag: str) -> str:
    if "}" in tag:
        return tag.rsplit("}", 1)[1].lower()
    return tag.lower()


def canonicalize_url(url: str, *, ignore_scheme: bool = False) -> str:
    """Normalize a feed URL for reliable duplicate detection."""
    raw = url.strip()
    if not raw:
        return ""
    parsed = urlparse(raw)
    if not parsed.scheme:
        return raw

    scheme = parsed.scheme.lower()
    if scheme == "file":
        return f"file://{parsed.path}"

    hostname = (parsed.hostname or "").lower()
    port = parsed.port
    default_port = (scheme == "http" and port == 80) or (scheme == "https" and port == 443)
    netloc = hostname if (port is None or default_port) else f"{hostname}:{port}"

    path = parsed.path or ""
    if path != "/" and path.endswith("/"):
        path = path.rstrip("/")
    elif path == "/":
        path = ""

    filtered_query = [
        (k, v)
        for k, v in parse_qsl(parsed.query, keep_blank_values=False)
        if k.lower() not in TRACKING_QUERY_PARAMS
    ]
    filtered_query.sort()
    query = urlencode(filtered_query)

    effective_scheme = "" if ignore_scheme else scheme
    return urlunparse((effective_scheme, netloc, path, "", query, ""))


def is_valid_feed_url(url: str) -> bool:
    """Check whether a feed URL is a syntactically valid HTTP(S) or file URI."""
    raw = url.strip()
    if not raw or any(ch.isspace() for ch in raw):
        return False
    parsed = urlparse(raw)
    scheme = parsed.scheme.lower()
    if scheme in {"http", "https"}:
        return bool(parsed.netloc and parsed.hostname)
    if scheme == "file":
        return bool(parsed.path)
    return False


def parse_opml(source: str | Path, *, is_xml_text: bool = False) -> OPMLDocument:
    """Parse an OPML 1.0 or 2.0 subscription file or XML string."""
    if is_xml_text:
        xml_text = _strip_bom(str(source))
    else:
        path = Path(source)
        xml_text = _strip_bom(path.read_text(encoding="utf-8-sig"))

    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError as exc:
        raise ValueError(f"Malformed OPML XML: {exc}") from exc

    if _local_tag(root.tag) != "opml":
        raise ValueError(f"Expected <opml> root element, got <{root.tag}>")

    issues: list[AuditIssue] = []
    version = _attr_ci(root, "version") or ""
    if not version:
        issues.append(
            AuditIssue(
                severity="warning",
                code="MISSING_OPML_VERSION",
                message="OPML root element is missing a 'version' attribute.",
            )
        )
        version = "unknown"
    elif version not in VALID_OPML_VERSIONS:
        issues.append(
            AuditIssue(
                severity="warning",
                code="UNSUPPORTED_OPML_VERSION",
                message=f"Unexpected OPML version '{version}' (expected 1.0, 1.1, or 2.0).",
            )
        )

    title = ""
    date_created = ""
    owner_name = ""
    head = None
    body = None
    for child in root:
        tag = _local_tag(child.tag)
        if tag == "head":
            head = child
        elif tag == "body":
            body = child

    if head is not None:
        for child in head:
            tag = _local_tag(child.tag)
            text = (child.text or "").strip()
            if tag == "title":
                title = text
            elif tag == "datecreated":
                date_created = text
            elif tag == "ownername":
                owner_name = text
    else:
        issues.append(
            AuditIssue(
                severity="warning",
                code="MISSING_HEAD",
                message="OPML document is missing a <head> section.",
            )
        )

    if body is None:
        issues.append(
            AuditIssue(
                severity="error",
                code="MISSING_BODY",
                message="OPML document is missing a <body> section.",
            )
        )
        return OPMLDocument(
            version=version,
            title=title,
            date_created=date_created,
            owner_name=owner_name,
            feeds=[],
            structural_issues=issues,
        )

    feeds: list[OPMLFeed] = []

    def walk_outlines(parent: ET.Element, category_path: list[str]) -> None:
        for elem in parent:
            if _local_tag(elem.tag) != "outline":
                continue

            child_outlines = [c for c in elem if _local_tag(c.tag) == "outline"]
            xml_url = _attr_ci(elem, "xmlUrl", "xmlurl", "url")
            html_url = _attr_ci(elem, "htmlUrl", "htmlurl")
            label = _attr_ci(elem, "title", "text")
            feed_type = _attr_ci(elem, "type") or "rss"
            description = _attr_ci(elem, "description")
            inline_category = _attr_ci(elem, "category")

            if xml_url:
                if category_path:
                    category = " / ".join(category_path)
                elif inline_category:
                    category = inline_category.strip("/").replace("/", " / ")
                else:
                    category = "Uncategorized"

                feeds.append(
                    OPMLFeed(
                        title=label,
                        xml_url=xml_url,
                        html_url=html_url,
                        category=category,
                        feed_type=feed_type.lower(),
                        description=description,
                    )
                )
                if child_outlines:
                    next_path = category_path + ([label] if label else [])
                    walk_outlines(elem, next_path)
            elif child_outlines:
                folder_name = label or "Untitled Folder"
                walk_outlines(elem, category_path + [folder_name])
            else:
                issues.append(
                    AuditIssue(
                        severity="error",
                        code="MISSING_XML_URL",
                        message=(
                            f"Leaf outline '{label or '(unnamed)'}' has no xmlUrl attribute "
                            "and no child outlines."
                        ),
                        category=" / ".join(category_path) if category_path else "Uncategorized",
                    )
                )

    walk_outlines(body, [])

    if not feeds:
        issues.append(
            AuditIssue(
                severity="error",
                code="EMPTY_SUBSCRIPTIONS",
                message="OPML <body> contains no feed subscriptions with xmlUrl.",
            )
        )

    return OPMLDocument(
        version=version,
        title=title,
        date_created=date_created,
        owner_name=owner_name,
        feeds=feeds,
        structural_issues=issues,
    )


def audit_opml(
    doc: OPMLDocument,
    *,
    source: str = "<memory>",
    check_urls: bool = False,
    timeout: float = 8.0,
    max_workers: int = 8,
    probe_fn: Callable[[str, float], FeedProbeResult] | None = None,
) -> AuditReport:
    """Validate OPML structure, detect duplicates and invalid URLs, and optionally probe feeds."""
    issues: list[AuditIssue] = list(doc.structural_issues)
    categories: dict[str, int] = {}
    canonical_map: dict[str, list[str]] = {}
    valid_unique_urls: list[str] = []
    seen_probe_keys: set[str] = set()

    for feed in doc.feeds:
        cat = feed.category or "Uncategorized"
        categories[cat] = categories.get(cat, 0) + 1

        if not feed.title:
            issues.append(
                AuditIssue(
                    severity="warning",
                    code="MISSING_TITLE",
                    message=f"Feed '{feed.xml_url}' is missing a title/text attribute.",
                    feed_url=feed.xml_url,
                    category=cat,
                )
            )

        if cat == "Uncategorized":
            issues.append(
                AuditIssue(
                    severity="info",
                    code="UNGROUPED_FEED",
                    message=f"Feed '{feed.title or feed.xml_url}' is not inside a category folder.",
                    feed_url=feed.xml_url,
                    category=cat,
                )
            )

        if not is_valid_feed_url(feed.xml_url):
            issues.append(
                AuditIssue(
                    severity="error",
                    code="INVALID_URL",
                    message=f"Invalid feed URL '{feed.xml_url}'.",
                    feed_url=feed.xml_url,
                    category=cat,
                )
            )
            continue

        parsed = urlparse(feed.xml_url)
        if parsed.scheme.lower() == "http":
            issues.append(
                AuditIssue(
                    severity="warning",
                    code="INSECURE_SCHEME",
                    message=(
                        f"Feed '{feed.title or feed.xml_url}' uses plain HTTP instead of HTTPS."
                    ),
                    feed_url=feed.xml_url,
                    category=cat,
                )
            )

        canonical_key = canonicalize_url(feed.xml_url, ignore_scheme=True)
        canonical_map.setdefault(canonical_key, []).append(feed.xml_url)
        if canonical_key not in seen_probe_keys:
            seen_probe_keys.add(canonical_key)
            valid_unique_urls.append(feed.xml_url)

    duplicate_groups: list[list[str]] = []
    for urls in canonical_map.values():
        if len(urls) > 1:
            duplicate_groups.append(urls)
            issues.append(
                AuditIssue(
                    severity="warning",
                    code="DUPLICATE_URL",
                    message=(
                        f"Duplicate feed subscription detected ({len(urls)} entries): "
                        + ", ".join(urls)
                    ),
                    feed_url=urls[0],
                )
            )

    probe_results: list[FeedProbeResult] = []
    if check_urls and valid_unique_urls:
        runner = probe_fn or probe_feed_source
        worker_count = max(1, min(max_workers, len(valid_unique_urls)))
        if worker_count == 1:
            probe_results = [runner(url, timeout) for url in valid_unique_urls]
        else:
            results_by_url: dict[str, FeedProbeResult] = {}
            with ThreadPoolExecutor(max_workers=worker_count) as pool:
                future_map = {pool.submit(runner, url, timeout): url for url in valid_unique_urls}
                for future in as_completed(future_map):
                    url = future_map[future]
                    try:
                        results_by_url[url] = future.result()
                    except Exception as exc:  # pragma: no cover - defensive guard
                        results_by_url[url] = FeedProbeResult(url=url, ok=False, error=str(exc))
            probe_results = [results_by_url[url] for url in valid_unique_urls]

        for probe in probe_results:
            if not probe.ok:
                issues.append(
                    AuditIssue(
                        severity="error",
                        code="BROKEN_FEED",
                        message=f"Feed probe failed for '{probe.url}': {probe.error}",
                        feed_url=probe.url,
                    )
                )

    return AuditReport(
        source=source,
        opml_version=doc.version,
        total_feeds=len(doc.feeds),
        unique_feeds=len(canonical_map),
        categories=dict(sorted(categories.items())),
        duplicate_groups=duplicate_groups,
        issues=issues,
        probe_results=probe_results,
    )


def write_opml(doc: OPMLDocument, *, deduplicate: bool = True) -> str:
    """Serialize an OPMLDocument into clean, normalized OPML 2.0 XML grouped by category."""
    opml_elem = ET.Element("opml", {"version": "2.0"})
    head = ET.SubElement(opml_elem, "head")
    title_elem = ET.SubElement(head, "title")
    title_elem.text = doc.title or "Curated Subscriptions"
    if doc.owner_name:
        owner_elem = ET.SubElement(head, "ownerName")
        owner_elem.text = doc.owner_name

    body = ET.SubElement(opml_elem, "body")

    seen: set[str] = set()
    grouped: dict[str, list[OPMLFeed]] = {}
    for feed in doc.feeds:
        if not is_valid_feed_url(feed.xml_url):
            continue
        key = canonicalize_url(feed.xml_url, ignore_scheme=True)
        if deduplicate and key in seen:
            continue
        seen.add(key)
        grouped.setdefault(feed.category or "Uncategorized", []).append(feed)

    for category in sorted(grouped):
        feeds = sorted(grouped[category], key=lambda item: (item.title or item.xml_url).lower())
        if category == "Uncategorized":
            parent = body
        else:
            parent = ET.SubElement(body, "outline", {"text": category, "title": category})
        for feed in feeds:
            label = feed.title or feed.xml_url
            attrs = {
                "type": feed.feed_type or "rss",
                "text": label,
                "title": label,
                "xmlUrl": feed.xml_url,
            }
            if feed.html_url:
                attrs["htmlUrl"] = feed.html_url
            if feed.description:
                attrs["description"] = feed.description
            ET.SubElement(parent, "outline", attrs)

    ET.indent(opml_elem, space="  ")
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        + ET.tostring(opml_elem, encoding="unicode")
        + "\n"
    )
