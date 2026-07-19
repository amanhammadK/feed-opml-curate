import { llm, configured } from "./llm.js";

export async function fetchSources(topics: string[]): Promise<string[]> {
  const items: string[] = [];
  for (const t of topics) {
    try {
      const res = await fetch(`https://hn.algolia.com/api/v1/search?query=${encodeURIComponent(t)}&tags=story&hits_per_page=3`);
      const data = await res.json();
      for (const h of data.hits || []) items.push(`${h.title} — ${h.url || ""}`);
    } catch {
      items.push(`[unavailable] ${t}`);
    }
  }
  return items;
}

export async function summarize(items: string[], maxItems = 5): Promise<string> {
  const slice = items.slice(0, maxItems);
  if (!configured()) return slice.join("\n");
  return llm(
    `Write a concise daily news digest from these stories:\n${slice.join("\n")}`,
    "You are a news editor. Be concise, neutral, and factual."
  );
}

export async function publish(digest: string, path = "digest.md"): Promise<boolean> {
  const fs = await import("fs/promises");
  await fs.writeFile(path, `# News Digest\n\n${digest}\n`, "utf-8");
  return true;
}
