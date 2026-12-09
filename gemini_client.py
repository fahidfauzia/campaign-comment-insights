import json
import os
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

MODEL = "gemini-3.1-flash-lite"
PROMPT_PATH = Path(__file__).with_name("classification_prompt.txt")


def classify_batch(comments, prompt, api_key):
    payload = {
        "systemInstruction": {"parts": [{"text": prompt}]},
        "contents": [{"parts": [{"text": json.dumps(comments, ensure_ascii=False)}]}],
        "generationConfig": {"responseMimeType": "application/json"},
    }
    request = Request(
        f"https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent",
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json", "x-goog-api-key": api_key},
        method="POST",
    )
    with urlopen(request, timeout=120) as response:
        result = json.load(response)

    candidates = result.get("candidates", [])
    if not candidates or candidates[0].get("finishReason") != "STOP":
        raise RuntimeError("Gemini did not return a complete answer.")

    parts = candidates[0].get("content", {}).get("parts", [])
    text = "".join(part.get("text", "") for part in parts if not part.get("thought"))
    return json.loads(text)


if __name__ == "__main__":
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        raise SystemExit("GEMINI_API_KEY is missing in this PowerShell tab.")

    comments = [
        {"comment_id": "test-1", "comment_text": "Hilft gut, aber seitdem ist mir morgens schwindelig."},
        {"comment_id": "test-2", "comment_text": "Can I take this before dinner?"},
        {"comment_id": "test-3", "comment_text": "It helped me sleep and I had no side effects."},
        {"comment_id": "test-4", "comment_text": ""},
    ]
    prompt = PROMPT_PATH.read_text(encoding="utf-8-sig")
    print("Sending four test comments to Gemini...", flush=True)
    try:
        labels = classify_batch(comments, prompt, api_key)
    except HTTPError as error:
        raise SystemExit(f"Gemini returned HTTP {error.code}: {error.reason}") from None
    except (URLError, TimeoutError) as error:
        raise SystemExit(f"Gemini connection failed: {error}") from None
    print(json.dumps(labels, indent=2, ensure_ascii=True))

