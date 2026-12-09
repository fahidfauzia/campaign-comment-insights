import csv
import re
from datetime import date, datetime, timezone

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


def clean_timestamp(value):
    if not value:
        return None
    if value.isdecimal():
        return datetime.fromtimestamp(int(value), tz=timezone.utc).isoformat()
    if "/" in value:
        return datetime.strptime(value, "%m/%d/%Y %I:%M %p").isoformat()
    if "." in value.split(" ")[0] and " " in value:
        return datetime.strptime(value, "%d.%m.%Y %H:%M").isoformat()
    return datetime.fromisoformat(value).isoformat()


def comment_rows(connection, folder):
    post_ids = {row[0] for row in connection.execute("SELECT post_id FROM posts")}
    for row in read_rows(folder / "comments.csv"):
        source_post_id = row["post_id"] or None
        row["source_post_id"] = source_post_id
        row["post_id"] = source_post_id if source_post_id in post_ids else None
        row["created_at"] = clean_timestamp(row["created_at"])
        row["edited_at"] = clean_timestamp(row["edited_at"])
        row["likes"] = clean_number(row["likes"], int)
        yield row


def load_comments(connection, folder):
    connection.executemany(
        """
        INSERT INTO comments (
            comment_id, source_post_id, post_id, author_handle,
            created_at, edited_at, comment_text, likes
        ) VALUES (
            :comment_id, :source_post_id, :post_id, :author_handle,
            :created_at, :edited_at, :comment_text, :likes
        )
        ON CONFLICT(comment_id) DO UPDATE SET
            source_post_id = excluded.source_post_id,
            post_id = excluded.post_id,
            author_handle = excluded.author_handle,
            created_at = excluded.created_at,
            edited_at = excluded.edited_at,
            comment_text = excluded.comment_text,
            likes = excluded.likes
        WHERE comments.edited_at IS NULL
           OR excluded.edited_at >= comments.edited_at
        """,
        comment_rows(connection, folder),
    )
    connection.execute(
        """
        UPDATE comments SET post_id = source_post_id
        WHERE post_id IS NULL
          AND source_post_id IN (SELECT post_id FROM posts)
        """
    )
