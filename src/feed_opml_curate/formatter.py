"""Markdown, HTML, JSON, and plain-text report renderers."""

from __future__ import annotations

from datetime import datetime
import html
import json
from urllib.parse import urlparse

from feed_opml_curate.models import AuditReport, DigestResult, RankedItem

_SAFE_LINK_SCHEMES = {"http", "https", "mailto"}


def _safe_href(url: str) -> str:
    raw = (url or "").strip()
    if not raw:
        return "#"
    scheme = urlparse(raw).scheme.lower()
    if scheme and scheme not in _SAFE_LINK_SCHEMES:
        return "#"
    return raw


def _format_date(dt: datetime | None) -> str:
    if dt is None:
        return "Undated"
    return dt.strftime("%Y-%m-%d %H:%M UTC")


def _render_md_item(ranked: RankedItem, *, include_scores: bool) -> list[str]:
    item = ranked.item
    safe_url = _safe_href(item.link)
    title_text = item.title.replace("[", r"\[").replace("]", r"\]")
    lines = [f"- **[{title_text}]({safe_url})**"]

    meta_parts: list[str] = []
    if item.feed_title:
        meta_parts.append(item.feed_title)
    elif ranked.domain:
        meta_parts.append(ranked.domain)
    if item.author:
        meta_parts.append(f"by {item.author}")
    meta_parts.append(_format_date(item.published))
    if include_scores:
        score_detail = f"score {ranked.score:.2f}"
        if ranked.matched_keywords:
            score_detail += f" [{', '.join(ranked.matched_keywords)}]"
        meta_parts.append(score_detail)

    lines.append(f"  _{' | '.join(meta_parts)}_")
    if item.summary:
        lines.append(f"  {item.summary}")

    if ranked.duplicates:
        dup_links = []
        for dup in ranked.duplicates:
            label = dup.feed_title or urlparse(dup.link).hostname or "Related"
            label_clean = label.replace("[", r"\[").replace("]", r"\]")
            dup_links.append(f"[{label_clean}]({_safe_href(dup.link)})")
        lines.append(f"  Also covered by: {', '.join(dup_links)}")

    return lines


def render_markdown(
    digest: DigestResult,
    *,
    group_by_category: bool = True,
    include_scores: bool = False,
) -> str:
    """Compile a DigestResult into a clean Markdown newsletter."""
    lines: list[str] = [
        f"# {digest.title}",
        "",
        (
            f"Generated: {_format_date(digest.generated_at)} | "
            f"Stories: {len(digest.items)} | "
            f"Fetched: {digest.total_fetched} | "
            f"Duplicates collapsed: {digest.total_collapsed}"
        ),
        "",
    ]

    if not digest.items:
        lines.append("No stories matched the configured filters.")
        lines.append("")
    elif group_by_category:
        grouped = digest.by_category
        for category in sorted(grouped):
            lines.append(f"## {category}")
            lines.append("")
            for ranked in grouped[category]:
                lines.extend(_render_md_item(ranked, include_scores=include_scores))
                lines.append("")
    else:
        for ranked in digest.items:
            lines.extend(_render_md_item(ranked, include_scores=include_scores))
            lines.append("")

    if digest.errors:
        lines.append("## Feed Errors")
        lines.append("")
        for err in digest.errors:
            lines.append(f"- {err}")
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def _render_html_item(ranked: RankedItem, *, include_scores: bool) -> str:
    item = ranked.item
    safe_url = html.escape(_safe_href(item.link), quote=True)
    safe_title = html.escape(item.title)

    meta_parts: list[str] = []
    if item.feed_title:
        meta_parts.append(html.escape(item.feed_title))
    elif ranked.domain:
        meta_parts.append(html.escape(ranked.domain))
    if item.author:
        meta_parts.append(f"by {html.escape(item.author)}")
    meta_parts.append(html.escape(_format_date(item.published)))
    if include_scores:
        score_text = f"score {ranked.score:.2f}"
        if ranked.matched_keywords:
            score_text += f" ({', '.join(ranked.matched_keywords)})"
        meta_parts.append(html.escape(score_text))

    parts = [
        '<article class="story">',
        f'  <h3><a href="{safe_url}" rel="noopener noreferrer">{safe_title}</a></h3>',
        f'  <p class="meta">{" &middot; ".join(meta_parts)}</p>',
    ]
    if item.summary:
        parts.append(f'  <p class="summary">{html.escape(item.summary)}</p>')

    if ranked.duplicates:
        dup_anchors = []
        for dup in ranked.duplicates:
            label = html.escape(dup.feed_title or urlparse(dup.link).hostname or "Related")
            href = html.escape(_safe_href(dup.link), quote=True)
            dup_anchors.append(f'<a href="{href}" rel="noopener noreferrer">{label}</a>')
        parts.append(f'  <p class="dups">Also covered by: {", ".join(dup_anchors)}</p>')

    parts.append("</article>")
    return "\n".join(parts)


