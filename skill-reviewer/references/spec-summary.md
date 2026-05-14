# Agent Skills spec — distilled summary

This is the working summary the reviewer relies on. Authoritative sources are
linked in `rules.md`.

## Two profiles

The reviewer operates in one of two profiles:

- **`spec`** — the cross-vendor [Agent Skills specification](https://agentskills.io/specification).
  Six recognised frontmatter fields. Strict.
- **`claude-code`** — the same six fields plus extensions recognised by the
  Claude Code runtime. Used when the skill lives under `~/.claude/skills/`
  or inside a Claude Code plugin.

## Frontmatter

```yaml
---
name: my-skill                       # required, 1-64 chars, lowercase, [a-z0-9-]
description: Use when ...            # required, ≤1024 chars, third person
license: MIT                         # optional
allowed-tools: Bash(git:*) Read      # optional, EXPERIMENTAL, space-separated
metadata:                            # optional, key/value strings
  version: "1.0"
compatibility: claude-code>=2.0      # optional, ≤500 chars
---
```

### Claude Code extensions

Recognised additionally by Claude Code (CC-DOCS):

| Field | Purpose |
|---|---|
| `when_to_use` | Additional discovery hint shown alongside `description` |
| `argument-hint` | Free-text hint for skill invocation arguments |
| `arguments` | Structured argument schema |
| `disable-model-invocation` | Disable model-driven discovery; only direct invocation |
| `user-invocable` | Whether the user can invoke the skill directly |
| `model` | Override the model for this skill |
| `effort` | Reasoning effort hint |
| `context` | Additional context configuration |
| `agent` | Agent-style skill marker |
| `hooks` | Skill-scoped hooks |
| `paths` | Path-based activation triggers |
| `shell` | Shell to use for bundled scripts |

When the reviewer finds these in `claude-code` profile they're tolerated
(warning, not error). In `spec` profile they're errors.

## Naming

- Lowercase Unicode alphanumerics + hyphens. Underscores are forbidden.
- 1-64 characters.
- Cannot start or end with a hyphen.
- Cannot contain `--`.
- Must equal the parent directory name after NFKC normalisation.
- On Anthropic platforms: cannot contain XML tags or the literal substrings
  `anthropic` / `claude`.

## File layout

```
my-skill/
├── SKILL.md              ← required
├── references/           ← optional: heavy reference docs (>100 lines each)
├── scripts/              ← optional: executable tools the skill calls
├── templates/            ← optional: scaffolding files copied for new artifacts
└── assets/               ← optional: images, fixtures, sample data
```

References should be **at most one directory level deep**. Claude truncates
long files when reading and may miss the back half if the indirection chain
goes deeper.

## Body

- ≤500 lines and ≤5000 tokens. Push details into `references/`.
- Forward slashes in all paths.
- No time-sensitive content outside an `## Old patterns` / `## History` section.
- Concrete examples beat abstract descriptions.
- One excellent code example beats five mediocre translations.
