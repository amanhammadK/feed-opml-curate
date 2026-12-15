"""Topic/domain ranking, recency decay, and cross-posted story collapsing."""

from __future__ import annotations

from datetime import datetime, timezone
from difflib import SequenceMatcher
import json
from pathlib import Path
import re
from urllib.parse import urlparse

from feed_opml_curate.models import DigestResult, FeedItem, RankedItem, RankingConfig
from feed_opml_curate.opml import canonicalize_url

_TOKEN_RE = re.compile(r"[a-z0-9]+")
_NON_ALNUM_RE = re.compile(r"[^a-z0-9\s]+")
_WHITESPACE_RE = re.compile(r"\s+")

_STOPWORDS = frozenset(
    {
        "a",
        "an",
        "and",
        "are",
        "as",
        "at",
        "be",
        "by",
        "for",
        "from",
        "has",
        "have",
        "how",
        "in",
        "into",
        "is",
        "it",
        "its",
        "new",
        "of",
        "on",
        "or",
        "our",
        "out",
        "over",
        "that",
        "the",
        "their",
        "this",
        "to",
        "up",
        "via",
        "was",
        "what",
        "when",
        "why",
        "with",
        "your",
    }
)


def extract_domain(url: str) -> str:
    """Extract normalized lowercase domain name without a leading www. prefix."""
    if not url:
        return ""
    host = (urlparse(url).hostname or "").lower()
    if host.startswith("www."):
        host = host[4:]
    return host


def normalize_title(title: str) -> str:
    """Normalize a headline for similarity comparison."""
    lowered = title.lower().replace("'", "").replace("\u2019", "")
    cleaned = _NON_ALNUM_RE.sub(" ", lowered)
    return _WHITESPACE_RE.sub(" ", cleaned).strip()


def tokenize_title(title: str) -> set[str]:
    """Extract meaningful normalized tokens from a story headline."""
    tokens = _TOKEN_RE.findall(normalize_title(title))
    significant = {tok for tok in tokens if len(tok) >= 2 and tok not in _STOPWORDS}
    if significant:
        return significant
    return set(tokens)


def title_similarity(title_a: str, title_b: str) -> float:
    """Compute a [0.0, 1.0] similarity score between two headlines."""
    norm_a = normalize_title(title_a)
    norm_b = normalize_title(title_b)
    if not norm_a or not norm_b:
        return 0.0
    if norm_a == norm_b:
        return 1.0

    tokens_a = tokenize_title(title_a)
    tokens_b = tokenize_title(title_b)
    union = tokens_a | tokens_b
    intersection = tokens_a & tokens_b

    jaccard = len(intersection) / len(union) if union else 0.0
    overlap_coeff = (
        len(intersection) / min(len(tokens_a), len(tokens_b)) if (tokens_a and tokens_b) else 0.0
    )
    seq_ratio = SequenceMatcher(None, norm_a, norm_b).ratio()

    if not intersection:
        return round(seq_ratio * 0.5, 4)

    # Guard against single-word overlap on very short titles unless sequence is close.
    if min(len(tokens_a), len(tokens_b)) <= 2 and len(intersection) < 2:
        return round(min(jaccard, seq_ratio), 4)

    blended = 0.50 * jaccard + 0.25 * overlap_coeff + 0.25 * seq_ratio
    return round(max(jaccard, blended), 4)


def compute_recency_score(
    published: datetime | None,
    *,
    now: datetime,
    half_life_hours: float = 48.0,
    recency_weight: float = 2.0,
) -> float:
    """Compute exponential half-life recency score for an item."""
    if recency_weight <= 0:
        return 0.0
    if published is None:
        return round(0.35 * recency_weight, 4)

    pub_utc = (
        published.replace(tzinfo=timezone.utc)
        if published.tzinfo is None
        else published.astimezone(timezone.utc)
    )
    now_utc = (
        now.replace(tzinfo=timezone.utc) if now.tzinfo is None else now.astimezone(timezone.utc)
    )
    age_hours = max(0.0, (now_utc - pub_utc).total_seconds() / 3600.0)
    effective_half_life = max(1.0, half_life_hours)
    decay = 0.5 ** (age_hours / effective_half_life)
    return round(recency_weight * decay, 4)


def compute_domain_score(domain: str, domain_weights: dict[str, float]) -> float:
    """Match an item domain against exact or parent-suffix weights."""
    if not domain or not domain_weights:
        return 0.0
    normalized_domain = domain.lower()
    best_weight = 0.0
    best_len = -1
    for rule_domain, weight in domain_weights.items():
        rule = rule_domain.strip().lower()
        if rule.startswith("www."):
            rule = rule[4:]
        if not rule:
            continue
        if (normalized_domain == rule or normalized_domain.endswith("." + rule)) and len(
            rule
        ) > best_len:
            best_len = len(rule)
            best_weight = float(weight)
    return round(best_weight, 4)


