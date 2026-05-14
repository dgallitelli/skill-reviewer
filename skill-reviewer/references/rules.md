# Rules implemented by `skill-reviewer`

Each rule has an ID (`F-NNN`), a severity, the precise check, and a citation
linking back to the source. The validator script `scripts/validate.py`
implements every rule in this table.

Severity legend:

- **error** — hard violation of the Agent Skills specification or the
  reference validator. Skill should not be published.
- **warning** — strong best-practice violation from Anthropic platform docs
  or the Claude Code docs. Recommend fixing.
- **info** — stylistic or community recommendation; user decides.

## Sources

- **SPEC** — [agentskills.io/specification](https://agentskills.io/specification)
- **VALIDATOR** — [agentskills/agentskills `skills-ref`](https://github.com/agentskills/agentskills/tree/main/skills-ref)
- **PLAT-OV** — [platform.claude.com Agent Skills overview](https://platform.claude.com/docs/en/agents-and-tools/agent-skills/overview)
- **PLAT-BP** — [platform.claude.com Skill authoring best practices](https://platform.claude.com/docs/en/agents-and-tools/agent-skills/best-practices)
- **CC-DOCS** — [code.claude.com/docs/en/skills](https://code.claude.com/docs/en/skills)
- **SKILLS-REPO** — [github.com/anthropics/skills](https://github.com/anthropics/skills)
- **SUPERPOWERS** — [obra/superpowers writing-skills](https://github.com/obra/superpowers/blob/main/skills/writing-skills/SKILL.md)

## Structural rules

| ID | Severity | Rule | Source |
|---|---|---|---|
| F-001 | error | Skill path exists | VALIDATOR |
| F-002 | error | Skill path is a directory, not a file | SPEC + VALIDATOR |
| F-003 | error | `SKILL.md` exists at the skill root | SPEC + VALIDATOR |
| F-004 | error | Frontmatter is present, properly delimited (`---`), and is valid YAML mapping | SPEC + VALIDATOR |

## Frontmatter required-field rules

| ID | Severity | Rule | Source |
|---|---|---|---|
| F-005 | error | `name` is present and non-empty | SPEC §required-fields |
| F-006 | error | `name` length is 1-64 characters after NFKC normalisation | SPEC + VALIDATOR (`MAX_SKILL_NAME_LENGTH=64`) |
| F-007 | error | `name` is lowercase | SPEC + VALIDATOR |
| F-008 | error | `name` does not start or end with a hyphen | SPEC + VALIDATOR |
| F-009 | error | `name` does not contain consecutive hyphens (`--`) | SPEC + VALIDATOR |
| F-010 | error | `name` only contains alphanumerics + hyphens (Unicode letters allowed; underscores forbidden) | SPEC + VALIDATOR |
| F-011 | error | `name` matches the parent directory name after NFKC normalisation | SPEC + VALIDATOR |
| F-012 | error | `name` does not contain XML tags (`<` / `>`) | PLAT-OV / PLAT-BP |
| F-013 | error (cc) / warning (spec) | `name` does not contain reserved words `anthropic` or `claude` | PLAT-OV |
| F-014 | error | `description` is present and non-empty | SPEC + VALIDATOR |
| F-015 | error | `description` is ≤1024 characters | SPEC + VALIDATOR (`MAX_DESCRIPTION_LENGTH=1024`) |
| F-016 | error | `description` does not contain XML tags | PLAT-OV / PLAT-BP |
| F-017 | info | `description` does not start by self-identifying as an "anthropic"/"claude" skill | PLAT-OV |
| F-018 | error | `compatibility` (when set) is a string ≤500 chars | VALIDATOR (`MAX_COMPATIBILITY_LENGTH=500`) |
| F-019 | error (spec) / warning (cc) | No unknown frontmatter fields beyond the active profile's allowed set | SPEC + VALIDATOR |

## Description style rules

| ID | Severity | Rule | Source |
|---|---|---|---|
| F-020 | warning | `description` is in third person (no "I", "I'll", "you", "we" leads) | PLAT-BP |
| F-021 | info | `description` opens with "Use when ..." (community convention) | SUPERPOWERS |
| F-022 | warning | `description` is at least 60 characters (vague descriptions don't get discovered) | PLAT-BP |
| F-023 | warning | `description` does not summarise the workflow (≥3 step verbs is a red flag) | SUPERPOWERS |

## Naming rules

| ID | Severity | Rule | Source |
|---|---|---|---|
| F-024 | info | Name avoids generic words (`helper`, `utils`, `tools`, `data`, etc.) | SUPERPOWERS + PLAT-BP |
| F-025 | info | Directory name uses hyphens, not underscores | SPEC §name |

## Body & structure rules

| ID | Severity | Rule | Source |
|---|---|---|---|
| F-026 | warning | `SKILL.md` body is ≤500 lines | PLAT-BP / CC-DOCS |
| F-027 | warning | `SKILL.md` body is ≤5000 estimated tokens | PLAT-OV |
| F-028 | warning | Reference files are at most one directory level deep | PLAT-BP |
| F-029 | warning | No Windows-style backslash paths in body | PLAT-BP |
| F-030 | info | Reference files >100 lines have a Table of Contents in the first 50 lines | PLAT-BP |
| F-031 | warning | Markdown links in body resolve to existing files | general correctness |
| F-032 | info | No generic filenames (`doc1.md`, `notes.md`, `file.py`) | PLAT-BP |
| F-033 | warning | No time-sensitive language (`as of 2025`, `before 2024`) outside an "old patterns"/"history" section | PLAT-BP |

## Bundled scripts

| ID | Severity | Rule | Source |
|---|---|---|---|
| F-035 | info | No voodoo constants — magic numbers in scripts have a why-comment OR a self-explaining name | PLAT-BP |

## Tooling and integrations

| ID | Severity | Rule | Source |
|---|---|---|---|
| F-039 | info | MCP tool references are fully qualified (`mcp__<server>__<tool>`) | PLAT-BP |
| F-040 | warning | `allowed-tools` entries match the syntax `Name(spec)` or bare `Name` | CC-DOCS |

## Quality

| ID | Severity | Rule | Source |
|---|---|---|---|
| F-041 | info | No multi-language example dilution (3+ languages of `example.*`) | SUPERPOWERS |
| F-042 | warning | SKILL.md body is not unmodified template residue (`Insert instructions below`, `your-skill-name`, etc.) | SKILLS-REPO template |
| F-043 | info | At least one fenced code block or `## Example(s)` section is present | PLAT-BP |
| F-044 | warning | SKILL.md has body content (not just frontmatter) | SPEC §body |
| F-045 | info | Consistent terminology — avoid mixing 3+ near-synonyms (`field`/`box`/`control`/`input`) | PLAT-BP |
