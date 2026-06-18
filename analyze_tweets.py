#!/usr/bin/env python3
"""
Scans a CSV of tweets containing "burn mosque" and flags any tweet that
references a *specific* mosque — by name or by location/address.

Usage:
    python analyze_tweets.py input.csv [output.csv]

If output.csv is omitted, results are written to flagged_tweets.csv.
"""

import csv
import re
import sys
from pathlib import Path

# ---------------------------------------------------------------------------
# Detection patterns
# ---------------------------------------------------------------------------

# Mosque name patterns — matches things like:
#   "Al-Noor Mosque", "Masjid Al-Rahman", "the Finsbury Park mosque",
#   "Dar Al-Hijra mosque", "East London Mosque"
MOSQUE_NAME_PATTERNS = [
    # "X Mosque" or "X Masjid" where X is a proper-noun-looking word/phrase
    r'\b([A-Z][A-Za-z\'\-]+(?:\s+[A-Z][A-Za-z\'\-]+){0,4})\s+[Mm]osque\b',
    # "Masjid X"
    r'\b[Mm]asjid\s+([A-Za-z][A-Za-z\'\-]+(?:\s+[A-Za-z\'\-]+){0,4})\b',
    # "the X mosque" — lowercased name after "the"
    r'\bthe\s+([A-Z][A-Za-z\'\-]+(?:\s+[A-Z][A-Za-z\'\-]+){0,3})\s+mosque\b',
    # Possessive: "X's mosque"
    r'\b([A-Z][A-Za-z\'\-]+(?:\'s)?)\s+mosque\b',
]

# Location / address patterns — matches things like:
#   "123 Main St", "on Finsbury Park Road", "in Christchurch",
#   "mosque in [City]", street-level addresses near "mosque"
LOCATION_PATTERNS = [
    # Street address: digits followed by street name
    r'\b\d+\s+[A-Z][A-Za-z]+(?:\s+[A-Z][A-Za-z]+){0,3}\s+(?:St(?:reet)?|Ave(?:nue)?|Rd|Road|Blvd|Boulevard|Dr(?:ive)?|Ln|Lane|Ct|Court|Way|Pl(?:ace)?|Pkwy|Parkway)\b',
    # "mosque in/at/on [City or Place]"
    r'\b[Mm]osque\s+(?:in|at|on|near)\s+([A-Z][A-Za-z]+(?:\s+[A-Z][A-Za-z]+){0,3})\b',
    # "in/at/near [Place] mosque"
    r'\b(?:in|at|near|outside|around)\s+([A-Z][A-Za-z]+(?:\s+[A-Z][A-Za-z]+){0,3})\s+[Mm]osque\b',
    # Neighbourhood / district names commonly associated with mosque attacks in news
    # e.g. "Finsbury Park", "Christchurch", "Quebec City" — kept generic so it's not exhaustive
    r'\b(?:mosque|masjid)\b.{0,60}?\b([A-Z][A-Za-z]+(?:\s+[A-Z][A-Za-z]+)?)\b',
]

# Compile all patterns
_NAME_RE = [re.compile(p) for p in MOSQUE_NAME_PATTERNS]
_LOC_RE  = [re.compile(p) for p in LOCATION_PATTERNS]


def detect_specific_target(text: str) -> tuple[bool, str, str, str]:
    """
    Returns (flagged, matched_text, explanation, extracted_target).
    matched_text  — the exact substring of the tweet that triggered the flag.
    explanation   — human-readable reason.
    extracted_target — the mosque name or place name pulled out.
    """
    if not isinstance(text, str):
        return False, "", "", ""

    for pat in _NAME_RE:
        m = pat.search(text)
        if m:
            target = (m.group(1) if m.lastindex else m.group(0)).strip()
            return (
                True,
                m.group(0),
                f"Tweet names a specific mosque: \"{target}\"",
                target,
            )

    for pat in _LOC_RE:
        m = pat.search(text)
        if m:
            target = (m.group(1) if m.lastindex else m.group(0)).strip()
            return (
                True,
                m.group(0),
                f"Tweet references a specific location: \"{target}\"",
                target,
            )

    return False, "", "", ""


# ---------------------------------------------------------------------------
# CSV helpers
# ---------------------------------------------------------------------------

TEXT_COLUMN_CANDIDATES = [
    "post text", "text", "tweet", "tweet_text", "full_text", "content", "body", "message",
]

URL_COLUMN_CANDIDATES = [
    "tweet url", "url", "link", "tweet_url", "tweet_link", "permalink", "tweet_permalink",
]

ID_COLUMN_CANDIDATES = [
    "id", "tweet_id", "id_str", "tweetid",
]


def find_column(fieldnames: list[str], candidates: list[str]) -> str | None:
    lower_map = {f.lower().strip(): f for f in fieldnames}
    for candidate in candidates:
        if candidate in lower_map:
            return lower_map[candidate]
    return None


def resolve_tweet_url(row: dict, url_col: str | None, id_col: str | None) -> str:
    if url_col and row.get(url_col):
        return str(row[url_col]).strip()
    if id_col and row.get(id_col):
        return f"https://x.com/i/web/status/{str(row[id_col]).strip()}"
    return ""


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    if len(sys.argv) < 2:
        print("Usage: python analyze_tweets.py input.csv [output.csv]")
        sys.exit(1)

    input_path  = Path(sys.argv[1])
    output_path = Path(sys.argv[2]) if len(sys.argv) > 2 else Path("flagged_tweets.csv")

    if not input_path.exists():
        print(f"Error: file not found: {input_path}")
        sys.exit(1)

    total = 0
    flagged_rows = []

    with input_path.open(newline="", encoding="utf-8-sig") as fh:
        reader = csv.DictReader(fh)

        text_col = find_column(reader.fieldnames or [], TEXT_COLUMN_CANDIDATES)
        if text_col is None:
            print(
                f"Could not auto-detect the tweet text column.\n"
                f"Columns found: {reader.fieldnames}\n"
                f"Please rename your tweet text column to one of: {TEXT_COLUMN_CANDIDATES}"
            )
            sys.exit(1)

        url_col = find_column(reader.fieldnames or [], URL_COLUMN_CANDIDATES)
        id_col  = find_column(reader.fieldnames or [], ID_COLUMN_CANDIDATES)
        print(f"Using column '{text_col}' as tweet text.")
        if url_col:
            print(f"Using column '{url_col}' as tweet URL.")
        elif id_col:
            print(f"No URL column found; will construct URL from '{id_col}'.")
        else:
            print("No URL or ID column found; tweet_url will be empty.")

        base_fields = reader.fieldnames or []

        for row in reader:
            total += 1
            tweet_text = row.get(text_col, "")
            flagged, matched_text, explanation, target = detect_specific_target(tweet_text)
            if flagged:
                row["matched_text"]      = matched_text
                row["explanation"]       = explanation
                row["extracted_target"]  = target
                row["tweet_url"]         = resolve_tweet_url(row, url_col, id_col)
                flagged_rows.append(row)

    print(f"Scanned {total} tweets — {len(flagged_rows)} flagged.")

    out_fields = base_fields + ["matched_text", "explanation", "extracted_target", "tweet_url"]
    with output_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=out_fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(flagged_rows)

    print(f"Results written to: {output_path}")


if __name__ == "__main__":
    main()
