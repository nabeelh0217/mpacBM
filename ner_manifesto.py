#!/usr/bin/env python3
"""
NER analysis of a long manifesto or document.

Usage:
    python ner_manifesto.py input.txt [output_report.txt]

Supports .txt and .pdf input. Produces a human-readable summary report.
"""

import re
import sys
import textwrap
from collections import Counter, defaultdict
from pathlib import Path


# ---------------------------------------------------------------------------
# spaCy entity label descriptions
# ---------------------------------------------------------------------------

LABEL_DESC = {
    "PERSON":    "People (real or fictional)",
    "NORP":      "Nationalities, religious/political groups",
    "FAC":       "Facilities (buildings, airports, highways)",
    "ORG":       "Organizations, companies, institutions",
    "GPE":       "Geo-political entities (countries, cities, states)",
    "LOC":       "Non-GPE locations (mountains, rivers)",
    "PRODUCT":   "Products, objects, vehicles, foods",
    "EVENT":     "Named events (wars, elections, disasters)",
    "WORK_OF_ART": "Titles of creative works (books, films, songs)",
    "LAW":       "Named laws or legal documents",
    "LANGUAGE":  "Named languages",
    "DATE":      "Absolute or relative dates/periods",
    "TIME":      "Times smaller than a day",
    "PERCENT":   "Percentages",
    "MONEY":     "Monetary values",
    "QUANTITY":  "Measurements (weight, distance, etc.)",
    "ORDINAL":   "Ordinal numbers ('first', 'second')",
    "CARDINAL":  "Numerals not under another type",
}

# Priority order for report display
LABEL_ORDER = [
    "PERSON", "ORG", "GPE", "NORP", "LOC", "FAC", "EVENT",
    "LAW", "WORK_OF_ART", "LANGUAGE", "PRODUCT",
    "DATE", "TIME", "MONEY", "PERCENT", "QUANTITY", "CARDINAL", "ORDINAL",
]


# ---------------------------------------------------------------------------
# Text loading
# ---------------------------------------------------------------------------

