---
name: reference-citation-manager
description: >-
  Use when asked to insert, verify, deduplicate, renumber, reformat, or audit
  citations and reference lists in scholarly manuscripts, including BibTeX,
  RIS, EndNote/CNKI exports, GB/T 7714 or APA conversion, claim-level evidence
  mapping, and editable DOCX/Markdown deliverables. Do not use for a general
  literature search without a manuscript or bibliography, or to invent sources.
---

# Reference and citation management

Produce an editable manuscript and synchronized bibliography whose citations,
metadata, evidence, and changes can be audited. Preserve the task's requested
language, venue, audience, citation style, and output schema.

## Non-negotiable rules

- Read the actual manuscript, bibliography, task, and source files. Never infer
  scientific content from filenames, discipline labels, or reference titles.
- Do not invent a reference, DOI, metadata field, quotation, source location,
  verification result, or benchmark score.
- Supplied metadata and externally verified metadata are different states.
- Do not silently merge records on author similarity alone. Do not silently
  resolve a preprint and a published version without title/author evidence.
- Keep a source when its support is partial or disputed, but record the limit.
  Remove a citation only when the task permits and record why.
- Preserve original files. Work on copies and make unresolved items visible.

## 1. Establish the contract and save early

1. Read `/input/case.json`, `/input/task.md`, every supplied material, and
   `environment/resources.yaml`. Resolve bundled paths relative to the latter.
2. Copy the original `output_contract` fields exactly. Read its shape instead of
   assuming a fixed schema; include `case_id` and honest `status`, `sources`,
   `uncertainty`, and change information in `/app/output/result.json`.
3. Inventory inputs with relative path, type, size, and SHA-256. Identify the
   manuscript, library, full texts, metadata snapshots, templates, and examples.
4. Create `/app/work` and `/app/output`. Write an honest partial `result.json`
   and available editable artifacts early, then improve them incrementally.
5. Record requested actions, target style, citation form, section scope,
   language, audience, and required artifacts. A nearby task that only asks for
   prose editing without citation work should not trigger this workflow.

## 2. Extract and inventory before editing

- For PDF, parse or render the actual PDF. Use page-level locations for claims;
  do not assume that a pre-extracted answer layer exists.
- For DOCX, inspect paragraphs, tables, footnotes/endnotes, fields, hyperlinks,
  comments, and tracked changes when accessible. Preserve styles and section
  order. Note unsupported constructs instead of discarding them.
- Parse BibTeX, RIS, EndNote, CNKI export, JSON, and numbered reference lists.
  Keep original record IDs and raw entries. Record unparsed entries and fields.
- Build a citation inventory covering body text, tables, captions, appendices,
  notes, and the reference list. Include old number/key, exact sentence,
  paragraph or page, and referenced record ID where known.

## 3. Run deterministic normalization when applicable

For Markdown/UTF-8 text with numeric citations and a final reference section,
run the bundled standard-library script from the loaded Skill directory:

```bash
# The evaluator installs this Skill at /skills/weekly-skill.
export SKILL_DIR="${SKILL_DIR:-/skills/weekly-skill}"
python "$SKILL_DIR/scripts/citation_workflow.py" \
  --manuscript /app/work/manuscript.md \
  --library /app/work/library.bib \
  --output-manuscript /app/output/manuscript_revised.md \
  --output-library /app/output/references.bib \
  --audit /app/output/citation_audit.json
```

Repeat `--library` for additional `.bib`, `.ris`, or supported JSON exports.
The script preserves inputs and produces citation mappings, merge reasons,
conflicts, unresolved citations, and a change summary. It does **not** verify
claim support or external metadata. Read the audit before accepting its output.

Do not use the numeric rewriting mode on author-date, footnote, legal, chemical
compound, or other bracket syntax that is not a citation. For those formats,
apply the same mapping rules with format-appropriate tools. See
`references/method.md` for merge thresholds, numbering, and failure behavior.

## 4. Deduplicate with explanations

Use this descending evidence order:

1. Exact normalized DOI, after removing URL prefixes and trailing punctuation.
2. Exact normalized title plus compatible year and author evidence.
3. Exact title plus first-author evidence for preprint/journal version linkage;
   retain both DOIs and prefer the published metadata when justified.
4. Fuzzy title or database-field similarity is only a review candidate.

For every merge, retain `canonical_id`, merged source IDs, reason, conflicting
fields, selected values, and alternate DOI/URLs. For every non-merged ambiguous
pair, record the missing discriminator. Never merge distinct works solely
because authors, venue, or year match.

## 5. Verify metadata and claim-level support

- Prefer the supplied full text and library snapshot. When external lookup is
  needed and permitted, use DOI registration metadata, the publisher record, or
  the original paper. Record query, URL/DOI, retrieval status, and fields checked.
- A resolved DOI does not prove that the cited paper supports the sentence.
- For each material claim, record manuscript location, exact claim, citation
  before/after, canonical reference ID, source locator (page/section/table or
  paragraph), support state, and action. Use `supported`, `partial`,
  `unsupported`, or `unverified`; do not upgrade the state without evidence.
- Check numbers, units, population, conditions, direction of effect, and claim
  strength. Preserve qualifiers and negative results from the source.
- Put a citation immediately after the sentence or clause it supports. Avoid
  dumping several citations at a paragraph end unless they support the whole
  paragraph. Distinguish one sentence with several sources from several
  sentences sharing one source.
- Missing full text, conflicting sources, and uncertain interpretations remain
  explicit human-review items. Do not create replacement facts or references.

## 6. Synchronize citations and references

For numeric styles, assign numbers by first appearance after merging, then
update every citation occurrence and the reference list in one mapping. Expand
old ranges before mapping and compress only consecutive new numbers. Keep
cross-references, captions, notes, and appendices synchronized. Check that
numbers are continuous, each cited item appears once, and no listed item is
accidentally orphaned when the task requires a cited-only bibliography.

For author-date or footnote styles, preserve the requested sorting, repeated
citation form, disambiguation suffixes, and note numbering. Convert fields only
when the target style requires it; retain DOI, volume/issue, pages/article
number, and document type. Never label generic formatting as fully compliant
when required fields are missing.

## 7. Editable outputs and previews

Unless the case specifies otherwise, provide:

- the revised editable manuscript in its original format when feasible;
- the synchronized bibliography or reference library;
- `citation_audit.json` or equivalent structured mapping;
- `evidence_map.json` with claim-level source locations and support states;
- a human-readable change summary and unresolved-item list;
- `result.json` containing every original `output_contract` field and `case_id`.

For DOCX/slides/diagrams, also create a real PDF or PNG preview with the declared
renderer and inspect it. A renamed file, unopened document, or fabricated preview
is not a valid render. If rendering is unavailable, keep the editable artifact
and report the missing preview explicitly.

## 8. Final self-check

Run all applicable checks and record actual results:

1. Every citation resolves to exactly one canonical record; no accidental
   duplicates, broken ranges, or stale old numbers remain.
2. All requested sections, citation points, and library records were processed;
   omissions and unsupported file constructs are listed.
3. Metadata discrepancies and claim-support states are not hidden by formatting.
4. The manuscript and bibliography contain no facts absent from supplied or
   retrieved sources; illustrative content is marked as an example.
5. Output files open, paths are relative to the output bundle where possible,
   and previews correspond to the final editable version.
6. `result.json` distinguishes `completed`, `partial`, and `failed`; list material
   gaps, exceptions, uncertainties, and required human confirmation.

A minimal marked example is in `references/minimal-example.md`.
