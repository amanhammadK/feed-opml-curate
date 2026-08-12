import { fetchSources, summarize, publish } from "./activities/index.js";

function parseInput(input: string): { topics: string[]; maxItems: number; outputPath?: string; format?: string } {
  try {
    const parsed = JSON.parse(input);
    return {
      topics: parsed.topics
        ? (Array.isArray(parsed.topics) ? parsed.topics : String(parsed.topics).split(",").map((s: string) => s.trim()))
        : ["ai"],
      maxItems: Number(parsed.maxItems) || 5,
      outputPath: parsed.outputPath || parsed.path,
      format: parsed.format || "markdown",
    };
  } catch {
    const topics = input.split(",").map(s => s.trim()).filter(Boolean);
    return { topics: topics.length > 0 ? topics : ["ai"], maxItems: 5 };
  }
}

function scoreStory(title: string, url: string): number {
  let score = 0;
  const t = title.toLowerCase();
  const trending = ["breaking", "launch", "new", "announce", "release", "major", "critical", "exclusive", "first", "record"];
  const techHot = ["gpt", "llm", "ai", "openai", "google", "apple", "meta", "nvidia", "startup", "funding", "billion"];
  const avoid = ["show hn", "ask hn", "tell hn", "hiring", "who is hiring", "launch hn"];
  for (const kw of trending) if (t.includes(kw)) score += 3;
  for (const kw of techHot) if (t.includes(kw)) score += 2;
  for (const kw of avoid) if (t.includes(kw)) score -= 2;
  if (t.includes("?")) score += 1;
  if (t.length > 30 && t.length < 80) score += 1;
  return score;
}

function rankStories(items: string[], maxItems: number): string[] {
  const scored = items.map(item => {
    const parts = item.split(" | ");
    const title = parts[0] || item;
    const url = parts[1] || "";
    return { item, score: scoreStory(title, url) };
  });
  scored.sort((a, b) => b.score - a.score);
  return scored.slice(0, maxItems).map(s => s.item);
}

function formatDigest(items: string[], topics: string[]): string {
  const lines: string[] = [];
  lines.push(`# News Digest`);
  lines.push(`Topics: ${topics.join(", ")}`);
  lines.push(`Generated: ${new Date().toISOString().split("T")[0]}`);
  lines.push("");
  const grouped: Record<string, string[]> = {};
  for (const item of items) {
    const title = item.split(" | ")[0] || item;
    const key = item.split(" | ")[1]?.includes("github.com") ? "Code" :
                item.split(" | ")[1]?.includes("arxiv.org") ? "Research" : "General";
    if (!grouped[key]) grouped[key] = [];
    grouped[key].push(item);
  }
  let rank = 1;
  for (const [cat, catItems] of Object.entries(grouped)) {
    lines.push(`## ${cat}`);
    for (const ci of catItems) {
      const title = ci.split(" | ")[0] || ci;
      const url = ci.split(" | ")[1] || "";
      lines.push(`${rank}. ${title}${url ? `\n   ${url}` : ""}`);
      rank++;
    }
    lines.push("");
  }
  return lines.join("\n").trim();
}

export async function processItem(input: string, params: any = {}): Promise<any> {
  const { topics, maxItems, outputPath, format } = parseInput(input);
  const items = await fetchSources(topics);
  const ranked = rankStories(items, maxItems);
  let digest: string;
  const useLLM = !!process.env.OPENAI_API_KEY;
  if (useLLM) {
    digest = await summarize(items, maxItems);
  } else {
    digest = formatDigest(ranked, topics);
  }
  const outPath = outputPath || `digest_${Date.now()}.md`;
  if (params.save !== false) {
    await publish(digest, outPath);
  }
  return {
    status: "completed",
    input,
    topics,
    totalFetched: items.length,
    includedInDigest: ranked.length,
    digest,
    outputPath: outPath,
    usedLLM: useLLM,
    timestamp: new Date().toISOString(),
  };
}