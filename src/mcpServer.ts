import { Server } from "@modelcontextprotocol/sdk/server/index.js";
import { run } from "./workflow.js";

export const server = new Server(
  { name: "news-digest-workflow", version: "1.0.0" },
  { capabilities: { tools: {} } }
);

server.setRequestHandler("list_tools", async () => ({
  tools: [
    {
      name: "create_digest",
      description: "Build a news digest from sources and summarize with an LLM",
      inputSchema: { type: "object", properties: {          topics: { type: "string", description: "Comma-separated topics" },
          maxItems: { type: "number", description: "Max stories to include" },
      }, required: ["topics"] },
    },
  ],
}));

server.setRequestHandler("call_tool", async (request) => {
  const { name, arguments: args } = request.params;
  if (name === "create_digest") {
    const result = await run(args);
    return { content: [{ type: "text", text: JSON.stringify(result, null, 2) }] };
  }
  throw new Error("Unknown tool");
});
