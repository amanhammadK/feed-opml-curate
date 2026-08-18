const SOURCE_AUTHORITY: Record<string, number> = {
  "reuters.com": 9.5, "apnews.com": 9.5, "bbc.com": 9, "nytimes.com": 9,
  "washingtonpost.com": 8.5, "theguardian.com": 8.5, "wsj.com": 9,
  "arxiv.org": 9.5, "nature.com": 9.5, "science.org": 9.5,
  "techcrunch.com": 7.5, "theverge.com": 7, "arstechnica.com": 7.5,
  "wired.com": 7, "github.com": 8, "stackoverflow.com": 7.5,
  "hackernews.com": 7, "medium.com": 5, "dev.to": 5,
  "thenewstack.io": 7, "infoworld.com": 7, "zdnet.com": 7,
  "engadget.com": 6.5, "gizmodo.com": 6, "tomsguide.com": 6,
  "venturebeat.com": 7, "protocol.com": 7.5, "stratechery.com": 8,
  "anandtech.com": 8.5, "semianalysis.com": 8.5, "platformer.news": 7,
  "bloomberg.com": 9, "ft.com": 9, "economist.com": 9,
  "cnbc.com": 8, "wsj.com": 9, "marketwatch.com": 7.5,
  "politico.com": 8, "axios.com": 7.5, "thehill.com": 7,
  "npr.org": 8.5, "pbs.org": 8.5, "apnews.com": 9.5,
  "cnn.com": 7.5, "foxnews.com": 6, "msnbc.com": 6.5,
  "usatoday.com": 7, "latimes.com": 7.5, "nypost.com": 6,
  "dailymail.co.uk": 4, "mirror.co.uk": 4, "sun.co.uk": 3.5,
  "sciencedaily.com": 6.5, "phys.org": 6.5, "techxplore.com": 6,
  "mit.edu": 9, "stanford.edu": 9, "harvard.edu": 9,
  "ieee.org": 8.5, "acm.org": 8.5, "dl.acm.org": 8,
  "springer.com": 8.5, "elsevier.com": 8.5, "wiley.com": 8,
  "reddit.com": 4, "twitter.com": 3, "youtube.com": 5,
  "substack.com": 6, "ghost.io": 5, "notion.so": 5,
  "arstechnica.com": 7.5, "extremetech.com": 6, "howtogeek.com": 6,
  "liliputing.com": 5.5, "notebookcheck.net": 7, "videocardz.com": 6,
  "videocardz.com": 6, "tomshardware.com": 7, "pcworld.com": 7,
  "digitaltrends.com": 6, "androidauthority.com": 6.5, "9to5mac.com": 6,
  "9to5google.com": 6, "appleinsider.com": 6, "macrumors.com": 5.5,
};

const TOPIC_KEYWORDS: Record<string, string[]> = {
  "ai-ml": ["ai", "artificial intelligence", "machine learning", "ml", "llm", "gpt", "chatgpt", "neural", "transformer", "diffusion", "deep learning", "openai", "anthropic", "claude", "gemini"],
  "web-dev": ["javascript", "typescript", "react", "vue", "angular", "node", "deno", "bun", "webpack", "vite", "css", "html", "nextjs", "svelte", "remix"],
  "cloud-infra": ["aws", "azure", "gcp", "kubernetes", "docker", "terraform", "serverless", "cloud", "devops", "ci/cd", "lambda", "microservices"],
  "security": ["security", "vulnerability", "breach", "hack", "ransomware", "zero-day", "exploit", "encryption", "privacy", "gdpr", "cve"],
  "startup": ["startup", "funding", "series", "ipo", "acquisition", "valuation", "vc", "investor", "seed", "unicorn", "billion"],
  "hardware": ["chip", "processor", "gpu", "cpu", "nvidia", "amd", "intel", "apple", "silicon", "quantum", "battery", "ev"],
  "open-source": ["open source", "oss", "github", "git", "foss", "mit license", "apache", "linux", "kernel", "contributor"],
  "space": ["spacex", "nasa", "rocket", "satellite", "mars", "orbit", "launch", "space", "telescope", "orbit"],
  "climate": ["climate", "sustainability", "renewable", "carbon", "solar", "wind", "green", "pollution", "emissions"],
  "biotech": ["biotech", "crispr", "gene", "pharmaceutical", "drug", "fda", "clinical", "vaccine", "mrna", "protein"],
};

