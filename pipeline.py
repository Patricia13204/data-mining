"""
Scholar record enrichment pipeline.

Implements:
  1. Generate search queries/candidates from existing records
  2. Query structured sources: ORCID, OpenAlex
  3. Web fallback for linkedin/researchgate/twitter/employer when structured
     sources are silent
  4. Merge + confidence-score, keep only high-confidence matches auto-applied,
     flag the rest for manual review

Run:
    python3 pipeline.py

Output (in ./output/):
    scholars_enriched.xlsx      -- original columns + new enrichment columns
    match_log.csv               -- every candidate considered, with scores,
                                    for transparency / your methodology writeup
"""
import os
import sys
import pandas as pd
from tqdm import tqdm

import config
from utils import (
    name_similarity,
    institution_similarity,
    thesis_keyword_overlap,
    compute_confidence,
    confidence_label,
)
from sources import orcid as orcid_src
from sources import openalex as openalex_src
from sources import web_fallback as web_src


NEW_COLUMNS = [
    "education_background",
    "current_employer",
    "current_position",
    "current_institution",
    "orcid_id",
    "linkedin_url",
    "twitter_url",
    "website_url",
    "researchgate_url",
    "published_at_source",
    "headline",
    "expertise",
    "match_confidence",
    "match_status",       # high / review / reject / no_candidate
    "match_source",       # orcid / openalex / web / none
]


def enrich_one_record(row):
    """
    Runs steps 2-3 for a single scholar row (a pandas Series).
    Returns a dict of NEW_COLUMNS values plus a list of log rows.
    """
    first = str(row.get("First name", "") or "")
    last = str(row.get("Last name", "") or "")
    institution = str(row.get("Institution", "") or "")
    thesis = str(row.get("Thesis title", "") or "")
    has_thesis = bool(thesis.strip()) and thesis.strip().lower() != "nan"

    result = {c: None for c in NEW_COLUMNS}
    result["match_status"] = "no_candidate"
    result["match_source"] = "none"
    log_rows = []

    # ---- Step 2a: ORCID ----
    candidates = orcid_src.search_orcid(
        first, last, delay=config.REQUEST_DELAY_SECONDS, contact_email=config.CONTACT_EMAIL
    )

    best = None
    best_score = -1
    best_record = None

    for cand in candidates[:5]:  # cap: avoid pulling full records for every namesake
        rec = orcid_src.fetch_orcid_record(
            cand["orcid"], delay=config.REQUEST_DELAY_SECONDS, contact_email=config.CONTACT_EMAIL
        )
        n_score = name_similarity(first, last, rec.get("full_name", ""))
        i_score = institution_similarity(institution, rec.get("current_institution", "") or "")
        t_score = thesis_keyword_overlap(thesis, rec.get("work_titles", []))
        conf = compute_confidence(n_score, i_score, t_score, has_thesis)

        log_rows.append({
            "first_name": first, "last_name": last, "institution": institution,
            "source": "orcid", "candidate_id": cand["orcid"],
            "name_score": n_score, "institution_score": i_score,
            "thesis_score": t_score, "confidence": conf,
        })

        if conf > best_score:
            best_score, best, best_record = conf, cand, rec

    if best_record and best_score >= config.MEDIUM_CONFIDENCE:
        result.update({
            "education_background": best_record.get("education_background"),
            "current_employer": best_record.get("current_employer"),
            "current_position": best_record.get("current_position"),
            "current_institution": best_record.get("current_institution"),
            "orcid_id": best_record.get("orcid_id"),
            "linkedin_url": best_record.get("linkedin_url"),
            "twitter_url": best_record.get("twitter_url"),
            "website_url": best_record.get("website_url"),
            "researchgate_url": best_record.get("researchgate_url"),
            "headline": best_record.get("headline"),
            "expertise": best_record.get("expertise"),
            "match_confidence": best_score,
            "match_status": confidence_label(best_score, config.HIGH_CONFIDENCE, config.MEDIUM_CONFIDENCE),
            "match_source": "orcid",
        })

    # ---- Step 2b: OpenAlex (fills gaps even if ORCID matched, e.g. published_at_source) ----
    author = openalex_src.search_author(
        first, last, institution, delay=config.REQUEST_DELAY_SECONDS, contact_email=config.CONTACT_EMAIL
    )
    if author:
        oa_fields = openalex_src.extract_fields(author)
        n_score = name_similarity(first, last, author.get("display_name", ""))
        i_score = institution_similarity(institution, oa_fields.get("current_institution") or "")

        titles, sources_list = openalex_src.fetch_author_works(
            author.get("id", ""), delay=config.REQUEST_DELAY_SECONDS, contact_email=config.CONTACT_EMAIL
        )
        t_score = thesis_keyword_overlap(thesis, titles)
        conf = compute_confidence(n_score, i_score, t_score, has_thesis)

        log_rows.append({
            "first_name": first, "last_name": last, "institution": institution,
            "source": "openalex", "candidate_id": author.get("id"),
            "name_score": n_score, "institution_score": i_score,
            "thesis_score": t_score, "confidence": conf,
        })

        if conf >= config.MEDIUM_CONFIDENCE:
            # fill only empty fields, don't overwrite a stronger ORCID match
            if not result["orcid_id"]:
                result["orcid_id"] = oa_fields.get("orcid_id")
            if not result["current_institution"]:
                result["current_institution"] = oa_fields.get("current_institution")
            if not result["expertise"]:
                result["expertise"] = oa_fields.get("expertise")
            if sources_list:
                result["published_at_source"] = "; ".join(sources_list)
            if result["match_status"] in ("no_candidate", "reject") and conf > (result.get("match_confidence") or 0):
                result["match_confidence"] = conf
                result["match_status"] = confidence_label(conf, config.HIGH_CONFIDENCE, config.MEDIUM_CONFIDENCE)
                result["match_source"] = "openalex" if result["match_source"] == "none" else result["match_source"] + "+openalex"

    # ---- Step 3: web fallback, only for fields still missing ----
    missing_web_fields = [
        f for f in ("linkedin_url", "researchgate_url", "twitter_url", "current_employer")
        if not result.get(f)
    ]
    if missing_web_fields and config.GOOGLE_CSE_API_KEY and config.GOOGLE_CSE_ID:
        queries = web_src.build_queries({
            "first_name": first, "last_name": last,
            "institution": institution, "thesis_title": thesis,
        })
        name_tokens = (first + " " + last).split()

        if "linkedin_url" in missing_web_fields:
            res = web_src.run_google_cse(queries["linkedin_url"], config.GOOGLE_CSE_API_KEY, config.GOOGLE_CSE_ID)
            link = web_src.best_link_for_domain(res, "linkedin.com", name_tokens)
            if link:
                result["linkedin_url"] = link
                result["match_source"] = (result["match_source"] + "+web").lstrip("none+")

        if "researchgate_url" in missing_web_fields:
            res = web_src.run_google_cse(queries["researchgate_url"], config.GOOGLE_CSE_API_KEY, config.GOOGLE_CSE_ID)
            link = web_src.best_link_for_domain(res, "researchgate.net", name_tokens)
            if link:
                result["researchgate_url"] = link
                result["match_source"] = (result["match_source"] + "+web").lstrip("none+")

    elif missing_web_fields:
        # No CSE key configured: just record the queries for manual follow-up
        queries = web_src.build_queries({
            "first_name": first, "last_name": last,
            "institution": institution, "thesis_title": thesis,
        })
        for f in missing_web_fields:
            if f in queries:
                result[f"{f}_search_query"] = queries[f]

    return result, log_rows


