"""--llm: input is the removed set, output schema is fixed, model is injectable."""
import json

from agentgc import llm
from agentgc.units import parse

RULE = "- Push is manual. Report the commit and stop; David pushes.\n"
NEVER = "- Never run deploy from a feature branch, it skips the gates\n"


def fake(verdicts):
    def run(prompt):
        return "\n".join(json.dumps({"id": i, **v}) for i, v in enumerate(verdicts))
    return run


def test_prompt_numbers_new_file_and_ids_old_units():
    old = parse(RULE + NEVER, "AGENTS.md")
    p = llm.build_prompt(old, {"AGENTS.md": "# A\n- Pushing is David's job\n"})
    assert "[0] AGENTS.md:L1" in p and "[1] AGENTS.md:L2" in p
    assert "   2 - Pushing is David's job" in p


def test_parse_ignores_noise_and_bad_verdicts():
    out = 'Sure!\n{"id": 0, "verdict": "covered", "line": 2, "note": ""}\n{"id": 1, "verdict": "maybe"}\n```'
    rows = llm.parse_rows(out)
    assert list(rows) == [0] and rows[0].line == 2


def test_absent_is_error_weakened_is_warning_covered_is_info(repo):
    repo.write({"CLAUDE.md": "# C\n\n" + RULE + NEVER + "- Prefer small functions over very large ones\n"}).commit()
    repo.write({"CLAUDE.md": "# C\n\n- Avoid deploying from branches\n"})
    r = repo.run(base="main", use_llm=True, llm_runner=fake([
        {"verdict": "absent", "line": None, "note": "push policy gone"},
        {"verdict": "weakened", "line": 3, "note": "never became avoid; gates reason lost"},
        {"verdict": "covered", "line": 3, "note": ""},
    ]))
    kinds = [(f.level, f.kind) for f in r.audit]
    assert kinds == [("ERR", "llm: absent"), ("WARN", "llm: weakened"), ("INFO", "llm: covered")]
    assert r.errors and r.errors[0].kind == "llm: absent"


def test_missing_verdict_is_flagged_not_assumed_covered(repo):
    repo.write({"CLAUDE.md": "# C\n\n" + RULE}).commit()
    repo.write({"CLAUDE.md": "# C\n"})
    r = repo.run(base="main", use_llm=True, llm_runner=lambda p: "")
    assert [f.kind for f in r.audit] == ["llm: no verdict"]


def test_llm_not_called_when_nothing_removed(repo):
    repo.write({"CLAUDE.md": "# C\n\n" + RULE}).commit()
    called = []
    repo.run(base="main", use_llm=True, llm_runner=lambda p: called.append(p) or "")
    assert called == []
