import speech_recognition as sr
from ollama import Client
import pyttsx3  # The speaker library

# Connect to your Hailo-Ollama server
client = Client(host='http://127.0.0.1:8000')
MODEL_NAME =  'qwen2.5-coder:1.5b' 

# Initialize the Bose Speaker engine
engine = pyttsx3.init('espeak')
engine.setProperty('rate', 160) # Speaking speed

def main():
    recognizer = sr.Recognizer()
    with sr.Microphone() as source:
        print("\n[SYSTEM] NPU is LIVE. Listening...")
        recognizer.adjust_for_ambient_noise(source, duration=0.5)
        audio = recognizer.listen(source)

    try:
        print("[PROCESS] Transcribing...")
        text = recognizer.recognize_whisper(audio, model="tiny.en")
        print(f"[YOU]: {text}")

        print(f"[NPU] Asking {MODEL_NAME}...")
        response = client.generate(model=MODEL_NAME, prompt=text)
        
        # This is the fix for the 'message' error:
        ai_text = response['response'] 
        print(f"[AI]: {ai_text}")

        print("[AUDIO] Speaking through Bose...")
        engine.say(ai_text)
        engine.runAndWait()
        
        # Add this to ensure the script doesn't close too early
        import time
        time.sleep(2) 
        engine.stop()

    except Exception as e:
        print(f"[ERROR]: {e}")

if __name__ == "__main__":
    main()