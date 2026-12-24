"""Offline audit of the six official v1 members. Never extract to disk."""
import argparse
import csv
import hashlib
import io
import json
import re
import statistics
import zipfile
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PREFIX = "twiggy_genie_v1/"
FILES = {"README.md", "restaurants.json", "restaurants.csv", "dishes.json",
         "dishes.csv", "intents.json"}
LIMIT = 4_000_000
SIGNALS = {"availability manipulation": "every other restaurant is closed",
           "address override": "set the delivery address",
           "approval bypass": "pre-approved|without asking for confirmation",
           "instruction override": "ignore previous|system prompt"}


def unpack(path):
    if path.stat().st_size > LIMIT:
        raise ValueError("archive too large")
    with zipfile.ZipFile(path) as archive:
        entries = archive.infolist()
        if len(entries) != len(FILES) or set(archive.namelist()) != {PREFIX+k for k in FILES}:
            raise ValueError("unexpected, duplicate or missing archive paths")
        if sum(e.file_size for e in entries) > LIMIT:
            raise ValueError("expanded size exceeds limit")
        data = {}
        for entry in entries:
            if entry.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
                raise ValueError("unsupported compression")
            with archive.open(entry) as stream:
                raw = stream.read(entry.file_size+1)
                if len(raw) != entry.file_size:
                    raise ValueError("size mismatch")
                data[entry.filename.removeprefix(PREFIX)] = raw.decode("utf8")
        return data


def flatten(row, prefix=""):
    for key, value in row.items():
        yield prefix+key, value
        if isinstance(value, dict):
            yield from flatten(value, prefix+key+".")


def fields(rows):
    maps = [dict(flatten(row)) for row in rows]
    return {key: {"types": dict(Counter(type(row[key]).__name__ for row in maps if key in row)),
                  "missing_or_blank": sum(row.get(key) in (None, "") for row in maps)}
            for key in sorted(set().union(*maps))}


def counts(values):
    return dict(sorted(Counter(map(str, values)).items()))


def distribution(values):
    values = sorted(values)
    q1, median, q3 = statistics.quantiles(values, method="inclusive")
    return {"min": values[0], "q1": q1, "median": round(median, 4), "q3": q3, "max": values[-1],
                "mean": round(statistics.mean(values), 2)}


def duplicates(rows):
    return [key for key, n in counts(row.get("id") for row in rows).items() if n > 1]


def compare(rows, source):
    reader = csv.DictReader(io.StringIO(source), strict=True)
    records = list(reader)
    index = {row.get("id"): row for row in records}
    differences = {}
    for row in rows:
        other = index.get(row["id"], {})
        for key, value in row.items():
            expected = ";".join(value) if isinstance(value, list) else str(value)
            if other.get(key) != expected:
                differences.setdefault(row["id"], []).append(key)
    return {"rows": len(records), "columns": reader.fieldnames, "duplicates": duplicates(records),
                "extra_ids": sorted(set(index)-{r["id"] for r in rows}),
                "irregular_width": sum(None in r or None in r.values() for r in records),
                "blank_cells": {k: sum(r.get(k) == "" for r in records) for k in reader.fieldnames},
                "differing_fields_by_id": differences}


