# Campaign Comment Insights

A Python and SQLite pipeline for the WEFRA LIFE case study. It imports campaign and comment exports, classifies German and English comments with Gemini, enriches products with openFDA report counts, and generates a dashboard and CSV.

## Setup and run

Use Python 3.11 or newer. The project uses the Python standard library. Run the commands from the repository root. Loading new comments requires a Gemini API key. The first openFDA refresh requires internet access.

In Windows PowerShell, enter the Gemini key when prompted.

```powershell
$env:GEMINI_API_KEY = ([System.Management.Automation.PSCredential]::new('gemini', (Read-Host 'Gemini API key' -AsSecureString))).GetNetworkCredential().Password
```

Start with Delivery 1, then run Delivery 2.

```powershell
py main.py data/delivery_1
py main.py data/delivery_2
```

On macOS or Linux, set `GEMINI_API_KEY` in your shell and use `python3` in place of `py`. For a future delivery, pass its folder to the same command. Open `output/dashboard.html` in a browser. The CSV is at `output/classified_comments.csv`.

The first classification run can take time because Gemini processes the comments in batches. Each completed batch is committed to SQLite. Rerunning the command after an interruption resumes from the remaining comments. The prompt is in `classification_prompt.txt` and the model used for this submission is `gemini-3.1-flash-lite`.

## Data model

```mermaid
erDiagram
    PRODUCTS ||--o{ CAMPAIGNS : has
    CAMPAIGNS ||--o{ POSTS : has
    POSTS o|--o{ COMMENTS : has
    COMMENTS ||--o| COMMENT_CLASSIFICATIONS : receives
    PRODUCTS ||--o{ OPENFDA_REACTIONS : has
    PRODUCTS ||--o| OPENFDA_PRODUCT_SOURCES : records
```

The four core tables use source IDs as their primary keys. `comment_classifications` stores one result per comment ID and saves the text used to produce that result. `openfda_reactions` stores one row per product and reaction term. `openfda_product_sources` tracks which ingredient names were used for the last refresh.

## Data cleaning

- I kept the original CSV exports and cleaned values during import. I trimmed surrounding whitespace, standardized date and timestamp formats, and kept a timezone when the input provided one. Blank numeric values become SQL `NULL`.
- I corrected the campaign's `P1` reference to `P01` because `P01` is the matching product ID in the source product file. Dotted thousands groups such as `25.000` and `86.073` become `25000` and `86073`.
- I used source IDs for upserts. In Delivery 1, 10 campaign rows became 9 campaigns, 73 post rows became 72 posts, and 3,105 comment rows became 3,030 comments. When an edited comment and its earlier version share an ID, the edit timestamp controls which version stays current.
- Some comments refer to missing posts. I preserved each original reference in `source_post_id` and left the foreign key `post_id` as `NULL` when the post could not be found. Delivery 1 contained 25 such comments. They remain eligible for classification and human review. The dashboard displays unavailable context, and a later delivery can supply the missing post.
- Comments with blank text stay in the database. The prompt assigns them `other`, `neutral`, and `false` with a reason explaining that the text was empty.

## Classification and review

The pipeline sends new comments and comments whose text has changed to Gemini. It validates the returned IDs, topics, sentiments, flags, and reasons before saving a batch. A possible adverse effect takes priority and is flagged even if the rest of the comment is positive. Both `topic` and `side_effect_flag` are made consistent with that decision.

The dashboard shows sentiment by campaign, flagged comments by product, and a review table with the comment and its available post, campaign, and product context. The openFDA column reports counts of terms in reports matching an active ingredient. Interpret the counts as reporting frequency within that set.

## Submission run

After processing both deliveries, the database contained 3,464 comments, including 30 with an edit timestamp. The dashboard showed 244 flagged comments and zero awaiting classification. A subsequent Delivery 2 pipeline run reported `Gemini calls: 0` and regenerated both files.

The CSV columns are `comment_id`, `topic`, `sentiment`, `side_effect_flag`, and `reason`, in that order. SQLite and the local API key stay outside Git.

## With more time

I would compare model labels with the supplied sample and inspect false negatives and ambiguous German and English wording. I would also add provider-enforced JSON schema validation, automated tests for delivery and retry behavior, and filters to make the review queue easier to use.