def main():
    in_path = config.INPUT_FILE
    if not os.path.exists(in_path):
        print(f"Input file not found: {in_path}")
        print("Edit INPUT_FILE in config.py or place the file in this folder.")
        sys.exit(1)

    df = pd.read_excel(in_path)
    os.makedirs(config.OUTPUT_DIR, exist_ok=True)

    all_results = []
    all_logs = []

    print(f"Enriching {len(df)} scholar records. This will take a while "
          f"(~{len(df) * 2 * config.REQUEST_DELAY_SECONDS / 60:.1f} min minimum "
          f"at current rate limit settings)...")

    for _, row in tqdm(df.iterrows(), total=len(df)):
        result, logs = enrich_one_record(row)
        all_results.append(result)
        all_logs.extend(logs)

    enriched_df = pd.concat([df.reset_index(drop=True), pd.DataFrame(all_results)], axis=1)

    out_xlsx = os.path.join(config.OUTPUT_DIR, "scholars_enriched.xlsx")
    out_log = os.path.join(config.OUTPUT_DIR, "match_log.csv")

    enriched_df.to_excel(out_xlsx, index=False)
    pd.DataFrame(all_logs).to_csv(out_log, index=False)

    print(f"\nDone.")
    print(f"  Enriched data -> {out_xlsx}")
    print(f"  Match log     -> {out_log}  (every candidate + score considered, for your report)")

    status_counts = enriched_df["match_status"].value_counts()
    print("\nMatch status summary:")
    print(status_counts.to_string())


if __name__ == "__main__":
    main()
