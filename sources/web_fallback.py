"""
Step 3: targeted web search fallback for scholars that ORCID/OpenAlex
couldn't resolve (or to fill remaining gaps like linkedin_url when ORCID
has no researcher-urls listed).

IMPORTANT: This module does NOT scrape LinkedIn, ResearchGate, or Twitter
pages directly -- that violates their Terms of Service and is a bad idea
for a student project (risk of IP bans / ToS violations / bad data).
Instead it:
  1. Builds precise, disambiguated search-engine queries per scholar.
  2. If you provide a Google Programmable Search Engine key (free tier,
     100 queries/day), it runs the query through Google's official
     Custom Search JSON API and returns the top result links + snippets
     -- which IS allowed, since you're using Google's API, not scraping.
  3. If no key is provided, it just writes the query strings to a CSV so
     you (or a teammate) can paste them into a browser search bar.

Get a free key + search engine ID at:
https://developers.google.com/custom-search/v1/introduction
"""
import time
import requests


def build_queries(record):
    """
    record: dict with keys first_name, last_name, institution, thesis_title
    Returns a dict of {field_name: query_string}
    """
    name = f"{record.get('first_name','')} {record.get('last_name','')}".strip()
    institution = record.get("institution", "") or ""

    queries = {
        "linkedin_url": f'"{name}" {institution} site:linkedin.com/in',
        "researchgate_url": f'"{name}" {institution} site:researchgate.net',
        "twitter_url": f'"{name}" {institution} site:twitter.com OR site:x.com',
        "university_profile": f'"{name}" {institution} profile OR staff OR faculty',
        "current_employer": f'"{name}" {institution} LinkedIn OR profile current',
    }
    return queries


def run_google_cse(query, api_key, cse_id, delay=1.0, num=3):
    """
    Execute a single query via Google's official Custom Search JSON API.
    Returns a list of {title, link, snippet} dicts.
    """
    if not api_key or not cse_id:
        return []

    params = {"key": api_key, "cx": cse_id, "q": query, "num": num}
    try:
        r = requests.get(
            "https://www.googleapis.com/customsearch/v1", params=params, timeout=15
        )
        r.raise_for_status()
        data = r.json()
    except Exception as e:
        print(f"  [web_fallback] search failed for '{query}': {e}")
        return []
    finally:
        time.sleep(delay)

    items = data.get("items", []) or []
    return [
        {"title": i.get("title"), "link": i.get("link"), "snippet": i.get("snippet")}
        for i in items
    ]


def best_link_for_domain(results, domain, name_tokens):
    """
    Pick the most plausible result link containing `domain`, requiring at
    least one name token to appear in the title/snippet as a lightweight
    confidence check (helps avoid grabbing a same-surname stranger).
    """
    name_tokens = [t.lower() for t in name_tokens if len(t) > 2]
    for r in results:
        link = (r.get("link") or "").lower()
        if domain not in link:
            continue
        text = f"{r.get('title','')} {r.get('snippet','')}".lower()
        if any(tok in text for tok in name_tokens):
            return r["link"]
    return None
