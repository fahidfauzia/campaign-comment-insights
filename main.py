import sqlite3
from pathlib import Path

DATABASE_PATH = Path(__file__).with_name("campaign_insights.db")

SCHEMA = """
CREATE TABLE IF NOT EXISTS products (
    product_id TEXT PRIMARY KEY NOT NULL,
    product_name TEXT,
    category TEXT,
    form TEXT,
    active_ingredient TEXT,
    launch_date TEXT
);

CREATE TABLE IF NOT EXISTS campaigns (
    campaign_id TEXT PRIMARY KEY NOT NULL,
    product_id TEXT NOT NULL REFERENCES products(product_id),
    campaign_name TEXT,
    start_date TEXT,
    end_date TEXT,
    budget_eur REAL,
    target_age TEXT
);

CREATE TABLE IF NOT EXISTS posts (
    post_id TEXT PRIMARY KEY NOT NULL,
    campaign_id TEXT NOT NULL REFERENCES campaigns(campaign_id),
    platform TEXT,
    published_at TEXT,
    impressions INTEGER,
    likes INTEGER
);

CREATE TABLE IF NOT EXISTS comments (
    comment_id TEXT PRIMARY KEY NOT NULL,
    source_post_id TEXT,
    post_id TEXT REFERENCES posts(post_id),
    author_handle TEXT,
    created_at TEXT,
    edited_at TEXT,
    comment_text TEXT,
    likes INTEGER
);
"""


def main():
    connection = sqlite3.connect(DATABASE_PATH)
    try:
        connection.execute("PRAGMA foreign_keys = ON")
        connection.executescript(SCHEMA)
        tables = connection.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' ORDER BY name"
        )
        print("Tables ready:", ", ".join(name for (name,) in tables))
    finally:
        connection.close()


if __name__ == "__main__":
    main()