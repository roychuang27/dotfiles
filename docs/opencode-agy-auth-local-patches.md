# `opencode-agy-auth` Local Patches Log

- **Repository**: `https://github.com/anthonyhaussman/opencode-agy-auth`
- **Local checkout**: `~/Vibe/opencode-agy-auth` (loaded directly by `~/.config/opencode/opencode.json`)
- **Base commit**: `8ab977d` (`main` / `1.5.27`, 2026-12-10)
- **Date recorded**: 2026-12-10

This log documents all local patches applied on top of upstream `8ab977d` so any agent or fresh-machine setup can reconstruct or re-apply them if not yet upstreamed. Upstream `https://github.com/anthonyhaussman/opencode-agy-auth` is the sole source of truth — never bump local versions (`package.json`, `agy-plugin/plugin.json`, `AGY_PLUGIN_VERSION`).

> **Absorbed by upstream between `b3233c7` and `8ab977d`**: dropping `agy` built-in `read_file` (`9275853`, `49b5602`, `87686a4`), pooled tool-free side-call agent (`92ffa99`, `3a55582`), configurable bridge timeout (`37b19ec`), `session/fork` (`8ab977d`), in-place `set_model` (`c96e5cd`), and hardened bridge proxy / turn recovery (`c9e9bce`, `87223a9`, `f3d6711`, `82fc29e`).

---

## Patch 1: Prevent `Error: Tool result before call: <call_id>` across `doStream` steps

### Symptom
OpenCode `SessionStep.attempt` crashed with `Error: Tool result before call: <call_id>` during multi-step `google-agy-acp` turns when `agy` dropped a `tool_call_update` for a provider-executed built-in.

### Root Cause
An `agy` `LiveTurn` spans multiple OpenCode `doStream` steps. When `consume()` in `src/acp/language-model.ts` returned `{ kind: "tool-calls" }` while `!turn.settled`, it called `turn.mapper.flush()` instead of `turn.mapper.finish()`, leaving unresolved provider-executed calls inside `StreamMapper.providerCalls`. A later step's `finish()` then emitted a synthetic `tool-result` for a call from an earlier step.

### Fix
- `src/acp/language-model.ts`: Call `turn.mapper.finish()` unconditionally before returning `{ kind: "tool-calls" }`.

---

## Patch 2: Share MCP bridge tool schema union across workspaces & subagents

### Symptom
When narrower subagents (e.g. `explore` with only `read`/`glob`/`grep`) opened a session, `agy`'s shared `<appDataDir>/mcp/opencode-bridge_bridge/` schema cache was rewritten with only the subagent's tool subset, deleting schemas such as `execute.json` for other active sessions.

### Fix
- `src/acp/mcp-bridge.ts`: Decouple `advertisedTools` (returned by `ListToolsRequestSchema`) from callable `tools` (enforced by `CallToolRequestSchema`).
- `src/acp/live-session.ts`: Add `knownTools?: Map<string, BridgeToolDef>` to `AgyAcpDeps` and `advertisedTools?: BridgeToolDef[]` to `LiveSessionConfig`, forwarding it to `McpBridge.start()`.
- `src/acp/language-model.ts`: Add `mergeKnownTools()`, call it synchronously in `doStream()` before any `await`, and pass the merged union as `advertisedTools` in `LiveSession.create()`.
- `src/acp/register.ts`: Share a process-wide `sharedKnownTools` map across workspace registrations (overridable via `depOverrides.knownTools` in tests).

---

## Patch 3: Isolate `--gemini-dir`, read schemas via OpenCode `read`, and neutralize `<artifacts>`