const SENTIMENT_POSITIVE = [
  "launch", "release", "announce", "breakthrough", "milestone", "success",
  "growth", "record", "innovation", "improve", "faster", "better", "new",
  "impressive", "revenue", "profit", "funding", "partnership", "launch",
];
const SENTIMENT_NEGATIVE = [
  "crash", "breach", "fail", "layoff", "shutdown", "delay",
  "controversy", "problem", "bug", "vulnerability", "decline", "loss",
  "risk", "threat", "outage", "scandal", "lawsuit", "recall",
];

function tokenize(text: string): string[] {
  return text.toLowerCase().replace(/[^a-z0-9\s-]/g, "").split(/\s+/).filter(w => w.length > 2);
}

function jaccardSimilarity(a: string[], b: string[]): number {
  const setA = new Set(a);
  const setB = new Set(b);
  let intersection = 0;
  for (const x of setA) if (setB.has(x)) intersection++;
  const union = setA.size + setB.size - intersection;
  return union === 0 ? 0 : intersection / union;
}

function cosineSimilarity(a: string[], b: string[]): number {
  const freqA: Record<string, number> = {};
  const freqB: Record<string, number> = {};
  for (const w of a) freqA[w] = (freqA[w] || 0) + 1;
  for (const w of b) freqB[w] = (freqB[w] || 0) + 1;
  let dot = 0, normA = 0, normB = 0;
  for (const w of new Set([...Object.keys(freqA), ...Object.keys(freqB)])) {
    dot += (freqA[w] || 0) * (freqB[w] || 0);
    normA += (freqA[w] || 0) ** 2;
    normB += (freqB[w] || 0) ** 2;
  }
  const denom = Math.sqrt(normA) * Math.sqrt(normB);
  return denom === 0 ? 0 : dot / denom;
}

function computeTextSimilarity(a: string, b: string): number {
  const tokensA = tokenize(a);
  const tokensB = tokenize(b);
  const jac = jaccardSimilarity(tokensA, tokensB);
  const cos = cosineSimilarity(tokensA, tokensB);
  return jac * 0.4 + cos * 0.6;
}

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

    if (bestMatches === 0) {
      for (const [existingTopic, existingStories] of Object.entries(clusters)) {
        for (const existing of existingStories.slice(0, 3)) {
          const sim = computeTextSimilarity(story.title, existing.title);
          if (sim > 0.4) {
            bestTopic = existingTopic;
            break;
          }
        }
        if (bestTopic !== "general") break;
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
    const posMatches = SENTIMENT_POSITIVE.filter(w => lower.includes(w)).length;
    const negMatches = SENTIMENT_NEGATIVE.filter(w => lower.includes(w)).length;
    if (posMatches > negMatches) positiveCount++;
    else if (negMatches > posMatches) negativeCount++;
  }

  const total = stories.length || 1;
  const score = (positiveCount - negativeCount) / total;
  const label = score > 0.2 ? "positive" : score < -0.2 ? "negative" : "neutral";

  return { score: Math.round(score * 100) / 100, label, positiveCount, negativeCount };
}

