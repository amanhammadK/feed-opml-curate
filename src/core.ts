const SOURCE_AUTHORITY: Record<string, number> = {
  "reuters.com": 9.5, "apnews.com": 9.5, "bbc.com": 9, "nytimes.com": 9,
  "washingtonpost.com": 8.5, "theguardian.com": 8.5, "wsj.com": 9,
  "arxiv.org": 9.5, "nature.com": 9.5, "science.org": 9.5,
  "techcrunch.com": 7.5, "theverge.com": 7, "arstechnica.com": 7.5,
  "wired.com": 7, "github.com": 8, "stackoverflow.com": 7.5,
  "hackernews.com": 7, "medium.com": 5, "dev.to": 5,
  "reddit.com": 4, "twitter.com": 3, "youtube.com": 4,
};

const TOPIC_KEYWORDS: Record<string, string[]> = {
  "ai-ml": ["ai", "artificial intelligence", "machine learning", "ml", "llm", "gpt", "chatgpt", "openai", "deep learning", "neural", "transformer", "diffusion", "bert", "claude"],
  "web-dev": ["javascript", "typescript", "react", "vue", "angular", "node", "deno", "bun", "webpack", "vite", "css", "html", "nextjs", "svelte"],
  "cloud-infra": ["aws", "azure", "gcp", "kubernetes", "docker", "terraform", "cloud", "serverless", "lambda", "microservice", "devops", "ci/cd"],
  "security": ["security", "vulnerability", "breach", "hack", "ransomware", "zero-day", "exploit", "encryption", "privacy", "gdpr", "cve"],
  "startup": ["startup", "funding", "series", "ipo", "acquisition", "valuation", "vc", "investor", "seed", "unicorn", "billion", "million"],
  "hardware": ["chip", "processor", "gpu", "cpu", "nvidia", "amd", "intel", "apple", "silicon", "quantum", "battery", "ev"],
  "open-source": ["open source", "oss", "github", "git", "foss", "mit license", "apache", "linux", "kernel", "contributor"],
};

const SENTIMENT_WORDS: Record<string, number> = {
  "positive": ["launch", "release", "announce", "breakthrough", "milestone", "success", "growth", "record", "innovation", "improve", "faster", "better", "new", "impressive"],
  "negative": ["crash", "breach", "fail", "layoff", "shutdown", "delay", "controversy", "problem", "bug", "vulnerability", "decline", "loss", "risk", "threat"],
};

