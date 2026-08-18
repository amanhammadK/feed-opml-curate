import { fetchSources, summarize, publish } from "./activities/index.js";
import { configured } from "./llm.js";

export async function run(args: any): Promise<any> {
  const topics = (args.topics || "ai").split(",").map((s: string) => s.trim());
  const items = await fetchSources(topics);
  const digest = await summarize(items, Number(args.maxItems) || 5);
  await publish(digest, args.outputPath || "digest.md");
  return { configured: configured(), topicCount: topics.length, storyCount: items.length, digest };
}
