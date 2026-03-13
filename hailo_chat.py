#!/usr/bin/env python3

import json
import sys
import time
import urllib.error
import urllib.request

SUPPORTED_MODELS = [
    "deepseek_r1_distill_qwen:1.5b",
    "llama3.2:3b",
    "qwen2.5-coder:1.5b",
    "qwen2.5-instruct:1.5b",
    "qwen2:1.5b",
]

DEFAULT_HOSTPORT = "localhost:8000"

MODEL_PARAMS_BILLIONS = {
    "deepseek_r1_distill_qwen:1.5b": 1.5,
    "llama3.2:3b": 3.0,
    "qwen2.5-coder:1.5b": 1.5,
    "qwen2.5-instruct:1.5b": 1.5,
    "qwen2:1.5b": 1.5,
}


def build_url(hostport):
    if hostport.startswith("http://") or hostport.startswith("https://"):
        base = hostport.rstrip("/")
    else:
        base = "http://{}".format(hostport.rstrip("/"))
    return "{}/api/chat".format(base)


def estimate_tokens(text):
    text = text.strip()
    if not text:
        return 0
    return max(1, int(round(len(text) / 4.0)))


def ns_to_seconds(value):
    if value is None:
        return None
    return value / 1000000000.0


def estimate_tops(model, tokens_per_second):
    params_b = MODEL_PARAMS_BILLIONS.get(model)
    if not params_b or tokens_per_second is None:
        return None

    # Rough rule of thumb:
    # ops per token ≈ 2 × parameter_count
    ops_per_token = 2.0 * params_b * 1000000000.0
    ops_per_second = tokens_per_second * ops_per_token
    tops = ops_per_second / 1000000000000.0
    return tops


def prompt_for_hostport():
    print("Enter the Hailo-Ollama server hostname and port.")
    print('Press Enter to use the default: {}'.format(DEFAULT_HOSTPORT))
    while True:
        value = input("Hostname:Port: ").strip()
        if not value:
            return DEFAULT_HOSTPORT
        if value.lower() == "exit":
            sys.exit(0)
        return value


def prompt_for_model():
    print("\nSupported Models:")
    for index, model in enumerate(SUPPORTED_MODELS, start=1):
        print("  {}. {}".format(index, model))

    while True:
        choice = input("\nSelect a model (1-{}): ".format(len(SUPPORTED_MODELS))).strip()

        if choice.lower() == "exit":
            sys.exit(0)

        if not choice:
            print("Please enter a number.")
            continue

        if not choice.isdigit():
            print("Invalid selection. Please enter a number.")
            continue

        model_index = int(choice)
        if 1 <= model_index <= len(SUPPORTED_MODELS):
            return SUPPORTED_MODELS[model_index - 1]

        print("Invalid selection. Please choose a number between 1 and {}.".format(len(SUPPORTED_MODELS)))


def send_chat(url, model, prompt):
    payload = {
        "model": model,
        "stream": True,
        "messages": [
            {
                "role": "user",
                "content": prompt
            }
        ]
    }

    data = json.dumps(payload).encode("utf-8")

    request = urllib.request.Request(
        url,
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST"
    )

    full_response = []
    last_chunk = None
    first_token_time = None
    raw_chunks = []

    start_time = time.perf_counter()

    print("\nResponse:")
    print("-" * 80)

    try:
        response = urllib.request.urlopen(request, timeout=300)

        for raw_line in response:
            line = raw_line.decode("utf-8", errors="replace").strip()
            if not line:
                continue

            raw_chunks.append(line)

            try:
                chunk = json.loads(line)
            except Exception:
                continue

            last_chunk = chunk

            if "error" in chunk:
                raise RuntimeError("Server error: {}".format(chunk.get("error")))

            content = ""

            if isinstance(chunk.get("message"), dict):
                content = chunk.get("message", {}).get("content", "") or ""
            elif "response" in chunk:
                content = chunk.get("response", "") or ""

            if content:
                if first_token_time is None:
                    first_token_time = time.perf_counter()
                print(content, end="", flush=True)
                full_response.append(content)

        response.close()

    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", errors="replace")
        raise RuntimeError("HTTP error {}: {}".format(e.code, body))
    except urllib.error.URLError as e:
        raise RuntimeError("Connection error: {}".format(e))
    except Exception as e:
        raise RuntimeError("Unexpected error: {}".format(e))

    end_time = time.perf_counter()

    print()
    print("-" * 80)

    response_text = "".join(full_response)

    if not response_text and last_chunk:
        print("No visible response text was returned by the server.")
        print("Last chunk received:")
        print(json.dumps(last_chunk, indent=2))

    return {
        "response_text": response_text,
        "wall_time": end_time - start_time,
        "time_to_first_token": (
            first_token_time - start_time if first_token_time is not None else None
        ),
        "last_chunk": last_chunk if last_chunk is not None else {},
        "raw_chunk_count": len(raw_chunks)
    }


