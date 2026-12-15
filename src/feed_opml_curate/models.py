"""Core data models for OPML auditing and feed curation."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any


@dataclass(slots=True)
class OPMLFeed:
    """A single subscription entry extracted from an OPML document."""

    title: str
    xml_url: str
    html_url: str = ""
    category: str = "Uncategorized"
    feed_type: str = "rss"
    description: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "title": self.title,
            "xml_url": self.xml_url,
            "html_url": self.html_url,
            "category": self.category,
            "feed_type": self.feed_type,
            "description": self.description,
        }


@dataclass(slots=True)
class OPMLDocument:
    """Parsed OPML 1.0 or 2.0 subscription document."""

    version: str = "2.0"
    title: str = ""
    date_created: str = ""
    owner_name: str = ""
    feeds: list[OPMLFeed] = field(default_factory=list)
    structural_issues: list[AuditIssue] = field(default_factory=list)

    @property
    def categories(self) -> dict[str, list[OPMLFeed]]:
        grouped: dict[str, list[OPMLFeed]] = {}
        for feed in self.feeds:
            grouped.setdefault(feed.category or "Uncategorized", []).append(feed)
        return grouped


@dataclass(slots=True)
class AuditIssue:
    """Validation or health issue detected while auditing an OPML file."""

    severity: str  # "error", "warning", "info"
    code: str
    message: str
    feed_url: str = ""
    category: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "severity": self.severity,
            "code": self.code,
            "message": self.message,
            "feed_url": self.feed_url,
            "category": self.category,
        }


@dataclass(slots=True)
class FeedProbeResult:
    """Network or file probe outcome for a feed URL."""

    url: str
    ok: bool
    status_code: int | None = None
    final_url: str = ""
    content_type: str = ""
    item_count: int = 0
    error: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "url": self.url,
            "ok": self.ok,
            "status_code": self.status_code,
            "final_url": self.final_url,
            "content_type": self.content_type,
            "item_count": self.item_count,
            "error": self.error,
        }


@dataclass(slots=True)
class AuditReport:
    """Complete result of auditing an OPML subscription list."""

    source: str
    opml_version: str
    total_feeds: int
    unique_feeds: int
    categories: dict[str, int]
    duplicate_groups: list[list[str]] = field(default_factory=list)
    issues: list[AuditIssue] = field(default_factory=list)
    probe_results: list[FeedProbeResult] = field(default_factory=list)

    @property
    def error_count(self) -> int:
        return sum(1 for issue in self.issues if issue.severity == "error")

    @property
    def warning_count(self) -> int:
        return sum(1 for issue in self.issues if issue.severity == "warning")

    @property
    def ok(self) -> bool:
        return self.error_count == 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "source": self.source,
            "opml_version": self.opml_version,
            "ok": self.ok,
            "total_feeds": self.total_feeds,
            "unique_feeds": self.unique_feeds,
            "error_count": self.error_count,
            "warning_count": self.warning_count,
            "categories": self.categories,
            "duplicate_groups": self.duplicate_groups,
            "issues": [issue.to_dict() for issue in self.issues],
            "probe_results": [probe.to_dict() for probe in self.probe_results],
        }


@dataclass(slots=True)
class FeedItem:
    """Normalized article entry parsed from an RSS or Atom feed."""

    title: str
    link: str
    published: datetime | None = None
    summary: str = ""
    author: str = ""
    feed_title: str = ""
    feed_url: str = ""
    category: str = "Uncategorized"
    guid: str = ""
    tags: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "title": self.title,
            "link": self.link,
            "published": self.published.isoformat() if self.published else None,
            "summary": self.summary,
            "author": self.author,
            "feed_title": self.feed_title,
            "feed_url": self.feed_url,
            "category": self.category,
            "guid": self.guid,
            "tags": list(self.tags),
        }


@dataclass(slots=True)
class RankingConfig:
    """Scoring, filtering, and deduplication settings for digest compilation."""

    keyword_weights: dict[str, float] = field(default_factory=dict)
    domain_weights: dict[str, float] = field(default_factory=dict)
    half_life_hours: float = 48.0
    recency_weight: float = 2.0
    similarity_threshold: float = 0.65
    max_items: int = 30
    min_score: float = 0.0
    include_categories: list[str] = field(default_factory=list)
    exclude_categories: list[str] = field(default_factory=list)
    now: datetime | None = None


@dataclass(slots=True)
class RankedItem:
    """Scored feed item along with any collapsed cross-posted duplicates."""

    item: FeedItem
    score: float
    keyword_score: float
    domain_score: float
    recency_score: float
    domain: str
    matched_keywords: list[str] = field(default_factory=list)
    duplicates: list[FeedItem] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "score": round(self.score, 4),
            "keyword_score": round(self.keyword_score, 4),
            "domain_score": round(self.domain_score, 4),
            "recency_score": round(self.recency_score, 4),
            "domain": self.domain,
            "matched_keywords": list(self.matched_keywords),
            "item": self.item.to_dict(),
            "duplicates": [dup.to_dict() for dup in self.duplicates],
        }


@dataclass(slots=True)
class DigestResult:
    """Compiled newsletter digest containing ranked stories and metadata."""

    title: str
    generated_at: datetime
    total_fetched: int
    total_collapsed: int
    items: list[RankedItem] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    @property
    def by_category(self) -> dict[str, list[RankedItem]]:
        grouped: dict[str, list[RankedItem]] = {}
        for ranked in self.items:
            cat = ranked.item.category or "Uncategorized"
            grouped.setdefault(cat, []).append(ranked)
        return grouped

    def to_dict(self) -> dict[str, Any]:
        return {
            "title": self.title,
            "generated_at": self.generated_at.isoformat(),
            "total_fetched": self.total_fetched,
            "total_selected": len(self.items),
            "total_collapsed": self.total_collapsed,
            "errors": list(self.errors),
            "items": [item.to_dict() for item in self.items],
        }
