---
name: self-reflect
description: >-
  Hermes-style self-learning reflection loop backed by Hindsight memory. Use
  when the user asks to reflect on recent sessions, crystallize lessons/skills,
  review past mistakes, or update persistent memory after completing a complex
  task.
---

# Self-Reflect (Hermes-Style Learning Loop on Hindsight)

Review recent conversation history, extract reusable lessons and user
preferences, and persist them into the right tier of the Hindsight memory system
and local skill/rule files without duplicating existing entries.

## Procedure

1. **Gather recent session traces**
   Run the bundled transcript digest script (adjust `--limit` or pass
   `--session <id>` for a specific conversation):
   ```nu
   python3 -B ~/.gemini/config/skills/self-reflect/scripts/recent_sessions.py --limit 8
   ```
   - Internal Hindsight LLM-provider transcripts (`"You keep a long-term
     memory..."`, `"Extract SIGNIFICANT facts..."`, `"Reply with the single word
     OK"`) are skipped automatically (pass `--include-internal` to view them).
   - **Sandbox note (standalone `agy`)**: Antigravity's sandbox only mounts the
     *current* session's brain directory, so reading sibling sessions requires
     `BypassSandbox: true` (follow the `bash-review` inspection pipeline: write
     a `.nu` script in scratch, call `inspect_command_script`, then execute
     `nu <script>`).
   - For deeper detail on a specific turn, inspect the session's
     `~/.gemini/antigravity-cli/brain/<id>/.system_generated/logs/transcript.jsonl`.

2. **Audit existing Hindsight memory first (prevent duplicates & catch stale facts)**
   Use the `hindsight` MCP server (directly in `agy`, or via `tools.hindsight.*`
   inside `execute` in OpenCode):
   - Call `list_documents` to see existing stable `document_id`s.
   - Call `recall` and/or `reflect` on the topics touched in recent sessions.
   - Check `list_mental_models` and `list_directives` when relevant.
   - Read `~/.gemini/config/GEMINI.md` (and `~/.config/opencode/AGENTS.md` if
     applicable) and list `~/.gemini/config/skills/`.

3. **Distill high-signal lessons only**
   Focus on:
   - User corrections and explicit preferences.
   - Non-obvious tool flags, schema/config quirks, or environment gotchas that
     caused retries or errors.
   - Reusable multi-step procedures that succeeded after troubleshooting.
   - Stale or superseded memories/skills that contradict the current setup.
   Skip one-off trivia or things the model already knows by default.

4. **Route each lesson to the right persistence tier**
   - **Fact / gotcha / environment detail** → call `retain` (or `sync_retain`
     when immediate availability is needed) on `hindsight` with clear `context`,
     `tags`, and a stable `document_id`.
     - When updating an existing topic, reuse its `document_id` with
       `update_mode: "replace"` instead of creating duplicates.
     - For obsolete entries, remove or invalidate them with `delete_document` or
       `invalidate_memory`.
   - **Recurring domain synthesis** → create or refresh a Hindsight mental model
     (`create_mental_model`, `update_mental_model`, `refresh_mental_model`).
   - **Always-on memory directive** → `create_directive` on `hindsight`, or for
     short behavioral rules, propose/append a brief bullet to
     `~/.gemini/config/GEMINI.md` (keeping the rules budget tight).
   - **Reusable multi-step workflow** → create or update a skill under
     `~/.gemini/config/skills/<skill-name>/SKILL.md` (with any helper scripts in
     `scripts/`).

5. **Report transparently**
   Summarize every Hindsight memory/document/mental model/directive created,
   updated, or invalidated (with IDs), plus any edits made to `GEMINI.md` or
   `skills/`, so the user can inspect or revert anything easily.
