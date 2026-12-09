
import argparse
import csv


import sqlite3
from pathlib import Path
from ingestion import load_campaigns_and_posts, load_comments

from classify_comments import classify_pending
from fda_enrichment import ensure_openfda
from project_config import DATABASE_PATH
from report import generate_reports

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


def load_products(connection, delivery_folder):
    csv_path = delivery_folder / "products.csv"
    if not csv_path.is_file():
        return

    with csv_path.open(encoding="utf-8-sig", newline="") as file:
        products = csv.DictReader(file)
        connection.executemany(
            """
            INSERT INTO products (
                product_id, product_name, category, form,
                active_ingredient, launch_date
            )
            VALUES (
                :product_id, :product_name, :category, :form,
                :active_ingredient, :launch_date
            )
            ON CONFLICT(product_id) DO UPDATE SET
                product_name = excluded.product_name,
                category = excluded.category,
                form = excluded.form,
                active_ingredient = excluded.active_ingredient,
                launch_date = excluded.launch_date
            """,
            products,
        )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("delivery_folder", type=Path)
    args = parser.parse_args()
    if not args.delivery_folder.is_dir():
        parser.error(f"Delivery folder not found: {args.delivery_folder}")

    connection = sqlite3.connect(DATABASE_PATH)
    try:
        connection.execute("PRAGMA foreign_keys = ON")
        connection.executescript(SCHEMA)
        with connection:
            load_products(connection, args.delivery_folder)
            load_campaigns_and_posts(connection, args.delivery_folder)
            load_comments(connection, args.delivery_folder)

        count = connection.execute("SELECT COUNT(*) FROM products").fetchone()[0]
        print(f"Products in database: {count}")
        classify_pending(connection)
        ensure_openfda(connection)
        generate_reports(connection)
    finally:
        connection.close()


if __name__ == "__main__":
    main()


