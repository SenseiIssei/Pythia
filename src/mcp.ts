// The user's MCP servers: small programs of an exchange, or its servers on the
// web, that Chartaurus can read from (docs/CONNECT.md, section 3). The rules live in the Rust core; this is
// the bridge to them and the reading of a tool's input fields.

import { call } from "./ticket";

export interface McpServer {
  id: string;
  name: string;
  commandLine: string;
  /** The file that would run; empty when it is not installed. */
  program: string;
  /** The user has allowed exactly this command to run. */
  allowed: boolean;
  released: number;
  /** It is on the web, and `commandLine` is its address. */
  remote: boolean;
  signedIn: { at: string; /** It got rights that do more than read. */ wide: boolean } | null;
}

/** What a server on the web wants before it shows its tools. */
export interface McpSignIn {
  /** Other places that take part and get to see the sign-in. */
  also: string[];
  /** Where the browser will go. */
  at: string;
  issuer: string;
  asks: string[];
  /** Rights the server suggested and Chartaurus does not ask for. */
  leftOut: string[];
  /** The user has to register a program there, with this address. */
  needsClient: string | null;
}

export interface McpPreset {
  id: string;
  name: string;
  command: string;
  args: string[];
  /** Run once by the user, in a terminal of their own. */
  setup: string[];
  needs: string;
  source: string;
}

export interface McpView {
  canEdit: boolean;
  servers: McpServer[];
  presets: McpPreset[];
}

export interface McpTool {
  name: string;
  title: string;
  description: string;
  kind: "read" | "order" | "unclear" | "locked";
  schema: unknown;
  fingerprint: string;
  released: boolean;
  changed: boolean;
}

export interface McpTools {
  tools: McpTool[];
  locked: number;
  signIn: McpSignIn | null;
}

export interface McpAnswer {
  text: string;
  failed: boolean;
  cut: boolean;
}

export const mcpView = () => call<McpView>("mcp_view", {}, "/api/mcp");
/** Desktop app only: a backend takes no command over the network. */
export const mcpAdd = (name: string, command: string, args: string[]) => call<null>("mcp_add", { name, command, args }, "/api/mcp/add", {});
export const mcpAddWeb = (name: string, url: string) => call<null>("mcp_add_web", { name, url }, "/api/mcp/add_web", {});
/** Opens the browser and answers when the user is done there. */
export const mcpSignIn = (id: string, issuer: string, client: string) => call<null>("mcp_sign_in", { id, issuer, client }, "/api/mcp/sign_in", {});
export const mcpSignInStop = () => call<null>("mcp_sign_in_stop", {}, "/api/mcp/sign_in_stop", {});
export const mcpSignOut = (id: string) => call<null>("mcp_sign_out", { id }, "/api/mcp/sign_out", {});
export const mcpRemove = (id: string) => call<null>("mcp_remove", { id }, "/api/mcp/remove", {});
/** Starts the server if needed. `seen` is the command line the user was shown. */
export const mcpTools = (id: string, seen: string) => call<McpTools>("mcp_tools", { id, seen }, "/api/mcp/tools", { id, seen });
export const mcpRelease = (id: string, tool: string, seen: string, on: boolean) =>
  call<null>("mcp_release", { id, tool, seen, on }, "/api/mcp/release", { id, tool, seen, on });
export const mcpCall = (id: string, tool: string, args: Record<string, unknown>) =>
  call<McpAnswer>("mcp_call", { id, tool, arguments: args }, "/api/mcp/call", { id, tool, arguments: args });

/** What AI programs on this computer may do with Chartaurus. */
export interface McpDesk {
  read: boolean;
  drafts: boolean;
  /** The switches work here; on a backend they stand in its own file. */
  canEdit: boolean;
  canDraft: boolean;
  problem?: string;
  command: string;
  args: string[];
  last?: { client: string; tool: string; atMs: number };
}

