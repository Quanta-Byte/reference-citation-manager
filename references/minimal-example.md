# Minimal invocation example (illustrative only)

This example is synthetic and demonstrates the interface. It is not a formal
challenge case, a scientific claim, or a precomputed evaluation answer.

## Input manuscript: `example.md`

```markdown
The example method reduces simulated error [2]. A later study reports a
simulated application [1,3].

## References

[1] Zhang A. Example method[J]. Example Journal, 2024, 1(1): 1-5. DOI: 10.1000/example.
[2] Zhang A. Example method[J]. Example Journal, 2024, 1(1): 1-5. DOI: https://doi.org/10.1000/example.
[3] Li B. Simulated application[J]. Example Journal, 2025, 2(1): 6-9.
```

## Input library: `library.bib`

```bibtex
@article{zhang2024,
  author = {Zhang, A.},
  title = {Example method},
  journal = {Example Journal},
  year = {2024},
  volume = {1},
  number = {1},
  pages = {1-5},
  doi = {10.1000/example}
}
@article{li2025,
  author = {Li, B.},
  title = {Simulated application},
  journal = {Example Journal},
  year = {2025},
  volume = {2},
  number = {1},
  pages = {6-9}
}
```

## Invocation

```bash
python "$SKILL_DIR/scripts/citation_workflow.py" \
  --manuscript example.md \
  --library library.bib \
  --output-manuscript example_revised.md \
  --output-library example_references.bib \
  --audit example_audit.json
```

## Illustrative result

The two Zhang records merge because their normalized DOI is identical. The
method citation becomes `[1]`, and the later cluster becomes `[1,2]` after the
application record is assigned number 2. The final list contains two entries,
not three. The audit records the original-to-canonical mapping, DOI merge reason,
old-to-new citation numbers, and reference-list rewrite.

This demonstrates bibliographic consistency only. No claim is marked as
supported until the relevant full-text passage has been read and entered in the
evidence map.
