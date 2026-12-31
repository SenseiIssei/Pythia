import { describe, expect, it } from "vitest";
import { deskConfig, inputFields, splitCommand, toArguments, type McpDesk } from "./mcp";

describe("the entry for an AI program", () => {
  const d = { command: "C:\\Apps\\chartaurus.exe", args: ["mcp"] } as McpDesk;
  it("has the form each program reads", () => {
    const entry = { chartaurus: { command: d.command, args: ["mcp"] } };
    expect(JSON.parse(deskConfig(d, "most"))).toEqual({ mcpServers: entry });
    expect(JSON.parse(deskConfig(d, "vscode"))).toEqual({ servers: entry });
    expect(deskConfig(d, "codex")).toBe('[mcp_servers.chartaurus]\ncommand = "C:\\\\Apps\\\\chartaurus.exe"\nargs = ["mcp"]');
  });
});

describe("MCP tool input", () => {
  const schema = {
    type: "object",
    properties: {
      limit: { type: "integer" },
      product_id: { type: "string" },
      kind: { type: ["string", "null"], enum: ["spot", "future"] },
      all: { type: "boolean" },
      ids: { type: "array" },
    },
    required: ["product_id"],
  };

  it("reads the fields, required ones first", () => {
    const f = inputFields(schema);
    expect(f[0]).toEqual({ name: "product_id", type: "text", required: true, options: undefined });
    expect(f.map((x) => x.type)).toEqual(["text", "number", "text", "yesno", "json"]);
    expect(f[2].options).toEqual(["spot", "future"]);
    expect(inputFields(null)).toEqual([]);
    expect(inputFields({ type: "object" })).toEqual([]);
  });

  it("turns typed text into arguments and leaves empty fields out", () => {
    const f = inputFields(schema);
    expect(toArguments(f, { product_id: " BTC-USD ", limit: "5", all: "false", ids: '["a"]' })).toEqual({ product_id: "BTC-USD", limit: 5, all: false, ids: ["a"] });
    expect(() => toArguments(f, {})).toThrow("product_id is needed");
    expect(() => toArguments(f, { product_id: "x", limit: "five" })).toThrow("number");
    expect(() => toArguments(f, { product_id: "x", ids: "a" })).toThrow("JSON");
  });

  it("splits a command and keeps quoted parts together", () => {
    expect(splitCommand('coinbase  mcp "a b" ""')).toEqual(["coinbase", "mcp", "a b", ""]);
    expect(splitCommand("  ")).toEqual([]);
  });
});
