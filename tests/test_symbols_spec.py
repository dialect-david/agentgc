"""Dead code symbols in rule text. --base only; the guard is 'was in the repo at base'."""
from agentgc.symbols import is_symbol
from conftest import kinds

RULE = "# C\n\n- Always wrap writes in `lockForMutation`, and validate with `@Validated`\n"


def test_symbol_shapes():
    assert all(is_symbol(s) for s in ["lockForMutation", "ToolPayloadValidator", "ALREADY_EXECUTED_CODES", "uq_scopeid_idx", "@Validated"])
    assert not any(is_symbol(s) for s in ["force", "Validated", "DEBUG", "src/x.kt", "a.b", "np", "ok"])


def test_symbol_deleted_since_base_is_dead(repo):
    repo.write({"src/Repo.kt": "fun lockForMutation() {}\n", "CLAUDE.md": RULE}).commit()
    repo.write({"src/Repo.kt": "fun lockForWrite() {}\n"})
    r = repo.run(base="main")
    assert kinds(r) == ["dead symbol"] and r.findings[0].detail == "lockForMutation" and r.findings[0].fix is None


def test_library_symbol_never_in_repo_is_not_dead(repo):
    repo.write({"src/Repo.kt": "fun lockForMutation() {}\n", "CLAUDE.md": RULE}).commit()
    assert kinds(repo.run(base="main")) == []


def test_symbol_only_in_rule_files_does_not_count_as_present(repo):
    repo.write({"src/Repo.kt": "fun lockForMutation() {}\n", "CLAUDE.md": RULE, "AGENTS.md": "- lockForMutation is sacred\n"}).commit()
    repo.write({"src/Repo.kt": "\n"})
    assert kinds(repo.run(base="main")) == ["dead symbol"]


def test_symbols_are_not_checked_without_base(repo):
    repo.write({"CLAUDE.md": RULE})
    assert kinds(repo.run()) == []
