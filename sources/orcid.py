"""
ORCID Public API client.

ORCID is the best single source for this project because researchers
self-report, in one structured record:
  - employment history (-> current_employer, current_position, current_institution)
  - education history  (-> educational background / further studies)
  - researcher-urls     (-> linkedin_url, twitter_url, website_url, researchgate_url
                            -- researchers often list these themselves)
  - keywords            (-> expertise)
  - biography            (-> headline, loosely)

No API key needed for the public API (v3.0), just be polite with rate limits.
Docs: https://info.orcid.org/documentation/api-tutorials/
"""
import time
import requests

BASE = "https://pub.orcid.org/v3.0"
HEADERS = {"Accept": "application/json"}


def search_orcid(first_name, last_name, delay=1.0, contact_email=""):
    """
    Search ORCID by given/family name. Returns list of candidate dicts:
    [{"orcid": "0000-...", "credit_name": "..."}]
    """
    if not first_name or not last_name:
        return []
    q = f'given-names:"{first_name}" AND family-name:"{last_name}"'
    params = {"q": q}
    headers = dict(HEADERS)
    if contact_email:
        headers["User-Agent"] = f"scholar-enrichment-research ({contact_email})"

    try:
        r = requests.get(f"{BASE}/search/", params=params, headers=headers, timeout=15)
        r.raise_for_status()
        data = r.json()
    except Exception as e:
        print(f"  [orcid] search failed for {first_name} {last_name}: {e}")
        return []
    finally:
        time.sleep(delay)

    results = []
    for item in data.get("result", []) or []:
        orcid_id = item.get("orcid-identifier", {}).get("path")
        if orcid_id:
            results.append({"orcid": orcid_id})
    return results


def fetch_orcid_record(orcid_id, delay=1.0, contact_email=""):
    """
    Fetch the person + employment + education sections for a given ORCID iD.
    Returns a flat dict of the fields we care about.
    """
    headers = dict(HEADERS)
    if contact_email:
        headers["User-Agent"] = f"scholar-enrichment-research ({contact_email})"

    out = {
        "orcid_id": orcid_id,
        "full_name": None,
        "current_employer": None,
        "current_position": None,
        "current_institution": None,
        "education_background": None,
        "linkedin_url": None,
        "twitter_url": None,
        "website_url": None,
        "researchgate_url": None,
        "headline": None,
        "expertise": None,
        "work_titles": [],
    }

    try:
        r = requests.get(f"{BASE}/{orcid_id}/person", headers=headers, timeout=15)
        r.raise_for_status()
        person = r.json()
    except Exception as e:
        print(f"  [orcid] person fetch failed for {orcid_id}: {e}")
        time.sleep(delay)
        return out
    time.sleep(delay)

    # Name
    name = person.get("name") or {}
    given = (name.get("given-names") or {}).get("value", "")
    family = (name.get("family-name") or {}).get("value", "")
    out["full_name"] = f"{given} {family}".strip()

    # Biography -> headline
    bio = person.get("biography")
    if bio and bio.get("content"):
        out["headline"] = bio["content"][:300]

    # Keywords -> expertise
    keywords = [
        k.get("content") for k in (person.get("keywords", {}) or {}).get("keyword", [])
        if k.get("content")
    ]
    if keywords:
        out["expertise"] = "; ".join(keywords)

    # Researcher URLs -> linkedin / twitter / website / researchgate
    urls = (person.get("researcher-urls", {}) or {}).get("researcher-url", [])
    for u in urls:
        url_name = (u.get("url-name") or "").lower()
        url_value = (u.get("url") or {}).get("value", "")
        if not url_value:
            continue
        low = url_value.lower()
        if "linkedin.com" in low or "linkedin" in url_name:
            out["linkedin_url"] = url_value
        elif "twitter.com" in low or "x.com" in low or "twitter" in url_name:
            out["twitter_url"] = url_value
        elif "researchgate.net" in low or "researchgate" in url_name:
            out["researchgate_url"] = url_value
        elif out["website_url"] is None:
            out["website_url"] = url_value  # first unmatched URL = personal site

    # Employment -> current_employer / current_position / current_institution
    try:
        r = requests.get(f"{BASE}/{orcid_id}/employments", headers=headers, timeout=15)
        r.raise_for_status()
        emp = r.json()
        employments = []
        for group in emp.get("affiliation-group", []):
            for summary in group.get("summaries", []):
                e = summary.get("employment-summary", {})
                employments.append(e)
        # Most recent = no end date, or latest start date
        current = None
        for e in employments:
            if not e.get("end-date"):
                current = e
                break
        if not current and employments:
            current = employments[0]
        if current:
            out["current_employer"] = (current.get("organization", {}) or {}).get("name")
            out["current_position"] = current.get("role-title")
            out["current_institution"] = out["current_employer"]
    except Exception as e:
        print(f"  [orcid] employment fetch failed for {orcid_id}: {e}")
    time.sleep(delay)

    # Education -> education_background
    try:
        r = requests.get(f"{BASE}/{orcid_id}/educations", headers=headers, timeout=15)
        r.raise_for_status()
        edu = r.json()
        edu_entries = []
        for group in edu.get("affiliation-group", []):
            for summary in group.get("summaries", []):
                e = summary.get("education-summary", {})
                org = (e.get("organization", {}) or {}).get("name")
                role = e.get("role-title")
                if org:
                    edu_entries.append(f"{role + ' - ' if role else ''}{org}")
        if edu_entries:
            out["education_background"] = "; ".join(edu_entries)
    except Exception as e:
        print(f"  [orcid] education fetch failed for {orcid_id}: {e}")
    time.sleep(delay)

    # Works (titles only, for thesis-title corroboration)
    try:
        r = requests.get(f"{BASE}/{orcid_id}/works", headers=headers, timeout=15)
        r.raise_for_status()
        works = r.json()
        titles = []
        for group in works.get("group", []):
            for summary in group.get("work-summary", []):
                t = (summary.get("title", {}) or {}).get("title", {}) or {}
                if t.get("value"):
                    titles.append(t["value"])
        out["work_titles"] = titles
    except Exception as e:
        print(f"  [orcid] works fetch failed for {orcid_id}: {e}")
    time.sleep(delay)

    return out
