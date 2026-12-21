# Pi AI Assistant — High-Level Project Plan

## Purpose

A voice-activated local AI assistant on a Raspberry Pi 5 with the AI HAT+ 2
(Hailo-10H). **This is a learning project and an experiment, not a product,
and not an attempt to compete with agents like Hermes or OpenClaw.**

The point is to learn how a small, fully local assistant works end to end:
microphone in, a small model on the Hailo accelerator, a spoken reply out,
a little memory, and (later) a few tools. Everything runs on the Pi.
Nothing is sent to a cloud service.

Expect it to be slow. The models are 1–1.5B parameters, at a few tokens
a second. That is part of the experiment, not a bug to chase.

## Working rules

- **One change at a time.** Test it, then move on — do not swap the voice
  stack and add tools in the same step.
- **Test on the Pi, then commit and push.** Like the voice-copilot rhythm:
  a thing that works gets committed locally, then pushed once tested.
- **Fixed, tested pieces only.** The assistant only ever runs commands and
  tools from a fixed list. No arbitrary shell commands, no self-installing
  packages, no unsupervised internet actions.
- **Keep it simple enough for the hardware.** SQLite and plain text first.
  Embeddings, vector search and bigger models only if the simple version
  proves too limited — and only after measuring speed on the Pi.

## Phase 0 — Stabilise the current build

*Now, before the Mexico trip (Jan 8, 2027). Goal: Phase 1 as built works
end to end again, reliably.*

1. Apply the Dec 20 refresh: instruct model (not coder), port 8000
   (not 11434), single memory save, real `main()` in `yoda_bot.py`.
2. Test in order: `hailo_chat.py` (typed, no mic), then `yoda_bot.py`
   (wake word "yoda", a follow-up, a spoken reply). Check
   `yoda_holocron.db` has one copy of each exchange.
3. Tidy the repo: README, requirements.txt, .gitignore in place; `atis.py`
   moved to the voice-copilot repo; CheckWX key rotated (it was in the
   public repo's history).
4. Remote control: set up Raspberry Pi Connect, test it from the
   Chromebook at home, then test the travel setup — phone hotspot, and
   the GL.iNet Beryl AX travel router in repeater mode on hotel Wi-Fi.
5. Backup: make sure the working code is pushed to GitHub, and note the
   Pi's working setup (OS, HailoRT / model zoo 5.1.1, hailo-ollama on
   port 8000) in the README.

*Done when: you can wake it, ask two questions in a row, hear both
answers, and the memory file looks right — from the Chromebook, away
from the Pi.*

## Phase 1 — Enhance memory: levels of memory

*Goal: it remembers the right things, at the right timescale, without
the history growing into a mess.*

- **Short-term (already exists):** the last few turns, kept in SQLite
  (`yoda_holocron.db`), fed into each prompt. Keep it at 3–5 turns.
- **Session memory:** a short summary at the end of each session —
  what was asked, what was decided. Stored as one row per session,
  not every turn.
- **Long-term memory:** durable facts and preferences, stored
  separately and edited by hand at first — e.g. "John likes short
  answers", "the Pi is called PiBot1", "favourite model is
  qwen2.5-instruct". The assistant reads these into the prompt; it
  does not invent new long-term facts on its own.
- **Recall:** start simple — most recent first, plus a keyword search
  over the session summaries. Only consider embeddings/vector search
  if keyword recall is clearly failing, and measure the speed cost.

**Workbook design (Dec 20, 2026):** John's agentic-AI workbook gives
this phase a concrete shape, now in the repo as `agent_config.yaml`
and `setup_agent.py`. The YAML blueprint holds identity, system prompt,
allowed tools (`search_duckduckgo`, `query_sqlite_memory`,
`get_weather`, plus `get_time`) and memory policy, separate from the
code. `setup_agent.py` creates `agent_memory.db` (WAL mode) with five
tables: `short_term_events` (raw session log), `semantic_memory`
(facts/preferences/rules), `episodic_memory` (past episodes, outcome
and reflector lesson), `procedural_memory` (reusable workflows/tool
chains), and `reflector_runs` (consolidation log). This replaces the
single `interactions` table in `yoda_bot.py` for the main assistant.
The reflector is Phase 3 — run it on demand at the end of a session
first, not automatically in the background.

