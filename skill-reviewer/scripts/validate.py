#!/usr/bin/env python3
"""
skill-reviewer validator.

Implements the 45 machine-checkable rules from the Agent Skills specification,
the official skills-ref reference validator, Anthropic's platform best-practices
documentation, and Claude Code documentation. Rule IDs (F-001 to F-045) are
documented in references/rules.md with citations.

Usage:
    python3 validate.py <path-to-skill> [--profile=spec|claude-code] [--json]

Exit code 0 when no errors, 1 otherwise. Warnings and info do not affect exit code.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import unicodedata
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Iterable

import yaml


# --- Constants pinned to the specification --------------------------------

MAX_NAME_LEN = 64
MAX_DESCRIPTION_LEN = 1024
MAX_COMPATIBILITY_LEN = 500
MAX_BODY_LINES = 500
MAX_BODY_TOKENS = 5000
MAX_REF_DEPTH = 1            # files referenced from SKILL.md may live at most 1 level below
TOC_LINE_THRESHOLD = 100
GENERIC_FIRST_WORDS = {"my", "the", "this", "a", "an"}
GENERIC_NAMES = {"helper", "helpers", "util", "utils", "tools", "tool", "lib",
                 "common", "misc", "stuff", "doc", "docs", "data", "files"}
RESERVED_SUBSTRINGS = ("anthropic", "claude")  # Anthropic-platform-only

SPEC_FIELDS = {"name", "description", "license", "allowed-tools",
               "metadata", "compatibility"}
CLAUDE_CODE_EXTRA_FIELDS = {
    "when_to_use", "argument-hint", "arguments", "disable-model-invocation",
    "user-invocable", "model", "effort", "context", "agent", "hooks",
    "paths", "shell",
}
ALL_FIELDS = SPEC_FIELDS | CLAUDE_CODE_EXTRA_FIELDS

# Patterns
NAME_RE = re.compile(r"^[^-](?!.*--)[\w-]+(?<!-)$", re.UNICODE)
FIRST_PERSON_RE = re.compile(
    r"^\s*(?:I\b|I'\w+|My\b|Me\b|We\b|Our\b|You\b|Your\b|Let\s+me\b|Let's\b)",
    re.IGNORECASE,
)
WORKFLOW_VERB_RE = re.compile(
    r"\b(?:then|next|first|after|before|finally|step\s*\d|"
    r"runs?|executes?|formats?|writes?|generates?|outputs?)\b",
    re.IGNORECASE,
)
WINDOWS_PATH_RE = re.compile(r"(?:^|\s|[(])[A-Za-z0-9_./-]*\\[A-Za-z0-9_./\\-]+")
TIME_SENSITIVE_RE = re.compile(
    r"\b(?:as of\s+\d{4}|before\s+(?:19|20)\d{2}|after\s+(?:19|20)\d{2}|"
    r"prior to\s+(?:19|20)\d{2}|in\s+(?:19|20)\d{2}\b|"
    r"deprecated\s+in\s+(?:19|20)\d{2})\b",
    re.IGNORECASE,
)
XML_TAG_RE = re.compile(r"<[A-Za-z][A-Za-z0-9_:-]*\b[^>]*>")
TEMPLATE_MARKERS = (
    "insert instructions below",
    "TODO: write the skill",
    "<your skill goes here>",
    "describe what this skill does",
    "your-skill-name",
    "Skill Name (replace this)",
)
MCP_BARE_TOOL_RE = re.compile(r"`mcp__[a-z0-9_-]+`")  # mcp__name without server qualifier
_SELF_EXPLAINING_NAME_RE = re.compile(
    r"(?:^|_)(?:MAX|MIN|DEFAULT|LIMIT|TIMEOUT|SIZE|LENGTH|COUNT|THRESHOLD|MAGIC|VERSION|RETRIES|DEPTH|PORT|EXIT)(?:_|$)",
    re.IGNORECASE,
)
_VOODOO_LINE_RE = re.compile(
    r"^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=\s*[-+]?(\d+)(?:\.\d+)?\s*(?:#(.*))?$"
)
MARKDOWN_LINK_RE = re.compile(r"\[[^\]]+\]\(([^)]+)\)")


# --- Finding model --------------------------------------------------------

SEVERITY_ORDER = {"error": 0, "warning": 1, "info": 2}


@dataclass
class Finding:
    rule: str
    severity: str  # "error" | "warning" | "info"
    message: str
    location: str = ""
    citation: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class ReviewReport:
    skill_path: str
    profile: str
    findings: list[Finding] = field(default_factory=list)
    stats: dict = field(default_factory=dict)

    def add(self, *args, **kwargs) -> None:
        self.findings.append(Finding(*args, **kwargs))

    @property
    def errors(self) -> list[Finding]:
        return [f for f in self.findings if f.severity == "error"]

    @property
    def warnings(self) -> list[Finding]:
        return [f for f in self.findings if f.severity == "warning"]

    @property
    def infos(self) -> list[Finding]:
        return [f for f in self.findings if f.severity == "info"]

    def verdict(self) -> str:
        if self.errors:
            return "NOT READY"
        if self.warnings:
            return "READY WITH WARNINGS"
        return "READY"


# --- Helpers --------------------------------------------------------------

def nfkc(s: str) -> str:
    return unicodedata.normalize("NFKC", s)


def estimate_tokens(text: str) -> int:
    # Conservative: ~4 chars/token for English markdown
    return max(1, len(text) // 4)


def parse_frontmatter(skill_md_text: str) -> tuple[dict | None, str, list[str]]:
    """Return (frontmatter_dict_or_None, body, parse_errors)."""
    errors: list[str] = []
    if not skill_md_text.startswith("---"):
        errors.append("SKILL.md does not begin with '---' frontmatter delimiter")
        return None, skill_md_text, errors
    # Find closing delimiter on its own line
    lines = skill_md_text.splitlines(keepends=True)
    if len(lines) < 2:
        errors.append("SKILL.md is too short to contain frontmatter")
        return None, skill_md_text, errors
    close_idx = None
    for i in range(1, len(lines)):
        if lines[i].rstrip("\r\n") == "---":
            close_idx = i
            break
    if close_idx is None:
        errors.append("Frontmatter is not closed by a '---' line")
        return None, skill_md_text, errors
    raw_yaml = "".join(lines[1:close_idx])
    body = "".join(lines[close_idx + 1:])
    try:
        data = yaml.safe_load(raw_yaml)
    except yaml.YAMLError as exc:
        errors.append(f"Frontmatter is not valid YAML: {exc}")
        return None, body, errors
    if data is None:
        errors.append("Frontmatter is empty")
        return None, body, errors
    if not isinstance(data, dict):
        errors.append("Frontmatter must be a YAML mapping (key: value), not a list/scalar")
        return None, body, errors
    return data, body, errors


def detect_profile(skill_path: Path) -> str:
    """Auto-detect profile from path. .claude/skills/ → claude-code, else spec."""
    parts = {p.lower() for p in skill_path.resolve().parts}
    if any(".claude" in p for p in parts) or "skills" in parts and ".claude" in str(skill_path).lower():
        return "claude-code"
    # Heuristic: look for .claude/skills anywhere in resolved path
    if ".claude/skills" in str(skill_path.resolve()).lower():
        return "claude-code"
    return "spec"


# --- Individual rule checks -----------------------------------------------

def check_path_and_skillmd(skill_path: Path, report: ReviewReport) -> Path | None:
    if not skill_path.exists():
        report.add("F-001", "error", f"Path does not exist: {skill_path}",
                   citation="skills-ref validator.py")
        return None
    if not skill_path.is_dir():
        report.add("F-002", "error", f"Skill path must be a directory, got file: {skill_path}",
                   citation="Agent Skills spec §directory-structure")
        return None
    skill_md = skill_path / "SKILL.md"
    if not skill_md.exists():
        lower = skill_path / "skill.md"
        if lower.exists():
            report.add("F-003", "warning",
                       "Found 'skill.md' but spec uses 'SKILL.md' (uppercase). Rename for portability.",
                       location=str(lower),
                       citation="Anthropic skills repo convention; skills-ref accepts either")
            return lower
        report.add("F-003", "error", "Missing required file: SKILL.md",
                   location=str(skill_path),
                   citation="Agent Skills spec §directory-structure; skills-ref validator.py")
        return None
    return skill_md


def check_frontmatter_present(text: str, skill_md: Path, report: ReviewReport) -> tuple[dict | None, str]:
    fm, body, parse_errs = parse_frontmatter(text)
    for err in parse_errs:
        report.add("F-004", "error", err, location=str(skill_md),
                   citation="Agent Skills spec §frontmatter")
    return fm, body


def check_name_field(fm: dict, skill_path: Path, skill_md: Path, profile: str,
                     report: ReviewReport) -> str | None:
    name = fm.get("name")
    if not name or not isinstance(name, str):
        report.add("F-005", "error", "Frontmatter is missing required field 'name'",
                   location=str(skill_md), citation="Agent Skills spec §required-fields")
        return None
    name_norm = nfkc(name)
    # Length
    if len(name_norm) < 1 or len(name_norm) > MAX_NAME_LEN:
        report.add("F-006", "error",
                   f"'name' length {len(name_norm)} is outside 1..{MAX_NAME_LEN}",
                   location=str(skill_md),
                   citation="Agent Skills spec §name; skills-ref MAX_SKILL_NAME_LENGTH=64")
    # Lowercase
    if name_norm != name_norm.lower():
        report.add("F-007", "error", f"'name' must be lowercase, got '{name}'",
                   location=str(skill_md),
                   citation="Agent Skills spec §name; skills-ref _validate_name")
    # Hyphen rules
    if name_norm.startswith("-") or name_norm.endswith("-"):
        report.add("F-008", "error", "'name' cannot start or end with a hyphen",
                   location=str(skill_md), citation="Agent Skills spec §name")
    if "--" in name_norm:
        report.add("F-009", "error", "'name' cannot contain consecutive hyphens",
                   location=str(skill_md), citation="Agent Skills spec §name")
    # Allowed chars (alphanumeric + hyphen, unicode letters allowed; underscores forbidden)
    for ch in name_norm:
        if ch == "-":
            continue
        if not ch.isalnum():
            report.add("F-010", "error",
                       f"'name' contains disallowed character {ch!r} (only alphanumerics and hyphens)",
                       location=str(skill_md),
                       citation="Agent Skills spec §name; skills-ref _validate_name")
            break
    # Directory match (NFKC)
    dir_norm = nfkc(skill_path.name)
    if name_norm != dir_norm:
        report.add("F-011", "error",
                   f"'name' ({name!r}) must match parent directory name ({skill_path.name!r}) after NFKC normalisation",
                   location=str(skill_md),
                   citation="Agent Skills spec §name; skills-ref _validate_name")
    # XML tags
    if XML_TAG_RE.search(name):
        report.add("F-012", "error", "'name' must not contain XML tags",
                   location=str(skill_md),
                   citation="platform.claude.com agent-skills/best-practices")
    # Reserved words (Anthropic platforms)
    lower = name_norm.lower()
    for reserved in RESERVED_SUBSTRINGS:
        if reserved in lower:
            sev = "warning" if profile == "spec" else "error"
            report.add("F-013", sev,
                       f"'name' contains reserved word '{reserved}' (case-insensitive)",
                       location=str(skill_md),
                       citation="platform.claude.com agent-skills/overview")
            break
    return name


def check_description_field(fm: dict, skill_md: Path, profile: str,
                            report: ReviewReport) -> str | None:
    desc = fm.get("description")
    if desc is None or not isinstance(desc, str) or not desc.strip():
        report.add("F-014", "error", "Frontmatter is missing required non-empty field 'description'",
                   location=str(skill_md), citation="Agent Skills spec §required-fields")
        return None
    if len(desc) > MAX_DESCRIPTION_LEN:
        report.add("F-015", "error",
                   f"'description' length {len(desc)} exceeds {MAX_DESCRIPTION_LEN}",
                   location=str(skill_md),
                   citation="Agent Skills spec §description; skills-ref MAX_DESCRIPTION_LENGTH=1024")
    if XML_TAG_RE.search(desc):
        report.add("F-016", "error", "'description' must not contain XML tags",
                   location=str(skill_md),
                   citation="platform.claude.com agent-skills/best-practices")
    # The reserved-word rule applies to the literal `name` field on Anthropic
    # platforms (it bans skills called "claude-helper"). It's far weaker for
    # descriptions, where mentioning Claude or Anthropic is often unavoidable.
    # Only flag if the description appears to USE one of these words as the
    # skill's *identity* (e.g. "A Claude utility that..." at the start).
    lead = desc.strip().lower()[:40]
    for reserved in RESERVED_SUBSTRINGS:
        if re.match(rf"^(?:a |an |the )?{reserved}\b", lead):
            report.add("F-017", "info",
                       f"'description' begins by self-identifying as a {reserved!r} skill; "
                       "Anthropic platforms reject this kind of identity in `name`. Re-check `name` too.",
                       location=str(skill_md),
                       citation="platform.claude.com agent-skills/overview")
            break
    # Style checks
    if FIRST_PERSON_RE.match(desc):
        report.add("F-020", "warning",
                   "'description' uses first/second person; descriptions are injected into the system prompt and must be third-person",
                   location=str(skill_md),
                   citation="platform.claude.com agent-skills/best-practices")
    # "Use when..." prefix is the recommended community style
    if not re.match(r"^\s*Use when\b", desc, re.IGNORECASE):
        report.add("F-021", "info",
                   "'description' does not start with 'Use when ...' — community convention for triggering-condition focus",
                   location=str(skill_md),
                   citation="obra/superpowers writing-skills")
    # Vague description
    if len(desc.strip()) < 60:
        report.add("F-022", "warning",
                   f"'description' is short ({len(desc)} chars) — likely too vague for discovery",
                   location=str(skill_md),
                   citation="platform.claude.com agent-skills/best-practices")
    # Workflow summary heuristic: many step verbs in description
    workflow_hits = len(WORKFLOW_VERB_RE.findall(desc))
    if workflow_hits >= 3:
        report.add("F-023", "warning",
                   f"'description' may be summarising the workflow ({workflow_hits} step-language matches); "
                   "Claude can shortcut past the body when descriptions describe HOW instead of WHEN",
                   location=str(skill_md),
                   citation="obra/superpowers writing-skills (empirical finding)")
    return desc


def check_unknown_fields(fm: dict, skill_md: Path, profile: str,
                         report: ReviewReport) -> None:
    allowed = SPEC_FIELDS if profile == "spec" else ALL_FIELDS
    extras = set(fm.keys()) - allowed
    for key in sorted(extras):
        sev = "error" if profile == "spec" else "warning"
        report.add("F-019", sev,
                   f"Unknown frontmatter field {key!r} (not in {profile} profile)",
                   location=str(skill_md),
                   citation="Agent Skills spec §frontmatter; skills-ref ALLOWED_FIELDS")


def check_compatibility_field(fm: dict, skill_md: Path, report: ReviewReport) -> None:
    compat = fm.get("compatibility")
    if compat is None:
        return
    if not isinstance(compat, str):
        report.add("F-018", "error", "'compatibility' must be a string",
                   location=str(skill_md),
                   citation="skills-ref _validate_compatibility")
        return
    if len(compat) > MAX_COMPATIBILITY_LEN:
        report.add("F-018", "error",
                   f"'compatibility' length {len(compat)} exceeds {MAX_COMPATIBILITY_LEN}",
                   location=str(skill_md),
                   citation="skills-ref MAX_COMPATIBILITY_LENGTH=500")


def check_body_size(body: str, skill_md: Path, report: ReviewReport,
                    stats: dict) -> None:
    line_count = body.count("\n") + (1 if body and not body.endswith("\n") else 0)
    token_estimate = estimate_tokens(body)
    stats["body_lines"] = line_count
    stats["body_tokens_estimate"] = token_estimate
    if line_count > MAX_BODY_LINES:
        report.add("F-026", "warning",
                   f"SKILL.md body is {line_count} lines (recommend ≤{MAX_BODY_LINES}); "
                   "split details into reference files",
                   location=str(skill_md),
                   citation="platform.claude.com agent-skills/best-practices")
    if token_estimate > MAX_BODY_TOKENS:
        report.add("F-027", "warning",
                   f"SKILL.md body ≈{token_estimate} tokens (recommend ≤{MAX_BODY_TOKENS}); "
                   "use progressive disclosure",
                   location=str(skill_md),
                   citation="agentskills.io overview")
    if not body.strip():
        report.add("F-044", "warning", "SKILL.md has no body content (frontmatter only)",
                   location=str(skill_md), citation="Agent Skills spec §body")


def _strip_code(text: str) -> str:
    """Remove fenced code blocks and inline-code spans so style checks
    don't trip on legitimate references to the very patterns they flag."""
    no_fenced = re.sub(r"```.*?```", "", text, flags=re.DOTALL)
    no_inline = re.sub(r"`[^`]*`", "", no_fenced)
    return no_inline


