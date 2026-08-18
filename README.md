# News Digest Workflow

[![License: Commercial](https://img.shields.io/badge/License-Commercial-red.svg)](LICENSE)
[![Node.js 18+](https://img.shields.io/badge/Node.js-18+-green.svg)](https://nodejs.org/)
[![TypeScript](https://img.shields.io/badge/TypeScript-5.3+-blue.svg)](https://www.typescriptlang.org/)
[![MCP Compatible](https://img.shields.io/badge/MCP-Compatible-green.svg)](https://modelcontextprotocol.io/)

Enterprise-grade automated news curation and digest generation from Hacker News with topic clustering, sentiment analysis, trend detection, duplicate removal, and AI-powered summarization. Delivered as an MCP server for content automation workflows.

## Features

- **Multi-Topic Curation** — Configurable topic tracking: AI/ML, web dev, cloud infrastructure, security, startups, hardware, open source, space, climate, biotech
- **Smart Scoring** — Multi-factor story scoring based on trending keywords, source authority, recency, and engagement signals
- **Topic Clustering** — Jaccard and cosine similarity-based story grouping by topic
- **Sentiment Analysis** — Per-topic sentiment scoring (positive/negative/neutral)
- **Trend Detection** — Emerging, declining, and stable trend identification across time windows
- **Duplicate Detection** — Text similarity-based deduplication across stories
- **Source Authority** — 60+ pre-configured domain authority scores for credibility ranking
- **Markdown Export** — Structured digest output with topic sections and sentiment indicators
- **AI Summarization** — LLM-powered concise digest generation

## Architecture

```
news-digest-workflow/
├── src/
│   ├── core.ts            # Scoring, clustering, sentiment, trends, deduplication
│   ├── workflow.ts        # Pipeline orchestration
│   ├── activities/
│   │   ├── index.ts       # Activity implementations (fetch, summarize, publish)
│   │   └── llm.ts         # LLM integration for summarization
│   ├── llm.ts             # OpenAI API client
│   ├── mcpServer.ts       # MCP tool definitions and routing
│   └── index.ts           # Express server with SSE transport
├── tests/
├── Dockerfile
└── tsconfig.json
```

### Pipeline Flow

```
┌──────────────┐    ┌──────────────┐    ┌──────────────┐    ┌──────────────┐
│   Fetch      │ →  │   Score &    │ →  │   Cluster    │ →  │  Summarize   │
│   Stories    │    │   Rank       │    │   by Topic   │    │   (LLM)      │
│   (HN API)   │    │              │    │              │    │              │
└──────────────┘    └──────────────┘    └──────────────┘    └──────────────┘
                                                ↓
                                        ┌──────────────┐
                                        │   Publish    │
                                        │   (Markdown) │
                                        └──────────────┘
```

## Installation

### Prerequisites

- Node.js 18+
- npm

### Setup

```bash
# Clone the repository
git clone <repository-url>
cd news-digest-workflow

# Install dependencies
npm install

# Copy environment configuration
cp .env.example .env
# Edit .env with your credentials
```

### Docker

```bash
docker build -t news-digest-workflow .
docker run -p 8080:8080 --env-file .env news-digest-workflow
```

## Usage

### Start the Server

```bash
npm run dev
# or
npm start
```

The server starts on port `8080` by default.

### Health Check

```bash
curl http://localhost:8080/health
```

### MCP Integration

Connect via SSE:

- **SSE Endpoint:** `http://localhost:8080/sse`
- **Message Endpoint:** `http://localhost:8080/message`

## API

### MCP Tools

#### `create_digest`

Builds a news digest from Hacker News sources with AI summarization.

**Parameters:**

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| `topics` | string | Yes | Comma-separated topics (e.g., `ai-ml,web-dev,security`) |
| `maxItems` | number | No | Maximum stories to include (default: 5) |

**Response:**

```json
{
  "status": "completed",
  "topics": ["ai-ml", "security"],
  "totalFetched": 45,
  "includedInDigest": 10,
  "clusters": {
    "ai-ml": [{ "title": "GPT-5 Released", "url": "...", "score": 42.5 }],
    "security": [{ "title": "Critical CVE Found", "url": "...", "score": 38.2 }]
  },
  "sentimentByTopic": {
    "ai-ml": { "score": 0.3, "label": "positive", "positiveCount": 8, "negativeCount": 2 }
  },
  "trends": {
    "emerging": ["ai-ml"],
    "declining": [],
    "stable": ["web-dev"]
  },
  "markdown": "# News Digest\n## AI/ML [+]\n..."
}
```

## Topic Categories

| Topic | Keywords |
|-------|----------|
| AI/ML | ai, artificial intelligence, machine learning, llm, gpt, neural, transformer |
| Web Dev | javascript, typescript, react, vue, node, nextjs, svelte |
| Cloud/Infra | aws, azure, gcp, kubernetes, docker, terraform, serverless |
| Security | security, vulnerability, breach, ransomware, zero-day, encryption |
| Startup | startup, funding, series, ipo, acquisition, valuation, unicorn |
| Hardware | chip, processor, gpu, cpu, nvidia, amd, intel, apple silicon |
| Open Source | open source, oss, github, git, linux, kernel |
| Space | spacex, nasa, rocket, satellite, mars, orbit |
| Climate | climate, sustainability, renewable, carbon, solar, wind |
| Biotech | biotech, crispr, gene, pharmaceutical, drug, fda, vaccine |

## Source Authority Tiers

| Tier | Score | Domains |
|------|-------|---------|
| Premium | 9–10 | reuters.com, apnews.com, arxiv.org, nature.com, mit.edu |
| High | 8–9 | bbc.com, nytimes.com, github.com, bloomberg.com |
| Medium | 6–8 | techcrunch.com, wired.com, venturebeat.com |
| Standard | 5–6 | medium.com, dev.to, youtube.com |
| Low | 3–5 | reddit.com, twitter.com, dailymail.co.uk |

## Story Scoring Algorithm

Multi-factor scoring:

| Factor | Weight |
|--------|--------|
| Trending keywords (breaking, launch, new) | +3 per match |
| Tech hot topics (gpt, llm, ai, nvidia) | +2 per match |
| Source authority | +0.5 × authority score |
| Recency (within 48h) | +10 → 0 decay |
| Title quality (length, punctuation) | +1–2 |

## Trend Detection

| Trend | Criteria |
|-------|----------|
| Emerging | 1.5× increase in recent 12h vs previous 48h |
| Declining | 1.5× decrease in recent 12h vs previous 48h |
| Stable | No significant change |

## Environment Variables

| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `PORT` | No | `8080` | Server port |
| `OPENAI_API_KEY` | Yes | — | OpenAI API key for summarization |
| `OPENAI_BASE_URL` | No | `https://api.openai.com/v1` | OpenAI API base URL |
| `OPENAI_MODEL` | No | `gpt-4o-mini` | OpenAI model for summarization |

## Testing

```bash
npm test
```

## License

MIT License. See [LICENSE](LICENSE) for details.