def load_text(path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        try:
            import pdfplumber
        except ImportError:
            sys.exit(
                "pdfplumber is required for PDF input. "
                "Install it with: pip install pdfplumber"
            )
        pages = []
        with pdfplumber.open(path) as pdf:
            for page in pdf.pages:
                t = page.extract_text()
                if t:
                    pages.append(t)
        return "\n".join(pages)
    else:
        return path.read_text(encoding="utf-8", errors="replace")


# ---------------------------------------------------------------------------
# NER
# ---------------------------------------------------------------------------

def run_ner(text: str):
    """Run spaCy NER and return (entity_list, doc_stats)."""
    import spacy

    print("Loading spaCy model en_core_web_lg …", flush=True)
    nlp = spacy.load("en_core_web_lg")

    # spaCy has a max_length guard; process in chunks if needed
    CHUNK = 900_000
    entities = []  # list of dicts: {label, text, sent_context}

    for start in range(0, len(text), CHUNK):
        chunk = text[start : start + CHUNK]
        if len(text) > CHUNK:
            print(
                f"  Processing chunk {start // CHUNK + 1}/"
                f"{(len(text) - 1) // CHUNK + 1} …",
                flush=True,
            )
        doc = nlp(chunk)
        for ent in doc.ents:
            clean = ent.text.strip().replace("\n", " ")
            clean = re.sub(r"\s{2,}", " ", clean)
            if not clean:
                continue
            # grab the sentence as context
            sent = ent.sent.text.strip().replace("\n", " ")
            sent = re.sub(r"\s{2,}", " ", sent)
            entities.append({
                "label":   ent.label_,
                "text":    clean,
                "context": sent,
            })

    word_count = len(text.split())
    char_count = len(text)
    return entities, {"word_count": word_count, "char_count": char_count}


# ---------------------------------------------------------------------------
# Report builder
# ---------------------------------------------------------------------------

def build_report(entities: list[dict], doc_stats: dict, source_name: str) -> str:
    lines = []

    def hr(char="=", width=72):
        lines.append(char * width)

    def section(title):
        lines.append("")
        hr()
        lines.append(f"  {title}")
        hr()

    # ── Header ──
    hr("=")
    lines.append(f"  NER ANALYSIS REPORT")
    lines.append(f"  Source : {source_name}")
    hr("=")
    lines.append(
        f"\n  Document size : {doc_stats['word_count']:,} words  |  "
        f"{doc_stats['char_count']:,} characters"
    )
    lines.append(f"  Total entity mentions : {len(entities):,}")

    # ── Type summary table ──
    section("ENTITY TYPE OVERVIEW")
    by_label = defaultdict(list)
    for e in entities:
        by_label[e["label"]].append(e["text"])

    col_w = max((len(LABEL_DESC.get(l, l)) for l in by_label), default=30) + 2
    header = f"  {'Type':<12} {'Description':<{col_w}} {'Mentions':>9}  {'Unique':>7}"
    lines.append(header)
    lines.append("  " + "-" * (len(header) - 2))

    ordered = [l for l in LABEL_ORDER if l in by_label]
    ordered += [l for l in by_label if l not in ordered]

    for label in ordered:
        texts = by_label[label]
        desc  = LABEL_DESC.get(label, "")
        lines.append(
            f"  {label:<12} {desc:<{col_w}} {len(texts):>9,}  {len(set(texts)):>7,}"
        )
    lines.append("")

    # ── Per-type detail ──
    section("ENTITY DETAILS  (top entities per type, with example context)")

    for label in ordered:
        texts = by_label[label]
        desc  = LABEL_DESC.get(label, "")
        counter = Counter(texts)
        top = counter.most_common(20)

        lines.append(f"\n  [{label}]  {desc}")
        lines.append(f"  {len(texts):,} mentions  |  {len(counter):,} unique")
        lines.append("  " + "─" * 68)

        # build a context map: entity text → first example sentence
        context_map: dict[str, str] = {}
        for e in entities:
            if e["label"] == label and e["text"] not in context_map:
                context_map[e["text"]] = e["context"]

        for rank, (ent_text, count) in enumerate(top, 1):
            ctx = context_map.get(ent_text, "")
            # truncate context to 120 chars
            if len(ctx) > 120:
                ctx = ctx[:117] + "…"
            lines.append(f"  {rank:>3}. {ent_text!r:<45}  x{count}")
            if ctx:
                wrapped = textwrap.fill(
                    ctx, width=68,
                    initial_indent="       Context: ",
                    subsequent_indent="                "
                )
                lines.append(wrapped)

    # ── Co-mention summary: top PERSON × ORG ──
    persons = [e["text"] for e in entities if e["label"] == "PERSON"]
    orgs    = [e["text"] for e in entities if e["label"] == "ORG"]
    gpes    = [e["text"] for e in entities if e["label"] == "GPE"]
    norps   = [e["text"] for e in entities if e["label"] == "NORP"]

    if persons or orgs or gpes or norps:
        section("FREQUENCY SUMMARY  (top 30 across key categories)")
        for label, items in [
            ("PERSON", persons), ("ORG", orgs),
            ("GPE", gpes), ("NORP", norps),
        ]:
            if not items:
                continue
            lines.append(f"\n  Top {label}:")
            for ent_text, count in Counter(items).most_common(30):
                bar = "█" * min(count, 40)
                lines.append(f"    {ent_text:<40} {count:>5}  {bar}")

    # ── Footer ──
    lines.append("")
    hr()
    lines.append("  End of report")
    hr()
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    if len(sys.argv) < 2:
        print("Usage: python ner_manifesto.py input.txt [output_report.txt]")
        sys.exit(1)

    input_path  = Path(sys.argv[1])
    output_path = Path(sys.argv[2]) if len(sys.argv) > 2 else \
                  input_path.with_name(input_path.stem + "_ner_report.txt")

    if not input_path.exists():
        print(f"Error: file not found: {input_path}")
        sys.exit(1)

    print(f"Loading text from: {input_path}", flush=True)
    text = load_text(input_path)
    print(
        f"Loaded {len(text.split()):,} words / {len(text):,} characters.",
        flush=True,
    )

    entities, doc_stats = run_ner(text)
    print(f"Extracted {len(entities):,} entity mentions.", flush=True)

    report = build_report(entities, doc_stats, source_name=str(input_path))

    output_path.write_text(report, encoding="utf-8")
    print(f"\nReport written to: {output_path}")
    print(report[:2000])  # preview first 2000 chars in terminal


if __name__ == "__main__":
    main()
