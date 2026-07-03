"""
Configuration for the scholar enrichment pipeline.
Edit the values below before running.
"""

# --- Input / output ---
INPUT_FILE = "scholars_export_20260702_NEW.xlsx"   # put this in the same folder, or give a full path
OUTPUT_DIR = "output"

# --- Politeness / rate limiting ---
# OpenAlex and ORCID are free public APIs but ask that you identify yourself
# and not hammer them. Put a real email here (used only for the API's
# "polite pool" header, not stored anywhere else).
CONTACT_EMAIL = "your_email@example.com"

# Seconds to sleep between requests to each API. 1 request/sec is safe and
# polite for both ORCID and OpenAlex; you can lower to 0.5 if needed.
REQUEST_DELAY_SECONDS = 1.0

# --- Confidence scoring thresholds ---
# Records scoring >= HIGH_CONFIDENCE are auto-accepted.
# Records scoring between MEDIUM and HIGH are flagged "review".
# Records below MEDIUM are flagged "reject" (kept in output but not merged).
HIGH_CONFIDENCE = 0.75
MEDIUM_CONFIDENCE = 0.45

# --- Web fallback (Step 3) ---
# This pipeline does NOT scrape LinkedIn/ResearchGate directly (against their
# Terms of Service, and risky for a coursework project). Instead it generates
# precise search-engine queries for each unmatched scholar, which you can run
# through a Custom Search API (legal, cheap, rate-limited) to get result
# links + snippets. Fill these in if you want Step 3 automated; otherwise
# leave blank and the pipeline will just output the query strings for you to
# run manually or paste into a browser.
#
# Get a free Google Programmable Search Engine + API key at:
# https://developers.google.com/custom-search/v1/introduction
GOOGLE_CSE_API_KEY = ""
GOOGLE_CSE_ID = ""
