import argparse
import os
import sqlite3
import time
from urllib.error import HTTPError

from gemini_client import PROMPT_PATH, classify_batch
from project_config import DATABASE_PATH

BATCH_SIZE = 40
TOPICS = {"effect", "side_effect", "price_availability", "usage_question", "other", "spam"}
SENTIMENTS = {"positive", "neutral", "negative"}

SCHEMA = """
CREATE TABLE IF NOT EXISTS comment_classifications (
    comment_id TEXT PRIMARY KEY NOT NULL REFERENCES comments(comment_id),
    classified_text TEXT NOT NULL,
    topic TEXT NOT NULL,
    sentiment TEXT NOT NULL,
    side_effect_flag INTEGER NOT NULL CHECK (side_effect_flag IN (0, 1)),
    reason TEXT NOT NULL
);
"""

SAVE_SQL = """
INSERT INTO comment_classifications (
    comment_id, classified_text, topic, sentiment, side_effect_flag, reason
)
SELECT :comment_id, :classified_text, :topic, :sentiment, :side_effect_flag, :reason
FROM comments
WHERE comment_id = :comment_id AND comment_text = :classified_text
ON CONFLICT(comment_id) DO UPDATE SET
    classified_text = excluded.classified_text,
    topic = excluded.topic,
    sentiment = excluded.sentiment,
    side_effect_flag = excluded.side_effect_flag,
    reason = excluded.reason
"""


def request_labels(batch, prompt, api_key):
    for attempt in range(3):
        try:
            return classify_batch(batch, prompt, api_key)
        except HTTPError as error:
            if error.code not in {429, 500, 502, 503, 504} or attempt == 2:
                raise
            delay = 15 * (attempt + 1)
            retry_after = error.headers.get("Retry-After", "")
            if retry_after.isdecimal():
                delay = max(delay, int(retry_after))
            if delay > 60:
                raise
            print(f"Gemini HTTP {error.code}. Retrying in {delay}s...", flush=True)
            time.sleep(delay)


def validated_rows(response, batch):
    expected = {item["comment_id"]: item["comment_text"] for item in batch}
    rows = []
    results = response.get("results") if isinstance(response, dict) else response
    if not isinstance(results, list):
        raise ValueError("Gemini did not return a list of classifications.")
    for label in results:
        if not isinstance(label, dict):
            raise ValueError("Gemini returned an invalid classification entry.")
        comment_id = label["comment_id"]
        topic = label["topic"]
        sentiment = label["sentiment"]
        flag = label["side_effect_flag"]
        reason = label["reason"]

        if comment_id not in expected:
            raise ValueError(f"Unexpected or repeated comment ID: {comment_id}")
        if topic not in TOPICS or sentiment not in SENTIMENTS:
            raise ValueError(f"Invalid topic or sentiment for {comment_id}")
        if type(flag) is not bool or not isinstance(reason, str) or not reason.strip():
            raise ValueError(f"Invalid flag or reason for {comment_id}")

        flag = flag or topic == "side_effect"
        rows.append({
            "comment_id": comment_id,
            "classified_text": expected.pop(comment_id),
            "topic": "side_effect" if flag else topic,
            "sentiment": sentiment,
            "side_effect_flag": int(flag),
            "reason": reason.strip(),
        })

    if expected:
        raise ValueError(f"Gemini omitted {len(expected)} comments from the batch.")
    return rows


def classify_pending(connection, limit=None):
    connection.executescript(SCHEMA)
    pending = [
        {"comment_id": comment_id, "comment_text": text}
        for comment_id, text in connection.execute(
            """
            SELECT c.comment_id, c.comment_text
            FROM comments AS c LEFT JOIN comment_classifications AS r
              ON r.comment_id = c.comment_id
            WHERE r.comment_id IS NULL OR r.classified_text <> c.comment_text
            ORDER BY c.comment_id LIMIT ?
            """,
            (-1 if limit is None else limit,),
        )
    ]
    if not pending:
        print("No new or changed comments. Gemini calls: 0")
        return

    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY is missing in this PowerShell tab.")
    prompt = PROMPT_PATH.read_text(encoding="utf-8-sig")

    for start in range(0, len(pending), BATCH_SIZE):
        batch = pending[start : start + BATCH_SIZE]
        print(f"Sending {len(batch)} comments to Gemini...", flush=True)
        rows = validated_rows(request_labels(batch, prompt, api_key), batch)
        with connection:
            saved = connection.executemany(SAVE_SQL, rows).rowcount
        print(f"Classifications saved: {saved}", flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int)
    args = parser.parse_args()
    if args.limit is not None and args.limit < 1:
        parser.error("--limit must be at least 1")

    connection = sqlite3.connect(DATABASE_PATH)
    try:
        connection.execute("PRAGMA foreign_keys = ON")
        classify_pending(connection, args.limit)
    except HTTPError as error:
        raise SystemExit(f"Gemini returned HTTP {error.code}. Earlier batches are saved.") from None
    except (RuntimeError, ValueError, KeyError) as error:
        raise SystemExit(f"Classification stopped: {error}") from None
    finally:
        connection.close()


if __name__ == "__main__":
    main()


