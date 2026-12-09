import csv
from collections import Counter, defaultdict
from html import escape
from pathlib import Path
import sqlite3

from project_config import DATABASE_PATH

OUTPUT = Path(__file__).with_name("output")
CSV_FIELDS = ("comment_id", "topic", "sentiment", "side_effect_flag", "reason")
SENTIMENTS = ("positive", "neutral", "negative")

COMMENT_QUERY = """
SELECT c.comment_id, c.comment_text, c.source_post_id, p.post_id, p.platform,
       a.campaign_id, a.campaign_name, d.product_id, d.product_name,
       r.topic, r.sentiment, r.side_effect_flag, r.reason
FROM comments AS c
LEFT JOIN posts AS p ON p.post_id = c.post_id
LEFT JOIN campaigns AS a ON a.campaign_id = p.campaign_id
LEFT JOIN products AS d ON d.product_id = a.product_id
LEFT JOIN comment_classifications AS r
  ON r.comment_id = c.comment_id AND r.classified_text = c.comment_text
ORDER BY c.comment_id
"""

STYLE = """
*{box-sizing:border-box}
body{margin:0;background:#f2f6f7;color:#152733;font:16px/1.5 system-ui,sans-serif}
main{max-width:1180px;margin:auto;padding:35px 20px}
header{border-radius:16px;background:#153b48;color:white;padding:28px}
h1,h2{line-height:1.2;margin:0 0 12px}
h1{font-size:clamp(28px,5vw,42px)}
a{color:#006574}header a{color:#c6ffff}
section{margin-top:22px;background:white;padding:22px;border:1px solid #d6e0e4;border-radius:14px}
.scroll{overflow-x:auto}table{width:100%;border-collapse:collapse;font-size:14px}
th,td{text-align:left;padding:10px;vertical-align:top;border-bottom:1px solid #e1e9ed}
th{background:#e8f1f3;white-space:nowrap}td{min-width:80px}
#review td:nth-child(2){min-width:260px;white-space:pre-wrap}
small{font-size:14px}
"""


def table(headers, rows, table_id=""):
    headings = "".join(f"<th scope='col'>{escape(str(value))}</th>" for value in headers)
    body = "".join(
        "<tr>" + "".join(f"<td>{escape(str(value))}</td>" for value in row) + "</tr>"
        for row in rows
    )
    if not body:
        body = f"<tr><td colspan='{len(headers)}'>No entries</td></tr>"
    return f"<div class='scroll'><table id='{table_id}'><thead><tr>{headings}</tr></thead><tbody>{body}</tbody></table></div>"


def render_dashboard(comments, campaigns, products, fda_rows):
    sentiments = defaultdict(Counter)
    flags = Counter()
    reactions = defaultdict(list)
    review = []
    pending = 0

    for product_id, term, count in fda_rows:
        reactions[product_id].append(f"{term} ({count:,})")

    for row in comments:
        campaign = row["campaign_id"]
        product = row["product_id"]
        if row["topic"] is None:
            pending += 1
            continue
        sentiments[campaign][row["sentiment"]] += 1
        if row["side_effect_flag"]:
            flags[product] += 1
            post = row["post_id"] or f'{row["source_post_id"] or "Unknown ID"} (unavailable)'
            review.append((
                row["comment_id"], row["comment_text"], post, row["platform"] or "Unknown",
                row["campaign_name"] or "Unknown", row["product_name"] or "Unknown", row["reason"],
            ))

    campaign_rows = [
        (name, *(sentiments[campaign][sentiment] for sentiment in SENTIMENTS))
        for campaign, name in campaigns
    ]
    if sentiments[None]:
        campaign_rows.append(("Unknown campaign", *(sentiments[None][s] for s in SENTIMENTS)))

    product_rows = [
        (name, ingredient, flags[product], ", ".join(reactions[product]) or "Unavailable")
        for product, name, ingredient in products
    ]
    if flags[None]:
        product_rows.append(("Unknown product", "Unknown", flags[None], "Unavailable"))

    campaign_table = table(("Campaign", "Positive", "Neutral", "Negative"), campaign_rows)
    product_table = table(("Product", "Active ingredient", "Flagged comments", "openFDA reported terms and counts"), product_rows)
    review_table = table(("Comment ID", "Comment", "Post ID", "Platform", "Campaign", "Product", "Reason"), review, "review")
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Campaign Comment Insights</title><style>{STYLE}</style></head>
<body><main>
<header><h1>Campaign Comment Insights</h1>
<p>{len(comments):,} comments &middot; {len(review):,} flagged for review &middot; {pending:,} awaiting classification</p>
<a href="classified_comments.csv">Download classified comments CSV</a></header>
<section><h2>Sentiment by campaign</h2>{campaign_table}</section>
<section><h2>Side-effect comments by product</h2>
<p><small>openFDA counts describe mentions in reports that include the active ingredient.</small></p>
{product_table}</section>
<section><h2>Needs human review</h2>{review_table}</section>
</main></body></html>"""


def generate_reports(connection, output_folder=OUTPUT):
    connection.row_factory = sqlite3.Row
    with connection:
        connection.execute("BEGIN")
        comments = connection.execute(COMMENT_QUERY).fetchall()
        campaigns = connection.execute(
            "SELECT campaign_id, campaign_name FROM campaigns ORDER BY campaign_id"
        ).fetchall()
        products = connection.execute(
            "SELECT product_id, product_name, active_ingredient FROM products ORDER BY product_id"
        ).fetchall()
        fda_rows = connection.execute(
            "SELECT product_id, reaction_term, report_count FROM openfda_reactions "
            "ORDER BY product_id, report_count DESC, reaction_term"
        ).fetchall()

    output_folder.mkdir(parents=True, exist_ok=True)
    csv_path = output_folder / "classified_comments.csv"
    with csv_path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(CSV_FIELDS)
        for row in comments:
            if row["topic"] is not None:
                writer.writerow([
                    ("true" if row[field] else "false") if field == "side_effect_flag" else row[field]
                    for field in CSV_FIELDS
                ])

    html_path = output_folder / "dashboard.html"
    html_path.write_text(render_dashboard(comments, campaigns, products, fda_rows), encoding="utf-8")
    print(f"CSV ready: {csv_path}")
    print(f"Dashboard ready: {html_path}")


if __name__ == "__main__":
    connection = sqlite3.connect(DATABASE_PATH)
    try:
        generate_reports(connection)
    finally:
        connection.close()

