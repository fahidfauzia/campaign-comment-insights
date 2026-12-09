import json
import re
import sqlite3
from project_config import DATABASE_PATH
from urllib.parse import urlencode
from urllib.request import urlopen

API_URL = "https://api.fda.gov/drug/event.json"

INGREDIENT_FIELD = "patient.drug.openfda.substance_name.exact"
REACTION_FIELD = "patient.reaction.reactionmeddrapt.exact"

INGREDIENT_ALIASES = {
    "DIPHENHYDRAMINE HCL": ("DIPHENHYDRAMINE", "DIPHENHYDRAMINE HYDROCHLORIDE"),
}


def fetch_reactions(active_ingredient):
    name = re.sub(
        r"\s+\d+(?:[.,]\d+)?\s*(?:MG|MCG|G|%)$",
        "",
        active_ingredient.strip().upper(),
    )
    aliases = INGREDIENT_ALIASES.get(name, (name,))
    search = " OR ".join(f'{INGREDIENT_FIELD}:"{alias}"' for alias in aliases)
    query = urlencode({"search": search, "count": REACTION_FIELD, "limit": 5})

    with urlopen(f"{API_URL}?{query}", timeout=30) as response:
        return json.load(response)["results"]


def refresh_openfda(connection):
    products = connection.execute(
        "SELECT product_id, active_ingredient FROM products ORDER BY product_id"
    ).fetchall()

    results = []
    for product_id, ingredient in products:
        reactions = fetch_reactions(ingredient)
        results.extend(
            (product_id, reaction["term"], reaction["count"])
            for reaction in reactions
        )
        print(f"{ingredient}: {len(reactions)} terms received")

    with connection:
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS openfda_reactions (
                product_id TEXT NOT NULL REFERENCES products(product_id),
                reaction_term TEXT NOT NULL,
                report_count INTEGER NOT NULL,
                PRIMARY KEY (product_id, reaction_term)
            )
            """
        )
        connection.execute("DELETE FROM openfda_reactions")
        connection.executemany(
            """
            INSERT INTO openfda_reactions (
                product_id, reaction_term, report_count
            ) VALUES (?, ?, ?)
            """,
            results,
        )
        record_openfda_source(connection, products)
    print(f"openFDA terms saved: {len(results)}")


def record_openfda_source(connection, products):
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS openfda_product_sources (
            product_id TEXT PRIMARY KEY NOT NULL REFERENCES products(product_id),
            active_ingredient TEXT NOT NULL
        )
        """
    )
    connection.execute("DELETE FROM openfda_product_sources")
    connection.executemany(
        "INSERT INTO openfda_product_sources (product_id, active_ingredient) VALUES (?, ?)",
        products,
    )


def ensure_openfda(connection):
    tables = {
        row[0] for row in connection.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' "
            "AND name IN ('openfda_reactions', 'openfda_product_sources')"
        )
    }
    if len(tables) == 2:
        products = connection.execute(
            "SELECT product_id, active_ingredient FROM products ORDER BY product_id"
        ).fetchall()
        saved_products = connection.execute(
            "SELECT product_id, active_ingredient FROM openfda_product_sources ORDER BY product_id"
        ).fetchall()
        if products == saved_products:
            print("openFDA terms are up to date.")
            return
    refresh_openfda(connection)


if __name__ == "__main__":
    connection = sqlite3.connect(DATABASE_PATH)
    try:
        connection.execute("PRAGMA foreign_keys = ON")
        refresh_openfda(connection)
    finally:
        connection.close()

