import os
import time
import json
import pyttsx3
from ollama import Client
from vosk import Model, KaldiRecognizer
import pyaudio
import sqlite3
from datetime import datetime

class YodaMemory:
    def __init__(self, db_path="yoda_holocron.db"):
        self.conn = sqlite3.connect(db_path, check_same_thread=False)
        self.create_table()

    def create_table(self):
        with self.conn:
            self.conn.execute('''
                CREATE TABLE IF NOT EXISTS interactions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT, role TEXT, content TEXT
                )''')

    def save(self, role, content):
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with self.conn:
            self.conn.execute("INSERT INTO interactions (timestamp, role, content) VALUES (?, ?, ?)",
                              (timestamp, role, content))

    def get_context(self, limit=3):
        cursor = self.conn.cursor()
        cursor.execute("SELECT role, content FROM interactions ORDER BY id DESC LIMIT ?", (limit,))
        rows = cursor.fetchall()[::-1]
        return "\n".join([f"{r}: {c}" for r, c in rows])

# Initialize it globally
holocron = YodaMemory()

# --- CONFIG ---
MODEL_NAME = 'qwen2.5-instruct:1.5b' # Chat model, not the coder model
client = Client(host='http://127.0.0.1:8000')
WAKE_WORD = "yoda"

# Initialize TTS (Bose)
engine = pyttsx3.init('espeak')
engine.setProperty('rate', 150)

# --- VOSK SETUP ---
# Make sure the "model" folder exists in your directory!
vosk_model = Model("model") 
rec = KaldiRecognizer(vosk_model, 16000)

# --- MICROPHONE SETUP ---
p = pyaudio.PyAudio()
stream = p.open(format=pyaudio.paInt16, 
                channels=1, 
                rate=16000, 
                input=True, 
                frames_per_buffer=8000)
stream.start_stream()

ACTIVE_TIMEOUT = 30  # Seconds to stay awake after the last interaction
last_interaction_time = 0 
is_awake = False

# Initialize Vosk (Wake Word)
# Note: You'll need a small vosk model folder in your directory
if not os.path.exists("model"):
    print("Please download a small vosk model (vosk-model-small-en-us) and rename it to 'model'")
    # I'll explain how to get this below!

def get_metrics(response):
    # Use 'or 0' to handle cases where Ollama returns None
    total_duration_ns = response.get('total_duration') or 0
    eval_count = response.get('eval_count') or 0
    eval_duration_ns = response.get('eval_duration') or 0

    total_s = total_duration_ns / 1e9

    # Prevent division by zero or None
    if eval_duration_ns > 0:
        tps = eval_count / (eval_duration_ns / 1e9)
    else:
        tps = 0.0
        
    return total_s, tps

def main():
    global is_awake, last_interaction_time
    while True:
        # Read mic data
        data = stream.read(4000, exception_on_overflow=False)
    
        if rec.AcceptWaveform(data):
            result = json.loads(rec.Result())
            user_text = result.get('text', '')
        
            # LOGIC: Should we process this speech?
            should_respond = False
        
            # 1. Check for Wake Word
            if WAKE_WORD in user_text:
                is_awake = True
                should_respond = True
                user_query = user_text.replace(WAKE_WORD, "").strip()
                print("\n[!] Yoda Awakened!")
        
            # 2. Check if we are in the "Follow-up" window
            elif is_awake and (time.time() - last_interaction_time) < ACTIVE_TIMEOUT:
                if user_text.strip(): # Did you actually say something?
                    should_respond = True
                    user_query = user_text.strip()
                    print(f"\n[FOLLOW-UP] Yoda is still listening: {user_query}")

            # 3. Process the response if either condition is met
            if should_respond and user_query:
                last_interaction_time = time.time()
            
                # 1. Fetch memory from the Holocron
                short_term_memory = holocron.get_context(limit=3) # Last 2 exchanges
            
                # 2. Build the 'Wise' Prompt
                system_instruction = "You are the character Yoda from Star Wars. ALWAYS speak in Yoda's unique grammar (Object-Subject-Verb). Be very brief, 1-2 sentences only. Do not provide code unless asked."
                full_prompt = f"{system_instruction}\n\n[CONVERSATION HISTORY]\n{short_term_memory}\n\nUser John asks: {user_query}"
            
                print(f"\n[DEBUG] Prompt with Memory:\n{full_prompt}")
            
                # 3. Ask the NPU
                response = client.generate(
                    model=MODEL_NAME, 
                    prompt=full_prompt,
                    options={
                        "num_predict": 80,
                        "temperature": 0.7,
                        "stop": ["User:", "John:"]
        }
    )
                ai_text = response.get('response', '').strip()

                # 4. SAVE the interaction to the Holocron
                holocron.save("user", user_query)
                holocron.save("yoda", ai_text)
            
                print(f"[AI]: {ai_text}")

                # --- FIX FOR CLIPPING ---
                # 1. Add a tiny delay to let the Bose Bluetooth/USB hardware 'wake up'
                time.sleep(0.5) 
            
                # 2. Add leading punctuation to force the engine to 'breathe' before speaking
                clipped_fix_text = "... " + ai_text 
            
            
            
                # Metrics
                total_s, tps = get_metrics(response)
                ai_text = response.get('response', '').strip()
            
                print(f"[AI]: {ai_text}")
                print(f"| Metrics | Time: {total_s:.2f}s | Speed: {tps:.2f} tokens/sec |")
            
                # Speak
                # --- REFINED SPEAKING BLOCK ---
                print(f"[AUDIO] Preparing speech...")
            
                # 1. Sanitize and Combine into ONE string (more stable for the driver)
                clean_text = ai_text.replace('Yoda:', '').replace('yoda:', '').replace('"', '').strip()
                # We add the '...' to create the natural delay inside one single command
                padding = "Listen. . . . . . . . . " 
                full_speech = f"{padding} {clean_text}"

                # 2. Reset the engine state (Crucial if it went silent)
                engine.stop() 
            
                print(f"[AI]: {clean_text}")
                print(f"[AUDIO] Waking up Bose...")
            
                engine.stop()
                engine.say(full_speech)
                engine.runAndWait()
            
                # 4. Give the hardware extra time to finish the vibration
                # NOTE: memory was already saved once above (after the model
                # replied). Saving again here used to duplicate every exchange
                # in yoda_holocron.db, so the second save was removed.
                time.sleep(1.0)
            
                print(f"... Stay-awake window active for {ACTIVE_TIMEOUT}s ...")

        # 4. Handle going back to sleep
        if is_awake and (time.time() - last_interaction_time) > ACTIVE_TIMEOUT:
            print("\n[ZZZ] Yoda is going back to sleep...")
            is_awake = False


if __name__ == "__main__":
    main()