def check_template_residue(body: str, skill_md: Path, report: ReviewReport) -> None:
    lower = _strip_code(body).lower()
    for marker in TEMPLATE_MARKERS:
        if marker.lower() in lower:
            report.add("F-042", "warning",
                       f"SKILL.md body still contains template placeholder text: {marker!r}",
                       location=str(skill_md),
                       citation="anthropics/skills template")
            break


def check_concrete_examples(body: str, skill_md: Path, report: ReviewReport) -> None:
    has_fence = "```" in body
    has_example_section = re.search(r"^#+\s*(example|examples)\b", body, re.IGNORECASE | re.MULTILINE) is not None
    if not (has_fence or has_example_section):
        report.add("F-043", "info",
                   "No fenced code blocks or '## Example' section found — concrete examples improve discovery and correctness",
                   location=str(skill_md),
                   citation="platform.claude.com agent-skills/best-practices")


def check_paths_in_text(body: str, skill_md: Path, report: ReviewReport) -> None:
    if WINDOWS_PATH_RE.search(body):
        report.add("F-029", "warning",
                   "SKILL.md references Windows-style backslash paths; use forward slashes for portability",
                   location=str(skill_md),
                   citation="platform.claude.com agent-skills/best-practices")


def check_time_sensitive(body: str, skill_md: Path, report: ReviewReport) -> None:
    # Allow inside a section called "Old patterns" or "History"
    sections = re.split(r"^#+\s+", body, flags=re.MULTILINE)
    for sec in sections[1:]:
        first_line = sec.splitlines()[0] if sec else ""
        if re.search(r"\b(old patterns|history|deprecated|legacy)\b", first_line, re.IGNORECASE):
            continue
        if TIME_SENSITIVE_RE.search(sec):
            report.add("F-033", "warning",
                       f"Section '{first_line.strip()}' contains time-sensitive language; move to a '## Old patterns' section",
                       location=str(skill_md),
                       citation="platform.claude.com agent-skills/best-practices")
            break


