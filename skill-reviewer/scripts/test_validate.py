"""Smoke tests for the validator. Run with: python3 -m pytest scripts/test_validate.py

These tests confirm the validator behaves correctly on the bundled
example skills. They double as integration tests against the rule table
documented in references/rules.md.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))

import validate as v  # noqa: E402

REPO_ROOT = HERE.parent.parent
GOOD_SKILL = REPO_ROOT / "examples" / "extracting-pdf-tables"
BAD_SKILL = REPO_ROOT / "examples" / "My_Bad_Skill"


def rule_ids(report: v.ReviewReport) -> set[str]:
    return {f.rule for f in report.findings}


def test_good_skill_has_zero_findings():
    """The bundled clean example must pass with READY verdict."""
    report = v.review(GOOD_SKILL, profile="spec")
    assert report.verdict() == "READY", [
        f"{f.rule} {f.severity}: {f.message}" for f in report.findings
    ]
    assert report.errors == []
    assert report.warnings == []


def test_bad_skill_has_errors():
    report = v.review(BAD_SKILL, profile="spec")
    assert report.verdict() == "NOT READY"
    ids = rule_ids(report)
    # The flawed fixture covers these rules at minimum:
    expected = {
        "F-007",  # name not lowercase
        "F-010",  # name has underscore
        "F-019",  # unknown frontmatter field
        "F-020",  # first-person description
        "F-022",  # vague description
        "F-029",  # backslash path
        "F-031",  # broken link
        "F-033",  # time-sensitive content
        "F-042",  # unmodified template marker
    }
    missing = expected - ids
    assert not missing, f"Bad fixture should trigger {expected}, missing: {missing}"


def test_missing_skill_md(tmp_path: Path):
    report = v.review(tmp_path, profile="spec")
    assert report.verdict() == "NOT READY"
    assert "F-003" in rule_ids(report)


def test_path_does_not_exist(tmp_path: Path):
    report = v.review(tmp_path / "does-not-exist", profile="spec")
    assert "F-001" in rule_ids(report)


def test_path_is_a_file(tmp_path: Path):
    p = tmp_path / "skill.md"
    p.write_text("---\nname: x\ndescription: y\n---\n")
    report = v.review(p, profile="spec")
    assert "F-002" in rule_ids(report)


def test_name_directory_mismatch(tmp_path: Path):
    skill_dir = tmp_path / "actual-name"
    skill_dir.mkdir()
    (skill_dir / "SKILL.md").write_text(
        "---\nname: different-name\n"
        "description: Use when testing the name-directory mismatch rule for skill validation\n"
        "---\n# Body\n"
    )
    report = v.review(skill_dir, profile="spec")
    assert "F-011" in rule_ids(report)


def test_description_too_long(tmp_path: Path):
    skill_dir = tmp_path / "long-desc"
    skill_dir.mkdir()
    long_desc = "Use when " + ("x" * 2000)
    (skill_dir / "SKILL.md").write_text(
        f"---\nname: long-desc\ndescription: {long_desc}\n---\n# Body\n"
    )
    report = v.review(skill_dir, profile="spec")
    assert "F-015" in rule_ids(report)


def test_body_oversize(tmp_path: Path):
    skill_dir = tmp_path / "huge"
    skill_dir.mkdir()
    body = "\n".join(f"line {i}" for i in range(600))
    (skill_dir / "SKILL.md").write_text(
        f"---\nname: huge\ndescription: Use when testing the body length rule for skill validation\n---\n{body}\n"
    )
    report = v.review(skill_dir, profile="spec")
    assert "F-026" in rule_ids(report)


def test_claude_code_profile_accepts_extras(tmp_path: Path):
    skill_dir = tmp_path / "cc-skill"
    skill_dir.mkdir()
    (skill_dir / "SKILL.md").write_text(
        "---\n"
        "name: cc-skill\n"
        "description: Use when testing that claude-code-specific frontmatter fields are tolerated\n"
        "when_to_use: Additional context\n"
        "disable-model-invocation: false\n"
        "---\n# Body\n"
    )
    report_spec = v.review(skill_dir, profile="spec")
    report_cc = v.review(skill_dir, profile="claude-code")
    spec_ids = rule_ids(report_spec)
    cc_ids = rule_ids(report_cc)
    # Spec profile errors on unknown fields; claude-code warns but allows.
    assert "F-019" in spec_ids
    # In CC profile the warning may still appear if the user added a *truly*
    # unknown field; here all fields are recognised CC extensions, so no F-019.
    assert "F-019" not in cc_ids
    assert report_cc.verdict() in ("READY", "READY WITH WARNINGS")


def test_nfkc_normalisation_is_used(tmp_path: Path):
    """Halfwidth and fullwidth Latin letters compare equal after NFKC."""
    fullwidth_name = "ｓｋｉｌｌ"  # U+FF53 etc.
    skill_dir = tmp_path / fullwidth_name
    skill_dir.mkdir()
    (skill_dir / "SKILL.md").write_text(
        f"---\nname: skill\ndescription: Use when testing NFKC normalisation in name-directory matching\n---\n# Body\n"
    )
    report = v.review(skill_dir, profile="spec")
    assert "F-011" not in rule_ids(report), \
        "NFKC-equivalent names must be treated as matching"


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-v"]))
