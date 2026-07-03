"""
OpenAlex API client (https://docs.openalex.org).

Free, no API key required. Good for:
  - orcid_id (cross-check against ORCID source)
  - current_institution (last_known_institutions)
  - expertise (x_concepts / topics)
  - published_at_source (host venues / journals of their works)

Add your email as `mailto` param to use OpenAlex's faster "polite pool".
"""
import time
import requests

BASE = "https://api.openalex.org"


def search_author(first_name, last_name, institution_hint="", delay=1.0, contact_email=""):
    """
    Search OpenAlex authors by display name, optionally biased by institution.
    Returns the best-scoring raw author dict, or None.
    """
    full_name = f"{first_name} {last_name}".strip()
    if not full_name:
        return None

    params = {"search": full_name, "per-page": 5}
    if contact_email:
        params["mailto"] = contact_email

    try:
        r = requests.get(f"{BASE}/authors", params=params, timeout=15)
        r.raise_for_status()
        data = r.json()
    except Exception as e:
        print(f"  [openalex] search failed for {full_name}: {e}")
        return None
    finally:
        time.sleep(delay)

    results = data.get("results", [])
    if not results:
        return None

    if not institution_hint:
        return results[0]

    # Prefer a result whose last known institution matches our hint
    inst_hint_low = institution_hint.lower()
    for author in results:
        insts = author.get("last_known_institutions") or []
        for inst in insts:
            if inst.get("display_name") and inst_hint_low in inst["display_name"].lower():
                return author
    return results[0]


def extract_fields(author):
    """Flatten an OpenAlex author record into our target fields."""
    out = {
        "orcid_id": None,
        "current_institution": None,
        "expertise": None,
        "published_at_source": None,
        "work_titles": [],
    }
    if not author:
        return out

    orcid = author.get("orcid")
    if orcid:
        out["orcid_id"] = orcid.replace("https://orcid.org/", "")

    insts = author.get("last_known_institutions") or []
    if insts:
        out["current_institution"] = insts[0].get("display_name")

    concepts = author.get("x_concepts") or []
    if concepts:
        top = sorted(concepts, key=lambda c: c.get("score", 0), reverse=True)[:6]
        out["expertise"] = "; ".join(c["display_name"] for c in top if c.get("display_name"))

    return out


def fetch_author_works(author_id, delay=1.0, contact_email="", limit=10):
    """
    Fetch a sample of an author's works to get journal/source names
    (-> published_at_source) and titles (for thesis corroboration).
    author_id is the OpenAlex ID, e.g. 'https://openalex.org/A123...'
    """
    params = {"filter": f"author.id:{author_id}", "per-page": limit}
    if contact_email:
        params["mailto"] = contact_email

    try:
        r = requests.get(f"{BASE}/works", params=params, timeout=15)
        r.raise_for_status()
        data = r.json()
    except Exception as e:
        print(f"  [openalex] works fetch failed: {e}")
        return [], []
    finally:
        time.sleep(delay)

    titles, sources = [], set()
    for w in data.get("results", []):
        if w.get("title"):
            titles.append(w["title"])
        host = (w.get("primary_location") or {}).get("source") or {}
        if host.get("display_name"):
            sources.add(host["display_name"])

    return titles, sorted(sources)