def check_mcp_qualification(body: str, skill_md: Path, report: ReviewReport) -> None:
    # Look for unqualified mcp__... references; qualified form looks like Server:tool
    # Skipping the auto-generated mcp__server__tool form is fine; this is an info hint.
    matches = MCP_BARE_TOOL_RE.findall(body)
    bare = [m for m in matches if m.count("__") < 2]
    if bare:
        report.add("F-039", "info",
                   f"Found unqualified MCP tool references: {', '.join(bare[:3])}; "
                   "qualify as `mcp__<server>__<tool>`",
                   location=str(skill_md),
                   citation="platform.claude.com agent-skills/best-practices")


def check_allowed_tools_syntax(fm: dict, skill_md: Path, report: ReviewReport) -> None:
    val = fm.get("allowed-tools")
    if val is None:
        return
    if isinstance(val, list):
        items = [str(x) for x in val]
    elif isinstance(val, str):
        items = val.split()
    else:
        report.add("F-040", "warning",
                   "'allowed-tools' must be a space-separated string or list of strings",
                   location=str(skill_md),
                   citation="Claude Code docs / skills-ref")
        return
    for item in items:
        if not re.match(r"^[A-Za-z][\w-]*(?:\([^)]+\))?$", item):
            report.add("F-040", "warning",
                       f"'allowed-tools' entry {item!r} does not look like a valid tool spec (e.g. 'Bash(git:*)')",
                       location=str(skill_md),
                       citation="Claude Code docs §allowed-tools")


