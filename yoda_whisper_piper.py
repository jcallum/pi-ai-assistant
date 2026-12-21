# yoda_whisper_piper.py — TEST version, Dec 21 2026
# 100% Whisper for speech-to-text, Piper for text-to-speech.
# No Vosk, no pyttsx3/espeak.
# Wake word "yoda", then ask a question. Plain prompt for this test
# (no Yoda-grammar instruction — the 1.5B model echoed that before).
# Based on voice_test.py, which already used SpeechRecognition + Whisper tiny.en.
import os
import time
import sqlite3
import subprocess
import wave
import sys
from datetime import datetime

import speech_recognition as sr
from ollama import Client

BASE_DIR = os.path.dirname(os.path.abspath(__file__)) if "__file__" in globals() else os.getcwd()
# When run as scripts/yoda_whisper_piper.py, BASE_DIR is scripts/, voices live in hailo_lab/
HAILO_LAB = os.path.dirname(BASE_DIR) if os.path.basename(BASE_DIR) == "scripts" else BASE_DIR
PIPER_MODEL = os.path.join(HAILO_LAB, "piper-voices", "en_US-lessac-medium.onnx")
REPLY_WAV = "/tmp/yoda_reply.wav"

MODEL_NAME = "qwen2.5-instruct:1.5b"
client = Client(host="http://127.0.0.1:8000")
WAKE_WORD = "yoda"
ACTIVE_TIMEOUT = 30

# --- Memory (same DB as yoda_bot.py, save once per exchange) ---
class YodaMemory:
    def __init__(self, db_path=os.path.join(HAILO_LAB, "yoda_holocron.db")):
        self.conn = sqlite3.connect(db_path, check_same_thread=False)
        with self.conn:
            self.conn.execute("""
                CREATE TABLE IF NOT EXISTS interactions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT, role TEXT, content TEXT
                )""")
    def save(self, role, content):
        ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with self.conn:
            self.conn.execute(
                "INSERT INTO interactions (timestamp, role, content) VALUES (?, ?, ?)",
                (ts, role, content))
    def get_context(self, limit=3):
        cur = self.conn.cursor()
        cur.execute("SELECT role, content FROM interactions ORDER BY id DESC LIMIT ?", (limit,))
        rows = cur.fetchall()[::-1]
        return "\n".join([f"{r}: {c}" for r, c in rows])

holocron = YodaMemory()

# --- Piper TTS ---

def pad_wav(path, lead_seconds=1.0):
    """Prepend silence so a slow-to-wake Bluetooth speaker eats silence, not words."""
    try:
        with wave.open(path, "rb") as w:
            params = w.getparams()
            frames = w.readframes(w.getnframes())
        silence = b"\x00" * int(params.framerate * lead_seconds) * params.sampwidth * params.nchannels
        with wave.open(path, "wb") as w:
            w.setparams(params)
            w.writeframes(silence + frames)
        return True
    except Exception as e:
        print(f"[TTS] Could not pad wav: {e}")
        return False

def speak(text):
    """Synthesise with Piper to a wav, then play it. Returns True if heard."""
    if not os.path.exists(PIPER_MODEL):
        print(f"[TTS] Piper model not found: {PIPER_MODEL}")
        print("[TTS] See README — download en_US-lessac-medium.onnx first.")
        return False
    print(f"[AUDIO] Speaking with Piper: {text}")
    try:
        # piper CLI: text on stdin, wav out
        with open(REPLY_WAV, "wb") as out:
            subprocess.run(
                ["piper", "--model", PIPER_MODEL, "--output_file", REPLY_WAV],
                input=text.encode("utf-8"), check=True,
                stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    except FileNotFoundError:
        print("[TTS] 'piper' command not found — run: pip install piper-tts")
        return False
    except subprocess.CalledProcessError as e:
        print(f"[TTS] Piper failed: {e.stderr.decode(errors='ignore')[:500]}")
        return False
    pad_wav(REPLY_WAV, lead_seconds=1.0)
    # Play: try paplay (PipeWire/Pulse, usually routes to Bluetooth),
    # fall back to aplay.
    for player in (["paplay", REPLY_WAV], ["aplay", REPLY_WAV]):
        try:
            subprocess.run(player, check=True,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return True
        except Exception:
            continue
    print("[TTS] Could not play the wav with paplay or aplay.")
    return False

# --- Whisper STT ---
recognizer = sr.Recognizer()
recognizer.pause_threshold = 1.0

def listen_and_transcribe(source, phrase_time_limit=10, timeout=None):
    """Listen once, transcribe with Whisper tiny.en, print and return text."""
    print("[LISTEN] Listening...")
    try:
        audio = recognizer.listen(source, timeout=timeout, phrase_time_limit=phrase_time_limit)
    except sr.WaitTimeoutError:
        return ""
    print("[PROCESS] Transcribing with Whisper tiny.en (takes a few seconds)...")
    try:
        text = recognizer.recognize_whisper(audio, model="tiny.en")
    except Exception as e:
        print(f"[STT] Whisper failed: {e}")
        return ""
    text = (text or "").strip()
    print(f"[YOU]: {text}")
    return text

def ask_model(user_query):
    short_term_memory = holocron.get_context(limit=3)
    system_instruction = "You are a helpful assistant. Be very brief, 1-2 sentences only. Do not provide code unless asked."
    full_prompt = f"{system_instruction}\n\n[CONVERSATION HISTORY]\n{short_term_memory}\n\nUser John asks: {user_query}"
    print(f"\n[DEBUG] Prompt:\n{full_prompt}")
    response = client.generate(
        model=MODEL_NAME, prompt=full_prompt,
        options={"num_predict": 80, "temperature": 0.7, "stop": ["User:", "John:"]})
    ai_text = (response.get("response") or "").strip()
    print(f"[AI]: {ai_text}")
    return ai_text

def main():
    print("[SYSTEM] Whisper + Piper test. Say 'yoda' to wake, then ask a question.")
    print(f"[SYSTEM] Piper model: {PIPER_MODEL}")
    with sr.Microphone() as source:
        recognizer.adjust_for_ambient_noise(source, duration=0.5)
        print("[SYSTEM] Listening for wake word...")
        last_interaction_time = 0
        is_awake = False
        while True:
            # Wake-word pass: short chunks, transcribed with Whisper
            if not is_awake:
                text = listen_and_transcribe(source, phrase_time_limit=5, timeout=None)
                if WAKE_WORD in text.lower():
                    is_awake = True
                    last_interaction_time = time.time()
                    print("\n[!] Yoda Awakened!")
                    speak("Yes?")
                    time.sleep(0.5)
                    continue
                continue
            # Awake: listen for a question (follow-up window 30s)
            if time.time() - last_interaction_time > ACTIVE_TIMEOUT:
                print("\n[ZZZ] Yoda is going back to sleep...")
                is_awake = False
                continue
            text = listen_and_transcribe(source, phrase_time_limit=10, timeout=30)
            if not text:
                continue
            last_interaction_time = time.time()
            ai_text = ask_model(text)
            if ai_text:
                holocron.save("user", text)
                holocron.save("yoda", ai_text)
                speak(ai_text)
            print(f"... Stay-awake window active for {ACTIVE_TIMEOUT}s ...")

if __name__ == "__main__":
    main()
