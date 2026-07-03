"""
Shared helpers: name cleaning, fuzzy matching, confidence scoring.
"""
import re
import unicodedata
from rapidfuzz import fuzz


def normalize_text(s):
    """Lowercase, strip accents/punctuation, collapse whitespace."""
    if s is None or (isinstance(s, float)):
        return ""
    s = str(s)
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode("ascii")
    s = re.sub(r"[^a-zA-Z0-9\s]", " ", s)
    s = re.sub(r"\s+", " ", s).strip().lower()
    return s


def name_similarity(record_first, record_last, candidate_full_name):
    """
    Compare our First/Last name fields against a candidate's full display name
    (as returned by ORCID / OpenAlex, which vary in format).
    Returns 0-100.
    """
    a = normalize_text(f"{record_first} {record_last}")
    b = normalize_text(candidate_full_name)
    if not a or not b:
        return 0
    # token_sort_ratio handles "Last, First" vs "First Last" ordering differences
    return fuzz.token_sort_ratio(a, b)


def institution_similarity(record_institution, candidate_institution):
    a = normalize_text(record_institution)
    b = normalize_text(candidate_institution)
    if not a or not b:
        return 0
    return fuzz.token_set_ratio(a, b)


def thesis_keyword_overlap(thesis_title, work_titles):
    """
    work_titles: list of publication/thesis titles pulled from ORCID/OpenAlex.
    Returns best fuzzy match score (0-100) between the known thesis title
    and any of the candidate's listed works. Useful because grad theses
    often get published as journal articles with an overlapping title.
    """
    if not thesis_title or not work_titles:
        return 0
    a = normalize_text(thesis_title)
    best = 0
    for t in work_titles:
        b = normalize_text(t)
        if not b:
            continue
        score = fuzz.token_set_ratio(a, b)
        best = max(best, score)
    return best


def compute_confidence(name_score, inst_score, thesis_score, has_thesis_data):
    """
    Weighted confidence score, 0.0-1.0.
    Name match is mandatory-ish (heavily weighted). Institution and thesis
    are corroborating signals. If we have no thesis data to compare (many
    records lack it), we reweight onto name+institution only.
    """
    name_w = 0.55
    inst_w = 0.30
    thesis_w = 0.15

    if not has_thesis_data:
        # redistribute thesis weight onto name+institution
        name_w += thesis_w * 0.6
        inst_w += thesis_w * 0.4
        thesis_w = 0

    score = (
        (name_score / 100) * name_w
        + (inst_score / 100) * inst_w
        + (thesis_score / 100) * thesis_w
    )
    return round(score, 3)


def confidence_label(score, high, medium):
    if score >= high:
        return "high"
    elif score >= medium:
        return "review"
    else:
        return "reject"