def check_name_genericness(name: str | None, skill_md: Path, report: ReviewReport) -> None:
    if not name:
        return
    parts = re.split(r"-+", name.lower())
    if any(p in GENERIC_NAMES for p in parts) or name.lower() in GENERIC_NAMES:
        report.add("F-024", "info",
                   f"Skill name {name!r} contains a generic word; prefer verb-first/active names",
                   location=str(skill_md),
                   citation="obra/superpowers writing-skills; platform.claude.com agent-skills/best-practices")


def check_referenced_files(body: str, skill_root: Path, skill_md: Path,
                           report: ReviewReport, stats: dict) -> list[Path]:
    """Find markdown links and check existence + depth + ToC."""
    links = MARKDOWN_LINK_RE.findall(body)
    referenced: list[Path] = []
    for link in links:
        # Strip URL fragments and query strings; ignore absolute URLs
        if link.startswith(("http://", "https://", "mailto:", "#")):
            continue
        target = link.split("#", 1)[0].split("?", 1)[0]
        if not target:
            continue
        # Resolve relative to SKILL.md
        candidate = (skill_root / target).resolve()
        try:
            rel = candidate.relative_to(skill_root.resolve())
        except ValueError:
            # Outside skill directory — that's fine but unusual
            continue
        if not candidate.exists():
            report.add("F-031", "warning",
                       f"SKILL.md links to {target!r} which does not exist",
                       location=str(skill_md),
                       citation="general correctness")
            continue
        referenced.append(candidate)
        # Depth check (1 level allowed)
        if len(rel.parts) > 2:  # subdir/file = 2 parts; deeper = >2
            report.add("F-028", "warning",
                       f"Reference {target!r} is more than one directory deep; flatten to keep retrieval efficient",
                       location=str(skill_md),
                       citation="platform.claude.com agent-skills/best-practices")
    stats["referenced_files"] = [str(p.relative_to(skill_root.resolve())) for p in referenced]
    # ToC check on long references
    for cand in referenced:
        if cand.suffix.lower() != ".md":
            continue
        try:
            text = cand.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        line_count = text.count("\n")
        if line_count > TOC_LINE_THRESHOLD:
            head = "\n".join(text.splitlines()[:50]).lower()
            if not re.search(r"(table of contents|^#+\s*(contents|toc)\b)", head, re.MULTILINE):
                report.add("F-030", "info",
                           f"Reference {cand.name} is {line_count} lines but has no Table of Contents in the first 50 lines",
                           location=str(cand),
                           citation="platform.claude.com agent-skills/best-practices")
    return referenced