export const mcpDesk = () => call<McpDesk>("mcp_desk", {}, "/api/mcp/desk");
/** Desktop app only. */
export const mcpDeskSet = (access: { read: boolean; drafts: boolean }) => call<McpDesk>("mcp_desk_set", { access }, "/api/mcp/desk/set", access);

/** One thing Chartaurus's assistant looked up. Without a server it asked Chartaurus itself. */
export interface OwnStep {
  server?: string;
  tool: string;
  arguments: string;
  result: string;
  failed: boolean;
}

export interface OwnReply {
  text: string;
  steps: OwnStep[];
  model: string;
  inputTokens: number;
  outputTokens: number;
  /** Known only for the provider the AI budget counts. */
  costUsd?: number;
}

export interface OwnQuestion {
  text: string;
  /** The one MCP server it may read from. */
  server: string | null;
  /** It may put order drafts on the Orders page. */
  drafts: boolean;
  /** Start over. */
  fresh: boolean;
}

/** Desktop app only. */
export const ownAsk = (provider: string, model: string, question: OwnQuestion) => call<OwnReply>("own_ask", { provider, model, question }, "/api/own/ask", {});
export const ownStop = () => call<null>("own_stop", {}, "/api/own/stop", {});

export type DeskFormat = "most" | "vscode" | "codex";

/** The entry for the settings file of an AI program: most of them share one form. */
export function deskConfig({ command, args }: McpDesk, format: DeskFormat): string {
  // A JSON string is a TOML string as well.
  if (format === "codex") return `[mcp_servers.chartaurus]\ncommand = ${JSON.stringify(command)}\nargs = ${JSON.stringify(args)}`;
  const servers = { chartaurus: { command, args } };
  return JSON.stringify(format === "vscode" ? { servers } : { mcpServers: servers }, null, 2);
}

export interface InputField {
  name: string;
  type: "text" | "number" | "yesno" | "json";
  required: boolean;
  options?: string[];
}

const MAX_FIELDS = 40;

/** The input fields a tool's schema asks for, the required ones first. */
export function inputFields(schema: unknown): InputField[] {
  const s = schema as { properties?: Record<string, { type?: unknown; enum?: unknown }>; required?: unknown } | null;
  const required = Array.isArray(s?.required) ? s.required : [];
  return Object.entries(s?.properties ?? {})
    .slice(0, MAX_FIELDS)
    .map(([name, p]): InputField => {
      const t = Array.isArray(p?.type) ? p.type.find((x) => x !== "null") : p?.type;
      const options = Array.isArray(p?.enum) && p.enum.every((o) => typeof o === "string") ? (p.enum as string[]) : undefined;
      const type = t === "number" || t === "integer" ? "number" : t === "boolean" ? "yesno" : t === "string" ? "text" : "json";
      return { name, type, required: required.includes(name), options };
    })
    .sort((a, b) => Number(b.required) - Number(a.required));
}

/** What was typed, as the tool's arguments. Empty fields are left out. */
export function toArguments(fields: InputField[], typed: Record<string, string>): Record<string, unknown> {
  const out: Record<string, unknown> = {};
  for (const f of fields) {
    const v = (typed[f.name] ?? "").trim();
    if (!v) {
      if (f.required) throw new Error(`${f.name} is needed.`);
      continue;
    }
    if (f.type === "text") out[f.name] = v;
    else if (f.type === "yesno") out[f.name] = v === "true";
    else if (f.type === "number") {
      const n = Number(v);
      if (!Number.isFinite(n)) throw new Error(`${f.name} has to be a number.`);
      out[f.name] = n;
    } else {
      try {
        out[f.name] = JSON.parse(v);
      } catch {
        throw new Error(`${f.name} has to be JSON, for example ["BTC-USD"].`);
      }
    }
  }
  return out;
}

/** "coinbase mcp --x" as program and arguments; quotes keep a space. */
export function splitCommand(line: string): string[] {
  return [...line.matchAll(/"([^"]*)"|(\S+)/g)].map((m) => m[1] ?? m[2]);
}
