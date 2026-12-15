"""OPML subscription auditor and local RSS/Atom digest compiler."""

from feed_opml_curate.feeds import load_feeds, parse_feed_xml
from feed_opml_curate.formatter import (
    render_audit_json,
    render_audit_text,
    render_html,
    render_json,
    render_markdown,
)
from feed_opml_curate.models import (
    AuditIssue,
    AuditReport,
    DigestResult,
    FeedItem,
    FeedProbeResult,
    OPMLDocument,
    OPMLFeed,
    RankedItem,
    RankingConfig,
)
from feed_opml_curate.opml import audit_opml, canonicalize_url, parse_opml, write_opml
from feed_opml_curate.ranking import compile_digest, load_ranking_config, title_similarity

__version__ = "0.1.0"

__all__ = [
    "__version__",
    "AuditIssue",
    "AuditReport",
    "DigestResult",
    "FeedItem",
    "FeedProbeResult",
    "OPMLDocument",
    "OPMLFeed",
    "RankedItem",
    "RankingConfig",
    "audit_opml",
    "canonicalize_url",
    "compile_digest",
    "load_feeds",
    "load_ranking_config",
    "parse_feed_xml",
    "parse_opml",
    "render_audit_json",
    "render_audit_text",
    "render_html",
    "render_json",
    "render_markdown",
    "title_similarity",
    "write_opml",
]