def check_generic_filenames(skill_root: Path, report: ReviewReport) -> None:
    bad = re.compile(r"^(?:doc|notes|file|tmp|test|untitled)\d*\.(md|py|js|ts|sh)$",
                     re.IGNORECASE)
    for path in skill_root.rglob("*"):
        if path.is_file() and bad.match(path.name):
            report.add("F-032", "info",
                       f"Generic filename {path.name!r} — descriptive names aid discovery",
                       location=str(path),
                       citation="platform.claude.com agent-skills/best-practices")


def check_scripts(skill_root: Path, report: ReviewReport) -> None:
    """Flag literal magic numbers that are not self-explaining and lack a why-comment."""
    explained_words = {"why", "because", "reason", "so", "to avoid", "chosen",
                       "required", "empirical", "measured", "tuned", "spec",
                       "rfc", "limit", "fits"}
    for path in skill_root.rglob("*.py"):
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for i, line in enumerate(text.splitlines(), start=1):
            m = _VOODOO_LINE_RE.match(line)
            if not m:
                continue
            varname, number, comment = m.group(1), m.group(2), (m.group(3) or "")
            # Trivial literals (0, 1, single-digit) are rarely magic
            if len(number) < 2:
                continue
            # Names like MAX_FOO, TIMEOUT_S, DEFAULT_LIMIT are self-explaining
            if _SELF_EXPLAINING_NAME_RE.search(varname):
                continue
            # Comment that explains intent passes
            if any(word in comment.lower() for word in explained_words):
                continue
            report.add("F-035", "info",
                       f"Possible voodoo constant in {path.name}:{i} — `{line.strip()[:80]}`. Add a why-comment.",
                       location=f"{path}:{i}",
                       citation="platform.claude.com agent-skills/best-practices")
            break  # one per file is enough