function detectTrends(stories: { title: string; publishedAt?: string }[]): { emerging: string[]; declining: string[]; stable: string[] } {
  const now = Date.now();
  const recentCutoff = now - 12 * 60 * 60 * 1000;
  const olderCutoff = now - 48 * 60 * 60 * 1000;

  const recentStories = stories.filter(s => s.publishedAt && new Date(s.publishedAt).getTime() > recentCutoff);
  const olderStories = stories.filter(s => {
    if (!s.publishedAt) return false;
    const t = new Date(s.publishedAt).getTime();
    return t > olderCutoff && t <= recentCutoff;
  });

  const countTopics = (list: { title: string }[]): Record<string, number> => {
    const counts: Record<string, number> = {};
    for (const s of list) {
      const lower = s.title.toLowerCase();
      for (const [topic, keywords] of Object.entries(TOPIC_KEYWORDS)) {
        if (keywords.some(kw => lower.includes(kw))) {
          counts[topic] = (counts[topic] || 0) + 1;
        }
      }
    }
    return counts;
  };

  const recentCounts = countTopics(recentStories);
  const olderCounts = countTopics(olderStories);

  const emerging: string[] = [];
  const declining: string[] = [];
  const stable: string[] = [];

  for (const topic of Object.keys({ ...recentCounts, ...olderCounts })) {
    const r = recentCounts[topic] || 0;
    const o = olderCounts[topic] || 0;
    if (r > o * 1.5 && r >= 2) emerging.push(topic);
    else if (o > r * 1.5 && o >= 2) declining.push(topic);
    else if (r > 0 || o > 0) stable.push(topic);
  }

  return { emerging, declining, stable };
}

function detectDuplicates(stories: { title: string; url: string; score: number }[]): { title: string; url: string; score: number; duplicates: string[] }[] {
  const merged: { title: string; url: string; score: number; duplicates: string[] }[] = [];
  const used = new Set<number>();

  for (let i = 0; i < stories.length; i++) {
    if (used.has(i)) continue;
    const group = { ...stories[i], duplicates: [] as string[] };

    for (let j = i + 1; j < stories.length; j++) {
      if (used.has(j)) continue;
      const sim = computeTextSimilarity(stories[i].title, stories[j].title);
      if (sim > 0.6) {
        group.duplicates.push(stories[j].title);
        used.add(j);
      }
    }
    merged.push(group);
    used.add(i);
  }

  return merged;
}

function classifyCategory(title: string): string {
  const lower = title.toLowerCase();
  const categories: Record<string, string[]> = {
    "Technology": ["ai", "software", "hardware", "chip", "programming", "code", "api", "cloud", "data", "cyber"],
    "Business": ["funding", "ipo", "revenue", "profit", "acquisition", "merger", "startup", "valuation"],
    "Science": ["research", "study", "discovery", "experiment", "physics", "chemistry", "biology", "space"],
    "Politics": ["election", "policy", "congress", "senate", "president", "regulation", "law"],
    "Health": ["health", "medical", "drug", "vaccine", "hospital", "patient", "disease"],
    "Environment": ["climate", "environment", "sustainability", "carbon", "renewable", "pollution"],
    "Entertainment": ["movie", "game", "music", "streaming", "content", "media"],
    "Sports": ["game", "match", "tournament", "championship", "team", "player", "score"],
  };

  let bestCategory = "General";
  let bestScore = 0;
  for (const [cat, keywords] of Object.entries(categories)) {
    const matches = keywords.filter(kw => lower.includes(kw)).length;
    if (matches > bestScore) {
      bestScore = matches;
      bestCategory = cat;
    }
  }
  return bestCategory;
}

function generateSummary(stories: { title: string; url: string; score: number }[], topic: string): string {
  if (stories.length === 0) return "No stories in this topic.";
  const topStories = stories.slice(0, 3);
  const headlines = topStories.map(s => s.title).join("; ");
  return `Top ${topic} stories: ${headlines}. ${stories.length} total stories tracked.`;
}

function formatRecency(publishedAt?: string): string {
  if (!publishedAt) return "unknown";
  const hours = (Date.now() - new Date(publishedAt).getTime()) / (1000 * 60 * 60);
  if (hours < 1) return "just now";
  if (hours < 24) return `${Math.round(hours)}h ago`;
  return `${Math.round(hours / 24)}d ago`;
}

