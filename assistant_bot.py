import time
import sqlite3
from ollama import Client
import pyttsx3

# --- CONFIGURATION ---
MODEL_NAME = "qwen2.5-instruct:1.5b" # Chat/instruct model for routing and chat
client = Client(host='http://localhost:8000') # hailo-ollama, not standard Ollama (11434)

# Initialize TTS
engine = pyttsx3.init()
engine.setProperty('rate', 170)
engine.setProperty('volume', 1.0)

# --- DATABASE SETUP ---
class Memory:
    def __init__(self, db_path="assistant_memory.db"):
        self.conn = sqlite3.connect(db_path)
        self.cursor = self.conn.cursor()
        self.cursor.execute("CREATE TABLE IF NOT EXISTS chat (role TEXT, content TEXT)")
        self.conn.commit()

    def save(self, role, content):
        self.cursor.execute("INSERT INTO chat VALUES (?, ?)", (role, content))
        self.conn.commit()

    def get_context(self, limit=5):
        self.cursor.execute("SELECT role, content FROM chat ORDER BY rowid DESC LIMIT ?", (limit,))
        rows = self.cursor.fetchall()[::-1]
        return "\n".join([f"{r}: {c}" for r, c in rows])

# --- THE ROUTER FUNCTION ---
def router(user_input):
    """
    Decides if the user wants to Chat, Search, or check Weather.
    """
    prompt = f"""
    Classify the following user request into one category: [CHAT], [SEARCH], or [WEATHER].
    
    Request: "{user_input}"
    
    Category:"""
    
    response = client.generate(model=MODEL_NAME, prompt=prompt, options={"num_predict": 10})
    label = response['response'].strip().upper()
    
    if "[WEATHER]" in label: return "WEATHER"
    if "[SEARCH]" in label: return "SEARCH"
    return "CHAT"

# --- MAIN LOOP ---
memory = Memory()

while True:
    user_query = input("\nYou: ")
    if user_query.lower() in ["exit", "quit"]: break

    # 1. ROUTING
    intent = router(user_query)
    print(f"[ROUTER] Intent detected: {intent}")

    if intent == "WEATHER":
        ai_response = "I see you're asking about the weather. (Weather API integration coming soon!)"
    elif intent == "SEARCH":
        ai_response = "That sounds like a search query. (Internet search integration coming soon!)"
    else:
        # 2. CHAT WITH MEMORY
        context = memory.get_context()
        full_prompt = f"You are a helpful assistant. Be brief.\n\nHistory:\n{context}\n\nUser: {user_query}\nAssistant:"
        
        response = client.generate(model=MODEL_NAME, prompt=full_prompt, options={"num_predict": 100})
        ai_response = response['response'].strip()

    # 3. SPEAKING (Bose Clipping Fix)
    print(f"Assistant: {ai_response}")
    # 'Mmm' is a sacrificial word to wake the speaker hardware
    engine.say(f"Mmm. . . . {ai_response}") 
    engine.runAndWait()

    # 4. SAVE MEMORY
    memory.save("user", user_query)
    memory.save("assistant", ai_response)