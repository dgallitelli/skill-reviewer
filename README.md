# skill-reviewer

A Claude Code / Agent Skill that audits **other** skills against the
[Agent Skills specification](https://agentskills.io/specification) and
Anthropic's published authoring best practices.

It finds the issues that cause real problems: malformed frontmatter, descriptions
that hurt discovery, body content that exceeds token budgets, broken file
references, voodoo constants in bundled scripts, time-sensitive language,
template residue from skills that were scaffolded but never finished — 45
checkable rules in total, each with a citation back to its source.

## Install (Claude Code)

Copy the `skill-reviewer/` directory into your skills directory:

```bash
git clone https://github.com/dgallitelli/skill-reviewer.git
mkdir -p ~/.claude/skills
cp -R skill-reviewer/skill-reviewer ~/.claude/skills/
```

Claude Code auto-discovers skills under `~/.claude/skills/`. Restart Claude
Code or open a new conversation and ask:

> Review the skill at `~/.claude/skills/some-skill` for me.

The model reads `SKILL.md`, runs the bundled validator, and reports findings
grouped by severity with rule IDs and citations.

## Use the validator standalone

You don't need Claude Code to run the validator — it's a self-contained
Python script with one dependency (`PyYAML`):

```bash
pip install pyyaml
python3 skill-reviewer/scripts/validate.py path/to/some-skill
```

Flags:

- `--profile=spec` — strict cross-vendor profile (the 6 frontmatter fields
  in the [Agent Skills spec](https://agentskills.io/specification)).
- `--profile=claude-code` — tolerates Claude-Code-specific extensions
  (`when_to_use`, `disable-model-invocation`, `paths`, `hooks`, …).
- `--json` — machine-readable output for CI pipelines.
- *(default)* — auto-detects from path (`.claude/skills/...` ⇒ `claude-code`).

Exit code is `0` when there are no errors, `1` otherwise. Warnings and info
findings do not affect exit code.

## Example

The repo ships two example skills you can run the validator against:

```bash
# A clean skill — passes with READY verdict
python3 skill-reviewer/scripts/validate.py examples/extracting-pdf-tables

# A deliberately flawed skill — produces 3 errors, 6 warnings, 3 info
python3 skill-reviewer/scripts/validate.py examples/My_Bad_Skill
```

## What the validator checks

Forty-five rules drawn from the Agent Skills specification, the official
[`skills-ref`](https://github.com/agentskills/agentskills/tree/main/skills-ref)
reference validator, Anthropic's
[platform Skills docs](https://platform.claude.com/docs/en/agents-and-tools/agent-skills/overview),
[Claude Code Skills docs](https://code.claude.com/docs/en/skills),
the [`anthropics/skills`](https://github.com/anthropics/skills) repo, and
community best-practice writeups. The full table with citations lives at
[`skill-reviewer/references/rules.md`](skill-reviewer/references/rules.md).

Highlights:

- **Frontmatter (errors):** structural validity, required `name` and
  `description`, character limits (`name` ≤ 64, `description` ≤ 1024,
  `compatibility` ≤ 500), naming rules (lowercase, no underscores, no leading/
  trailing/consecutive hyphens, NFKC-matches the directory), no XML tags or
  reserved words on Anthropic platforms.
- **Description quality (warnings):** third-person, ≥60 chars, doesn't
  summarise the workflow, "Use when …" prefix.
- **Body (warnings):** ≤500 lines and ≤5000 estimated tokens, forward slashes
  only, time-sensitive content segregated, references one level deep,
  no broken file links, no template residue.
- **Bundled scripts (info):** voodoo constants, generic filenames,
  multi-language example dilution, MCP tool references qualified as
  `mcp__<server>__<tool>`.

## Run the tests

```bash
pip install pytest pyyaml
python3 -m pytest skill-reviewer/scripts/test_validate.py -v
```

## Acknowledgements

The rule set was distilled from research across the
[`agentskills.io`](https://agentskills.io) cross-vendor spec, the official
[`anthropics/skills`](https://github.com/anthropics/skills) repository
(in particular the `skill-creator` skill's evaluation tooling), Anthropic's
[engineering blog post on Agent Skills](https://www.anthropic.com/engineering/equipping-agents-for-the-real-world-with-agent-skills),
and the community
[`obra/superpowers`](https://github.com/obra/superpowers) `writing-skills`
skill. See [`skill-reviewer/references/rules.md`](skill-reviewer/references/rules.md)
for per-rule citations.

## License

MIT — see [`LICENSE`](LICENSE).
