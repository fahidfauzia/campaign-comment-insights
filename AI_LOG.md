# AI use log

## Tools used

- I used OpenAI ChatGPT as a coding assistant to plan the pipeline, draft Python and SQL, review the CSV inputs, interpret errors, and prepare the documentation.
- I used Gemini 3.1 Flash-Lite to generate comment classifications. Its prompt is in classification_prompt.txt. I tested it on four short examples, then on 10 and 40 real comments before processing the full dataset.

## Three things I corrected

### 1. Product IDs did not always match

The initial import assumed that campaign product IDs matched the product file as supplied. A test against Delivery 1 failed with a SQLite foreign-key error. Checking the campaign and product CSVs revealed that one campaign referenced P1 while the product file used P01. I added that specific correction during import and kept the foreign key enabled.

### 2. A 30-second timeout was too short for a larger batch

The AI-assisted Gemini client used a 30-second timeout. The 10-comment test passed, but the 40-comment run produced a read timeout. I increased the timeout to 120 seconds and reran the same batch. The output confirmed that all 40 values were saved. Batch-level commits let the pipeline keep work from earlier successful requests.

### 3. Gemini returned a different JSON shape

The prompt requested a JSON object containing a results array. During the full run Gemini returned a top-level array for one batch. The Python traceback showed that the code was indexing a list as if it were a dictionary. I updated the parser to accept both shapes while keeping validation for IDs, labels, flags, and reasons. The resumed run finished, and the final database query showed 3,464 current classifications.