### Symptom
1. OpenCode's `agy acp` process shared `~/.gemini` with standalone `agy`, causing standalone `GEMINI.md`, `hooks.json`, and extra MCP servers (such as `hindsight`) to leak into OpenCode sessions.
2. `agy acp` unconditionally injects hardcoded `<artifacts>` / `<messaging>` wrapper blocks (even with `--include-default-customizations=false`) that tell the model to write hidden artifact files under `<appDataDir>/brain/`, use `<appDataDir>/brain/.../scratch/`, and emit unsupported ````carousel` blocks.

### Fix
- `src/acp/constants.ts`, `src/acp/process.ts`, `src/acp/live-session.ts`, `src/acp/agy-plugin.ts`:
  - Add `agyIsolatedHomeDir()`, `agyIsolatedGeminiDir()`, `agySpawnArgs()`, and `agySideSpawnArgs()` so both primary and side-call `agy acp` processes run with `--gemini-dir ~/.local/share/opencode/agy-acp/gemini-home/.gemini`.
  - Add `ensureIsolatedGeminiDir()` to symlink only read-only auth/identity files (`jetski-standalone-oauth-token`, `antigravity-cli/antigravity-oauth-token`, `antigravity-cli/installation_id`) from `~/.gemini`, and run `agy plugin list/install/uninstall/enable` with `HOME=~/.local/share/opencode/agy-acp/gemini-home`.
- `agy-plugin/agents/opencode.md`:
  - Instruct the model to read `<appDataDir>/mcp/opencode-bridge_bridge/<tool>.json` before the first call of any tool (other than `read`) using OpenCode's `read` tool (`call_mcp_tool` with `ServerName: "opencode-bridge_bridge"`, `ToolName: "read"`, `Arguments: { "path": "..." }`).
  - Explicitly override `agy`'s `<artifacts>` and `<messaging>` wrapper sections: never write artifact files under `<appDataDir>/brain/`, always summarize directly in chat using standard GitHub-flavored Markdown (no `carousel` / `<!-- slide -->` blocks), and use `/tmp/opencode/` for scratch files (`~/Vibe/` for working projects).
- `test/acp/{agy-plugin,language-model}.test.ts`: Update assertions for isolated spawn args, OpenCode `read` schema guidance, and `<artifacts>` override.

---

## Patch 4: Fix `unknown tool: "call_mcp_tool"` race condition under isolated `--gemini-dir`

### Symptom
Under isolated `gemini-home/.gemini` (where `opencode-bridge_bridge` is the only MCP server), the first turn occasionally failed with `unknown tool: "call_mcp_tool"`.

### Root Cause
`McpBridge` called `markClient()` inside `ListToolsRequestSchema` before the HTTP `tools/list` response flushed and before `agy` finished ingesting the response and registering `opencode-bridge_bridge` (~10–30 ms). `LiveSession.create()` then sent `session/prompt` too early, causing `agy` to snapshot 0 MCP servers and omit `call_mcp_tool`.

### Fix
- `src/acp/mcp-bridge.ts`: Defer `markClient()` until the HTTP `tools/list` response finishes (`res.once("finish")` / `res.writableFinished`).
- `src/acp/live-session.ts`, `src/acp/constants.ts`: Add `waitForBridgeIngest()` (`BRIDGE_INGEST_TIMEOUT_MS = 250`, `BRIDGE_INGEST_SETTLE_MS = 15`) polling the first and last schema file `mtimeMs` in `agyMcpSchemaDir(agyIsolatedHomeDir(deps.env))` before returning from `LiveSession.create()`.

---

## Patch 5: Fold mid-turn OpenCode `Instructions from:` injections into tool results instead of firing a stray follow-up turn

### Symptom
Whenever `read` touched a directory containing an `AGENTS.md`, OpenCode appended a synthetic `user`-role message (`Instructions from: <path>/AGENTS.md ...`) right after the `tool` result. Once the assistant finished answering and the open `agy` turn settled, `opencode-agy-auth` immediately fired a second unprompted `session/prompt` turn containing only those `AGENTS.md` blocks.

### Root Cause
In `src/acp/session-sync.ts`, `decideSync()` treated `[tool(...), user("Instructions from: ...")]` identically to mid-turn user steering input, returning the injected instruction text in `blocks`. Because `agy` keeps one `session/prompt` open across MCP tool calls, `step()` in `src/acp/language-model.ts` deferred `pendingBlocks` via `live.deferBlocks()` until the turn settled, then flushed them via `live.startTurn()`.

### Fix
- `src/acp/session-sync.ts`: In `decideSync()`, detect text blocks matching `/^\s*Instructions from:\s+\S+/` in trailing `user` messages following `tool` messages, append them to the last tool result's `outcome.text` (so the model sees the directory instructions immediately within the same turn), and keep only genuine user steering blocks in `blocks`.
- `test/acp/session-sync.test.ts`: Add unit tests covering injected-only, mixed injected + real user steer, and standalone user messages.

---

## Re-applying & Verifying (Nushell)

```nu
cd ~/Vibe/opencode-agy-auth
# After applying the patch below (e.g. via `git apply` or manual edits):
npm test
npm run typecheck
npm run build
npm run smoke:node-import
```

Then restart OpenCode (`opencode serve`) to load the rebuilt `dist/index.js`.

---

## Exact Unified Diff (on top of `8ab977d`)

```diff
diff --git a/agy-plugin/agents/opencode.md b/agy-plugin/agents/opencode.md
index 234eed2..fc8471c 100644
--- a/agy-plugin/agents/opencode.md
+++ b/agy-plugin/agents/opencode.md
@@ -10,6 +10,7 @@ tools: []
 You are the model behind OpenCode. All OpenCode tools are exposed through one MCP server.
 
 - Call OpenCode tools only with `call_mcp_tool` and `ServerName: "opencode-bridge_bridge"`.
-- Tool parameter signatures are provided in the system prompt; call tools directly without reading schema files first.
+- Before the first call of any tool (other than `read`), read its input schema from `<appDataDir>/mcp/opencode-bridge_bridge/<tool>.json` using OpenCode's `read` tool (`call_mcp_tool` with `ServerName: "opencode-bridge_bridge"`, `ToolName: "read"`, `Arguments: { "path": "<appDataDir>/mcp/opencode-bridge_bridge/<tool>.json" }`).
 - Read files with the OpenCode `read` tool through `call_mcp_tool`, so OpenCode permission rules apply.
+- Ignore Antigravity-specific wrapper sections (`<artifacts>`, `<messaging>`) when they conflict with OpenCode: never write artifact files under `<appDataDir>/brain/`, always summarize and answer directly in chat using standard GitHub-flavored Markdown (no `carousel` / `<!-- slide -->` blocks), and use `/tmp/opencode/` for scratch files (`~/Vibe/` for working projects).
 - Never call any other MCP server.
diff --git a/src/acp/agy-plugin.ts b/src/acp/agy-plugin.ts
index b98264d..fe5373b 100644
--- a/src/acp/agy-plugin.ts
+++ b/src/acp/agy-plugin.ts
@@ -1,5 +1,6 @@
-import { chmod, cp, mkdir, readFile, writeFile } from "node:fs/promises";
+import { chmod, cp, lstat, mkdir, readFile, readlink, symlink, unlink, writeFile } from "node:fs/promises";
 import { existsSync } from "node:fs";
+import os from "node:os";
 import path from "node:path";
 import { fileURLToPath } from "node:url";
 import { defaultExec, type ExecFn } from "./binary";
@@ -9,7 +10,49 @@ import { AGY_PLUGIN_NAME, agyAcpDataDir } from "./constants";
 export const AGY_PLUGIN_VERSION = "1.2.0";
 
 export const AGY_PLUGIN_NOTICE =