def compute_keyword_score(
    item: FeedItem,
    keyword_weights: dict[str, float],
) -> tuple[float, list[str]]:
    """Score an item using weighted keyword/phrase rules across title, tags, and summary."""
    if not keyword_weights:
        return 0.0, []

    title_text = item.title or ""
    body_text = " ".join(part for part in (item.summary, " ".join(item.tags)) if part)
    total = 0.0
    matched: list[str] = []

    for keyword, raw_weight in keyword_weights.items():
        term = keyword.strip()
        if not term:
            continue
        weight = float(raw_weight)
        pattern = re.compile(rf"(?<!\w){re.escape(term)}(?!\w)", re.IGNORECASE)
        if pattern.search(title_text):
            total += weight * 1.5
            matched.append(term)
        elif body_text and pattern.search(body_text):
            total += weight
            matched.append(term)

    return round(total, 4), matched


def _category_matches(item_category: str, patterns: list[str]) -> bool:
    norm_cat = (item_category or "Uncategorized").strip().lower()
    for pat in patterns:
        norm_pat = pat.strip().lower()
        if not norm_pat:
            continue
        if norm_cat == norm_pat or norm_cat.startswith(norm_pat + " / "):
            return True
    return False


def score_item(item: FeedItem, config: RankingConfig, *, now: datetime) -> RankedItem:
    """Compute the composite ranking breakdown for a single FeedItem."""
    domain = extract_domain(item.link) or extract_domain(item.feed_url)
    keyword_score, matched_keywords = compute_keyword_score(item, config.keyword_weights)
    domain_score = compute_domain_score(domain, config.domain_weights)
    recency_score = compute_recency_score(
        item.published,
        now=now,
        half_life_hours=config.half_life_hours,
        recency_weight=config.recency_weight,
    )
    total_score = round(keyword_score + domain_score + recency_score, 4)
    return RankedItem(
        item=item,
        score=total_score,
        keyword_score=keyword_score,
        domain_score=domain_score,
        recency_score=recency_score,
        domain=domain,
        matched_keywords=matched_keywords,
    )


def collapse_duplicates(
    ranked_items: list[RankedItem],
    *,
    similarity_threshold: float = 0.65,
) -> tuple[list[RankedItem], int]:
    """Collapse exact-link and cross-posted similar-title stories into primary clusters."""
    primaries: list[RankedItem] = []
    primary_links: list[str] = []
    collapsed_count = 0

    for candidate in ranked_items:
        cand_link = canonicalize_url(candidate.item.link, ignore_scheme=True)
        matched_primary: RankedItem | None = None

        for idx, primary in enumerate(primaries):
            if cand_link and primary_links[idx] and cand_link == primary_links[idx]:
                matched_primary = primary
                break
            sim = title_similarity(candidate.item.title, primary.item.title)
            if sim >= similarity_threshold:
                matched_primary = primary
                break

        if matched_primary is not None:
            matched_primary.duplicates.append(candidate.item)
            collapsed_count += 1
        else:
            primaries.append(candidate)
            primary_links.append(cand_link)

    return primaries, collapsed_count


def compile_digest(
    items: list[FeedItem],
    config: RankingConfig | None = None,
    *,
    title: str = "Feed Digest",
    errors: list[str] | None = None,
) -> DigestResult:
    """Filter, rank, deduplicate, and assemble items into a DigestResult."""
    cfg = config or RankingConfig()
    now = cfg.now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)

    filtered: list[FeedItem] = []
    for item in items:
        if cfg.include_categories and not _category_matches(item.category, cfg.include_categories):
            continue
        if cfg.exclude_categories and _category_matches(item.category, cfg.exclude_categories):
            continue
        filtered.append(item)

    scored = [score_item(item, cfg, now=now) for item in filtered]

    def _sort_key(ranked: RankedItem) -> tuple[float, float, str]:
        ts = ranked.item.published.timestamp() if ranked.item.published else 0.0
        return (-ranked.score, -ts, ranked.item.title.lower())

    scored.sort(key=_sort_key)

    deduped, collapsed_count = collapse_duplicates(
        scored,
        similarity_threshold=cfg.similarity_threshold,
    )

    selected = [entry for entry in deduped if entry.score >= cfg.min_score]
    if cfg.max_items > 0:
        selected = selected[: cfg.max_items]

    return DigestResult(
        title=title,
        generated_at=now,
        total_fetched=len(items),
        total_collapsed=collapsed_count,
        items=selected,
        errors=list(errors or []),
    )


def load_ranking_config(path: str | Path) -> RankingConfig:
    """Load RankingConfig from a JSON configuration file."""
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError("Ranking configuration JSON must be an object.")

    def _float_map(key: str) -> dict[str, float]:
        val = raw.get(key, {})
        if not isinstance(val, dict):
            raise ValueError(f"Config field '{key}' must be a mapping of string to number.")
        return {str(k): float(v) for k, v in val.items()}

    def _str_list(key: str) -> list[str]:
        val = raw.get(key, [])
        if not isinstance(val, list):
            raise ValueError(f"Config field '{key}' must be a list of strings.")
        return [str(v) for v in val]

    return RankingConfig(
        keyword_weights=_float_map("keyword_weights"),
        domain_weights=_float_map("domain_weights"),
        half_life_hours=float(raw.get("half_life_hours", 48.0)),
        recency_weight=float(raw.get("recency_weight", 2.0)),
        similarity_threshold=float(raw.get("similarity_threshold", 0.65)),
        max_items=int(raw.get("max_items", 30)),
        min_score=float(raw.get("min_score", 0.0)),
        include_categories=_str_list("include_categories"),
        exclude_categories=_str_list("exclude_categories"),
    )
