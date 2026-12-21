#!/usr/bin/env python3
"""Reflector — on-demand memory consolidation for the Pi AI Assistant.

Reads unconsolidated rows from short_term_events in agent_memory.db,
works out what happened in each session, and writes one lesson per
session into episodic_memory, plus a row in reflector_runs.

This is Phase 3 work, run on demand — not automatically in the
background. Run it at the end of a session, on the Pi:

    python3 reflector.py                  # consolidate all sessions
    python3 reflector.py --session abc123  # one session only
    python3 reflector.py --dry-run         # show what it would do, write nothing

By default it uses simple rules to detect errors (a tool response
containing "error", "failed", "Traceback", etc.). That is deliberate:
it is fast, deterministic, and works even when the model server is
down. With --use-llm it will also ask the instruct model to write
the lesson, falling back to the rule-based lesson if the server
does not answer.
"""
import argparse
import json
import sqlite3
import sys

try:
    import yaml
except ImportError:  # PyYAML is in requirements.txt; config is optional
    yaml = None

DEFAULT_DB = "agent_memory.db"
DEFAULT_CONFIG = "agent_config.yaml"

ERROR_WORDS = (
    "error", "failed", "failure", "traceback", "exception",
    "not found", "timed out", "timeout", "refused", "unreachable",
)

# Lessons for the error patterns we have actually seen on this project.
# Keep them concrete and specific — a vague lesson helps nobody.
KNOWN_LESSONS = {
    "11434": "hailo-ollama runs on port 8000, not standard Ollama port 11434. Check the port before assuming the model server is down.",
    "coder": "Use qwen2.5-instruct for chat, not qwen2.5-coder. The coder model is for code.",
}


def load_config(path=DEFAULT_CONFIG):
    if yaml is None:
        return {}
    try:
        with open(path, "r", encoding="utf-8") as f:
            return yaml.safe_load(f) or {}
    except FileNotFoundError:
        return {}


def detect_errors(events):
    """Return (error_events, error_pattern) from a list of event dicts."""
    error_events = []
    for ev in events:
        text = (ev["content"] or "").lower()
        if ev["event_type"] in ("tool_response", "system_log") and any(
            w in text for w in ERROR_WORDS
        ):
            error_events.append(ev)
    if not error_events:
        return [], None
    # Name the pattern after the first recognisable clue, if any.
    first = (error_events[0]["content"] or "").lower()
    for clue in KNOWN_LESSONS:
        if clue in first:
            return error_events, clue
    return error_events, "tool_error"


def lesson_for(error_pattern, error_events):
    if error_pattern in KNOWN_LESSONS:
        return KNOWN_LESSONS[error_pattern]
    if error_events:
        snippet = (error_events[0]["content"] or "").strip()[:120]
        return f"Tool call failed ({error_pattern}). First error was: {snippet}. Check the tool, its inputs, and whether the service it calls is actually running before retrying."
    return "Session completed without a tool error. No corrective lesson needed."


def llm_lesson(summary, model_host, model_name):
    """Ask the instruct model for a one-sentence lesson. None on failure."""
    try:
        from ollama import Client

        client = Client(host=model_host)
        response = client.generate(
            model=model_name,
            prompt=(
                "You are reviewing a session of a small local AI assistant. "
                "Write one short, concrete lesson (one sentence) the assistant "
                "should remember so it does not repeat the same mistake.\n\n"
                f"Session summary:\n{summary}"
            ),
            options={"num_predict": 60, "temperature": 0.3},
        )
        text = (response.get("response") or "").strip()
        return text or None
    except Exception as e:  # server down, model missing, etc. — fall back to rules
        print(f"[reflector] LLM lesson unavailable ({e}); using rule-based lesson.")
        return None


def consolidate(db_path, session_id=None, dry_run=False, use_llm=False, config=None):
    config = config or {}
    model = (config.get("model") or {}) if isinstance(config, dict) else {}
    model_host = model.get("host", "http://localhost:8000")
    model_name = model.get("name", "qwen2.5-instruct:1.5b")

    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()

    query = (
        "SELECT * FROM short_term_events WHERE is_consolidated = 0"
        + (" AND session_id = ?" if session_id else "")
        + " ORDER BY session_id, id"
    )
    params = (session_id,) if session_id else ()
    rows = cur.execute(query, params).fetchall()
    if not rows:
        print("No unconsolidated events found. Nothing to do.")
        return 0

    # Group by session
    sessions = {}
    for row in rows:
        sessions.setdefault(row["session_id"], []).append(dict(row))

    consolidated = 0
    for sid, events in sessions.items():
        user_inputs = [e for e in events if e["event_type"] == "user_input"]
        tool_calls = [e for e in events if e["event_type"] == "tool_call"]
        goal = (user_inputs[0]["content"] if user_inputs else "(no user input)")[:200]
        summary = (
            f"{len(events)} events, {len(user_inputs)} user inputs, "
            f"{len(tool_calls)} tool calls: "
            + ", ".join((e["content"] or "")[:60] for e in tool_calls)
        )
        error_events, error_pattern = detect_errors(events)
        if error_events:
            outcome = "failure" if len(error_events) >= 2 else "partial"
        else:
            outcome = "success"

        lesson = lesson_for(error_pattern, error_events)
        if use_llm and error_events:
            llm_text = llm_lesson(summary, model_host, model_name)
            if llm_text:
                lesson = llm_text

        print(f"\nSession {sid}: {outcome} — {summary}")
        print(f"  Lesson: {lesson}")

        if dry_run:
            continue

        cur.execute(
            """INSERT INTO episodic_memory
               (session_id, task_goal, execution_summary, outcome,
                error_pattern, reflector_lesson)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (sid, goal, summary, outcome, error_pattern, lesson),
        )
        cur.execute(
            "UPDATE short_term_events SET is_consolidated = 1 "
            "WHERE session_id = ? AND is_consolidated = 0",
            (sid,),
        )
        cur.execute(
            """INSERT INTO reflector_runs
               (session_id, events_processed, insights_extracted)
               VALUES (?, ?, ?)""",
            (sid, len(events), 1),
        )
        consolidated += 1

    if not dry_run:
        conn.commit()
        print(f"\nConsolidated {consolidated} session(s).")
    else:
        print(f"\nDry run: would consolidate {len(sessions)} session(s).")
    conn.close()
    return consolidated


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", default=DEFAULT_DB, help="SQLite database path")
    parser.add_argument("--session", help="Consolidate one session only")
    parser.add_argument("--dry-run", action="store_true", help="Show, do not write")
    parser.add_argument("--use-llm", action="store_true",
                        help="Ask the model to write the lesson (falls back to rules)")
    args = parser.parse_args(argv)
    config = load_config()
    db_path = (config.get("memory_policy") or {}).get("database_path", args.db) \
        if isinstance(config, dict) else args.db
    return consolidate(db_path, args.session, args.dry_run, args.use_llm, config)


if __name__ == "__main__":
    sys.exit(0 if main() else 0)
