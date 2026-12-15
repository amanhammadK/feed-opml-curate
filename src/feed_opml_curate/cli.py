"""Command-line interface for feed-opml-curate."""

from __future__ import annotations

import argparse
from collections.abc import Sequence
import json
from pathlib import Path
import sys

from feed_opml_curate import __version__
from feed_opml_curate.feeds import load_feeds
from feed_opml_curate.formatter import (
    render_audit_json,
    render_audit_text,
    render_html,
    render_json,
    render_markdown,
)
from feed_opml_curate.models import OPMLFeed, RankingConfig
from feed_opml_curate.opml import audit_opml, parse_opml, write_opml
from feed_opml_curate.ranking import compile_digest, load_ranking_config


def _parse_weight_pairs(pairs: list[str] | None, flag_name: str) -> dict[str, float]:
    result: dict[str, float] = {}
    for entry in pairs or []:
        if "=" not in entry:
            raise ValueError(f"Invalid {flag_name} value '{entry}': expected KEY=WEIGHT.")
        key, raw_val = entry.rsplit("=", 1)
        key = key.strip()
        if not key:
            raise ValueError(f"Invalid {flag_name} value '{entry}': key cannot be empty.")
        try:
            weight = float(raw_val.strip())
        except ValueError as exc:
            raise ValueError(
                f"Invalid {flag_name} weight '{raw_val}' for '{key}': must be a number."
            ) from exc
        result[key] = weight
    return result


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="feed-opml-curate",
        description=(
            "OPML subscription auditor and local RSS/Atom digest compiler with topic "
            "ranking, duplicate collapsing, and Markdown/HTML output."
        ),
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")

    subparsers = parser.add_subparsers(dest="command", required=True)

    # audit subcommand
    audit_cmd = subparsers.add_parser(
        "audit",
        help="Validate OPML structure, detect duplicate/invalid URLs, and optionally probe feeds.",
    )
    audit_cmd.add_argument("opml", help="Path to an OPML 1.0/2.0 subscription file.")
    audit_cmd.add_argument(
        "--check-urls",
        action="store_true",
        help="Probe each unique feed URL (HTTP/HTTPS or file://) to verify reachability and XML.",
    )
    audit_cmd.add_argument(
        "--timeout",
        type=float,
        default=8.0,
        help="Per-feed network timeout in seconds (default: 8.0).",
    )
    audit_cmd.add_argument(
        "--workers",
        type=int,
        default=8,
        help="Maximum concurrent probes when --check-urls is enabled (default: 8).",
    )
    audit_cmd.add_argument(
        "--format",
        choices=("text", "json"),
        default="text",
        help="Report output format (default: text).",
    )
    audit_cmd.add_argument(
        "--export-clean",
        metavar="PATH",
        help="Write a deduplicated, normalized OPML 2.0 file to PATH.",
    )
    audit_cmd.add_argument(
        "--strict",
        action="store_true",
        help="Return a non-zero exit code on warnings as well as errors.",
    )

    # groups subcommand
    groups_cmd = subparsers.add_parser(
        "groups",
        help="List feeds grouped by OPML category.",
    )
    groups_cmd.add_argument("opml", help="Path to an OPML 1.0/2.0 subscription file.")
    groups_cmd.add_argument(
        "--format",
        choices=("text", "json"),
        default="text",
        help="Output format (default: text).",
    )

    # compile subcommand
    compile_cmd = subparsers.add_parser(
        "compile",
        help="Fetch/parse feeds, rank items, collapse duplicates, and render a digest.",
    )
    compile_cmd.add_argument(
        "--opml",
        help="Path to an OPML file supplying feed URLs and categories.",
    )
    compile_cmd.add_argument(
        "--feed",
        action="append",
        default=[],
        help="RSS/Atom XML file path or HTTP(S) URL (repeatable).",
    )
    compile_cmd.add_argument(
        "--config",
        help="Path to JSON ranking configuration file.",
    )
    compile_cmd.add_argument(
        "--keyword",
        action="append",
        default=[],
        metavar="TERM=WEIGHT",
        help="Keyword or phrase weight override, e.g. --keyword python=2.5 (repeatable).",
    )
    compile_cmd.add_argument(
        "--domain",
        action="append",
        default=[],
        metavar="HOST=WEIGHT",
        help="Domain weight override, e.g. --domain lwn.net=2.0 (repeatable).",
    )
    compile_cmd.add_argument(
        "--half-life",
        type=float,
        default=None,
        help="Recency decay half-life in hours (default: 48.0).",
    )
    compile_cmd.add_argument(
        "--recency-weight",
        type=float,
        default=None,
        help="Maximum recency score contribution for brand-new items (default: 2.0).",
    )
    compile_cmd.add_argument(
        "--similarity",
        type=float,
        default=None,
        help="Title similarity threshold [0.0-1.0] for collapsing cross-posts (default: 0.65).",
    )
    compile_cmd.add_argument(
        "--max-items",
        type=int,
        default=None,
        help="Maximum number of stories to include in the digest (default: 30).",
    )
    compile_cmd.add_argument(
        "--min-score",
        type=float,
        default=None,
        help="Minimum composite score required for inclusion (default: 0.0).",
    )
    compile_cmd.add_argument(
        "--category",
        action="append",
        default=[],
        help="Include only feeds in this category or prefix (repeatable).",
    )
    compile_cmd.add_argument(
        "--exclude-category",
        action="append",
        default=[],
        help="Exclude feeds in this category or prefix (repeatable).",
    )
    compile_cmd.add_argument(
        "--format",
        choices=("markdown", "html", "json"),
        default="markdown",
        help="Digest output format (default: markdown).",
    )
    compile_cmd.add_argument(
        "--flat",
        action="store_true",
        help="Render a single score-ordered list instead of grouping by category.",
    )
    compile_cmd.add_argument(
        "--show-scores",
        action="store_true",
        help="Display numeric ranking scores and matched keywords next to each story.",
    )
    compile_cmd.add_argument(
        "--title",
        default="Feed Digest",
        help="Digest title heading (default: 'Feed Digest').",
    )
    compile_cmd.add_argument(
        "--output",
        "-o",
        help="Write rendered digest to this file path instead of stdout.",
    )
    compile_cmd.add_argument(
        "--timeout",
        type=float,
        default=10.0,
        help="Per-feed network timeout in seconds (default: 10.0).",
    )
    compile_cmd.add_argument(
        "--workers",
        type=int,
        default=8,
        help="Maximum concurrent feed fetches (default: 8).",
    )

    return parser