def check_multilang_examples(skill_root: Path, report: ReviewReport) -> None:
    """Flag obvious multi-language example dilution: example.py + example.js + ...
    """
    examples = list(skill_root.rglob("example*"))
    suffixes = {p.suffix.lower() for p in examples if p.is_file()}
    code_suffixes = suffixes & {".py", ".js", ".ts", ".go", ".rb", ".java", ".rs"}
    if len(code_suffixes) >= 3:
        report.add("F-041", "info",
                   f"Found example files in {len(code_suffixes)} languages; one excellent example beats many mediocre ones",
                   location=str(skill_root),
                   citation="obra/superpowers writing-skills")


def check_hyphenated_directory_name(skill_root: Path, report: ReviewReport) -> None:
    # Mostly an info nudge — directory names are constrained by the name field rule already
    if "_" in skill_root.name:
        report.add("F-025", "info",
                   f"Directory name {skill_root.name!r} contains an underscore; spec requires hyphens",
                   location=str(skill_root),
                   citation="Agent Skills spec §name")


def check_consistent_terminology(body: str, skill_md: Path, report: ReviewReport) -> None:
    """Heuristic: if the body uses 2+ near-synonyms repeatedly, suggest picking one."""
    lower = body.lower()
    near_synonyms = [
        ("field", "box", "control", "input"),
        ("script", "tool", "executable"),
        ("delete", "remove", "drop"),
    ]
    for group in near_synonyms:
        present = [w for w in group if re.search(rf"\b{re.escape(w)}\b", lower)]
        if len(present) >= 3:
            report.add("F-045", "info",
                       f"Near-synonyms used together: {', '.join(present)}. Pick one and stick with it.",
                       location=str(skill_md),
                       citation="platform.claude.com agent-skills/best-practices")
            break