*Done when: it can answer "what did we talk about yesterday?" from a
session summary, and it uses a stored preference without being told
again — and the prompt stays short enough to stay fast.*

## Phase 2 — Add tools

*Goal: it can do a few useful things, not just chat. The router in
`assistant_bot.py` already sketches this (CHAT / SEARCH / WEATHER).*

Candidate tools, in order:

1. **Time and date** — trivial, no network, a good first tool to prove
   the pattern.
2. **Weather** — reuse the CheckWX / ATIS idea (now in the voice-copilot
   repo): current conditions for an airport or place, in one short
   spoken sentence.
3. **Web search** — a simple search API or a fetched page, summarised
   in 1–2 sentences. Keep the summary short; the model is small and
   slow, and long web pages will swamp it.
4. **Notes** — save a short note to a file ("remember that…"), and read
   notes back. This is the bridge to Phase 1's long-term memory.
5. Later, only if the pattern is solid: calendar, timers, or a
   flight-sim lookup (e.g. ATIS for a departure airport).

How a tool runs: the model (or a simple classifier first) picks a tool
from the fixed list, Python runs it, and the result is fed back to the
model for a short spoken answer. The model never runs a tool that is
not on the list, and a tool never runs a shell command.

*Done when: "what's the weather at Toronto Pearson?" and "what time is
it?" come back as short spoken answers, with the tool call visible in
the terminal log — and a request that matches no tool just gets a chat
answer, not an error.*

## Phase 3 — Self-improvement (in the learning sense)

*Goal: the assistant gets better at being itself, by measuring and
tuning — not by rewriting itself.*

This phase is **not** autonomous self-modification. The assistant does
not edit its own code, install things, or change its own tools. Instead:

1. **Logging and review:** keep a simple log of each session — what was
   asked, which tool (if any) ran, how long the reply took, and whether
   it was right. Review the log yourself, once a week.
2. **Prompt tuning:** try small changes to the system prompt (shorter,
   plainer, different stop words) and compare the same 5–10 test
   questions each time. Keep what works, revert what does not.
3. **Model comparison:** run the same test questions against the 5
   Hailo models and record tokens/sec and answer quality. The "best"
   model may differ by task — chat vs. routing vs. summarising.
4. **Memory pruning:** summarise old sessions, drop stale short-term
   turns, and correct long-term facts that turned out wrong. The
   assistant suggests, you decide.
5. **Failure list:** keep a short list of things it gets wrong
   (misheard words, slow replies, wrong tool choice) and fix one at a
   time, in Phase 0 style.

*Done when: there is a repeatable test — the same questions, the same
timing log — and each change can be shown to help or hurt, instead of
guessed at.*

## Later, only after Phase 3 is solid

- **Voice loop upgrade:** try Whisper for speech-to-text and Piper for
  text-to-speech, and compare with the current Vosk + pyttsx3/espeak
  loop on the same test phrases. Only swap if it is clearly better.
- **Better wake word:** the current "yoda" check is a plain substring
  match on Vosk output. A dedicated wake-word check is a possible
  later step, if false wakes become a problem.
- **Travel mode:** a stripped-down mode for Mexico — fewer tools,
  shorter answers, everything offline except weather/search when
  Wi-Fi is available.

## Risks to watch

- **Speed:** 1–1.5B models at a few tokens/sec. Long prompts and long
  answers hurt. Keep prompts and replies short.
- **Speech recognition:** Vosk's small model will mishear names and
  uncommon words. Test with real phrases, not just clean ones.
- **Power and heat:** the HAT+ 2 under sustained load, in a warm room
  or a travel bag, needs airflow. Watch for throttling on long sessions.
- **Hotel Wi-Fi:** captive portals can block a headless Pi. Phone
  hotspot or the travel router is the fallback, tested before travel.
- **Secrets in the repo:** no API keys in code, ever — environment
  variables only. The CheckWX key incident (Dec 20) is the reminder.
