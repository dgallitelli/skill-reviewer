# Anti-pattern gallery

Side-by-side bad/good examples for the issues `skill-reviewer` flags.
Use this when the reviewer reports a finding and you need a concrete fix.

## 1. Description style

### 1a. First/second person `[F-020]`

```yaml
# ❌ Bad
description: I can help you process Excel files

# ✅ Good
description: Use when reading, writing, or transforming Excel (.xlsx) files
```

The description is injected into the system prompt. Mixed point of view harms
discovery and confuses the orchestrator.

### 1b. Workflow summary `[F-023]`

```yaml
# ❌ Bad
description: Use when reviewing skills - reads SKILL.md, parses frontmatter, runs validator, generates report

# ✅ Good
description: Use when auditing or about to publish a Claude / Agent Skill to verify it follows the spec and best practices
```

If the description summarises HOW, the agent may follow the description and
skip reading the body. Describe WHEN instead.

### 1c. Vague `[F-022]`

```yaml
# ❌ Bad
description: Helps with documents

# ✅ Good
description: Use when extracting tables, headings, or structured data from PDF documents
```

Specific triggering conditions win the discovery competition against other skills.

## 2. Naming

### 2a. Generic name `[F-024]`

```
# ❌ Bad
skills/data-helper/
skills/utils/
skills/my-tools/

# ✅ Good
skills/extracting-pdf-tables/
skills/validating-skill-md/
skills/transforming-json-schemas/
```

### 2b. Underscores `[F-010]`

```
# ❌ Bad — fails the spec validator
skills/my_skill/  →  name: my_skill

# ✅ Good
skills/my-skill/  →  name: my-skill
```

### 2c. Mismatched name vs directory `[F-011]`

The parent directory and the `name` field must match after NFKC normalisation.
Renaming a directory but not the field is the most common cause.

## 3. File layout

### 3a. Deep references `[F-028]`

```
# ❌ Bad — Claude truncates when chasing chains
my-skill/
├── SKILL.md
└── docs/
    └── guides/
        └── advanced/
            └── reference.md

# ✅ Good — flat
my-skill/
├── SKILL.md
└── references/
    └── reference.md
```

### 3b. Generic filenames `[F-032]`

```
# ❌ Bad
notes.md, doc1.md, file.py, untitled.md

# ✅ Good
form-validation-rules.md, ooxml-cheatsheet.md, render-graph.py
```

## 4. Body content

### 4a. Backslash paths `[F-029]`

```markdown
<!-- ❌ Bad -->
Run scripts\helpers\validate.py to lint.

<!-- ✅ Good -->
Run scripts/helpers/validate.py to lint.
```

### 4b. Time-sensitive content `[F-033]`

```markdown
<!-- ❌ Bad — in main body -->
## Workflow
As of 2025, the API requires the X-Beta header.

<!-- ✅ Good — segregated -->
## Workflow
Send the X-Beta header on every request.

## Old patterns
Before the 2025-Q3 rollout, this header was optional.
```

### 4c. Voodoo constants `[F-035]`

```python
# ❌ Bad
TIMEOUT = 47

# ✅ Good — self-explaining name
TIMEOUT_S = 47

# ✅ Good — why-comment
RETRY_DELAY = 47  # empirical: half-life of upstream cache invalidation
```

### 4d. Multi-language example dilution `[F-041]`

```
# ❌ Bad — dilutes quality across translations
my-skill/
├── example.py
├── example.js
├── example.go
└── example.rs

# ✅ Good — one excellent worked example
my-skill/
└── example.py    # complete, runnable, well-commented
```

### 4e. Unmodified template `[F-042]`

```markdown
<!-- ❌ Bad — never actually written -->
# My Skill

Insert instructions below.

<!-- ✅ Good — purposeful body -->
# Pdf Table Extractor

Use when extracting tables from PDFs that pdfplumber struggles with...
```

## 5. Allowed-tools

### 5a. Syntax `[F-040]`

```yaml
# ❌ Bad — invalid token
allowed-tools: Bash:*

# ✅ Good
allowed-tools: Bash(git:*) Bash(jq:*) Read

# ✅ Also good (Claude Code accepts list)
allowed-tools:
  - Bash(git:*)
  - Read
  - Grep
```
