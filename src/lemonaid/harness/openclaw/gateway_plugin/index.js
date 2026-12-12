// lemonaid's OpenClaw plugin. Each hook hands its event to `lemonaid openclaw hook <event>`
// as JSON on stdin, as Claude Code and Codex run `lemonaid hooks`; lemonaid decides what it
// means. `lemonaid openclaw plugin install` writes lemonaid.json beside this file.

import { spawn } from "node:child_process";
import { readdirSync, readFileSync, statSync } from "node:fs";
import { basename, dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const TIMEOUT_MS = 5000;
const RENEW_MS = 60000; // a running turn's record is renewed this often, so it never goes stale
const QUEUED_MS = 24 * 60 * 60 * 1000; // how long a doc waits for a next turn

export function settingsFrom(dir) {
  return JSON.parse(readFileSync(join(dir, "lemonaid.json"), "utf8"));
}

// Runs one event; resolves to its exit code, stdout and stderr, never rejects.
export function runner(settings, spawnProcess = spawn) {
  return (event, payload) =>
    new Promise((resolve) => {
      let child;
      try {
        child = spawnProcess(
          settings.python,
          ["-m", "lemonaid", "openclaw", "hook", event, "--plugin-version", settings.version],
          { env: { ...process.env, ...settings.env }, stdio: ["pipe", "pipe", "pipe"] },
        );
      } catch (error) {
        resolve({ code: -1, stdout: "", stderr: String(error) });
        return;
      }
      let stdout = "";
      let stderr = "";
      const timer = setTimeout(() => child.kill("SIGKILL"), TIMEOUT_MS);
      child.stdout.on("data", (chunk) => (stdout += chunk));
      child.stderr.on("data", (chunk) => (stderr += chunk));
      child.on("error", (error) => {
        clearTimeout(timer);
        resolve({ code: -1, stdout, stderr: String(error) });
      });
      child.on("close", (code) => {
        clearTimeout(timer);
        resolve({ code: code ?? -1, stdout, stderr });
      });
      child.stdin.on("error", () => {});
      child.stdin.end(JSON.stringify(payload));
    });
}

// Whether a tool call can change a doc the session's waiters watch, or push: only those are
// worth starting lemonaid for, before a tool that waits on it. Its own hooks do the same.
export function worthRecording(ownEdits, sessionKey, params) {
  const text = JSON.stringify(params ?? {});
  if (/\bgit\b[\s\S]*\bpush\b/.test(text)) {
    return true;
  }
  const dir = join(ownEdits, `openclaw-${sessionKey}`);
  let names;
  try {
    names = readdirSync(dir).filter((name) => name.endsWith(".doc"));
  } catch {
    return false;
  }
  return names.some((name) => {
    try {
      const doc = basename(readFileSync(join(dir, name), "utf8").trim());
      return doc !== "" && text.includes(doc);
    } catch {
      return false;
    }
  });
}

// The context lemonaid printed for the lemon, or "".
export function contextFrom(result) {
  try {
    return result.code === 0 ? (JSON.parse(result.stdout || "{}").context ?? "") : "";
  } catch {
    return "";
  }
}

function strings(value, found = []) {
  if (typeof value === "string") {
    found.push(value);
  } else if (Array.isArray(value)) {
    value.forEach((item) => strings(item, found));
  } else if (value && typeof value === "object") {
    Object.values(value).forEach((item) => strings(item, found));
  }
  return found;
}

// Python regex syntax that means the same in JavaScript on printable ASCII text: no `(?`
// group, no `{,n}`, only these escapes, and no set that opens with `]`, which Python reads as
// a literal and JavaScript as an empty set. Python's `\Z`, flags and named groups are not.
const PORTABLE = /^(?:[^\\({]|\\[bBsSdDwWtn.\-/\\()[\]{}*+?|^$ ]|\((?!\?)|\{(?!,))*$/;
const EMPTY_SET = /\[\^?\]/;
// Text both languages trim and split alike: printable ASCII, tabs and newlines.
const PRINTABLE = /^[\x20-\x7e\t\n]*$/;

// A Python regex as JavaScript reads it, or null when JavaScript might read it otherwise.
function pattern(source) {
  if (typeof source !== "string" || !PORTABLE.test(source) || EMPTY_SET.test(source)) {
    return null;
  }
  try {
    return new RegExp(source);
  } catch {
    return null;
  }
}

const UNKNOWN = { commands: [null], files: true }; // anything may match: let lemonaid decide

// What the docs index (lemonaid's docs/index.json) says a tool call can match: each command
// trigger's regex (null for one JavaScript can't read), and whether any trigger is on files.
// Kept until the index changes. An index missing or older than *maxAgeMs* is one lemonaid
// rebuilds before matching, so it may have rules this one lacks.
export function triggerReader(maxAgeMs) {
  let seen = { mtimeMs: -1, path: "" };
  let triggers = { commands: [], files: false };
  return (indexPath, nowMs = Date.now()) => {
    let mtimeMs;
    try {
      mtimeMs = statSync(indexPath).mtimeMs;
    } catch {
      return UNKNOWN;
    }
    if (nowMs - mtimeMs >= maxAgeMs) {
      return UNKNOWN;
    }
    if (mtimeMs !== seen.mtimeMs || indexPath !== seen.path) {
      seen = { mtimeMs, path: indexPath };
      try {
        const all = Object.values(JSON.parse(readFileSync(indexPath, "utf8")))
          .flatMap((entry) => entry?.doc?.triggers ?? []);
        triggers = {
          commands: all.filter((t) => t.kind === "command").map((t) => pattern(t.pattern)),
          files: all.some((t) => t.kind === "edit" || t.kind === "create"),
        };
      } catch {
        triggers = UNKNOWN;
      }
    }
    return triggers;
  };
}

const FILE_TOOLS = new Set(["write", "edit", "apply_patch"]);

// Whether a doc's trigger could match a tool call, so that lemonaid, which decides, is
// started only for those. It says no only when it is sure: a command trigger is tried on every
// simple command in every string of the call's input, split as lemonaid splits a shell line,
// and a pattern, command or script JavaScript might read differently starts lemonaid.
export function mayTrigger(triggers, toolName, params) {
  const texts = strings(params ?? {});
  if (triggers.files && (FILE_TOOLS.has(toolName) || texts.some((s) => s.includes("*** Begin Patch")))) {
    return true;
  }
  if (triggers.commands.length === 0) {
    return false;
  }
  if (texts.some((text) => text.includes("exec_command") || !PRINTABLE.test(text))) {
    return true; // lemonaid unquotes an exec_command script's commands before matching them
  }
  const commands = texts
    .flatMap((text) => text.split(/&&|\|\||[;|\n]/))
    .map((part) => part.trim().replace(/^(?:[A-Za-z_][A-Za-z0-9_]*=\S*\s+)+/, ""));
  return triggers.commands.some((regex) => regex === null || commands.some((c) => regex.test(c)));
}

// Hands *text* to the session's running turn, or, when it can't take it, to its next turn.
export async function steer(api, sessionKey, text, idempotencyKey) {
  const workflow = api.session?.workflow;
  const steered = workflow?.steerActiveRun
    ? await workflow.steerActiveRun({ sessionKey, text, idempotencyKey })
    : { steered: false };
  if (!steered.steered && steered.reason !== "duplicate" && workflow?.enqueueNextTurnInjection) {
    await workflow.enqueueNextTurnInjection({ sessionKey, text, idempotencyKey, ttlMs: QUEUED_MS });
  }
}

// The text of the last assistant message among a turn's messages.
export function finalText(messages) {
  for (let i = (messages ?? []).length - 1; i >= 0; i -= 1) {
    const message = messages[i];
    if (message?.role !== "assistant") {
      continue;
    }
    const content = message.content;
    if (typeof content === "string") {
      return content;
    }
    return (Array.isArray(content) ? content : [])
      .filter((block) => block?.type === "text" && typeof block.text === "string")
      .map((block) => block.text)
      .join("\n");
  }
  return "";
}

export function register(api, settings, run = runner(settings), now = Date.now) {
  const renewed = new Map(); // session key: when its turn was last recorded as running, in ms
  const readTriggers = triggerReader(settings.docsIndexMaxAgeMs ?? 60_000);
  // session key: the request its last prompt build was for, and the context it was given.
  // OpenClaw may build one request's prompt again (a retry, a refreshed thread), and lemonaid
  // gives a doc once per window, so a rebuild gets the same context without asking lemonaid.
  const built = new Map();
  const warn = (event, result) => {
    if (result.code !== 0 && result.code !== 2) {
      api.logger?.warn?.(`lemonaid openclaw hook ${event} exited ${result.code}: ${result.stderr}`);
    }
  };
  const fire = (event, payload) => run(event, payload).then((result) => warn(event, result));
  const running = (sessionKey, runId) => {
    renewed.set(sessionKey, now());
    return fire("turn", { session_key: sessionKey, run: runId ?? "", at: now() / 1000 });
  };
  const tool = (hookEventName, event, ctx, extra = {}) => ({
    session_key: ctx.sessionKey,
    hook_event_name: hookEventName,
    tool_name: event.toolName ?? "",
    tool_use_id: event.toolCallId ?? ctx.toolCallId ?? "",
    tool_input: event.params ?? {},
    cwd: ctx.workspaceDir ?? "",
    ...extra,
  });
  const mayGiveDocs = (event) =>
    Boolean(settings.docsIndex) &&
    mayTrigger(readTriggers(settings.docsIndex), event.toolName ?? "", event.params);

  api.on("llm_input", async (event, ctx) => {
    if (ctx?.sessionKey) {
      await running(ctx.sessionKey, event.runId ?? ctx.runId);
    }
  });
  api.on("before_prompt_build", async (event, ctx) => {
    // The turn's start is the only place a plugin can add to its context: lemonaid gives
    // the session's packages here, and docs whose `prompt` triggers match the user's message.
    if (!ctx?.sessionKey || !settings.docsIndex) {
      return undefined;
    }
    const request = { id: event.currentUserMessageId ?? "", run: ctx.runId ?? "" };
    const last = built.get(ctx.sessionKey);
    const rebuilt =
      last && (request.id ? request.id === last.id : request.run && request.run === last.run);
    let context = rebuilt ? last.context : "";
    if (!rebuilt) {
      const result = await run("prompt", {
        session_key: ctx.sessionKey,
        session_id: ctx.sessionId ?? "",
        cwd: ctx.workspaceDir ?? "",
        prompt: event.currentUserMessage ?? "", // `prompt` may hold reconstructed history
      });
      warn("prompt", result);
      context = contextFrom(result);
      built.set(ctx.sessionKey, { ...request, context });
    }
    return context ? { prependContext: context } : undefined;
  });
  api.on("before_tool_call", async (event, ctx) => {
    if (
      !ctx?.sessionKey ||
      !(worthRecording(settings.ownEdits, ctx.sessionKey, event.params) || mayGiveDocs(event))
    ) {
      return undefined;
    }
    const result = await run("tool", tool("PreToolUse", event, ctx));
    warn("tool", result);
    if (result.code === 2) {
      return { block: true, blockReason: result.stderr.trim() };
    }
    const context = contextFrom(result);
    if (context) {
      const id = event.toolCallId ?? ctx.toolCallId ?? String(now());
      await steer(api, ctx.sessionKey, context, `lemonaid-docs-${id}`).catch((error) =>
        api.logger?.warn?.(`lemonaid could not give ${ctx.sessionKey} its docs: ${error}`),
      );
    }
    return undefined;
  });
  api.on("after_tool_call", async (event, ctx) => {
    if (!ctx?.sessionKey) {
      return;
    }
    const waits = [];
    if (now() - (renewed.get(ctx.sessionKey) ?? 0) >= RENEW_MS) {
      waits.push(running(ctx.sessionKey, event.runId ?? ctx.runId));
    }
    if (worthRecording(settings.ownEdits, ctx.sessionKey, event.params)) {
      waits.push(fire("tool", tool("PostToolUse", event, ctx, { tool_response: event.result })));
    }
    await Promise.all(waits);
  });
  api.on("agent_end", async (event, ctx) => {
    if (!ctx?.sessionKey) {
      return;
    }
    renewed.delete(ctx.sessionKey);
    await fire("turn-end", {
      session_key: ctx.sessionKey,
      run: event.runId ?? ctx.runId ?? "",
      at: now() / 1000,
      said: event.success ? finalText(event.messages) : "",
      failed: !event.success,
      error: event.error ?? "",
    });
  });
  api.on("resolve_exec_env", async (event, ctx) => {
    // Names the session to every command it runs, so `lemonaid ... --self` finds its lemon
    // whatever model runtime the session uses.
    const sessionKey = event?.sessionKey ?? ctx?.sessionKey;
    return sessionKey ? { OPENCLAW_SESSION_KEY: sessionKey } : undefined;
  });
  api.on("after_compaction", async (event, ctx) => {
    if (ctx?.sessionKey && settings.docsIndex && (event?.compactedCount ?? 1) > 0) {
      await fire("compaction", { session_key: ctx.sessionKey });
    }
  });
  api.on("gateway_start", async () => {
    await fire("gateway-start", { at: now() / 1000 });
  });
}

export default {
  id: "lemonaid",
  name: "lemonaid",
  description:
    "Tells lemonaid when a session's turns run and end and what its tool calls change, names the session to its commands, and gives the session the docs lemonaid has for it.",
  register(api) {
    register(api, settingsFrom(dirname(fileURLToPath(import.meta.url))));
  },
};
