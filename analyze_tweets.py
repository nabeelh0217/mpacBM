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


def detect_specific_target(text: str) -> tuple[bool, str, str]:
    """
    Returns (flagged, reason, extracted_target).
    Checks for named mosque references first, then location/address markers.
    """
    for pat in _NAME_RE:
        m = pat.search(text)
        if m:
            captured = m.group(1) if m.lastindex else m.group(0)
            return True, "named_mosque", captured.strip()

    for pat in _LOC_RE:
        m = pat.search(text)
        if m:
            captured = m.group(1) if m.lastindex else m.group(0)
            return True, "location_mention", captured.strip()

    return False, "", ""


# ---------------------------------------------------------------------------
# CSV helpers
# ---------------------------------------------------------------------------

TEXT_COLUMN_CANDIDATES = [
    "text", "tweet", "tweet_text", "full_text", "content", "body", "message",
]

def find_text_column(fieldnames: list[str]) -> str | None:
    lower_map = {f.lower().strip(): f for f in fieldnames}
    for candidate in TEXT_COLUMN_CANDIDATES:
        if candidate in lower_map:
            return lower_map[candidate]
    return None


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

        text_col = find_text_column(reader.fieldnames or [])
        if text_col is None:
            print(
                f"Could not auto-detect the tweet text column.\n"
                f"Columns found: {reader.fieldnames}\n"
                f"Please rename your tweet text column to one of: {TEXT_COLUMN_CANDIDATES}"
            )
            sys.exit(1)

        print(f"Using column '{text_col}' as tweet text.")
        base_fields = reader.fieldnames or []

        for row in reader:
            total += 1
            tweet_text = row.get(text_col, "")
            flagged, reason, target = detect_specific_target(tweet_text)
            if flagged:
                row["flagged"]           = True
                row["detection_reason"]  = reason
                row["extracted_target"]  = target
                flagged_rows.append(row)

    print(f"Scanned {total} tweets — {len(flagged_rows)} flagged.")

    out_fields = base_fields + ["flagged", "detection_reason", "extracted_target"]
    with output_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=out_fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(flagged_rows)

    print(f"Results written to: {output_path}")


if __name__ == "__main__":
    main()