function exportToMarkdown(
  clusters: Record<string, { title: string; url: string; score: number }[]>,
  sentimentByTopic: Record<string, any>,
  trends: { emerging: string[]; declining: string[]; stable: string[] },
): string {
  const lines: string[] = [];
  lines.push("# News Digest");
  lines.push(`Generated: ${new Date().toISOString().split("T")[0]}`);
  lines.push("");

  lines.push("## Trends");
  if (trends.emerging.length) lines.push(`Emerging: ${trends.emerging.join(", ")}`);
  if (trends.declining.length) lines.push(`Declining: ${trends.declining.join(", ")}`);
  if (trends.stable.length) lines.push(`Stable: ${trends.stable.join(", ")}`);
  lines.push("");

  const sortedTopics = Object.entries(clusters)
    .sort(([, a], [, b]) => b.length - a.length);

  for (const [topic, stories] of sortedTopics) {
    const sent = sentimentByTopic[topic];
    const emoji = sent?.label === "positive" ? "[+]" : sent?.label === "negative" ? "[-]" : "[~]";
    lines.push(`## ${topic.charAt(0).toUpperCase() + topic.slice(1)} ${emoji}`);
    lines.push(`Sentiment: ${sent?.label || "neutral"} (${sent?.positiveCount || 0} positive, ${sent?.negativeCount || 0} negative)`);
    lines.push("");

    for (const story of stories.slice(0, 5)) {
      lines.push(`- **${story.title}**`);
      if (story.url) lines.push(`  ${story.url}`);
    }
    lines.push("");
  }

  return lines.join("\n");
}

export async function processItem(input: string, params: any = {}): Promise<any> {
  let topics: string[] = ["ai-ml"];
  let maxItems = 5;
  let format = "markdown";

  try {
    const parsed = JSON.parse(input);
    topics = parsed.topics || topics;
    maxItems = Number(parsed.maxItems) || maxItems;
    format = parsed.format || format;
  } catch {
    const t = input.split(",").map((s: string) => s.trim()).filter(Boolean);
    if (t.length > 0) topics = t;
  }

  const stories = (params.stories || []).map((s: any) => ({
    title: s.title || "",
    url: s.url || "",
    publishedAt: s.publishedAt || "",
    score: scoreStory(s.title || "", s.url || "", s.publishedAt || ""),
  }));

  stories.sort((a: any, b: any) => b.score - a.score);
  const topStories = stories.slice(0, maxItems);

  const clusters = clusterByTopic(topStories);
  const sentimentByTopic: Record<string, any> = {};
  for (const [topic, topicStories] of Object.entries(clusters)) {
    sentimentByTopic[topic] = analyzeTopicSentiment(topicStories);
  }

  const trends = detectTrends(stories);
  const deduplicated = detectDuplicates(topStories);
  const categories = deduplicated.map(s => ({ ...s, category: classifyCategory(s.title) }));

  const summaries: Record<string, string> = {};
  for (const [topic, topicStories] of Object.entries(clusters)) {
    summaries[topic] = generateSummary(topicStories, topic);
  }

  const markdown = exportToMarkdown(clusters, sentimentByTopic, trends);

  return {
    status: "completed",
    input,
    topics,
    totalFetched: stories.length,
    includedInDigest: topStories.length,
    clusters,
    sentimentByTopic,
    trends,
    deduplicatedCount: deduplicated.length,
    duplicatesRemoved: stories.length - deduplicated.length,
    categories,
    summaries,
    markdown,
    topStories: topStories.slice(0, 5).map((s: any) => ({
      title: s.title, url: s.url, score: s.score,
      recency: formatRecency(s.publishedAt),
      category: classifyCategory(s.title),
    })),
    timestamp: new Date().toISOString(),
  };
}

