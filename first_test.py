import ollama

# Using the explicit IP address to be safe
client = ollama.Client(host='http://127.0.0.1:8000')

print("--- Checking Hailo-10H Connection ---")

try:
    # 1. Get the list of models
    response = client.list()
    
    # 2. Access the list of models inside the ListResponse object
    # In newer library versions, we use .models
    model_list = response.models
    
    print(f"Success! Connection verified. Found {len(model_list)} models:")
    for m in model_list:
        # Each model is an object, so we access .model (which is the name)
        print(f" - {m.model}")

    print("\n--- Testing llama3.2 Speed ---")
    
    # 3. Simple generation
    res = client.generate(model='llama3.2:3b', prompt='Write a 200 word essay on why cats are better than dogs as pets?')
    print(f"AI: {res['response']}")

    # Assuming 'response' is the variable from your previous script
    text = res['response']
    word_count = len(text.split())
    char_count = len(text)

    print(f"Total Words: {word_count}")
    print(f"Total Characters: {char_count}")

# Calculate Words Per Second
    duration_sec = res['total_duration'] / 1e9
    wps = word_count / duration_sec
    print(f"Speed: {wps:.2f} words per second")from avwx import Metar
    
    # 4. Show timing
    duration = res['total_duration'] / 1e9
    print(f"\n[Generation completed in {duration:.2f} seconds]")

except Exception as e:
    print(f"Encountered an error: {e}")