function scoreStory(title: string, url: string, publishedAt: string): number {
  let score = 0;

  const t = title.toLowerCase();
  const trending = ["breaking", "launch", "new", "announce", "release", "major", "critical", "exclusive", "first", "record", "breakthrough"];
  const techHot = ["gpt", "llm", "ai", "openai", "google", "apple", "meta", "nvidia", "startup", "funding", "billion"];
  for (const kw of trending) if (t.includes(kw)) score += 3;
  for (const kw of techHot) if (t.includes(kw)) score += 2;

  const hostname = url.replace(/^https?:\/\//, "").split("/")[0];
  const authority = Object.entries(SOURCE_AUTHORITY).find(([k]) => hostname.includes(k))?.[1] || 5;
  score += authority * 0.5;

  if (publishedAt) {
    const pubDate = new Date(publishedAt);
    const ageHours = (Date.now() - pubDate.getTime()) / (1000 * 60 * 60);
    const recencyScore = Math.max(0, 10 - ageHours * 0.5);
    score += recencyScore;
  }

  if (t.length > 30 && t.length < 100) score += 1;
  if (t.includes("?")) score += 1;
  if (t.includes(":")) score += 0.5;

  return Math.round(score * 10) / 10;
}

function clusterByTopic(stories: { title: string; url: string; score: number }[]): Record<string, { title: string; url: string; score: number }[]> {
  const clusters: Record<string, { title: string; url: string; score: number }[]> = {};

  for (const story of stories) {
    const lower = story.title.toLowerCase();
    let bestTopic = "general";
    let bestMatches = 0;

    for (const [topic, keywords] of Object.entries(TOPIC_KEYWORDS)) {
      const matches = keywords.filter(kw => lower.includes(kw)).length;
      if (matches > bestMatches) {
        bestMatches = matches;
        bestTopic = topic;
      }
    }

    if (!clusters[bestTopic]) clusters[bestTopic] = [];
    clusters[bestTopic].push(story);
  }

  for (const topic of Object.keys(clusters)) {
    clusters[topic].sort((a, b) => b.score - a.score);
  }

  return clusters;
}

function analyzeTopicSentiment(stories: { title: string }[]): { score: number; label: string; positiveCount: number; negativeCount: number } {
  let positiveCount = 0;
  let negativeCount = 0;

  for (const story of stories) {
    const lower = story.title.toLowerCase();
    const posMatches = SENTIMENT_WORDS.positive.filter(w => lower.includes(w)).length;
    const negMatches = SENTIMENT_WORDS.negative.filter(w => lower.includes(w)).length;
    if (posMatches > negMatches) positiveCount++;
    else if (negMatches > posMatches) negativeCount++;
  }

  const total = stories.length || 1;
  const score = (positiveCount - negativeCount) / total;
  const label = score > 0.2 ? "positive" : score < -0.2 ? "negative" : "neutral";

  return { score: Math.round(score * 100) / 100, label, positiveCount, negativeCount };
}

function generateDigest(
  clusters: Record<string, { title: string; url: string; score: number }[]>,
  topics: string[],
  maxPerTopic: number
): string {
  const lines: string[] = [];
  lines.push("# News Digest");
  lines.push(`Topics: ${topics.join(", ")}`);
  lines.push(`Generated: ${new Date().toISOString().split("T")[0]}`);
  lines.push("");

  const sortedTopics = Object.entries(clusters)
    .sort(([, a], [, b]) => b[0].length - a[0].length)
    .sort(([, a], [, b]) => b.reduce((sum, s) => sum + s.score, 0) - a.reduce((sum, s) => sum + s.score, 0));

  let rank = 1;
  for (const [topic, stories] of sortedTopics) {
    const sentiment = analyzeTopicSentiment(stories);
    const emoji = sentiment.label === "positive" ? "[+]" : sentiment.label === "negative" ? "[-]" : "[~]";
    lines.push(`## ${topic.charAt(0).toUpperCase() + topic.slice(1)} ${emoji}`);
    lines.push(`Sentiment: ${sentiment.label} (${sentiment.positiveCount} positive, ${sentiment.negativeCount} negative)`);
    lines.push("");

    for (const story of stories.slice(0, maxPerTopic)) {
      lines.push(`${rank}. ${story.title}`);
      if (story.url) lines.push(`   ${story.url}`);
      rank++;
    }
    lines.push("");
  }

  return lines.join("\n").trim();
}

export async function processItem(input: string, params: any = {}): Promise<any> {
  let topics: string[] = ["ai-ml"];
  let maxItems = 5;
  let format = "markdown";

  try {
    const parsed = JSON.parse(input);
    topics = parsed.topics
      ? (Array.isArray(parsed.topics) ? parsed.topics : String(parsed.topics).split(",").map((s: string) => s.trim()))
      : topics;
    maxItems = Number(parsed.maxItems) || maxItems;
    format = parsed.format || format;
  } catch {
    const t = input.split(",").map(s => s.trim()).filter(Boolean);
    if (t.length > 0) topics = t;
  }

  const stories = (params.stories || []).map((s: any) => ({
    title: s.title || "",
    url: s.url || "",
    score: scoreStory(s.title || "", s.url || "", s.publishedAt || ""),
  }));

  stories.sort((a: any, b: any) => b.score - a.score);
  const topStories = stories.slice(0, maxItems);

  const clusters = clusterByTopic(topStories);
  const sentimentByTopic: Record<string, any> = {};
  for (const [topic, topicStories] of Object.entries(clusters)) {
    sentimentByTopic[topic] = analyzeTopicSentiment(topicStories);
  }

  const digest = generateDigest(clusters, topics, params.maxPerTopic || 3);

  return {
    status: "completed", input,
    topics,
    totalFetched: stories.length,
    includedInDigest: topStories.length,
    digest,
    topicsClustered: Object.keys(clusters).length,
    sentimentByTopic,
    topStories: topStories.slice(0, 5).map((s: any) => ({ title: s.title, url: s.url, score: s.score })),
    timestamp: new Date().toISOString(),
  };
}
