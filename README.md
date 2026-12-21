# Pi AI Assistant

A voice-activated local AI assistant running on a Raspberry Pi 5 with the
AI HAT+ 2 (Hailo-10H). It is a **learning project and an experiment** — not a
product, and not an attempt to compete with agents like Hermes or OpenClaw.

The point is to learn how a small, fully local assistant works end to end:
a microphone in, a small model running on the Hailo accelerator, a spoken
reply out, a little memory, and (later) a few tools. Everything runs on the
Pi. Nothing is sent to a cloud service.

Expect it to be slow. The models are 1–1.5B parameters, running at a few
tokens a second. That is part of the experiment, not a bug to chase.

## Hardware

- Raspberry Pi 5, 8 GB (hostname `PiBot1`)
- AI HAT+ 2 with Hailo-10H accelerator, firmware 5.1.1
- Hailo GenAI Model Zoo / hailo-ollama 5.1.1 — the model server runs on
  **port 8000**, not standard Ollama's port 11434

## Models

`hailo-ollama` on port 8000 lists these models:

- `qwen2.5-instruct:1.5b` — the chat model used by the bots below
- `qwen2.5-coder:1.5b` — code, not chat
- `qwen2:1.5b`
- `llama3.2:3b`
- `deepseek_r1_distill_qwen:1.5b`

## Phase 1 — what works

Phase 1 is the base to refresh and stabilise before adding memory and
tools. It worked a while ago; this refresh fixes the three bugs found on
review (see below) and does not change the design.

| File | What it is |
| --- | --- |
| `yoda_bot.py` | The main voice bot. Wake word "yoda", then a 30-second follow-up window. Listens with Vosk, answers with the instruct model, speaks with pyttsx3/espeak, and remembers the last 3 turns in SQLite (`yoda_holocron.db`). Answers as Yoda, 1–2 sentences. |
| `assistant_bot.py` | A typed-input bot. It classifies each request as CHAT, SEARCH or WEATHER, then chats with memory. Weather and search are placeholders for now — they just say the integration is coming. |
| `hailo_chat.py` | A clean typed chat test harness for all 5 models on port 8000, with timing and tokens/sec statistics. Use this first to check the HAT and the server are working. |
| `first_test.py` | The very first HAT connection test. Lists the models on the server, then asks llama3.2:3b for a 200-word essay and measures words per second. |
| `voice_test.py` | One-shot voice test: listens once, transcribes with Whisper (tiny.en), asks the model, speaks the reply. No wake word, no memory, runs once and exits. |
| `voice_test2.py` | Identical to `voice_test.py` — same code, same Whisper setup. |
| `atis.py` | Moved to the voice-copilot repo (Dec 20, 2026) — it is a flight-sim tool, not part of this assistant. |

**Important — rotate the old CheckWX key:** the key was in `atis.py` in
this public repo, so removing it from the file is not enough — it is still
in the repo's git history. Revoke/rotate it on CheckWX and use the new
key via `CHECKWX_API_KEY` in the voice-copilot copy.

Note on speech: Phase 1 as built uses **Vosk** for speech-to-text and
**pyttsx3/espeak** for text-to-speech. Whisper (STT) and Piper (TTS) were
the original plan and may be tried later — they are not what this code
uses today.

## Run it

On the Pi, in `~/AI_Projects/hailo_lab/scripts`:

```bash
# Check the model server first
curl http://localhost:8000/hailo/v1/list

# Typed chat test (no mic needed)
python3 hailo_chat.py

# The voice bot (mic + speaker needed)
python3 yoda_bot.py
```

Say "yoda" to wake it, then ask something. It stays awake for 30 seconds
after each reply, so you can follow up without saying the wake word again.
Press Ctrl+C to stop it.

## Fixes in this refresh (Dec 20, 2026)

1. **Chat model** — `yoda_bot.py` and `assistant_bot.py` used
   `qwen2.5-coder:1.5b` for chatting. Changed both to
   `qwen2.5-instruct:1.5b`.
2. **Wrong port** — `assistant_bot.py` pointed at `localhost:11434`
   (standard Ollama). Changed to `localhost:8000` (hailo-ollama), or it
   would never reach the model server.
3. **`yoda_bot.py` bugs** — it saved every exchange to memory *twice*,
   so the history doubled; the second save was removed. It also called
   `main()` at the end without defining `main()`; the main loop is now
   wrapped in a real `def main():`. The unused `from unittest import result`
   import was removed as well.

## Cognitive blueprint — Phase 1 memory (from John's workbook)

`agent_config.yaml` holds the agent's identity, system prompt, allowed
tools and memory policy, separate from the code. `setup_agent.py` reads
it and creates the hierarchical SQLite memory database
(`agent_memory.db`, WAL mode — good on a Pi):

- `short_term_events` — raw session log: user input, reasoning,
  tool calls/responses, system logs
- `semantic_memory` — long-term facts, preferences and rules
  (key/value, with confidence)
- `episodic_memory` — past episodes: goal, summary, outcome
  (success/failure/partial), error pattern, and the reflector lesson
- `procedural_memory` — reusable workflows / tool chains, with
  success and failure counts
- `reflector_runs` — log of each consolidation run

Run once on the Pi, in the scripts folder:

```bash
python3 setup_agent.py
```

This is the Phase 1 memory design — it replaces the single
`interactions` table in `yoda_bot.py` for the main assistant. The
reflector (which moves short-term events into episodic/semantic
memory) is Phase 3 work: run it on demand at the end of a session
first, not automatically in the background.

`reflector.py` is that reflector, as a separate on-demand script:

```bash
python3 reflector.py --dry-run   # show what it would do, write nothing
python3 reflector.py              # consolidate all unconsolidated sessions
python3 reflector.py --session abc123
python3 reflector.py --use-llm   # ask the model to write the lesson
```

It reads unconsolidated `short_term_events`, detects tool errors by
rule (fast and deterministic, works even if the model server is down),
writes one lesson per session into `episodic_memory`, marks the events
consolidated, and logs the run in `reflector_runs`. With `--use-llm`
it asks the instruct model for the lesson instead, falling back to
the rule-based lesson if the server does not answer.

`PROJECT_PLAN.md` is the high-level plan for the whole project:
Phase 0 stabilise, Phase 1 memory, Phase 2 tools, Phase 3
self-improvement.

## Not in the repo

- The Vosk model (`model/`, ~68 MB) — download `vosk-model-small-en-us-0.15`
  and rename it to `model`.
- The virtual environment (`.venv/`), databases (`*.db`), logs (`*.log`),
  and `*.zip` files — see `.gitignore`.

## Next steps

- Test this refresh end to end on the Pi: wake word, a follow-up, and a
  spoken reply, and check the memory file has one copy of each exchange.
- Then add memory and tools, one at a time, on top of this stable base.
- Try Whisper/Piper as an alternative voice loop only after the base is
  stable — do not swap the voice stack and add tools in the same step.
