# Expected output shape

Each extracted table is written as a CSV with:

- UTF-8 encoding, LF line endings.
- One header row (extracted from the first row that the layout heuristics
  identify as headers; falls back to `col_0`, `col_1`, ... if none found).
- All cells trimmed of leading/trailing whitespace.
- Empty cells written as the empty string (not `null` or `NA`).

Filenames follow `<source-stem>_p<page>_t<index>.csv`, where `index` is the
table's 0-based position on the page (top to bottom, then left to right).
