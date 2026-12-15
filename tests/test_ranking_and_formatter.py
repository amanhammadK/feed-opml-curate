"""Tests for ranking algorithms, duplicate collapsing, config loading, and renderers."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
from pathlib import Path

from feed_opml_curate.formatter import render_html, render_json, render_markdown
from feed_opml_curate.models import FeedItem, RankingConfig
from feed_opml_curate.ranking import (
    compile_digest,
    compute_domain_score,
    compute_recency_score,
    load_ranking_config,
    title_similarity,
)

FIXED_NOW = datetime(2026, 12, 15, 12, 0, 0, tzinfo=timezone.utc)


def test_recency_half_life_decay_and_undated_baseline() -> None:
    fresh = compute_recency_score(
        FIXED_NOW, now=FIXED_NOW, half_life_hours=48.0, recency_weight=2.0
    )
    one_half_life = compute_recency_score(
        FIXED_NOW - timedelta(hours=48), now=FIXED_NOW, half_life_hours=48.0, recency_weight=2.0
    )
    two_half_lives = compute_recency_score(
        FIXED_NOW - timedelta(hours=96), now=FIXED_NOW, half_life_hours=48.0, recency_weight=2.0
    )
    undated = compute_recency_score(None, now=FIXED_NOW, half_life_hours=48.0, recency_weight=2.0)

    assert fresh == 2.0
    assert one_half_life == 1.0
    assert two_half_lives == 0.5
    assert undated == 0.7


def test_domain_scoring_prefers_most_specific_rule() -> None:
    weights = {"example.com": 1.0, "engineering.example.com": 3.0}
    assert compute_domain_score("blog.example.com", weights) == 1.0
    assert compute_domain_score("engineering.example.com", weights) == 3.0
    assert compute_domain_score("other.org", weights) == 0.0


def test_title_similarity_collapses_cross_posts_and_separates_distinct() -> None:
    sim_crosspost = title_similarity(
        "Python 3.13 Introduces Experimental Free-Threaded Mode",
        "Experimental free-threaded mode arrives in Python 3.13",
    )
    sim_distinct = title_similarity(
        "Python 3.13 Introduces Experimental Free-Threaded Mode",
        "Postgres 18 Vacuum Improvements for Large Partitioned Tables",
    )
    assert sim_crosspost >= 0.65
    assert sim_distinct < 0.25


def test_compile_digest_ranks_and_collapses_cross_posted_stories() -> None:
    items = [
        FeedItem(
            title="Python 3.13 Introduces Experimental Free-Threaded Mode",
            link="https://lwn.net/Articles/1001/",
            published=FIXED_NOW - timedelta(hours=2),
            summary="Detailed look at nogil runtime changes.",
            feed_title="LWN",
            category="Engineering / Python",
        ),
        FeedItem(
            title="Experimental free-threaded mode arrives in Python 3.13",
            link="https://aggregator.example.com/posts/python-313",
            published=FIXED_NOW - timedelta(hours=1),
            summary="Summary of the Python 3.13 release.",
            feed_title="Tech Aggregator",
            category="Engineering / Python",
        ),
        FeedItem(
            title="Sponsored: Daily Promo Offer",
            link="https://ads.example.net/offer",
            published=FIXED_NOW,
            summary="Limited time sponsored webinar.",
            feed_title="Ads Daily",
            category="Marketing",
        ),
        FeedItem(
            title="SQLite Query Planner Deep Dive",
            link="https://sqlite.org/notes/planner",
            published=FIXED_NOW - timedelta(hours=12),
            summary="How indexes and covering scans are chosen.",
            feed_title="SQLite Notes",
            category="Engineering / Databases",
        ),
    ]

    config = RankingConfig(
        keyword_weights={"python": 2.0, "sqlite": 1.5, "sponsored": -5.0, "ai": 3.0},
        domain_weights={"lwn.net": 2.5},
        half_life_hours=48.0,
        similarity_threshold=0.65,
        min_score=0.5,
        exclude_categories=["Marketing"],
        now=FIXED_NOW,
    )

    digest = compile_digest(items, config, title="Weekly Engineering Digest")
    assert digest.total_fetched == 4
    assert digest.total_collapsed == 1
    assert len(digest.items) == 2

    top = digest.items[0]
    assert top.item.feed_title == "LWN"
    assert len(top.duplicates) == 1
    assert top.duplicates[0].feed_title == "Tech Aggregator"
    # Verify word-boundary match: "ai" must NOT falsely match "daily" or "detailed"
    assert "ai" not in top.matched_keywords


def test_render_markdown_html_and_json_with_xss_sanitization() -> None:
    xss_item = FeedItem(
        title='Breaking <script>alert("x")</script> News',
        link="javascript:alert(1)",
        published=FIXED_NOW,
        summary="Check <b>bold</b> & raw <img src=x onerror=alert(1)>",
        feed_title="Untrusted Feed",
        category="Security",
    )
    digest = compile_digest([xss_item], RankingConfig(now=FIXED_NOW), title="Security <Digest>")

    md = render_markdown(digest, include_scores=True)
    assert "# Security <Digest>" in md
    assert "javascript:alert" not in md
    assert "(#)" in md

    html_doc = render_html(digest, include_scores=True)
    assert "<script>" not in html_doc
    assert "javascript:" not in html_doc
    assert "&lt;script&gt;alert(&quot;x&quot;)&lt;/script&gt;" in html_doc
    assert "Security &lt;Digest&gt;" in html_doc

    payload = json.loads(render_json(digest))
    assert payload["total_selected"] == 1
    assert payload["items"][0]["item"]["category"] == "Security"


def test_load_ranking_config_from_json(tmp_path: Path) -> None:
    cfg_file = tmp_path / "config.json"
    cfg_file.write_text(
        json.dumps(
            {
                "keyword_weights": {"rust": 2.0, "wasm": 1.5},
                "domain_weights": {"lwn.net": 2.0},
                "half_life_hours": 24,
                "similarity_threshold": 0.7,
                "max_items": 10,
                "include_categories": ["Systems"],
            }
        ),
        encoding="utf-8",
    )
    cfg = load_ranking_config(cfg_file)
    assert cfg.keyword_weights == {"rust": 2.0, "wasm": 1.5}
    assert cfg.half_life_hours == 24.0
    assert cfg.max_items == 10
    assert cfg.include_categories == ["Systems"]
