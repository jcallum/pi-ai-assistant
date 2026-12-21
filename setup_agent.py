#!/usr/bin/env python3
"""Set up the Pi AI Assistant from its YAML blueprint.

Reads agent_config.yaml, then creates the hierarchical SQLite memory
database (agent_memory.db) with WAL mode — better for concurrent
read/write on a Raspberry Pi.

Run once, on the Pi, in the scripts folder:
    python3 setup_agent.py
"""
import sqlite3
import yaml


# 1. Load the Declarative Cognitive Blueprint
def load_blueprint(config_path="agent_config.yaml") -> dict:
    with open(config_path, "r", encoding="utf-8") as f:
        blueprint = yaml.safe_load(f)
    print(f"Loaded blueprint for agent: {blueprint['metadata']['name']}")
    return blueprint


# 2. Initialize the Hierarchical SQLite Memory Database
def init_agent_memory(db_path="agent_memory.db"):
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()

    # Enable WAL mode for efficient concurrent performance on local hardware
    cursor.execute("PRAGMA journal_mode=WAL;")

    schema_queries = [
        # Short-Term Event Stream (Working Memory)
        """
        CREATE TABLE IF NOT EXISTS short_term_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id TEXT NOT NULL,
            event_type TEXT CHECK(event_type IN ('user_input', 'reasoning_thought', 'tool_call', 'tool_response', 'system_log')) NOT NULL,
            content TEXT NOT NULL,
            is_consolidated INTEGER DEFAULT 0,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP
        );
        """,
        # Semantic Memory (Facts, Preferences & Rules)
        """
        CREATE TABLE IF NOT EXISTS semantic_memory (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            category TEXT NOT NULL,
            key TEXT NOT NULL UNIQUE,
            value TEXT NOT NULL,
            confidence REAL DEFAULT 1.0,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
        );
        """,
        # Episodic Memory (Past Episodes & Reflector Lessons)
        """
        CREATE TABLE IF NOT EXISTS episodic_memory (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id TEXT NOT NULL,
            task_goal TEXT NOT NULL,
            execution_summary TEXT NOT NULL,
            outcome TEXT CHECK(outcome IN ('success', 'failure', 'partial')) NOT NULL,
            error_pattern TEXT,
            reflector_lesson TEXT NOT NULL,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP
        );
        """,
        # Procedural Memory (Reusable Workflows & Tool Chains)
        """
        CREATE TABLE IF NOT EXISTS procedural_memory (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            workflow_name TEXT UNIQUE NOT NULL,
            trigger_intent TEXT NOT NULL,
            steps_json TEXT NOT NULL,
            success_count INTEGER DEFAULT 1,
            failure_count INTEGER DEFAULT 0,
            last_used_at DATETIME DEFAULT CURRENT_TIMESTAMP
        );
        """,
        # Memory Consolidation Log
        """
        CREATE TABLE IF NOT EXISTS reflector_runs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id TEXT NOT NULL,
            events_processed INTEGER NOT NULL,
            insights_extracted INTEGER NOT NULL,
            consolidated_at DATETIME DEFAULT CURRENT_TIMESTAMP
        );
        """,
    ]

    for query in schema_queries:
        cursor.execute(query)

    conn.commit()
    conn.close()
    print("Agent memory schema initialized successfully.")


# 3. Hydrate Runtime Context
def build_initial_context(blueprint: dict, user_objective: str) -> list:
    return [
        {"role": "system", "content": blueprint["interface"]["system_prompt"]},
        {"role": "user", "content": f"Current Objective: {user_objective}"},
    ]


if __name__ == "__main__":
    # Load configuration & set up SQLite storage
    agent_blueprint = load_blueprint()
    init_agent_memory(agent_blueprint["memory_policy"]["database_path"])

    # Example session startup
    session_context = build_initial_context(
        agent_blueprint, "Check weather and summarize morning notes"
    )
    print(f"\nInitial Session Context:\n{session_context}")