def print_stats(model, prompt, result):
    response_text = result["response_text"]
    wall_time = result["wall_time"]
    time_to_first_token = result["time_to_first_token"]
    last_chunk = result["last_chunk"]
    raw_chunk_count = result["raw_chunk_count"]

    total_duration_ns = last_chunk.get("total_duration")
    load_duration_ns = last_chunk.get("load_duration")
    prompt_eval_count = last_chunk.get("prompt_eval_count")
    prompt_eval_duration_ns = last_chunk.get("prompt_eval_duration")
    eval_count = last_chunk.get("eval_count")
    eval_duration_ns = last_chunk.get("eval_duration")
    done_reason = last_chunk.get("done_reason")
    created_at = last_chunk.get("created_at")

    estimated_prompt_tokens = estimate_tokens(prompt)
    estimated_response_tokens = estimate_tokens(response_text)

    wall_tokens_per_second = 0.0
    if wall_time > 0 and estimated_response_tokens > 0:
        wall_tokens_per_second = estimated_response_tokens / wall_time

    server_tokens_per_second = None
    if isinstance(eval_count, int) and eval_duration_ns:
        eval_duration_seconds = ns_to_seconds(eval_duration_ns)
        if eval_duration_seconds and eval_duration_seconds > 0:
            server_tokens_per_second = float(eval_count) / eval_duration_seconds

    estimated_tops_wall = estimate_tops(model, wall_tokens_per_second)
    estimated_tops_server = estimate_tops(model, server_tokens_per_second)

    total_duration_seconds = ns_to_seconds(total_duration_ns)
    load_duration_seconds = ns_to_seconds(load_duration_ns)
    prompt_eval_duration_seconds = ns_to_seconds(prompt_eval_duration_ns)
    eval_duration_seconds = ns_to_seconds(eval_duration_ns)

    print("\nStatistics:")
    print("  Model: {}".format(model))
    print("  Request length (chars): {}".format(len(prompt)))
    print("  Response length (chars): {}".format(len(response_text)))
    print("  Estimated prompt tokens: {}".format(estimated_prompt_tokens))
    print("  Estimated response tokens: {}".format(estimated_response_tokens))
    print("  Total wall-clock time: {:.3f} sec".format(wall_time))
    print("  Raw chunks received: {}".format(raw_chunk_count))
    print("  Estimated tokens/sec (wall clock): {:.2f}".format(wall_tokens_per_second))

    if estimated_tops_wall is not None:
        print("  Estimated achieved TOPS (wall clock): {:.4f}".format(estimated_tops_wall))

    if time_to_first_token is not None:
        print("  Time to first token: {:.3f} sec".format(time_to_first_token))

    if created_at:
        print("  Response created at: {}".format(created_at))

    if total_duration_seconds is not None:
        print("  Server total duration: {:.3f} sec".format(total_duration_seconds))

    if load_duration_seconds is not None:
        print("  Model load duration: {:.3f} sec".format(load_duration_seconds))

    if isinstance(prompt_eval_count, int):
        print("  Prompt eval count: {}".format(prompt_eval_count))

    if prompt_eval_duration_seconds is not None:
        print("  Prompt eval duration: {:.3f} sec".format(prompt_eval_duration_seconds))

    if isinstance(eval_count, int):
        print("  Response eval count: {}".format(eval_count))

    if eval_duration_seconds is not None:
        print("  Response eval duration: {:.3f} sec".format(eval_duration_seconds))

    if server_tokens_per_second is not None:
        print("  Tokens/sec from server stats: {:.2f}".format(server_tokens_per_second))

    if estimated_tops_server is not None:
        print("  Estimated achieved TOPS (server stats): {:.4f}".format(estimated_tops_server))

    if done_reason:
        print("  Done reason: {}".format(done_reason))


def main():
    print("Hailo Chat Demo")
    print("=" * 80)
    print('Hint: Type "exit" at any prompt to quit the application.')

    hostport = prompt_for_hostport()
    model = prompt_for_model()
    url = build_url(hostport)

    print("\nServer: {}".format(hostport))
    print("Model: {}".format(model))
    print('Type "exit" at the "Your Request:" prompt to quit.')

    while True:
        try:
            prompt = input("\nYour Request: ").strip()

            if not prompt:
                print("Please enter a request, or type 'exit' to quit.")
                continue

            if prompt.lower() == "exit":
                print("Exiting application.")
                break

            result = send_chat(url, model, prompt)
            print_stats(model, prompt, result)

        except KeyboardInterrupt:
            print("\nExiting application.")
            break
        except Exception as e:
            print("\nError: {}".format(e))


if __name__ == "__main__":
    sys.exit(main() or 0)