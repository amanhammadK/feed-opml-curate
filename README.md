# feed-opml-curate

OPML subscription auditor and local RSS/Atom digest compiler with topic ranking, duplicate collapsing, and Markdown/HTML newsletter output.

`feed-opml-curate` runs on Python 3.10+ using only the Python standard library. It works both offline (against local OPML and XML files) and over HTTP(S).

## Capabilities

- **OPML 1.0 and 2.0 parsing and auditing:** validates document structure (`<head>`, `<body>`, versions, missing `xmlUrl`), normalizes URLs to flag duplicates across scheme/port/tracking parameters (`utm_*`, `fbclid`, `gclid`, `ref`), reports category counts, optionally probes live or `file://` feeds concurrently, and exports clean deduplicated OPML 2.0 files.
- **RSS 1.0/2.0 and Atom 1.0 ingestion:** parses RFC 2822 and ISO 8601 dates, strips HTML/script tags into clean excerpts, and loads local files, `file://` URIs, or HTTP(S) feeds concurrently.
- **Deterministic ranking and story collapsing:** scores articles by weighted keyword/phrase rules (title boost + summary/tag matches, positive or negative weights), domain rules (exact and parent-domain matching), and exponential half-life recency decay. Collapses exact-link duplicates and cross-posted stories using hybrid token-Jaccard and sequence title similarity while retaining secondary links under "Also covered by".
- **Newsletter output:** compiles grouped or flat digests in Markdown, self-contained HTML5 (with strict HTML escaping and URL scheme sanitization), or structured JSON.

## Architecture

```
                  +-----------------------------+
                  |  OPML 1.0 / 2.0  |  Direct  |
                  |  Subscription    |  Feeds   |
                  +--------+---------+----+-----+
                           |              |
                           v              |
                    [ opml.py ]           |
             validate / canonicalize      |
             audit / export clean OPML    |
                           |              |
                           +------+-------+
                                  |
                                  v
                           [ feeds.py ]
              concurrent HTTP / file:// / local XML
                   RSS 2.0 + RSS 1.0 + Atom 1.0
                                  |
                                  v
                          [ ranking.py ]
             keyword weights + domain weights + recency
                  title-similarity story collapsing
                                  |
                                  v
                         [ formatter.py ]
                   Markdown  |  HTML5  |  JSON
```

## Installation

```bash
pip install git+https://github.com/amanhammadK/feed-opml-curate.git
```

For local development:

```bash
git clone https://github.com/amanhammadK/feed-opml-curate.git
cd feed-opml-curate
pip install -e .
```

## Usage

### 1. Audit an OPML subscription file

Validate structure, detect duplicate URLs across HTTP/HTTPS or tracking parameters, probe feed health, and export a cleaned OPML 2.0 file:

```bash
feed-opml-curate audit subscriptions.opml --check-urls --export-clean clean.opml
```

Sample output:

```text
OPML Audit: PASS
Source: subscriptions.opml
OPML Version: 2.0
Feeds: 14 total, 13 unique
Issues: 0 error(s), 2 warning(s)

Categories:
  - Engineering / Databases: 4
  - Engineering / Systems: 6
  - Security: 4

Duplicate Feed Groups:
  - https://lwn.net/Headlines/rss, http://lwn.net/Headlines/rss/?utm_source=reader

URL Probes: 13/13 reachable
  [OK] https://lwn.net/Headlines/rss (15 items)
  [OK] https://lobste.rs/rss (25 items)

Issues:
  [WARNING] INSECURE_SCHEME: Feed 'LWN Mirror' uses plain HTTP instead of HTTPS.
  [WARNING] DUPLICATE_URL: Duplicate feed subscription detected (2 entries): ...
```

Use `--strict` in CI to exit with status `1` on warnings as well as errors, or `--format json` for machine-readable output.

### 2. Inspect feed categories

```bash
feed-opml-curate groups subscriptions.opml
```

### 3. Compile a ranked Markdown or HTML digest

Compile from an OPML file, direct local XML files, or live feed URLs with keyword/domain weights:

```bash
feed-opml-curate compile \
  --opml subscriptions.opml \
  --keyword "sqlite=2.5" \
  --keyword "python=2.0" \
  --keyword "sponsored=-4.0" \
  --domain "lwn.net=2.0" \
  --half-life 36 \
  --similarity 0.65 \
  --max-items 20 \
  --show-scores \
  --title "Weekly Systems Digest" \
  --format markdown \
  --output digest.md
```

Sample Markdown output:

```markdown
# Weekly Systems Digest

Generated: 2026-12-15 12:00 UTC | Stories: 12 | Fetched: 64 | Duplicates collapsed: 5

## Engineering / Databases

- **[SQLite WAL Internals Explained](https://systems.example.com/sqlite-wal)**
  _Systems Weekly | by Ada Lovelace | 2026-12-15 10:00 UTC | score 5.69 [sqlite]_
  Deep dive into write-ahead logging & checkpoints.
  Also covered by: [Database Mirror](https://mirror.example.org/sqlite-wal-overview)
```

To generate a standalone HTML newsletter, pass `--format html --output digest.html`.

### Ranking configuration file (`--config`)

Repeated weighting rules can be stored in a JSON file and overridden on the command line:

```json
{
  "keyword_weights": {
    "sqlite": 2.5,
    "python": 2.0,
    "linux": 1.5,
    "sponsored": -5.0
  },
  "domain_weights": {
    "lwn.net": 2.0,
    "sqlite.org": 1.8
  },
  "half_life_hours": 48.0,
  "recency_weight": 2.0,
  "similarity_threshold": 0.65,
  "max_items": 25,
  "min_score": 0.5,
  "include_categories": ["Engineering"],
  "exclude_categories": ["Marketing"]
}
```

## CLI Reference

| Command | Key Flags | Description |
| --- | --- | --- |
| `audit <opml>` | `--check-urls`, `--timeout`, `--workers`, `--format text\|json`, `--export-clean PATH`, `--strict` | Validate OPML structure, find duplicate or broken feeds, and optionally write clean OPML 2.0. Exits `1` on errors (or warnings with `--strict`). |
| `groups <opml>` | `--format text\|json` | Print subscriptions grouped by OPML category path. |
| `compile` | `--opml PATH`, `--feed SRC`, `--config JSON`, `--keyword TERM=W`, `--domain HOST=W`, `--half-life H`, `--recency-weight W`, `--similarity T`, `--max-items N`, `--min-score S`, `--category CAT`, `--exclude-category CAT`, `--format markdown\|html\|json`, `--flat`, `--show-scores`, `--title STR`, `--output PATH` | Fetch/parse feeds, rank entries, collapse cross-posted stories, and render a digest. |

## Development

```bash
pip install -e . pytest ruff
ruff format --check src tests
ruff check src tests
pytest -q
python -m feed_opml_curate --help
```

## License

MIT License. See [LICENSE](LICENSE).