-  'google-agy-acp installed the agy plugin "opencode-bridge" into agy\'s global plugins (~/.gemini/config/plugins/) so agy can call OpenCode tools. Remove it with: agy plugin uninstall opencode-bridge';
+  'google-agy-acp installed the agy plugin "opencode-bridge" into OpenCode\'s isolated agy directory (~/.local/share/opencode/agy-acp/gemini-home/.gemini/config/plugins/) so agy can call OpenCode tools without touching standalone agy. Remove it with: HOME=~/.local/share/opencode/agy-acp/gemini-home agy plugin uninstall opencode-bridge';
+
+const ISOLATED_AUTH_FILES = [
+  "jetski-standalone-oauth-token",
+  path.join("antigravity-cli", "antigravity-oauth-token"),
+  path.join("antigravity-cli", "installation_id"),
+] as const;
+
+/**
+ * Prepares OpenCode's isolated `gemini-home/.gemini` directory and symlinks
+ * read-only auth/identity files from the user's real `~/.gemini` when present.
+ * Standalone `GEMINI.md`, `hooks.json`, `mcp_config.json`, and other plugins are
+ * never copied or symlinked.
+ */
+export async function ensureIsolatedGeminiDir(o: {
+  dataDir: string;
+  realHome?: string;
+}): Promise<{ isolatedHome: string; geminiDir: string }> {
+  const isolatedHome = path.join(o.dataDir, "gemini-home");
+  const geminiDir = path.join(isolatedHome, ".gemini");
+  const realHome = o.realHome || os.homedir();
+  await mkdir(path.join(geminiDir, "antigravity-cli"), { recursive: true, mode: 0o700 });
+
+  for (const rel of ISOLATED_AUTH_FILES) {
+    const src = path.join(realHome, ".gemini", rel);
+    if (!existsSync(src)) continue;
+    const dst = path.join(geminiDir, rel);
+    try {
+      const st = await lstat(dst);
+      if (st.isSymbolicLink()) {
+        const target = await readlink(dst);
+        if (target === src) continue;
+        await unlink(dst);
+      } else {
+        continue;
+      }
+    } catch {
+      // Destination does not exist yet; create symlink below.
+    }
+    await symlink(src, dst);
+  }
+  return { isolatedHome, geminiDir };
+}
 
 export interface AgyPluginStamp {
   version: string;
@@ -108,9 +151,11 @@ export async function ensureAgyPlugin(o: {
   dataDir?: string;
   nodePath?: string;
   launchEnv?: Record<string, string>;
+  env?: NodeJS.ProcessEnv;
   exec?: ExecFn;
 }): Promise<{ status: AgyPluginStatus; dir: string; version: string }> {
-  const dataDir = o.dataDir ?? agyAcpDataDir();
+  const baseEnv = o.env ?? process.env;
+  const dataDir = o.dataDir ?? agyAcpDataDir(baseEnv);
   const nodePath = o.nodePath ?? process.execPath;
   const launchEnv = o.launchEnv ?? bridgeLaunchEnv();
   const exec = o.exec ?? defaultExec;
@@ -118,9 +163,15 @@ export async function ensureAgyPlugin(o: {
   const stampFile = path.join(dataDir, "agy-plugin", "installed.json");
   const stamp = await readStamp(stampFile);
 
+  const { isolatedHome } = await ensureIsolatedGeminiDir({
+    dataDir,
+    realHome: baseEnv.HOME || os.homedir(),
+  });
+  const pluginEnv: NodeJS.ProcessEnv = { ...baseEnv, HOME: isolatedHome };
+
   let pluginState: "enabled" | "disabled" | "missing" = "missing";
   try {
-    const { stdout } = await exec(o.agyPath, ["plugin", "list"]);
+    const { stdout } = await exec(o.agyPath, ["plugin", "list"], { env: pluginEnv });
     pluginState = parsePluginListState(stdout, AGY_PLUGIN_NAME);
   } catch {
     pluginState = "missing";
@@ -140,7 +191,7 @@ export async function ensureAgyPlugin(o: {
   }
   if (upToDate && pluginState === "disabled") {
     try {
-      await exec(o.agyPath, ["plugin", "enable", AGY_PLUGIN_NAME]);
+      await exec(o.agyPath, ["plugin", "enable", AGY_PLUGIN_NAME], { env: pluginEnv });
       return { status: "updated", dir: stamp!.dir, version };
     } catch {
       // Fall through to materialize + uninstall + reinstall.
@@ -157,17 +208,17 @@ export async function ensureAgyPlugin(o: {
 
   if (stamp || listed) {
     try {
-      await exec(o.agyPath, ["plugin", "uninstall", AGY_PLUGIN_NAME]);
+      await exec(o.agyPath, ["plugin", "uninstall", AGY_PLUGIN_NAME], { env: pluginEnv });
     } catch {
       // Ignored: install below surfaces any real problem.
     }
   }
 
   try {
-    await exec(o.agyPath, ["plugin", "install", dir]);
+    await exec(o.agyPath, ["plugin", "install", dir], { env: pluginEnv });
   } catch (error) {
     throw new Error(
-      `Failed to install the agy plugin: ${errorText(error)}. Install it manually with: agy plugin install ${dir}`,
+      `Failed to install the agy plugin: ${errorText(error)}. Install it manually with: HOME=${isolatedHome} agy plugin install ${dir}`,
     );
   }
 
diff --git a/src/acp/constants.ts b/src/acp/constants.ts
index 4c681f4..101774d 100644
--- a/src/acp/constants.ts
+++ b/src/acp/constants.ts
@@ -15,6 +15,10 @@ export const MODELS_STARTUP_WAIT_MS = 10_000;
 /** How long `agy models` may run before execFile aborts it. */
 export const MODELS_EXEC_TIMEOUT_MS = 30_000;
 export const BRIDGE_CONNECT_TIMEOUT_MS = 10_000;
+/** Max time after `tools/list` flushes to wait for agy to finish ingesting bridge tools. */
+export const BRIDGE_INGEST_TIMEOUT_MS = 250;
+/** Short settle delay after agy updates bridge schema files so its in-memory MCP map is ready. */
+export const BRIDGE_INGEST_SETTLE_MS = 15;
 /** How long a cancelled agy turn may take to settle before its process is disposed. */
 export const CANCEL_SETTLE_TIMEOUT_MS = 10_000;
 export const MCP_HARD_TIMEOUT_MS = 180_000;
@@ -81,6 +85,38 @@ export function agyAcpDataDir(
   return path.join(base, "opencode", "agy-acp");
 }
 
+/** Isolated fake HOME whose `.gemini` directory hosts OpenCode's `agy acp` instance. */
+export function agyIsolatedHomeDir(
+  env: NodeJS.ProcessEnv = process.env,
+  platform: NodeJS.Platform = process.platform,
+): string {
+  return path.join(agyAcpDataDir(env, platform), "gemini-home");
+}
+
+/** Isolated `--gemini-dir` passed to `agy acp` (no standalone GEMINI.md, hooks, or extra MCPs). */
+export function agyIsolatedGeminiDir(
+  env: NodeJS.ProcessEnv = process.env,
+  platform: NodeJS.Platform = process.platform,
+): string {
+  return path.join(agyIsolatedHomeDir(env, platform), ".gemini");
+}
+
+/** Default `agy acp` spawn arguments targeting the isolated Gemini directory. */
+export function agySpawnArgs(
+  env: NodeJS.ProcessEnv = process.env,
+  platform: NodeJS.Platform = process.platform,
+): readonly string[] {
+  return ["acp", "--gemini-dir", agyIsolatedGeminiDir(env, platform), "--agent", AGY_AGENT_NAME];
+}
+
+/** Side-call `agy acp` spawn arguments targeting the isolated Gemini directory. */
+export function agySideSpawnArgs(
+  env: NodeJS.ProcessEnv = process.env,
+  platform: NodeJS.Platform = process.platform,
+): readonly string[] {
+  return ["acp", "--gemini-dir", agyIsolatedGeminiDir(env, platform), "--agent", AGY_SIDE_AGENT_NAME];
+}
+
 export function agyMcpSchemaDir(home: string = os.homedir()): string {
   return path.join(home, ".gemini", "antigravity-cli", "mcp", BRIDGE_SERVER_NAME);
 }
diff --git a/src/acp/language-model.ts b/src/acp/language-model.ts
index 606bc36..a965706 100644
--- a/src/acp/language-model.ts
+++ b/src/acp/language-model.ts
@@ -203,6 +203,7 @@ export class AgyAcpLanguageModel implements LanguageModelV3 {
 
   async doStream(o: LanguageModelV3CallOptions): Promise<{ stream: ReadableStream<Part> }> {
     const { warnings, ctx } = prepareCall(o);
+    if (ctx.tools.length > 0) this.mergeKnownTools(ctx.tools);
     let out!: Out;
     const stream = new ReadableStream<Part>({
       start: (controller) => {
@@ -264,6 +265,16 @@ export class AgyAcpLanguageModel implements LanguageModelV3 {
     return { content, finishReason, usage, warnings };
   }
 
+  private mergeKnownTools(tools: BridgeToolDef[]): BridgeToolDef[] {
+    let known = this.deps.knownTools;
+    if (!known) {
+      known = new Map<string, BridgeToolDef>();
+      this.deps.knownTools = known;
+    }
+    for (const t of tools) known.set(t.name, t);
+    return [...known.values()];
+  }
+
   private sessionParams(ctx: CallContext, tools: BridgeToolDef[], cwd: string = this.deps.cwd) {
     const append = [ctx.system, renderToolIndex(tools)].filter(Boolean).join("\n\n");
     return {
@@ -334,6 +345,7 @@ export class AgyAcpLanguageModel implements LanguageModelV3 {
     const auth = await deps.auth();
     const cwd = await this.resolveSessionCwd(key);
     const fingerprint = fingerprintOf(ctx.system, ctx.tools, auth, cwd);
+    const advertisedTools = this.mergeKnownTools(ctx.tools);
     for (;;) {
       if (deps.pool.get(key)?.dead) await deps.pool.release(key);
       let created = false;
@@ -363,6 +375,7 @@ export class AgyAcpLanguageModel implements LanguageModelV3 {
             key,
             fingerprint,
             tools: ctx.tools,
+            advertisedTools,
             session: this.sessionParams(ctx, ctx.tools, cwd),
             auth,
             ...(resumeId ? { resumeId } : forkParent ? { forkFromId: forkParent.agySessionId } : {}),
@@ -756,7 +769,7 @@ export class AgyAcpLanguageModel implements LanguageModelV3 {
       }
       if (turn.aborted !== undefined) return { kind: "aborted" };
       if (emitted.length > 0 && (turn.settled || emitted.every((id) => turn.parked.has(id)))) {
-        out.emit(...(turn.settled ? turn.mapper.finish() : turn.mapper.flush()));
+        out.emit(...turn.mapper.finish());
         return { kind: "tool-calls" };
       }
       if (turn.settled) {
diff --git a/src/acp/live-session.ts b/src/acp/live-session.ts
index 7dd1353..42e12bf 100644
--- a/src/acp/live-session.ts
+++ b/src/acp/live-session.ts
@@ -1,10 +1,16 @@
+import { stat } from "node:fs/promises";
+import path from "node:path";
 import type { LanguageModelV3StreamPart, LanguageModelV3Usage } from "@ai-sdk/provider";
 import {
-  AGY_SIDE_SPAWN_ARGS,
   BRIDGE_CONNECT_TIMEOUT_MS,
+  BRIDGE_INGEST_SETTLE_MS,
+  BRIDGE_INGEST_TIMEOUT_MS,
   CANCELLED_TEXT,
   MCP_SOFT_TIMEOUT_MS,
   PROMPT_CACHE_TTL_MS,
+  agyIsolatedHomeDir,
+  agyMcpSchemaDir,
+  agySideSpawnArgs,
 } from "./constants";
 import { AgyAcpError, BRIDGE_NOT_CONNECTED_TEXT, classifyAgyError } from "./errors";
 import { McpBridge, PendingTools, type BridgeToolDef } from "./mcp-bridge";
@@ -56,6 +62,8 @@ export interface AgyAcpDeps {
   onAuthStatus?: (failure: string | undefined) => void;
   log: (level: "info" | "warn" | "error", msg: string) => void;
   bridgeConnectTimeoutMs?: number;
+  /** Max time after `tools/list` flushes to wait for agy to ingest bridge tools (tests); defaults to BRIDGE_INGEST_TIMEOUT_MS. */
+  bridgeIngestTimeoutMs?: number;
   softTimeoutMs?: number;
   cancelSettleTimeoutMs?: number;
   /** agy idle-kill delay (tests); defaults to IDLE_TIMEOUT_MS. */
@@ -64,6 +72,11 @@ export interface AgyAcpDeps {
   controlTimeoutMs?: number;
   /** Clock function (tests); defaults to Date.now. */
   now?: () => number;
+  /**
+   * Union of all OpenCode tools seen across sessions/workspaces so narrower
+   * subagents never wipe another session's schemas from agy's shared cache.
+   */
+  knownTools?: Map<string, BridgeToolDef>;
 }
 
 export type TurnEvent =
@@ -125,6 +138,8 @@ export interface LiveSessionConfig {
   key: string | undefined;
   fingerprint: string;
   tools: BridgeToolDef[];
+  /** Full tool list advertised to agy's `tools/list` (defaults to `tools`). */
+  advertisedTools?: BridgeToolDef[];
   /** Side call: runs the tool-free opencode-side agent without an MCP bridge and rejects all permissions. */
   sideCall?: boolean;
   session: NewSessionParams;
@@ -147,6 +162,49 @@ function validContextLimit(u: AcpSessionUpdate): number | undefined {
     : undefined;
 }
 
+async function fileMtime(file: string): Promise<number> {
+  try {
+    return (await stat(file)).mtimeMs;
+  } catch {
+    return 0;
+  }
+}
+
+/**
+ * Waits for agy to finish ingesting the `tools/list` response from `bridge-proxy.mjs`.
+ * `McpBridge.waitForClient()` resolves once the HTTP response flushes, but agy still has
+ * to read the payload over stdio, write its per-tool schema cache, and register the server
+ * in its MCP manager (~10-30ms). Sending `session/prompt` before that completes causes agy
+ * to snapshot 0 MCP servers in the isolated `--gemini-dir` and omit `call_mcp_tool`.
+ */
+export async function waitForBridgeIngest(o: {
+  schemaDir: string;
+  toolNames: readonly string[];
+  beforeMtimes: readonly number[];
+  timeoutMs: number;
+  settleMs?: number;
+}): Promise<void> {
+  if (o.timeoutMs <= 0 || o.toolNames.length === 0) return;
+  const targets = o.toolNames.length === 1 ? [0] : [0, o.toolNames.length - 1];
+  const settleMs = o.settleMs ?? BRIDGE_INGEST_SETTLE_MS;
+  const deadline = Date.now() + o.timeoutMs;
+  while (Date.now() < deadline) {
+    let allUpdated = true;
+    for (const idx of targets) {
+      const mtime = await fileMtime(path.join(o.schemaDir, `${o.toolNames[idx]}.json`));
+      if (mtime <= (o.beforeMtimes[idx] ?? 0)) {
+        allUpdated = false;
+        break;
+      }
+    }
+    if (allUpdated) {
+      if (settleMs > 0) await new Promise((r) => setTimeout(r, settleMs));
+      return;
+    }
+    await new Promise((r) => setTimeout(r, 10));
+  }
+}
+
 /** agy process + MCP bridge + agy session for one OpenCode session. */
 export class LiveSession implements PoolEntry {
   agySessionId?: string;
@@ -202,14 +260,30 @@ export class LiveSession implements PoolEntry {
       ? undefined
       : await McpBridge.start({
           tools: config.tools,
+          ...(config.advertisedTools ? { advertisedTools: config.advertisedTools } : {}),
           pending,
           log: (m) => deps.log("warn", m),
         });
+    const advertised = config.advertisedTools ?? config.tools;
+    const schemaDir = agyMcpSchemaDir(agyIsolatedHomeDir(deps.env));
+    const ingestTimeoutMs = deps.bridgeIngestTimeoutMs ?? BRIDGE_INGEST_TIMEOUT_MS;
+    const watchedNames =
+      config.tools.length > 0 && bridge && ingestTimeoutMs > 0
+        ? advertised.map((t) => t.name)
+        : [];
+    const beforeMtimes =
+      watchedNames.length > 0
+        ? await Promise.all(
+            (watchedNames.length === 1 ? [0] : [0, watchedNames.length - 1]).map((idx) =>
+              fileMtime(path.join(schemaDir, `${watchedNames[idx]}.json`)),
+            ),
+          )
+        : [];
     let proc: AgyAcpProcess | undefined;
     try {
       proc = await AgyAcpProcess.start({
         binaryPath: deps.agyPath,
-        ...(config.sideCall ? { args: AGY_SIDE_SPAWN_ARGS } : {}),
+        ...(config.sideCall ? { args: agySideSpawnArgs(deps.env) } : {}),
         cwd: config.session.cwd,
         env: buildAgyEnv(deps.env, {
           ...(bridge ? { bridgeUrl: bridge.url, bridgeToken: bridge.token } : {}),
@@ -231,6 +305,17 @@ export class LiveSession implements PoolEntry {
       if (config.tools.length > 0 && bridge) {
         const connected = await bridge.waitForClient(deps.bridgeConnectTimeoutMs ?? BRIDGE_CONNECT_TIMEOUT_MS);
         if (!connected) throw new AgyAcpError("bridge_unreachable", BRIDGE_NOT_CONNECTED_TEXT);
+        if (watchedNames.length > 0) {
+          const mtimeByIndex: number[] = [];
+          mtimeByIndex[0] = beforeMtimes[0] ?? 0;
+          if (watchedNames.length > 1) mtimeByIndex[watchedNames.length - 1] = beforeMtimes[1] ?? 0;
+          await waitForBridgeIngest({
+            schemaDir,
+            toolNames: watchedNames,
+            beforeMtimes: mtimeByIndex,
+            timeoutMs: ingestTimeoutMs,
+          });
+        }
       }
       return live;
     } catch (error) {
diff --git a/src/acp/mcp-bridge.ts b/src/acp/mcp-bridge.ts
index 2878426..51c3c57 100644
--- a/src/acp/mcp-bridge.ts
+++ b/src/acp/mcp-bridge.ts
@@ -198,6 +198,7 @@ function errorResult(text: string) {
 
 export class McpBridge {
   private clientSeen = false;
+  private listHandled = false;
   private waiters: Array<(connected: boolean) => void> = [];
   private closed = false;
   private current: { mcp: Server; transport: StreamableHTTPServerTransport };
@@ -209,15 +210,20 @@ export class McpBridge {
     private readonly makePair: (onList: () => void) => { mcp: Server; transport: StreamableHTTPServerTransport },
     private readonly log: ((msg: string) => void) | undefined,
   ) {
-    this.current = makePair(() => this.markClient());
+    this.current = makePair(() => {
+      this.listHandled = true;
+    });
   }
 
   static async start(opts: {
     tools: BridgeToolDef[];
+    /** Full tool list advertised to `tools/list` (for agy's shared schema cache). Defaults to `tools`. */
+    advertisedTools?: BridgeToolDef[];
     pending: PendingTools;
     log?: (msg: string) => void;
   }): Promise<McpBridge> {
     const { tools, pending, log } = opts;
+    const listed = opts.advertisedTools ?? tools;
     const ajv = new Ajv({ strict: false, allErrors: true });
     const validators = new Map<string, ValidateFunction>();
     for (const tool of tools) {
@@ -242,7 +248,7 @@ export class McpBridge {
       mcp.setRequestHandler(ListToolsRequestSchema, async () => {
         onList();
         return {
-          tools: tools.map((t) => ({
+          tools: listed.map((t) => ({
             name: t.name,
             ...(t.description === undefined ? {} : { description: t.description }),
             inputSchema: t.inputSchema as { type: "object"; [k: string]: unknown },
@@ -301,6 +307,7 @@ export class McpBridge {
     }
     try {
       let parsed: unknown;
+      let listedInRequest = false;
       if (req.method === "POST") {
         try {
           parsed = JSON.parse(await this.readBody(req));
@@ -311,13 +318,25 @@ export class McpBridge {
         const messages = Array.isArray(parsed) ? parsed : [parsed];
         if (messages.some((m) => isInitializeRequest(m)) && this.current.transport.sessionId !== undefined) {
           const old = this.current;
-          this.current = this.makePair(() => this.markClient());
+          this.current = this.makePair(() => {
+            this.listHandled = true;
+          });
           await this.current.mcp.connect(this.current.transport);
           this.log?.("MCP client re-initialized; replaced transport");
           void old.mcp.close().catch(() => {});
         }
+        listedInRequest = messages.some((m) => (m as { method?: unknown })?.method === "tools/list");
+      }
+      if (listedInRequest) {
+        this.listHandled = false;
+        res.once("finish", () => {
+          if (this.listHandled) this.markClient();
+        });
       }
       await this.current.transport.handleRequest(req, res, parsed);
+      if (listedInRequest && this.listHandled && res.writableFinished) {
+        this.markClient();
+      }
     } catch (error) {
       this.log?.(`bridge request failed: ${error instanceof Error ? error.message : String(error)}`);
       if (!res.headersSent) res.writeHead(500).end();
diff --git a/src/acp/process.ts b/src/acp/process.ts
index fa933e3..7ea19c4 100644
--- a/src/acp/process.ts
+++ b/src/acp/process.ts
@@ -7,7 +7,6 @@ import {
   AGY_ADC_ENV,
   AGY_API_KEY_ENV,
   AGY_API_KEY_OVERRIDE_ENV,
-  AGY_SPAWN_ARGS,
   BRIDGE_TOKEN_ENV,
   BRIDGE_URL_ENV,
   IDLE_TIMEOUT_MS,
@@ -15,6 +14,7 @@ import {
   RPC_CONTROL_TIMEOUT_MS,
   SESSION_CLOSE_TIMEOUT_MS,
   STARTUP_TIMEOUT_MS,
+  agySpawnArgs,
 } from "./constants";
 import { createAgyDebugLog } from "./debug";
 import { JsonRpcConnection } from "./rpc";
@@ -265,7 +265,8 @@ export class AgyAcpProcess {
   }
 
   static async start(opts: AgyProcessOptions): Promise<AgyAcpProcess> {
-    const child = spawn(opts.binaryPath, [...(opts.args ?? AGY_SPAWN_ARGS)], {
+    const spawnArgs = [...(opts.args ?? agySpawnArgs(opts.env))];
+    const child = spawn(opts.binaryPath, spawnArgs, {
       cwd: opts.cwd,
       env: opts.env,
       stdio: ["pipe", "pipe", "pipe"],
@@ -276,7 +277,7 @@ export class AgyAcpProcess {
     const debug = createAgyDebugLog(opts.env, [opts.env[BRIDGE_TOKEN_ENV], opts.env[AGY_API_KEY_ENV]]);
     debug?.(
       "spawn",
-      `pid=${child.pid ?? "none"} binary=${opts.binaryPath} args=${JSON.stringify(opts.args ?? AGY_SPAWN_ARGS)} cwd=${opts.cwd}`,
+      `pid=${child.pid ?? "none"} binary=${opts.binaryPath} args=${JSON.stringify(spawnArgs)} cwd=${opts.cwd}`,
     );
 
     let stderrTail = "";
diff --git a/src/acp/register.ts b/src/acp/register.ts
index 59c371a..7b34c1b 100644
--- a/src/acp/register.ts
+++ b/src/acp/register.ts
@@ -13,6 +13,13 @@ import { createAgyDebugLog } from "./debug";
 import { resolveSoftTimeoutMs } from "./tool-timeout";
 import { AgyAcpError, type AgyErrorCode } from "./errors";
 import { AgyAcpLanguageModel, type AgyAcpDeps, type LiveSession } from "./language-model";
+import type { BridgeToolDef } from "./mcp-bridge";
+
+/**
+ * Shared across all workspace registrations in this OpenCode process so narrower
+ * subagents never wipe schemas from agy's isolated bridge schema cache.
+ */
+const sharedKnownTools = new Map<string, BridgeToolDef>();
 import { AgyProcessPool, applyAgyAuthEnv, type AcpModelInfo } from "./process";
 import {
   normalizeAgyPath,
@@ -306,6 +313,7 @@ export async function registerAgyAcpProvider(
       if (failure !== undefined) setStatus({ status: "needs_auth", message: failure });
       else if (status.status === "needs_auth" && probe) setStatus(statusFromProbe(probe));
     },
+    knownTools: sharedKnownTools,
     ...depOverrides,
   };
   Object.defineProperty(deps, "agyPath", {
diff --git a/test/acp/agy-plugin.test.ts b/test/acp/agy-plugin.test.ts
index 69c488d..f4c7cd3 100644
--- a/test/acp/agy-plugin.test.ts
+++ b/test/acp/agy-plugin.test.ts
@@ -122,11 +122,12 @@ describe("template", () => {
     });
     expect(primary.body).toContain("call_mcp_tool");
     expect(primary.body).toContain("opencode-bridge_bridge");
-    expect(primary.body).toMatch(/system prompt/i);
+    expect(primary.body).toContain('ToolName: "read"');
+    expect(primary.body).toContain("<artifacts>");
     expect(primary.body).toContain("OpenCode `read`");
     expect(primary.body).not.toMatch(/read_file/);
-    expect(primary.body).not.toContain("opencode-bridge_bridge/<tool>.json");
-    expect(primary.body).not.toMatch(/before the first call/i);
+    expect(primary.body).toContain("opencode-bridge_bridge/<tool>.json");
+    expect(primary.body).toMatch(/before the first call/i);
     expect(primary.body).not.toContain(String.fromCharCode(0x2014));
 
     const side = parseFrontmatter(fs.readFileSync(path.join(dir, "agents", "opencode-side.md"), "utf8"));
diff --git a/test/acp/language-model.test.ts b/test/acp/language-model.test.ts
index 7d13f28..44322c2 100644
--- a/test/acp/language-model.test.ts
+++ b/test/acp/language-model.test.ts
@@ -9,12 +9,13 @@ import type {
 } from "@ai-sdk/provider";
 import { afterEach, describe, expect, it, vi } from "vitest";
 import {
-  AGY_SIDE_SPAWN_ARGS,
   CANCELLED_TEXT,
   FORK_HEADER,
   MAX_PROMPT_BYTES,
   SIDE_POOL_KEY,
   STILL_RUNNING_TEXT,
+  agySideSpawnArgs,
+  agySpawnArgs,
 } from "../../src/acp/constants";
 import { BRIDGE_NOT_CONNECTED_TEXT, TOS_DISABLED_TEXT } from "../../src/acp/errors";
 import {
@@ -221,7 +222,7 @@ describe("AgyAcpLanguageModel", () => {
     expect(h.deps.ensurePlugin).toHaveBeenCalledTimes(1);
     expect(logExistedAtInstall).toBe(false);
     const start = h.starts()[0];
-    expect(start.argv).toEqual(["acp", "--agent", "opencode"]);
+    expect(start.argv).toEqual([...agySpawnArgs(h.deps.env)]);
     expect(start.env.AGY_ACP_BRIDGE_URL).toMatch(/^http:\/\/127\.0\.0\.1:\d+\/mcp$/);
     expect(start.env.AGY_ACP_BRIDGE_TOKEN).toBe("set");
     const newParams = h.recv("session/new")[0].message.params;
@@ -970,7 +971,7 @@ describe("AgyAcpLanguageModel", () => {
     expect(errorsOf(parts)).toHaveLength(0);
     expect(finishOf(parts).finishReason.unified).toBe("stop");
     const start = h.starts()[0];
-    expect(start.argv).toEqual([...AGY_SIDE_SPAWN_ARGS]);
+    expect(start.argv).toEqual([...agySideSpawnArgs(h.deps.env)]);
     expect(start.env.AGY_ACP_BRIDGE_URL).toBe("unset");
     expect(start.env.AGY_ACP_BRIDGE_TOKEN).toBe("unset");
     expect(h.bridge("tools/list")).toHaveLength(0);
@@ -999,7 +1000,7 @@ describe("AgyAcpLanguageModel", () => {
     expect(errorsOf(parts)).toHaveLength(0);
     expect(finishOf(parts).finishReason.unified).toBe("stop");
     const start = h.starts()[0];
-    expect(start.argv).toEqual([...AGY_SIDE_SPAWN_ARGS]);
+    expect(start.argv).toEqual([...agySideSpawnArgs(h.deps.env)]);
     expect(start.env.AGY_ACP_BRIDGE_URL).toBe("unset");
     expect(start.env.AGY_ACP_BRIDGE_TOKEN).toBe("unset");
     expect(h.bridge("tools/list")).toHaveLength(0);
@@ -1405,7 +1406,7 @@ describe("AgyAcpLanguageModel", () => {
     expect(errorsOf(parts)).toHaveLength(0);
     expect(finishOf(parts).finishReason.unified).toBe("stop");
     expect(startSpy).not.toHaveBeenCalled();
-    expect(h.starts()[0].argv).toEqual([...AGY_SIDE_SPAWN_ARGS]);
+    expect(h.starts()[0].argv).toEqual([...agySideSpawnArgs(h.deps.env)]);
     expect(h.starts()[0].env.AGY_ACP_BRIDGE_URL).toBe("unset");
     expect(h.starts()[0].env.AGY_ACP_BRIDGE_TOKEN).toBe("unset");
     expect(h.bridge("tools/list")).toHaveLength(0);
@@ -1437,7 +1438,7 @@ describe("AgyAcpLanguageModel", () => {
     expect(textOf(second)).toBe("## Objective");
     expect(finishOf(second).finishReason.unified).toBe("stop");
     expect(h.starts()).toHaveLength(1);
-    expect(h.starts()[0].argv).toEqual([...AGY_SIDE_SPAWN_ARGS]);
+    expect(h.starts()[0].argv).toEqual([...agySideSpawnArgs(h.deps.env)]);
     expect(h.recv("session/new")).toHaveLength(2);
     expect(h.recv("session/close")).toHaveLength(2);
     expect(h.recv("session/set_model")).toHaveLength(1);
@@ -4076,7 +4077,7 @@ describe("AgyAcpLanguageModel session/fork for compaction and generate side call
     expect(errorsOf(compact)).toHaveLength(0);
     expect(textOf(compact)).toBe("## Objective\nDone");
     expect(h.starts()).toHaveLength(2);
-    expect(h.starts()[1].argv).toEqual([...AGY_SIDE_SPAWN_ARGS]);
+    expect(h.starts()[1].argv).toEqual([...agySideSpawnArgs(h.deps.env)]);
     expect(h.deps.pool.get(SIDE_POOL_KEY)?.bridge).toBeUndefined();
     expect(h.recv("session/fork")[0].message.params).toEqual({
       sessionId: "s-primary",
diff --git a/src/acp/session-sync.ts b/src/acp/session-sync.ts
index c894559..7de2668 100644
--- a/src/acp/session-sync.ts
+++ b/src/acp/session-sync.ts
@@ -478,6 +478,12 @@ function toolResultsOf(msgs: LanguageModelV3Message[]) {
   return results;
 }
 
+const INJECTED_INSTRUCTION_RE = /^\s*Instructions from:\s+\S+/;
+
+function isInjectedInstructionBlock(b: AcpContentBlock): b is { type: "text"; text: string } {
+  return b.type === "text" && INJECTED_INSTRUCTION_RE.test(b.text);
+}
+
 export function decideSync(
   record: SessionRecord | undefined,
   prompt: LanguageModelV3Prompt,
@@ -511,14 +517,30 @@ export function decideSync(
   while (toolEnd < tail.length && tail[toolEnd]!.role === "tool") toolEnd++;
   if (toolEnd > 0) {
     const rest = tail.slice(toolEnd);
+    const toolResults = toolResultsOf(tail.slice(0, toolEnd));
     if (rest.length === 0) {
-      return { kind: "continue", blocks: [], toolResults: toolResultsOf(tail) };
+      return { kind: "continue", blocks: [], toolResults };
     }
     if (rest.every((m) => m.role === "user")) {
+      const blocks = rest.flatMap(userBlocks);
+      const injected: string[] = [];
+      const userOnly: AcpContentBlock[] = [];
+      for (const b of blocks) {
+        if (isInjectedInstructionBlock(b)) injected.push(b.text);
+        else userOnly.push(b);
+      }
+      if (injected.length > 0 && toolResults.length > 0) {
+        const last = toolResults[toolResults.length - 1]!;
+        const suffix = injected.join("\n\n");
+        last.outcome = {
+          ...last.outcome,
+          text: last.outcome.text ? `${last.outcome.text}\n\n${suffix}` : suffix,
+        };
+      }
       return {
         kind: "continue",
-        blocks: rest.flatMap(userBlocks),
-        toolResults: toolResultsOf(tail.slice(0, toolEnd)),
+        blocks: userOnly,
+        toolResults,
       };
     }
   }
diff --git a/test/acp/session-sync.test.ts b/test/acp/session-sync.test.ts
index 22926ef..d234730 100644
--- a/test/acp/session-sync.test.ts
+++ b/test/acp/session-sync.test.ts
@@ -383,6 +383,48 @@ describe("decideSync", () => {
     });
   });
 
+  it("folds OpenCode injected Instructions from: user messages into the last tool result instead of deferring", () => {
+    const hist = [user("a")];
+    const instr1 = "Instructions from: /repo/AGENTS.md\n# Rules";
+    const instr2 = "Instructions from: /repo/sub/AGENTS.md\n# Sub rules";
+
+    const onlyInjected = decideSync(
+      rec(hist),
+      [...hist, toolMsg("c1", "read", { type: "text", value: "file contents" }), user(instr1), user(instr2)],
+      "fp",
+    );
+    expect(onlyInjected).toEqual({
+      kind: "continue",
+      toolResults: [
+        { toolCallId: "c1", outcome: { text: `file contents\n\n${instr1}\n\n${instr2}`, isError: false } },
+      ],
+      blocks: [],
+    });
+
+    const mixed = decideSync(
+      rec(hist),
+      [
+        ...hist,
+        toolMsg("c1", "read", { type: "text", value: "" }),
+        user(instr1),
+        user("real user steer"),
+      ],
+      "fp",
+    );
+    expect(mixed).toEqual({
+      kind: "continue",
+      toolResults: [{ toolCallId: "c1", outcome: { text: instr1, isError: false } }],
+      blocks: [{ type: "text", text: "real user steer" }],
+    });
+
+    const standalone = decideSync(rec(hist), [...hist, asst("done"), user(instr1)], "fp");
+    expect(standalone).toEqual({
+      kind: "continue",
+      toolResults: [],
+      blocks: [{ type: "text", text: instr1 }],
+    });
+  });
+
   it("non-steering user and tool mixes still yield catch-up", () => {
     const hist = [user("a")];
     const userThenTool = decideSync(
```
