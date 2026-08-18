# news-digest-workflow

Automated news digest from Hacker News with AI summarization

## Quick Start

```bash
npm install
cp .env.example .env
# Edit .env with your credentials
npm run dev
```

## Environment Variables

| Variable | Required |
|----------|----------|
| `OPENAI_API_KEY` | Required |

Copy `.env.example` to `.env` and fill in values.


## Tools

- **fetch_news** — Fetch top stories from Hacker News
- **summarize** — Summarize articles with AI
- **publish** — Publish digest as Markdown

## Docker

```bash
docker build -t news-digest-workflow .
docker run -p 8080:8080 --env-file .env news-digest-workflow
```

## Health Check

```bash
curl http://localhost:8080/health
```

## API

Connect via MCP protocol:
- **SSE endpoint:** `http://localhost:8080/sse`
- **Message endpoint:** `http://localhost:8080/message`

## License

MIT