function computeRelevanceScore(
  title: string,
  url: string,
  publishedAt: string,
  topics: string[],
  recencyDecayHours: number = 48,
): number {
  let relevance = scoreStory(title, url, publishedAt);
  const lower = title.toLowerCase();
  let topicMatchBonus = 0;
  for (const topic of topics) {
    const keywords = TOPIC_KEYWORDS[topic] || [];
    const matches = keywords.filter(kw => lower.includes(kw)).length;
    topicMatchBonus += matches * 2;
  }
  relevance += topicMatchBonus;
  if (publishedAt) {
    const ageHours = (Date.now() - new Date(publishedAt).getTime()) / (1000 * 60 * 60);
    const decay = Math.exp(-ageHours / recencyDecayHours);
    relevance *= decay;
  }
  return Math.round(relevance * 100) / 100;
}

function analyzeSourceDiversity(stories: { url: string }[]): { uniqueDomains: number; topDomains: Record<string, number>; diversityScore: number } {
  const domainCounts: Record<string, number> = {};
  for (const story of stories) {
    const hostname = story.url.replace(/^https?:\/\//, "").split("/")[0];
    domainCounts[hostname] = (domainCounts[hostname] || 0) + 1;
  }
  const total = stories.length || 1;
  const uniqueDomains = Object.keys(domainCounts).length;
  const sortedDomains = Object.entries(domainCounts).sort(([, a], [, b]) => b - a);
  const topDomains = Object.fromEntries(sortedDomains.slice(0, 10));
  const shannonEntropy = -Object.values(domainCounts).reduce((sum, count) => {
    const p = count / total;
    return sum + (p > 0 ? p * Math.log2(p) : 0);
  }, 0);
  const maxEntropy = Math.log2(uniqueDomains || 1);
  const diversityScore = maxEntropy > 0 ? Math.round((shannonEntropy / maxEntropy) * 100) / 100 : 0;
  return { uniqueDomains, topDomains, diversityScore };
}

function computeWordFrequency(stories: { title: string }[]): Array<{ word: string; count: number; frequency: number }> {
  const wordCounts: Record<string, number> = {};
  let totalWords = 0;
  const stopWords = new Set(["the", "a", "an", "is", "are", "was", "were", "be", "been", "being",
    "have", "has", "had", "do", "does", "did", "will", "would", "could", "should", "may",
    "might", "shall", "can", "need", "dare", "ought", "used", "to", "of", "in", "for",
    "on", "with", "at", "by", "from", "as", "into", "through", "during", "before", "after",
    "above", "below", "between", "out", "off", "over", "under", "again", "further", "then",
    "once", "here", "there", "when", "where", "why", "how", "all", "each", "every", "both",
    "few", "more", "most", "other", "some", "such", "no", "nor", "not", "only", "own",
    "same", "so", "than", "too", "very", "just", "because", "but", "and", "or", "if",
    "while", "about", "up", "it", "its", "this", "that", "these", "those", "i", "me",
    "my", "we", "our", "you", "your", "he", "him", "his", "she", "her", "they", "them",
    "their", "what", "which", "who", "whom"]);
  for (const story of stories) {
    const tokens = tokenize(story.title);
    for (const token of tokens) {
      if (!stopWords.has(token) && token.length > 2) {
        wordCounts[token] = (wordCounts[token] || 0) + 1;
        totalWords++;
      }
    }
  }
  return Object.entries(wordCounts)
    .map(([word, count]) => ({ word, count, frequency: Math.round((count / (totalWords || 1)) * 10000) / 100 }))
    .sort((a, b) => b.count - a.count)
    .slice(0, 50);
}

function generateTimeline(stories: { title: string; publishedAt?: string; url: string; score: number }[]): Array<{ hour: string; count: number; avgScore: number; topStory: string }> {
  const hourBuckets: Record<string, { count: number; totalScore: number; topStory: string; topScore: number }> = {};
  for (const story of stories) {
    if (!story.publishedAt) continue;
    const date = new Date(story.publishedAt);
    const hour = `${date.toISOString().split("T")[0]} ${date.getHours().toString().padStart(2, "0")}:00`;
    if (!hourBuckets[hour]) hourBuckets[hour] = { count: 0, totalScore: 0, topStory: "", topScore: -Infinity };
    hourBuckets[hour].count++;
    hourBuckets[hour].totalScore += story.score;
    if (story.score > hourBuckets[hour].topScore) {
      hourBuckets[hour].topScore = story.score;
      hourBuckets[hour].topStory = story.title;
    }
  }
  return Object.entries(hourBuckets)
    .sort(([a], [b]) => a.localeCompare(b))
    .map(([hour, data]) => ({
      hour,
      count: data.count,
      avgScore: Math.round((data.totalScore / data.count) * 10) / 10,
      topStory: data.topStory,
    }));
}

function exportToJson(clusters: Record<string, any[]>, sentimentByTopic: Record<string, any>, trends: any): string {
  const output = {
    generatedAt: new Date().toISOString(),
    topicCount: Object.keys(clusters).length,
    totalStories: Object.values(clusters).reduce((sum, arr) => sum + arr.length, 0),
    topics: Object.entries(clusters).map(([topic, stories]) => ({
      name: topic,
      storyCount: stories.length,
      sentiment: sentimentByTopic[topic],
      stories: stories.slice(0, 5).map((s: any) => ({ title: s.title, url: s.url, score: s.score })),
    })),
    trends,
  };
  return JSON.stringify(output, null, 2);
}

function exportToPlainText(clusters: Record<string, any[]>, sentimentByTopic: Record<string, any>): string {
  const lines: string[] = [];
  lines.push("NEWS DIGEST");
  lines.push(`Generated: ${new Date().toISOString().split("T")[0]}`);
  lines.push("=".repeat(50));
  for (const [topic, stories] of Object.entries(clusters)) {
    const sent = sentimentByTopic[topic];
    lines.push("");
    lines.push(`${topic.toUpperCase()} (${sent?.label || "neutral"})`);
    lines.push("-".repeat(40));
    for (const story of stories.slice(0, 5)) {
      lines.push(`  * ${story.title}`);
      if (story.url) lines.push(`    ${story.url}`);
    }
  }
  return lines.join("\n");
}

function generateDigestStats(stories: any[], clusters: Record<string, any[]>, trends: any): {
  totalStories: number;
  topicsCovered: number;
  avgScore: number;
  topScore: number;
  emergingTopics: number;
  decliningTopics: number;
  uniqueDomains: number;
  timeSpan: string;
} {
  const scores = stories.map(s => s.score);
  const avgScore = scores.length ? Math.round((scores.reduce((a, b) => a + b, 0) / scores.length) * 10) / 10 : 0;
  const topScore = scores.length ? Math.max(...scores) : 0;
  const domains = new Set(stories.map(s => {
    try { return new URL(s.url).hostname; } catch { return "unknown"; }
  }));
  const timestamps = stories.filter(s => s.publishedAt).map(s => new Date(s.publishedAt).getTime());
  let timeSpan = "unknown";
  if (timestamps.length >= 2) {
    const spanMs = Math.max(...timestamps) - Math.min(...timestamps);
    const spanHours = Math.round(spanMs / (1000 * 60 * 60));
    timeSpan = spanHours < 24 ? `${spanHours}h` : `${Math.round(spanHours / 24)}d`;
  }
  return {
    totalStories: stories.length,
    topicsCovered: Object.keys(clusters).length,
    avgScore,
    topScore,
    emergingTopics: trends.emerging.length,
    decliningTopics: trends.declining.length,
    uniqueDomains: domains.size,
    timeSpan,
  };
}

export {
  SOURCE_AUTHORITY, TOPIC_KEYWORDS, SENTIMENT_POSITIVE, SENTIMENT_NEGATIVE,
  tokenize, jaccardSimilarity, cosineSimilarity, computeTextSimilarity,
  scoreStory, clusterByTopic, analyzeTopicSentiment, detectTrends,
  detectDuplicates, classifyCategory, generateSummary, formatRecency, exportToMarkdown,
  computeRelevanceScore, analyzeSourceDiversity, computeWordFrequency,
  generateTimeline, exportToJson, exportToPlainText, generateDigestStats,
};
