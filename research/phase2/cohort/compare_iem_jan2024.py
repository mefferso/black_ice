"""Compare two hash-pinned responses for the frozen January 2024 development export.

This is a source-reproducibility diagnostic, not a new cohort or a way to
bypass the original strict hash gate. No temperature or condition values are
printed; any differing CSV fields are counted, not disclosed.
"""
import argparse
import csv
import hashlib
import json
from collections import Counter
from pathlib import Path

from summarize_iem_cohort import SOURCES, summarize


def sha256(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def read_export(path: Path, expected_sha: str):
    raw = path.read_bytes()
    digest = sha256(raw)
    if digest != expected_sha:
        raise ValueError(f"SHA-256 mismatch: {path}: {digest}")
    reader = csv.DictReader(raw.decode("utf-8-sig").splitlines())
    rows = list(reader)
    keys = [(row["station"], row["obtime"]) for row in rows]
    if len(keys) != len(set(keys)):
        raise ValueError(f"duplicate station/observation time: {path}")
    if any(None in row or any(value is None for value in row.values()) for row in rows):
        raise ValueError(f"malformed CSV row: {path}")
    lines = raw.splitlines(keepends=True)
    return raw, list(reader.fieldnames or []), keys, dict(zip(keys, rows)), lines


def compare(original: Path, alternate: Path, alternate_sha: str) -> dict:
    source = SOURCES[0]
    a_raw, a_fields, a_keys, a_rows, a_lines = read_export(original, source["sha256"])
    b_raw, b_fields, b_keys, b_rows, b_lines = read_export(alternate, alternate_sha)
    same_fields = a_fields == b_fields
    differences = Counter(
        field for key in a_rows.keys() & b_rows.keys()
        for field in a_fields if field in b_fields
        and a_rows[key][field] != b_rows[key][field]
    )
    original_summary = summarize(original, source)
    alternate_summary = summarize(alternate, {**source, "sha256": alternate_sha})
    original_summary.pop("sha256")
    alternate_summary.pop("sha256")
    return {
        "url": source["url"],
        "original_sha256": sha256(a_raw),
        "alternate_sha256": sha256(b_raw),
        "original_bytes": len(a_raw),
        "alternate_bytes": len(b_raw),
        "original_rows": len(a_rows),
        "alternate_rows": len(b_rows),
        "csv_field_names_identical": same_fields,
        "common_station_times": len(a_rows.keys() & b_rows.keys()),
        "original_only_station_times": len(a_rows.keys() - b_rows.keys()),
        "alternate_only_station_times": len(b_rows.keys() - a_rows.keys()),
        "station_time_order_identical": a_keys == b_keys,
        "different_order_positions": sum(a != b for a, b in zip(a_keys, b_keys))
            if len(a_keys) == len(b_keys) else None,
        "changed_common_row_field_counts": dict(sorted(differences.items())),
        "header_bytes_identical": a_lines[0] == b_lines[0],
        "data_line_byte_multiset_identical": Counter(a_lines[1:]) == Counter(b_lines[1:]),
        "original_sorted_line_sha256": sha256(a_lines[0] + b"".join(sorted(a_lines[1:]))),
        "alternate_sorted_line_sha256": sha256(b_lines[0] + b"".join(sorted(b_lines[1:]))),
        "descriptive_summary_equal_excluding_raw_hash": original_summary == alternate_summary,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("original", type=Path, help="exact original January 2024 export")
    parser.add_argument("alternate", type=Path, help="alternate response to the same frozen URL")
    parser.add_argument("--alternate-sha256", required=True, help="recorded raw SHA-256 of the alternate")
    args = parser.parse_args()
    print(json.dumps(compare(args.original, args.alternate, args.alternate_sha256), indent=2))


if __name__ == "__main__":
    main()