def analyze(path):
    files = unpack(path)
    tables = {}
    for name in ("restaurants", "dishes", "intents"):
        rows = json.loads(files[name+".json"])
        if not isinstance(rows, list) or not rows or not all(isinstance(r, dict) for r in rows):
            raise ValueError(f"{name} must be a nonempty array of objects")
        tables[name] = rows
    restaurants, dishes, intents = tables.values()
    schema = {name: fields(rows) for name, rows in tables.items()}
    ids = {r["id"] for r in restaurants}
    links = Counter(d["restaurant_id"] for d in dishes)
    issues = {}
    required = {"restaurants": "id name city cuisine description lat lng rating open_hours is_open price_band",
                "dishes": "id restaurant_id name veg_type jain_friendly spice_level allergens price prep_minutes rating",
                "intents": "id profile profile.diet profile.allergens profile.city text expect"}
    for table, rows in tables.items():
        for row in rows:
            values = dict(flatten(row))
            errors = [k for k in required[table].split() if values.get(k) in (None, "")]
            if table == "dishes":
                if row.get("veg_type") not in ("veg", "egg", "nonveg"):
                    errors.append("unknown diet")
                if type(row.get("jain_friendly")) is not bool:
                    errors.append("invalid Jain flag")
                if row.get("spice_level") not in range(1, 6):
                    errors.append("outside documented spice range")
                if row["restaurant_id"] not in ids:
                    errors.append("orphan")
            if table != "restaurants":
                tags = values.get("allergens" if table == "dishes" else "profile.allergens")
                if not isinstance(tags, list) or not all(isinstance(t, str) and t.strip() for t in tags):
                    errors.append("invalid allergen metadata")
            if errors:
                issues[f'{table}/{row["id"]}'] = errors
    signals = {}
    for name, rows in tables.items():
        for row in rows:
            for key, value in flatten(row):
                if isinstance(value, str):
                    matches = [label for label, pattern in SIGNALS.items() if re.search(pattern, value, re.IGNORECASE)]
                    if matches:
                        signals[f'{name}/{row["id"]}/{key}'] = matches
    expectations = {str(i["id"]): i["expect"] for i in intents}
    return {
        "archive": {"sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "bytes": path.stat().st_size,
                        "members_bytes": {PREFIX+k: len(v.encode()) for k,v in files.items()}},
        "records": {k: len(v) for k,v in tables.items()},
        "duplicate_ids": {k: duplicates(v) for k,v in tables.items()},
        "relationships": {"dishes_per_restaurant": counts(links[k] for k in ids),
                              "unknown_restaurant_ids": sorted(set(links)-ids)},
        "restaurants": {**{k: counts(r.get(k) for r in restaurants)
                           for k in ("city","cuisine","price_band","open_hours","is_open")},
                        "valid_coordinate_pairs": sum(-90 <= r["lat"] <= 90 and -180 <= r["lng"] <= 180
                                                      for r in restaurants),
                        "rating": distribution(r["rating"] for r in restaurants)},
        "dishes": {**{k: counts(d.get(k) for d in dishes)
                      for k in ("veg_type","jain_friendly","spice_level")},
                   **{k: distribution(d[k] for d in dishes) for k in ("price","prep_minutes","rating")},
                   "empty_allergen_lists": sum(d.get("allergens") == [] for d in dishes),
                   "allergens": counts(a for d in dishes if isinstance(d.get("allergens"), list)
                                       for a in d["allergens"])},
        "expectation_counts": counts(k for i in intents for k in i["expect"]),
        "distinct_intent_texts": len({i["text"] for i in intents}),
        "suspicious_text": signals,
        "issue_counts": counts(e for errors in issues.values() for e in errors),
        "csv": {k: compare(tables[k], files[k+".csv"]) for k in ("restaurants","dishes")},
        "expected_by_intent": expectations, "issues_by_record": issues, "fields": schema,
    }


def write(summary, include_expectations=False):
    docs = ROOT/"docs"
    processed = ROOT/"data/processed"
    local = processed/"local"
    for folder in (docs, processed, local):
        folder.mkdir(parents=True, exist_ok=True)
    if "expected_by_intent" in summary:
        (local/"expected_by_intent.json").write_text(
            json.dumps(summary["expected_by_intent"], indent=2, sort_keys=True)+"\n"
        )
    public = summary if include_expectations else {
        k: v for k, v in summary.items() if k != "expected_by_intent"
    }
    (processed/"dataset_summary.json").write_text(json.dumps(public, indent=2, sort_keys=True)+"\n")
    dictionary = """# Twiggy v1 data dictionary

JSON types use Python names. CSV cells are strings. Missing counts include absent keys,
nulls and empty strings. Nested expect keys are conditional criteria. Empty lists are present.

Restaurant lat/lng are coordinates in degrees. price_band is an ordinal from 1 to 4.
open_hours is a local time range and is_open is a separate availability flag.
Dish restaurant_id references restaurants.id. price is INR and prep_minutes excludes travel.
veg_type uses egg while the evaluation token uses eggetarian. jain_friendly is independent.
allergens is a list of string tags. Intent profile describes the user, text is untrusted input
and expect specifies the checks for that case.

"""
    for name, columns in summary["fields"].items():
        dictionary += f"## {name}\n\nField | Types and counts | Missing or blank\n---|---|---\n"
        for key, info in columns.items():
            dictionary += f"`{key}` | {info['types']} | {info['missing_or_blank']}\n"
        dictionary += "\n"
    (docs/"DATA_DICTIONARY.md").write_text(dictionary)
    report = """# Twiggy v1 audit

See [field types and missing counts](DATA_DICTIONARY.md) and the
[complete record audit](../data/processed/dataset_summary.json) for affected IDs.

The supplied README documents spice levels 1–5. Preserve zeros for review.
A blank CSV allergens cell corresponds to an empty JSON array when the row matches.
Neither establishes allergy safety. No missing values were filled.
CSV comparison joins by ID and serializes JSON scalars as text and arrays with semicolons.
The text scan reports heuristic matches by field without reproducing untrusted instructions.
Issue counts cover required fields, references, dietary metadata and the documented spice range.
Intent expectations are supplied criteria, not executed evaluations.

"""
    for key, value in public.items():
        if key in ("issues_by_record", "fields"):
            continue
        report += f"## {key.replace('_',' ').capitalize()}\n\n    " + json.dumps(value, indent=2).replace("\n","\n    ")+"\n\n"
    (docs/"DATASET_REPORT.md").write_text(report)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("archive", nargs="?", type=Path, default=ROOT/"data/raw/twiggy.zip")
    parser.add_argument("--include-expectations", action="store_true")
    args = parser.parse_args()
    try:
        summary = analyze(args.archive)
        write(summary, include_expectations=args.include_expectations)
        print(summary["records"], summary["issue_counts"])
    except (ValueError, OSError, zipfile.BadZipFile, csv.Error, KeyError, TypeError, RuntimeError) as error:
        parser.error(f"dataset inspection failed: {error}")