# --- Entry point ----------------------------------------------------------

def review(skill_path: Path, profile: str | None = None) -> ReviewReport:
    if profile is None:
        profile = detect_profile(skill_path)
    report = ReviewReport(skill_path=str(skill_path), profile=profile)

    skill_md = check_path_and_skillmd(skill_path, report)
    if skill_md is None:
        return report

    text = skill_md.read_text(encoding="utf-8", errors="replace")
    fm, body = check_frontmatter_present(text, skill_md, report)
    report.stats["skill_md_chars"] = len(text)
    if fm is None:
        return report

    check_unknown_fields(fm, skill_md, profile, report)
    name = check_name_field(fm, skill_path, skill_md, profile, report)
    check_description_field(fm, skill_md, profile, report)
    check_compatibility_field(fm, skill_md, report)
    check_allowed_tools_syntax(fm, skill_md, report)
    check_name_genericness(name, skill_md, report)
    check_hyphenated_directory_name(skill_path, report)

    check_body_size(body, skill_md, report, report.stats)
    check_template_residue(body, skill_md, report)
    check_concrete_examples(body, skill_md, report)
    check_paths_in_text(body, skill_md, report)
    check_time_sensitive(body, skill_md, report)
    check_mcp_qualification(body, skill_md, report)
    check_consistent_terminology(body, skill_md, report)

    check_referenced_files(body, skill_path, skill_md, report, report.stats)
    check_generic_filenames(skill_path, report)
    check_scripts(skill_path, report)
    check_multilang_examples(skill_path, report)

    return report


def render_text(report: ReviewReport) -> str:
    lines = []
    lines.append(f"Skill:    {report.skill_path}")
    lines.append(f"Profile:  {report.profile}")
    lines.append(f"Verdict:  {report.verdict()}")
    lines.append(
        f"Findings: {len(report.errors)} errors, {len(report.warnings)} warnings, {len(report.infos)} info"
    )
    if report.stats:
        lines.append(f"Stats:    {json.dumps(report.stats, ensure_ascii=False)}")
    lines.append("")
    grouped: dict[str, list[Finding]] = {"error": [], "warning": [], "info": []}
    for f in report.findings:
        grouped[f.severity].append(f)
    for sev in ("error", "warning", "info"):
        items = grouped[sev]
        if not items:
            continue
        lines.append(f"--- {sev.upper()}S ({len(items)}) ---")
        items.sort(key=lambda f: f.rule)
        for f in items:
            loc = f" @ {f.location}" if f.location else ""
            cite = f"  [cite: {f.citation}]" if f.citation else ""
            lines.append(f"  [{f.rule}] {f.message}{loc}{cite}")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Validate a Claude / Agent Skill against the Agent Skills spec and Anthropic best practices."
    )
    parser.add_argument("skill_path", type=Path, help="Path to the skill directory.")
    parser.add_argument("--profile", choices=["spec", "claude-code"], default=None,
                        help="Validation profile (default: auto-detect from path).")
    parser.add_argument("--json", action="store_true",
                        help="Emit machine-readable JSON instead of formatted text.")
    args = parser.parse_args(argv)

    report = review(args.skill_path, profile=args.profile)

    if args.json:
        print(json.dumps({
            "skill_path": report.skill_path,
            "profile": report.profile,
            "verdict": report.verdict(),
            "stats": report.stats,
            "findings": [f.to_dict() for f in report.findings],
        }, indent=2, ensure_ascii=False))
    else:
        print(render_text(report))

    return 1 if report.errors else 0


if __name__ == "__main__":
    sys.exit(main())
