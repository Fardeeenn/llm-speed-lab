#Wraps that call in query_model() so a loop can run all your questions.json prompts,
#collect the full answer + TTFT + total_time, and write them into benchmark_results.csv.

import csv
import json
import ast
import re
import subprocess
import time
from pathlib import Path
import requests

URL = "http://localhost:11434/api/chat"
MODELS = ["qwen2.5:1.5b", "qwen2.5:3b"]
QUESTIONS_FILE = Path("questions.json")
OUTPUT_FILE = Path("benchmark_results.csv")


def get_memory_snapshot(model: str) -> str:
    try:
        proc = subprocess.run(
            ["ollama", "ps"],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        for line in proc.stdout.splitlines()[1:]:
            if line.startswith(model):
                parts = re.split(r"\s{2,}", line.strip())
                return parts[2] if len(parts) >= 3 else line.strip()
    except OSError:
        pass
    return "unknown"

def _extract_python_code(answer: str) -> str:
    if "```" not in answer:
        return answer.strip()
    parts = answer.split("```")
    for block in parts[1::2]:
        lines = block.splitlines()
        if lines and lines[0].strip().lower() in ("python", "py"):
            lines = lines[1:]
        candidate = "\n".join(lines).strip()
        if candidate:
            return candidate
    return answer.strip()

def score_answer(question_id: int, answer: str) -> int:
    text = answer.lower()
    if question_id == 1:
        return int("tokyo" in text)
    if question_id == 2:
        return int(any(k in text for k in ("protocol", "http", "request", "web")))
    if question_id == 3:
        return int("0.05" in text or "5 cents" in text)
    if question_id == 4:
        code = _extract_python_code(answer)
        if "reversed(" in code or "[::-1]" in code:
            return 0
        try:
            tree = ast.parse(code)
        except SyntaxError:
            return 0
        return int(any(isinstance(node, ast.FunctionDef) for node in ast.walk(tree)))
    return 0


def query_model(model: str, prompt: str) -> tuple[str, float, float]:
    payload = {
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "stream": True,
    }
    t0 = time.perf_counter()
    first_token_time = None
    chunks = []

    with requests.post(URL, json=payload, stream=True, timeout=120) as resp:
        resp.raise_for_status()
        for line in resp.iter_lines(decode_unicode=True):
            if not line:
                continue
            data = json.loads(line)
            piece = data.get("message", {}).get("content", "")
            if piece and first_token_time is None:
                first_token_time = time.perf_counter() - t0
            if piece:
                chunks.append(piece)
            if data.get("done"):
                total_time = time.perf_counter() - t0
                break

    ttft = first_token_time if first_token_time is not None else total_time
    return "".join(chunks).strip(), ttft, total_time


def main() -> None:
    questions = json.loads(QUESTIONS_FILE.read_text(encoding="utf-8"))
    fieldnames = [
        "model",
        "question_id",
        "difficulty",
        "ttft_s",
        "total_time_s",
        "memory_proc",
        "score",
        "answer",
    ]

    with OUTPUT_FILE.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()

        for model in MODELS:
            for q in questions:
                answer, ttft, total_time = query_model(model, q["prompt"])
                mem = get_memory_snapshot(model)
                score = score_answer(q["id"], answer)
                writer.writerow(
                    {
                        "model": model,
                        "question_id": q["id"],
                        "difficulty": q["difficulty"],
                        "ttft_s": round(ttft, 3),
                        "total_time_s": round(total_time, 3),
                        "memory_proc": mem,
                        "score": score,
                        "answer": answer,
                    }
                )
                print(
                    f"[{model}] Q{q['id']} ({q['difficulty']}) "
                    f"TTFT={ttft:.3f}s Total={total_time:.3f}s Mem={mem} Score={score}"
                )


if __name__ == "__main__":
    main()