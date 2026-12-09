import csv
import re
from datetime import date, datetime

CAMPAIGN_COLUMNS = (
    "campaign_id", "product_id", "campaign_name", "start_date",
    "end_date", "budget_eur", "target_age",
)
POST_COLUMNS = (
    "post_id", "campaign_id", "platform", "published_at",
    "impressions", "likes",
)


def read_rows(path):
    with path.open(encoding="utf-8-sig", newline="") as file:
        for row in csv.DictReader(file):
            yield {column: value.strip() for column, value in row.items()}


def clean_date(value):
    if not value:
        return None
    if "." in value:
        return datetime.strptime(value, "%d.%m.%Y").date().isoformat()
    return date.fromisoformat(value).isoformat()


def clean_number(value, convert):
    if not value:
        return None
    if re.fullmatch(r"[0-9]{1,3}(\.[0-9]{3})+", value):
        value = value.replace(".", "")
    return convert(value)


def upsert_rows(connection, table, columns, rows):
    primary_key = columns[0]
    values = ", ".join(f":{column}" for column in columns)
    updates = ", ".join(f"{column} = excluded.{column}" for column in columns[1:])
    connection.executemany(
        f"""
        INSERT INTO {table} ({", ".join(columns)}) VALUES ({values})
        ON CONFLICT({primary_key}) DO UPDATE SET {updates}
        """,
        rows,
    )


def campaign_rows(folder):
    for row in read_rows(folder / "campaigns.csv"):
        if row["product_id"] == "P1":
            row["product_id"] = "P01"
        row["start_date"] = clean_date(row["start_date"])
        row["end_date"] = clean_date(row["end_date"])
        row["budget_eur"] = clean_number(row["budget_eur"], float)
        yield row


def post_rows(folder):
    for row in read_rows(folder / "posts.csv"):
        row["published_at"] = datetime.fromisoformat(row["published_at"]).isoformat()
        row["impressions"] = clean_number(row["impressions"], int)
        row["likes"] = clean_number(row["likes"], int)
        yield row


def load_campaigns_and_posts(connection, folder):
    upsert_rows(connection, "campaigns", CAMPAIGN_COLUMNS, campaign_rows(folder))
    upsert_rows(connection, "posts", POST_COLUMNS, post_rows(folder))