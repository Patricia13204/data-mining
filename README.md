# Scholar Record Enrichment Pipeline

Automates the 4-step plan for enriching your 416-record scholar dataset:

1. **Generate queries** from existing records (name, institution, thesis).
2. **Query structured sources** — ORCID and OpenAlex — using those queries.
3. **Web fallback** for LinkedIn / ResearchGate / Twitter / employer when
   structured sources don't return a confident match.
4. **Merge + confidence-score**, keeping only matches where name,
   institution, and (if available) thesis title agree.

## 1. Setup (Ubuntu)

```bash
cd scholar_enrichment
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

Copy your file in:
```bash
cp /path/to/scholars_export_20260702_NEW.xlsx .
```

Edit `config.py`:
- Set `CONTACT_EMAIL` to your real email (used only for API politeness headers).
- Leave `GOOGLE_CSE_API_KEY` / `GOOGLE_CSE_ID` blank at first — see step 3 below.

## 2. Run

```bash
python3 pipeline.py
```

This will take a while — with the default 1 request/second rate limit and
~2-4 requests per scholar per API, expect roughly **20-40 minutes for 416
records**. It prints a progress bar. You can safely lower
`REQUEST_DELAY_SECONDS` in `config.py` to 0.5 if you want it faster; going
much lower risks getting rate-limited or blocked.

## 3. Output

In `output/`:

- **`scholars_enriched.xlsx`** — your original columns plus:
  `education_background, current_employer, current_position,
  current_institution, orcid_id, linkedin_url, twitter_url, website_url,
  researchgate_url, published_at_source, headline, expertise,
  match_confidence, match_status, match_source`

  `match_status` is one of:
  - `high` — auto-trust (score ≥ 0.75): name + institution (+ thesis, if
    available) all agree strongly.
  - `review` — plausible but not certain (0.45-0.75): **spot-check these
    manually** before using them in analysis.
  - `reject` — a candidate was found but didn't match well enough; fields
    left blank.
  - `no_candidate` — nothing found in ORCID or OpenAlex at all.

- **`match_log.csv`** — every candidate considered for every scholar, with
  its name/institution/thesis sub-scores. Keep this — it's exactly the kind
  of audit trail a data mining report needs to justify your matching
  methodology (precision/recall discussion, threshold choice, etc.).

## 4. Enabling the web fallback (Step 3) — optional

LinkedIn and ResearchGate profile URLs are **not** available from ORCID or
OpenAlex for most people (unless the researcher listed them manually in
their ORCID `researcher-urls`, which the pipeline already checks for free).

To fill in remaining LinkedIn/ResearchGate/Twitter links, the pipeline can
use **Google's official Programmable Search Engine API** — this is legal
and ToS-compliant because you're calling Google's API, not scraping the
target sites directly.

1. Create a free Custom Search Engine: https://programmablesearchengine.google.com/
   (set it to search the whole web).
2. Get an API key: https://developers.google.com/custom-search/v1/introduction
3. Free tier: 100 queries/day. Put the key + search engine ID in
   `config.py` (`GOOGLE_CSE_API_KEY`, `GOOGLE_CSE_ID`).
4. Re-run `pipeline.py` — only scholars still missing those fields after
   ORCID/OpenAlex will consume a query (keeps you inside the free quota
   across multiple runs/days if needed).

If you don't set these, the pipeline still runs fine — it just leaves those
fields blank and won't attempt Step 3.

## Why this approach, and its limits (for your methodology section)

- **ORCID** is prioritized because it's structured, free, and
  self-reported by the researcher across exactly the fields you need
  (employment, education, external profile links, keywords).
- **OpenAlex** corroborates ORCID matches and adds publication venues
  (`published_at_source`) and topic/expertise tags even for researchers
  without an ORCID profile.
- **Web search fallback** is intentionally *not* a scraper. Directly
  scraping LinkedIn or ResearchGate profile pages violates their Terms of
  Service and is unreliable/blockable at scale — a real risk for a
  student project. Using Google's official Search API to *find* the URL
  (not extract page content) is the compliant middle ground.
- **Confidence thresholds** (0.75 / 0.45) are a starting point — tune them
  in `config.py` based on how many `review` records you're willing to
  manually check. Lowering `MEDIUM_CONFIDENCE` gets you more matches but
  more false positives; this tradeoff (precision vs. recall) is worth
  discussing explicitly in your report.
- Records with common names (e.g., generic first+last name combos) are
  the main source of ambiguity — the `match_log.csv` lets you see exactly
  which candidates were considered and why one was picked, so you can
  audit and justify (or override) the pipeline's choices.
