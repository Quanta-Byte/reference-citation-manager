# Deterministic rules and evidence model

## Scope and dependencies

`citation_workflow.py` uses only the Python 3 standard library. It accepts
UTF-8 Markdown/text manuscripts with numeric bracket citations and a final
reference section, plus BibTeX, RIS, or simple JSON reference exports. It is a
normalization aid, not a metadata authority or a claim-support classifier.
DOCX, footnotes, author-date styles, non-final reference sections, and complex
Word fields require format-aware Agent handling.

## Input preservation and identifiers

Hash and copy inputs before processing. Every parsed record receives a unique
internal ID based on source file and entry order. Original citation keys, RIS
IDs, reference-list numbers, raw entries, and source paths are retained in the
audit. Canonical IDs are processing identifiers, not external identifiers.

Normalize DOI by Unicode compatibility normalization, case folding, removal of
`doi:`, `https://doi.org/`, and terminal punctuation. Normalize titles by
Unicode compatibility normalization, case folding, whitespace removal, and
punctuation/symbol removal. Preserve the original values for display.

## Merge decisions

The deterministic script automatically joins records only for:

- exact normalized DOI;
- exact normalized title with no conflicting year and no conflicting first
  author;
- exact normalized title with compatible first author when at least one record
  is marked as a preprint and the year differs by no more than two years.

A missing field is unknown, not a conflict. Different non-empty DOI values do
not by themselves prevent a preprint-version join, but both values are retained.
Similar titles below exact normalization, matching author names alone, and
matching venue/year alone produce no automatic merge. High-similarity pairs are
reported as review candidates. Field conflicts survive in the canonical audit;
the preferred record is selected by publication status, DOI presence, and field
completeness, not by silently discarding alternatives.

## Number synchronization

The reference-list parser recognizes headings such as `References`,
`Bibliography`, and `参考文献`, and entries beginning with `[n]` or `n.`.
Manuscript reference entries are matched to library records by DOI or normalized
title evidence. If no reliable mapping exists, the citation becomes an explicit
`[UNRESOLVED:old=n]` marker and the audit status is `partial`. A repeated old
number that maps to different canonical records is also left unresolved; the
script never silently chooses the last declaration.

Citations are expanded before rewriting. New numbers follow first appearance in
body text. Within a cluster, numbers are sorted and runs of at least three
consecutive values are compressed. The final reference list contains each cited
canonical record once. Existing formatted entries are reused where possible;
otherwise a generic numeric journal-style entry is emitted with available
fields. Missing fields remain missing.

## Claim-evidence mapping

For each claim that materially depends on a source, use this field set:

| Field | Meaning |
|---|---|
| `claim_id` | Stable local identifier |
| `manuscript_location` | Section plus paragraph, page, table, caption, or note |
| `claim_text` | Exact sentence or clause being assessed |
| `citation_before` / `citation_after` | Original and final citation forms |
| `canonical_id` | Link to the deduplicated reference record |
| `source_locator` | PDF page/section/table/figure or text paragraph |
| `evidence_excerpt` | Short faithful excerpt when permitted and useful |
| `support` | `supported`, `partial`, `unsupported`, or `unverified` |
| `action` | Retained, moved, added, removed, merged, or flagged |
| `notes` | Qualifier, conflict, missing material, or human decision |

A bibliographic match verifies identity only. Support requires reading the
relevant source passage. `partial` includes narrower populations, different
conditions, weaker effects, or a source that addresses only part of a compound
sentence. `unverified` means the necessary evidence was not obtained; it is not
a synonym for `unsupported`.

## Result and failure states

- `completed`: all requested actions and checks completed, with no material
  unresolved citation, output, or render failure.
- `partial`: usable artifacts exist but identified citations, metadata,
  evidence, sections, or previews remain unresolved.
- `failed`: the requested result could not be produced; preserve diagnostics and
  any usable partial artifacts.

Malformed input, unreadable files, unsupported constructs, DOI resolution
failure, ambiguous merges, missing full text, and renderer failure are separate
conditions. Record the affected item and continue independent work where safe.
Do not convert an empty lookup result into proof that a work does not exist.

## Reusable self-check queries

1. Which citation occurrences have no canonical ID or source locator?
2. Which canonical records have multiple DOI/title/year values after merging?
3. Which claims are compound statements supported only in part?
4. Which reference entries lack requested style-critical fields?
5. Which output sections or embedded objects were not parsed or rendered?
6. Does every reported check correspond to an actual artifact or tool result?
