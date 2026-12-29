#(Phase 1): Prints tokens live to the screen for a quick one-off check.

import json
import time
import requests

URL = "http://localhost:11434/api/chat"

payload = {
    "model": "qwen2.5:1.5b",
    "messages": [{"role": "user", "content": "Explain latency in one short sentence."}],
    "stream": True,
}

t0 = time.perf_counter()
first_word_time = None

with requests.post(URL, json=payload, stream=True, timeout=120) as resp:
    resp.raise_for_status()
    for line in resp.iter_lines(decode_unicode=True):
        if not line:
            continue
        chunk = json.loads(line)
        piece = chunk.get("message", {}).get("content", "")
        if piece and first_word_time is None:
            first_word_time = time.perf_counter() - t0
        print(piece, end="", flush=True)
        if chunk.get("done"):
            total_time = time.perf_counter() - t0
            print(f"\nTTFT: {first_word_time:.3f}s | Total: {total_time:.3f}s")