def _cmd_audit(args: argparse.Namespace) -> int:
    opml_path = Path(args.opml)
    doc = parse_opml(opml_path)
    report = audit_opml(
        doc,
        source=str(opml_path),
        check_urls=args.check_urls,
        timeout=args.timeout,
        max_workers=args.workers,
    )

    if args.export_clean:
        clean_xml = write_opml(doc, deduplicate=True)
        Path(args.export_clean).write_text(clean_xml, encoding="utf-8")

    output = render_audit_json(report) if args.format == "json" else render_audit_text(report)
    sys.stdout.write(output)

    if not report.ok:
        return 1
    if args.strict and report.warning_count > 0:
        return 1
    return 0


def _cmd_groups(args: argparse.Namespace) -> int:
    opml_path = Path(args.opml)
    doc = parse_opml(opml_path)
    grouped = doc.categories

    if args.format == "json":
        payload = {
            cat: [feed.to_dict() for feed in feeds] for cat, feeds in sorted(grouped.items())
        }
        sys.stdout.write(json.dumps(payload, indent=2, ensure_ascii=False) + "\n")
        return 0

    lines: list[str] = []
    for cat in sorted(grouped):
        feeds = grouped[cat]
        lines.append(f"{cat} ({len(feeds)})")
        for feed in feeds:
            label = feed.title or "(untitled)"
            lines.append(f"  - {label} <{feed.xml_url}>")
    sys.stdout.write("\n".join(lines) + ("\n" if lines else ""))
    return 0


def _cmd_compile(args: argparse.Namespace) -> int:
    if not args.opml and not args.feed:
        sys.stderr.write("Error: provide at least one source via --opml or --feed.\n")
        return 2

    feeds: list[OPMLFeed] = []
    if args.opml:
        doc = parse_opml(Path(args.opml))
        feeds.extend(doc.feeds)

    for feed_src in args.feed:
        feeds.append(OPMLFeed(title="", xml_url=feed_src, category="Direct"))

    config = load_ranking_config(args.config) if args.config else RankingConfig()

    kw_overrides = _parse_weight_pairs(args.keyword, "--keyword")
    dom_overrides = _parse_weight_pairs(args.domain, "--domain")
    config.keyword_weights.update(kw_overrides)
    config.domain_weights.update(dom_overrides)

    if args.half_life is not None:
        config.half_life_hours = args.half_life
    if args.recency_weight is not None:
        config.recency_weight = args.recency_weight
    if args.similarity is not None:
        if not 0.0 <= args.similarity <= 1.0:
            raise ValueError("--similarity must be between 0.0 and 1.0.")
        config.similarity_threshold = args.similarity
    if args.max_items is not None:
        config.max_items = args.max_items
    if args.min_score is not None:
        config.min_score = args.min_score
    if args.category:
        config.include_categories = list(args.category)
    if args.exclude_category:
        config.exclude_categories = list(args.exclude_category)

    items, errors = load_feeds(feeds, timeout=args.timeout, max_workers=args.workers)
    digest = compile_digest(items, config, title=args.title, errors=errors)

    group_by_category = not args.flat
    if args.format == "markdown":
        rendered = render_markdown(
            digest, group_by_category=group_by_category, include_scores=args.show_scores
        )
    elif args.format == "html":
        rendered = render_html(
            digest, group_by_category=group_by_category, include_scores=args.show_scores
        )
    else:
        rendered = render_json(digest)

    if args.output:
        Path(args.output).write_text(rendered, encoding="utf-8")
    else:
        sys.stdout.write(rendered)

    return 1 if (not items and errors) else 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        if args.command == "audit":
            return _cmd_audit(args)
        if args.command == "groups":
            return _cmd_groups(args)
        if args.command == "compile":
            return _cmd_compile(args)
        parser.print_help()
        return 2
    except (FileNotFoundError, ValueError, OSError) as exc:
        sys.stderr.write(f"Error: {exc}\n")
        return 1