def render_html(
    digest: DigestResult,
    *,
    group_by_category: bool = True,
    include_scores: bool = False,
) -> str:
    """Compile a DigestResult into a standalone semantic HTML5 newsletter."""
    safe_title = html.escape(digest.title)
    subtitle = html.escape(
        f"Generated {_format_date(digest.generated_at)} | "
        f"{len(digest.items)} stories | "
        f"{digest.total_fetched} fetched | "
        f"{digest.total_collapsed} duplicates collapsed"
    )

    body_sections: list[str] = []
    if not digest.items:
        body_sections.append("<p>No stories matched the configured filters.</p>")
    elif group_by_category:
        grouped = digest.by_category
        for category in sorted(grouped):
            items_html = "\n".join(
                _render_html_item(ranked, include_scores=include_scores)
                for ranked in grouped[category]
            )
            body_sections.append(
                f"<section>\n<h2>{html.escape(category)}</h2>\n{items_html}\n</section>"
            )
    else:
        items_html = "\n".join(
            _render_html_item(ranked, include_scores=include_scores) for ranked in digest.items
        )
        body_sections.append(f"<section>\n{items_html}\n</section>")

    if digest.errors:
        err_items = "\n".join(f"  <li>{html.escape(err)}</li>" for err in digest.errors)
        body_sections.append(
            f'<section class="errors">\n<h2>Feed Errors</h2>\n<ul>\n{err_items}\n</ul>\n</section>'
        )

    main_content = "\n".join(body_sections)
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{safe_title}</title>
  <style>
    body {{
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      line-height: 1.55;
      color: #1a1a1a;
      background: #fafafa;
      margin: 0;
      padding: 2rem 1rem;
    }}
    main {{
      max-width: 760px;
      margin: 0 auto;
      background: #ffffff;
      border: 1px solid #e5e5e5;
      border-radius: 6px;
      padding: 2rem;
    }}
    header {{ border-bottom: 1px solid #e5e5e5; padding-bottom: 1rem; margin-bottom: 1.5rem; }}
    h1 {{ margin: 0 0 0.4rem 0; font-size: 1.75rem; }}
    .subtitle {{ margin: 0; color: #555555; font-size: 0.9rem; }}
    h2 {{
      margin: 2rem 0 0.75rem 0;
      font-size: 1.2rem;
      border-bottom: 1px solid #eeeeee;
      padding-bottom: 0.3rem;
    }}
    .story {{ margin-bottom: 1.25rem; }}
    .story h3 {{ margin: 0 0 0.25rem 0; font-size: 1.05rem; }}
    .story a {{ color: #0b57d0; text-decoration: none; }}
    .story a:hover {{ text-decoration: underline; }}
    .meta {{ margin: 0 0 0.35rem 0; font-size: 0.85rem; color: #666666; }}
    .summary {{ margin: 0 0 0.35rem 0; font-size: 0.95rem; color: #2b2b2b; }}
    .dups {{ margin: 0; font-size: 0.85rem; color: #444444; }}
    .errors {{ margin-top: 2rem; color: #8a1c1c; font-size: 0.9rem; }}
  </style>
</head>
<body>
  <main>
    <header>
      <h1>{safe_title}</h1>
      <p class="subtitle">{subtitle}</p>
    </header>
    {main_content}
  </main>
</body>
</html>
"""


def render_json(digest: DigestResult) -> str:
    """Serialize a DigestResult to formatted JSON."""
    return json.dumps(digest.to_dict(), indent=2, ensure_ascii=False) + "\n"


def render_audit_text(report: AuditReport) -> str:
    """Render a human-readable plain-text summary of an OPML AuditReport."""
    status = "PASS" if report.ok else "FAIL"
    lines = [
        f"OPML Audit: {status}",
        f"Source: {report.source}",
        f"OPML Version: {report.opml_version}",
        f"Feeds: {report.total_feeds} total, {report.unique_feeds} unique",
        f"Issues: {report.error_count} error(s), {report.warning_count} warning(s)",
    ]

    if report.categories:
        lines.append("")
        lines.append("Categories:")
        for cat, count in report.categories.items():
            lines.append(f"  - {cat}: {count}")

    if report.duplicate_groups:
        lines.append("")
        lines.append("Duplicate Feed Groups:")
        for group in report.duplicate_groups:
            lines.append(f"  - {', '.join(group)}")

    if report.probe_results:
        ok_count = sum(1 for p in report.probe_results if p.ok)
        lines.append("")
        lines.append(f"URL Probes: {ok_count}/{len(report.probe_results)} reachable")
        for probe in report.probe_results:
            if probe.ok:
                lines.append(f"  [OK] {probe.url} ({probe.item_count} items)")
            else:
                lines.append(f"  [FAIL] {probe.url} -> {probe.error}")

    if report.issues:
        lines.append("")
        lines.append("Issues:")
        for issue in report.issues:
            lines.append(f"  [{issue.severity.upper()}] {issue.code}: {issue.message}")

    return "\n".join(lines) + "\n"


def render_audit_json(report: AuditReport) -> str:
    """Serialize an AuditReport to formatted JSON."""
    return json.dumps(report.to_dict(), indent=2, ensure_ascii=False) + "\n"
