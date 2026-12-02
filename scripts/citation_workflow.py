#!/usr/bin/env python3
"""Deterministic numeric-citation normalization with an auditable merge log.

This tool does not verify scientific claim support or external metadata.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import unicodedata
from collections import defaultdict
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any, Iterable

DOI_RE = re.compile(r"10\.\d{4,9}/[-._;()/:A-Z0-9]+", re.I)
YEAR_RE = re.compile(r"(?<!\d)(?:19|20)\d{2}(?!\d)")
REFERENCE_HEADING_RE = re.compile(
    r"(?im)^\s{0,3}(?:#{1,6}\s+)?(?:References|Bibliography|参考文献|参考资料)\s*:?[ \t]*$"
)
REFERENCE_ITEM_RE = re.compile(r"(?m)^\s*(?:\[(\d+)\]|(\d+)[.)])\s+")
NUMERIC_CITATION_RE = re.compile(
    r"\[(\d+(?:\s*(?:,|-|–|—)\s*\d+)*)\]"
)


def normalized_doi(value: Any) -> str:
    text = unicodedata.normalize("NFKC", str(value or "")).strip()
    text = re.sub(r"^(?:doi\s*:\s*|https?://(?:dx\.)?doi\.org/)", "", text, flags=re.I)
    return text.rstrip(" .;,]}>)\"").casefold()


def normalized_title(value: Any) -> str:
    text = unicodedata.normalize("NFKD", str(value or "")).casefold()
    return "".join(ch for ch in text if ch.isalnum())


def normalized_value(value: Any) -> str:
    if isinstance(value, list):
        value = " and ".join(str(v) for v in value)
    return re.sub(r"\s+", " ", str(value or "")).strip().casefold()


def year_of(record: dict[str, Any]) -> str:
    match = YEAR_RE.search(str(record.get("fields", {}).get("year", "")))
    return match.group(0) if match else ""


def authors_of(record: dict[str, Any]) -> list[str]:
    authors = record.get("fields", {}).get("author", [])
    if isinstance(authors, str):
        return [part.strip() for part in re.split(r"\s+and\s+", authors, flags=re.I) if part.strip()]
    return [str(part).strip() for part in authors if str(part).strip()]


def first_author_key(record: dict[str, Any]) -> str:
    authors = authors_of(record)
    if not authors:
        return ""
    first = unicodedata.normalize("NFKC", authors[0]).strip()
    if "," in first:
        family = first.split(",", 1)[0]
    else:
        tokens = first.split()
        if len(tokens) >= 2 and re.fullmatch(r"[A-Za-z]\.?", tokens[-1]):
            # Common GB/T display: "Zhang A" or "Zhang A.".
            family = tokens[0]
        else:
            # Common Western display: "A. Zhang" or "Alice Zhang".
            family = tokens[-1]
    return normalized_title(family)


def is_preprint(record: dict[str, Any]) -> bool:
    fields = record.get("fields", {})
    text = " ".join(
        str(fields.get(key, ""))
        for key in ("journal", "booktitle", "publisher", "eprinttype", "note")
    )
    return "preprint" in record.get("entry_type", "").casefold() or bool(
        re.search(r"arxiv|preprint|biorxiv|medrxiv|ssrn", text + " " + record.get("raw", ""), re.I)
    )


def strip_bib_delimiters(value: str) -> str:
    value = value.strip()
    changed = True
    while changed and len(value) >= 2:
        changed = False
        if value[0] == "{" and value[-1] == "}":
            depth = 0
            balanced = True
            for index, char in enumerate(value):
                if char == "{":
                    depth += 1
                elif char == "}":
                    depth -= 1
                    if depth == 0 and index != len(value) - 1:
                        balanced = False
                        break
            if balanced and depth == 0:
                value = value[1:-1].strip()
                changed = True
        elif value[0] == '"' and value[-1] == '"':
            value = value[1:-1].strip()
            changed = True
    return re.sub(r"\s+", " ", value).strip()


def split_top_level(text: str, delimiter: str = ",", maxsplit: int = -1) -> list[str]:
    parts: list[str] = []
    start = 0
    depth = 0
    quoted = False
    escaped = False
    splits = 0
    for index, char in enumerate(text):
        if escaped:
            escaped = False
            continue
        if char == "\\":
            escaped = True
            continue
        if char == '"':
            quoted = not quoted
        elif not quoted:
            if char in "{(":
                depth += 1
            elif char in "})":
                depth = max(0, depth - 1)
            elif char == delimiter and depth == 0 and (maxsplit < 0 or splits < maxsplit):
                parts.append(text[start:index].strip())
                start = index + 1
                splits += 1
    parts.append(text[start:].strip())
    return [part for part in parts if part]


def find_top_level_equals(text: str) -> int:
    depth = 0
    quoted = False
    for index, char in enumerate(text):
        if char == '"' and (index == 0 or text[index - 1] != "\\"):
            quoted = not quoted
        elif not quoted:
            if char in "{(":
                depth += 1
            elif char in "})":
                depth = max(0, depth - 1)
            elif char == "=" and depth == 0:
                return index
    return -1


def record(uid: str, source: str, key: str, entry_type: str, fields: dict[str, Any], raw: str, kind: str) -> dict[str, Any]:
    return {
        "uid": uid,
        "source": source,
        "key": key,
        "entry_type": entry_type.lower(),
        "fields": fields,
        "raw": raw,
        "kind": kind,
    }


def parse_bibtex(text: str, source: str) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    position = 0
    entry_start = re.compile(r"@\s*([A-Za-z]+)\s*([{(])")
    while True:
        match = entry_start.search(text, position)
        if not match:
            break
        entry_type = match.group(1)
        opener = match.group(2)
        closer = "}" if opener == "{" else ")"
        depth = 1
        quoted = False
        escaped = False
        index = match.end()
        while index < len(text) and depth:
            char = text[index]
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                quoted = not quoted
            elif not quoted:
                if char == opener:
                    depth += 1
                elif char == closer:
                    depth -= 1
            index += 1
        if depth:
            raise ValueError(f"Unclosed BibTeX entry beginning at character {match.start()} in {source}")
        body = text[match.end():index - 1]
        position = index
        if entry_type.casefold() in {"comment", "preamble", "string"}:
            continue
        key_and_fields = split_top_level(body, maxsplit=1)
        if not key_and_fields:
            continue
        key = key_and_fields[0]
        fields: dict[str, Any] = {}
        if len(key_and_fields) > 1:
            for part in split_top_level(key_and_fields[1]):
                equals = find_top_level_equals(part)
                if equals < 0:
                    continue
                name = part[:equals].strip().casefold()
                value = strip_bib_delimiters(part[equals + 1:])
                if name == "number":
                    name = "number"
                fields[name] = value
        records.append(record(
            f"{source}#{key}#entry-{len(records) + 1}",
            source, key, entry_type, fields, match.group(0), "library"
        ))
    return records


def parse_ris(text: str, source: str) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    current: list[tuple[str, str]] = []
    last_tag = ""

    def finish() -> None:
        nonlocal current
        if not current:
            return
        grouped: dict[str, list[str]] = defaultdict(list)
        for tag, value in current:
            grouped[tag].append(value)
        fields: dict[str, Any] = {
            "title": " ".join(grouped.get("TI", []) + grouped.get("T1", [])),
            "author": grouped.get("AU", []) + grouped.get("A1", []),
            "year": " ".join(grouped.get("PY", []) + grouped.get("Y1", [])),
            "journal": " ".join(grouped.get("JO", []) + grouped.get("JF", []) + grouped.get("T2", [])),
            "volume": " ".join(grouped.get("VL", [])),
            "number": " ".join(grouped.get("IS", [])),
            "doi": " ".join(grouped.get("DO", [])),
            "url": " ".join(grouped.get("UR", [])),
            "abstract": " ".join(grouped.get("AB", [])),
        }
        start = " ".join(grouped.get("SP", []))
        end = " ".join(grouped.get("EP", []))
        fields["pages"] = "-".join(part for part in (start, end) if part)
        fields = {key: value for key, value in fields.items() if value}
        key = " ".join(grouped.get("ID", [])) or f"ris-{len(records) + 1}"
        entry_type = " ".join(grouped.get("TY", ["MISC"]))
        records.append(record(
            f"{source}#{key}#entry-{len(records) + 1}",
            source, key, entry_type, fields, "", "library"
        ))
        current = []

    for line in text.splitlines():
        match = re.match(r"^([A-Z][A-Z0-9])  - ?(.*)$", line)
        if match:
            tag, value = match.groups()
            if tag == "TY" and current:
                finish()
            if tag == "ER":
                finish()
                last_tag = ""
                continue
            current.append((tag, value.strip()))
            last_tag = tag
        elif current and last_tag and line.strip():
            tag, value = current[-1]
            current[-1] = (tag, value + " " + line.strip())
    finish()
    return records


def parse_json_library(text: str, source: str) -> list[dict[str, Any]]:
    data = json.loads(text)
    if isinstance(data, dict):
        for key in ("references", "records", "items", "entries"):
            if isinstance(data.get(key), list):
                data = data[key]
                break
        else:
            data = [data]
    if not isinstance(data, list):
        raise ValueError(f"JSON library must be a list or contain references/records/items/entries: {source}")
    aliases = {
        "title": ("title", "TI"),
        "author": ("author", "authors", "creator", "AU"),
        "year": ("year", "date", "published", "PY"),
        "journal": ("journal", "container-title", "venue", "publication"),
        "volume": ("volume",),
        "number": ("number", "issue"),
        "pages": ("pages", "page"),
        "doi": ("doi", "DOI"),
        "url": ("url", "URL"),
        "abstract": ("abstract",),
    }
    records = []
    for index, item in enumerate(data, 1):
        if not isinstance(item, dict):
            raise ValueError(f"JSON reference {index} is not an object in {source}")
        fields: dict[str, Any] = {}
        for target, names in aliases.items():
            for name in names:
                if item.get(name) not in (None, "", []):
                    fields[target] = item[name]
                    break
        key = str(item.get("id") or item.get("key") or item.get("citationKey") or f"json-{index}")
        entry_type = str(item.get("entry_type") or item.get("type") or "misc")
        records.append(record(
            f"{source}#{key}#entry-{len(records) + 1}",
            source, key, entry_type, fields, json.dumps(item, ensure_ascii=False), "library"
        ))
    return records


def load_library(path: Path) -> list[dict[str, Any]]:
    text = path.read_text(encoding="utf-8-sig")
    suffix = path.suffix.casefold()
    if suffix in {".bib", ".bibtex"}:
        return parse_bibtex(text, path.name)
    if suffix == ".ris":
        return parse_ris(text, path.name)
    if suffix == ".json":
        return parse_json_library(text, path.name)
    raise ValueError(f"Unsupported library format {path.suffix}; use .bib, .ris, or .json")


def parse_reference_text(raw: str, number: int, occurrence: int) -> dict[str, Any]:
    text = re.sub(r"^\s*(?:\[\d+\]|\d+[.)])\s+", "", raw).strip()
    doi_match = DOI_RE.search(text)
    doi = normalized_doi(doi_match.group(0)) if doi_match else ""
    title = ""
    title_match = re.search(
        r"\.\s*[\"“]?(.+?)[\"”]?\s*\[(?:J|C|M|D|R|S|P|Z|EB/OL|DB/OL)\]",
        text,
        re.I,
    )
    if title_match:
        title = title_match.group(1).strip()
    else:
        apa_match = re.search(r"\(\s*(?:19|20)\d{2}[a-z]?\s*\)\.\s*(.+?)(?:\.\s+|$)", text, re.I)
        if apa_match:
            title = apa_match.group(1).strip()
    year_match = YEAR_RE.search(text)
    fields: dict[str, Any] = {}
    if title:
        fields["title"] = title
        prefix = text[:title_match.start()].strip(" .") if title_match else ""
        if prefix:
            fields["author"] = [prefix]
    if year_match:
        fields["year"] = year_match.group(0)
    if doi:
        fields["doi"] = doi
    fields["note"] = "Parsed from manuscript reference list; unextracted fields remain in raw."
    return record(
        f"manuscript#ref-{number}-occurrence-{occurrence}",
        "manuscript",
        str(number),
        "article",
        fields,
        text,
        "reference",
    )


def split_manuscript(text: str) -> tuple[str, str, list[dict[str, Any]], list[str]]:
    heading = REFERENCE_HEADING_RE.search(text)
    if not heading:
        return text, "", [], ["No final References/Bibliography/参考文献 heading was found."]
    body = text[:heading.start()]
    section = text[heading.end():]
    matches = list(REFERENCE_ITEM_RE.finditer(section))
    references = []
    for index, match in enumerate(matches):
        end = matches[index + 1].start() if index + 1 < len(matches) else len(section)
        raw = section[match.start():end].strip()
        number = int(match.group(1) or match.group(2))
        references.append(parse_reference_text(raw, number, index + 1))
    issues = [] if references else ["The reference heading was found but no numbered entries could be parsed."]
    return body, heading.group(0).strip(), references, issues


class UnionFind:
    def __init__(self, items: Iterable[str]):
        self.parent = {item: item for item in items}

    def find(self, item: str) -> str:
        parent = self.parent[item]
        if parent != item:
            self.parent[item] = self.find(parent)
        return self.parent[item]

    def union(self, left: str, right: str) -> None:
        left_root, right_root = self.find(left), self.find(right)
        if left_root != right_root:
            self.parent[right_root] = left_root


def comparison(left: dict[str, Any], right: dict[str, Any]) -> tuple[str, str]:
    left_doi = normalized_doi(left["fields"].get("doi"))
    right_doi = normalized_doi(right["fields"].get("doi"))
    if left_doi and left_doi == right_doi:
        return "merge", "exact_normalized_doi"
    left_title = normalized_title(left["fields"].get("title"))
    right_title = normalized_title(right["fields"].get("title"))
    if left_title and left_title == right_title:
        left_year, right_year = year_of(left), year_of(right)
        left_author, right_author = first_author_key(left), first_author_key(right)
        year_conflict = bool(left_year and right_year and left_year != right_year)
        author_conflict = bool(left_author and right_author and left_author != right_author)
        version_link = (is_preprint(left) or is_preprint(right)) and not author_conflict
        year_close = not left_year or not right_year or abs(int(left_year) - int(right_year)) <= 2
        if version_link and year_close:
            return "merge", "exact_title_preprint_version_with_compatible_author"
        if not year_conflict and not author_conflict and not (left_doi and right_doi):
            return "merge", "exact_normalized_title_compatible_year_author"
        return "candidate", "exact_title_but_conflicting_or_distinct_identifiers"
    if left_title and right_title:
        similarity = SequenceMatcher(None, left_title, right_title).ratio()
        same_author = bool(first_author_key(left) and first_author_key(left) == first_author_key(right))
        same_year = bool(year_of(left) and year_of(left) == year_of(right))
        if similarity >= 0.94 and (same_author or same_year):
            return "candidate", f"fuzzy_title_similarity_{similarity:.3f}_requires_review"
    return "none", ""


def publication_rank(item: dict[str, Any]) -> tuple[Any, ...]:
    fields = item["fields"]
    return (
        1 if is_preprint(item) else 0,
        0 if normalized_doi(fields.get("doi")) else 1,
        -sum(1 for value in fields.values() if value),
        item["uid"],
    )


def deduplicate(records: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], dict[str, str], list[dict[str, Any]], list[dict[str, Any]]]:
    union = UnionFind(item["uid"] for item in records)
    merge_events = []
    candidates = []
    for index, left in enumerate(records):
        for right in records[index + 1:]:
            action, reason = comparison(left, right)
            if action == "merge":
                union.union(left["uid"], right["uid"])
                merge_events.append({"left": left["uid"], "right": right["uid"], "reason": reason})
            elif action == "candidate":
                candidates.append({"left": left["uid"], "right": right["uid"], "reason": reason})
    groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for item in records:
        groups[union.find(item["uid"])].append(item)
    ordered_groups = sorted(groups.values(), key=lambda group: min(records.index(item) for item in group))
    canonical_records = []
    uid_to_canonical = {}
    merge_decisions = []
    for number, group in enumerate(ordered_groups, 1):
        canonical_id = f"C{number:04d}"
        ranked = sorted(group, key=publication_rank)
        primary = ranked[0]
        field_names = sorted({name for item in group for name in item["fields"]})
        fields: dict[str, Any] = {}
        conflicts = []
        for name in field_names:
            values = []
            for item in ranked:
                value = item["fields"].get(name)
                if value in (None, "", []):
                    continue
                if all(normalized_value(value) != normalized_value(existing["value"]) for existing in values):
                    values.append({"value": value, "source_id": item["uid"]})
            if not values:
                continue
            fields[name] = values[0]["value"]
            if len(values) > 1:
                conflicts.append({"field": name, "selected": values[0], "alternatives": values[1:]})
        for item in group:
            uid_to_canonical[item["uid"]] = canonical_id
        reasons = sorted({
            event["reason"] for event in merge_events
            if event["left"] in {item["uid"] for item in group}
            and event["right"] in {item["uid"] for item in group}
        })
        formatted = next((item["raw"] for item in ranked if item["kind"] == "reference" and item["raw"]), "")
        canonical = {
            "canonical_id": canonical_id,
            "entry_type": primary["entry_type"],
            "fields": fields,
            "source_records": [
                {"id": item["uid"], "key": item["key"], "source": item["source"], "kind": item["kind"]}
                for item in group
            ],
            "merge_reasons": reasons,
            "field_conflicts": conflicts,
            "formatted_reference": formatted,
        }
        canonical_records.append(canonical)
        if len(group) > 1:
            merge_decisions.append({
                "canonical_id": canonical_id,
                "merged_ids": [item["uid"] for item in group],
                "reasons": reasons,
                "field_conflicts": conflicts,
            })
    unresolved_candidates = []
    for candidate in candidates:
        candidate["left_canonical"] = uid_to_canonical[candidate["left"]]
        candidate["right_canonical"] = uid_to_canonical[candidate["right"]]
        if candidate["left_canonical"] != candidate["right_canonical"]:
            unresolved_candidates.append(candidate)
    return canonical_records, uid_to_canonical, merge_decisions, unresolved_candidates


def expand_citation(content: str) -> tuple[list[int], list[str]]:
    numbers: list[int] = []
    issues = []
    for token in re.split(r"\s*,\s*", content):
        range_match = re.fullmatch(r"(\d+)\s*[-–—]\s*(\d+)", token)
        if range_match:
            start, end = map(int, range_match.groups())
            if end < start or end - start > 100:
                issues.append(f"Invalid or excessive citation range: {token}")
                continue
            numbers.extend(range(start, end + 1))
        elif token.strip().isdigit():
            numbers.append(int(token.strip()))
        else:
            issues.append(f"Unparsed citation token: {token}")
    return numbers, issues


def format_number_cluster(numbers: Iterable[int]) -> str:
    ordered = sorted(set(numbers))
    if not ordered:
        return ""
    parts = []
    start = previous = ordered[0]
    for number in ordered[1:] + [None]:
        if number is not None and number == previous + 1:
            previous = number
            continue
        length = previous - start + 1
        if length >= 3:
            parts.append(f"{start}-{previous}")
        elif length == 2:
            parts.extend((str(start), str(previous)))
        else:
            parts.append(str(start))
        if number is not None:
            start = previous = number
    return ",".join(parts)


def format_authors(canonical: dict[str, Any]) -> str:
    authors = canonical["fields"].get("author", [])
    if isinstance(authors, list):
        return ", ".join(str(author).strip() for author in authors if str(author).strip())
    return str(authors).strip()


def type_code(entry_type: str, fields: dict[str, Any]) -> str:
    entry_type = entry_type.casefold()
    if "inproceedings" in entry_type or "conference" in entry_type or entry_type == "c":
        return "C"
    if "book" in entry_type or entry_type == "m":
        return "M"
    if "thesis" in entry_type or entry_type == "d":
        return "D"
    if "techreport" in entry_type or "report" in entry_type or entry_type == "r":
        return "R"
    if entry_type in {"j", "article", "jour"}:
        return "J"
    return "EB/OL" if fields.get("url") else "Z"


def format_reference(number: int, canonical: dict[str, Any]) -> str:
    if canonical.get("formatted_reference") and not canonical.get("field_conflicts"):
        return f"[{number}] {canonical['formatted_reference']}"
    fields = canonical["fields"]
    authors = format_authors(canonical)
    title = str(fields.get("title", "Untitled reference")).strip().rstrip(".")
    code = type_code(canonical["entry_type"], fields)
    prefix = f"[{number}] "
    if authors:
        prefix += authors.rstrip(".") + ". "
    text = f"{prefix}{title}[{code}]"
    venue = str(fields.get("journal") or fields.get("booktitle") or fields.get("publisher") or "").strip()
    year = year_of(canonical)
    volume = str(fields.get("volume", "")).strip()
    issue = str(fields.get("number") or fields.get("issue") or "").strip()
    pages = str(fields.get("pages") or fields.get("page") or "").strip()
    details = ""
    if venue:
        details += ". " + venue.rstrip(".")
    if year:
        details += (", " if details else ". ") + year
    if volume:
        details += (", " if details else ". ") + volume
    if issue:
        details += f"({issue})"
    if pages:
        details += (": " if details else ". ") + pages
    doi = normalized_doi(fields.get("doi"))
    if doi:
        details += f". DOI: {doi}"
    url = str(fields.get("url", "")).strip()
    if url and not doi:
        details += f". {url}"
    return (text + details).rstrip(".") + "."


def bibtex_escape_value(value: Any) -> str:
    if isinstance(value, list):
        value = " and ".join(str(item) for item in value)
    return re.sub(r"\s+", " ", str(value)).strip()


def write_bibtex(canonical_records: list[dict[str, Any]]) -> str:
    chunks = []
    allowed = {"author", "title", "journal", "booktitle", "year", "volume", "number", "pages", "doi", "url", "publisher", "note"}
    for index, canonical in enumerate(canonical_records, 1):
        entry_type = canonical["entry_type"] if re.fullmatch(r"[a-zA-Z]+", canonical["entry_type"]) else "misc"
        if entry_type.casefold() in {"j", "jour"}:
            entry_type = "article"
        lines = [f"@{entry_type}{{Ref{index:04d},"]
        for name in sorted(allowed.intersection(canonical["fields"])):
            value = bibtex_escape_value(canonical["fields"][name])
            if value:
                lines.append(f"  {name} = {{{value}}},")
        lines.append("}")
        chunks.append("\n".join(lines))
    return "\n\n".join(chunks) + ("\n" if chunks else "")


def process(args: argparse.Namespace) -> dict[str, Any]:
    manuscript_path = Path(args.manuscript)
    original_text = manuscript_path.read_text(encoding="utf-8-sig")
    body, heading, reference_records, issues = split_manuscript(original_text)
    library_records = []
    for filename in args.library or []:
        library_records.extend(load_library(Path(filename)))
    all_records = library_records + reference_records
    canonical_records, uid_to_canonical, merges, candidates = deduplicate(all_records)
    canonical_by_id = {item["canonical_id"]: item for item in canonical_records}
    old_number_candidates: dict[int, list[str]] = defaultdict(list)
    for item in reference_records:
        if item["key"].isdigit():
            old_number_candidates[int(item["key"])].append(uid_to_canonical[item["uid"]])
    old_to_canonical = {}
    conflicting_old_numbers = set()
    for old_number, canonical_ids in old_number_candidates.items():
        distinct_ids = sorted(set(canonical_ids))
        if len(distinct_ids) == 1:
            old_to_canonical[old_number] = distinct_ids[0]
        else:
            conflicting_old_numbers.add(old_number)
            issues.append(
                f"Reference number {old_number} maps to conflicting canonical records: {', '.join(distinct_ids)}."
            )
        if len(canonical_ids) > 1:
            issues.append(f"Reference number {old_number} is declared more than once.")
    if not reference_records:
        for item in library_records:
            if item["key"].isdigit():
                old_to_canonical[int(item["key"])] = uid_to_canonical[item["uid"]]
    new_numbers: dict[str, int] = {}
    citation_occurrences = []
    unresolved = []
    ignored_brackets = []

    def citation_replacement(match: re.Match[str]) -> str:
        old_numbers, expansion_issues = expand_citation(match.group(1))
        issues.extend(expansion_issues)
        if old_numbers and not any(
            number in old_to_canonical or number in conflicting_old_numbers for number in old_numbers
        ):
            ignored_brackets.append({"text": match.group(0), "offset": match.start()})
            return match.group(0)
        resolved_ids = []
        missing = []
        for old_number in old_numbers:
            canonical_id = old_to_canonical.get(old_number)
            if not canonical_id:
                missing.append(old_number)
                continue
            resolved_ids.append(canonical_id)
            if canonical_id not in new_numbers:
                new_numbers[canonical_id] = len(new_numbers) + 1
        assigned = [new_numbers[canonical_id] for canonical_id in resolved_ids]
        cluster = format_number_cluster(assigned)
        unresolved_parts = [f"UNRESOLVED:old={number}" for number in missing]
        replacement = "[" + ",".join(part for part in [cluster] + unresolved_parts if part) + "]"
        occurrence = {
            "offset": match.start(),
            "before": match.group(0),
            "after": replacement,
            "old_numbers": old_numbers,
            "canonical_ids": resolved_ids,
            "new_numbers": assigned,
            "unresolved_old_numbers": missing,
        }
        citation_occurrences.append(occurrence)
        for number in missing:
            unresolved.append({"type": "citation", "old_number": number, "offset": match.start()})
        return replacement

    revised_body = NUMERIC_CITATION_RE.sub(citation_replacement, body)
    if not citation_occurrences and reference_records:
        for item in sorted(reference_records, key=lambda record_item: int(record_item["key"])):
            canonical_id = uid_to_canonical[item["uid"]]
            if canonical_id not in new_numbers:
                new_numbers[canonical_id] = len(new_numbers) + 1
    cited_canonicals = sorted(new_numbers, key=lambda canonical_id: new_numbers[canonical_id])
    reference_lines = [format_reference(new_numbers[canonical_id], canonical_by_id[canonical_id]) for canonical_id in cited_canonicals]
    if heading:
        revised_text = revised_body.rstrip() + "\n\n" + heading + "\n\n" + "\n".join(reference_lines) + "\n"
    else:
        revised_text = revised_body
        if reference_lines:
            revised_text = revised_text.rstrip() + "\n\n## References\n\n" + "\n".join(reference_lines) + "\n"
    if not all_records:
        issues.append("No library or numbered reference-list records were parsed.")
    if unresolved or issues or candidates:
        status = "partial"
    else:
        status = "ok"
    audit = {
        "status": status,
        "scope": "Deterministic bibliography normalization only; claim support and external metadata are unverified.",
        "inputs": {
            "manuscript": {"name": manuscript_path.name, "sha256": hashlib.sha256(manuscript_path.read_bytes()).hexdigest()},
            "libraries": [
                {"name": str(path), "sha256": hashlib.sha256(Path(path).read_bytes()).hexdigest()}
                for path in (args.library or [])
            ],
        },
        "summary": {
            "library_records": len(library_records),
            "manuscript_reference_records": len(reference_records),
            "canonical_records": len(canonical_records),
            "merged_groups": len(merges),
            "review_candidates": len(candidates),
            "citation_occurrences": len(citation_occurrences),
            "unresolved_citations": len(unresolved),
        },
        "canonical_records": canonical_records,
        "merge_decisions": merges,
        "review_candidates": candidates,
        "reference_number_map": [
            {"old_number": old, "canonical_id": canonical_id, "new_number": new_numbers.get(canonical_id)}
            for old, canonical_id in sorted(old_to_canonical.items())
        ],
        "citation_occurrences": citation_occurrences,
        "unresolved": unresolved,
        "issues": issues,
        "ignored_numeric_brackets": ignored_brackets,
        "human_review_required": sorted(set(
            [f"Resolve citation old={item['old_number']}" for item in unresolved]
            + [f"Review possible duplicate pair: {item['left']} / {item['right']}" for item in candidates]
            + issues
        )),
    }
    Path(args.output_manuscript).parent.mkdir(parents=True, exist_ok=True)
    Path(args.output_manuscript).write_text(revised_text, encoding="utf-8")
    if args.output_library:
        Path(args.output_library).parent.mkdir(parents=True, exist_ok=True)
        Path(args.output_library).write_text(write_bibtex(canonical_records), encoding="utf-8")
    Path(args.audit).parent.mkdir(parents=True, exist_ok=True)
    Path(args.audit).write_text(json.dumps(audit, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return audit


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manuscript", required=True, help="UTF-8 Markdown/text manuscript")
    parser.add_argument("--library", action="append", help="BibTeX, RIS, or JSON library; repeatable")
    parser.add_argument("--output-manuscript", required=True)
    parser.add_argument("--output-library")
    parser.add_argument("--audit", required=True)
    args = parser.parse_args()
    try:
        audit = process(args)
    except (OSError, UnicodeError, ValueError, json.JSONDecodeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    print(json.dumps({"status": audit["status"], "summary": audit["summary"]}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
