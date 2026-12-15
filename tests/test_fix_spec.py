from agentgc import fix


def test_fix_rewrites_moved_path_in_place(repo):
    repo.write({"src/voice/models.ts": "", "CLAUDE.md": "# C\n\n- see `models.ts` here\n"})
    r = repo.run(do_fix=True)
    assert r.applied == 1
    assert repo.read("CLAUDE.md") == "# C\n\n- see `src/voice/models.ts` here\n"


def test_fix_deletes_dead_ref_unit_and_later_dup(repo):
    repo.write({"CLAUDE.md": "# C\n\n- keep this one line here please\n- see `gone/x.md`\n- keep this one line here please\n"})
    r = repo.run(do_fix=True, delete=True)
    assert r.applied == 2
    assert repo.read("CLAUDE.md") == "# C\n\n- keep this one line here please\n"


def test_fix_refuses_mass_delete_without_force(repo):
    body = "".join(f"- see `gone/{i}.py`\n" for i in range(10))
    repo.write({"CLAUDE.md": "# C\n\n" + body})
    r = repo.run(do_fix=True, delete=True)
    assert r.applied == 0 and len(r.refused) == 1
    assert repo.read("CLAUDE.md") == "# C\n\n" + body


def test_fix_mass_delete_proceeds_with_force(repo):
    body = "".join(f"- see `gone/{i}.py`\n" for i in range(10))
    repo.write({"CLAUDE.md": "# C\n\n" + body})
    r = repo.run(do_fix=True, delete=True, force=True)
    assert r.applied == 10 and repo.read("CLAUDE.md") == "# C\n\n"


def test_breaker_ignores_small_files(repo):
    repo.write({"CLAUDE.md": "# C\n\n- see `gone/a.py`\n- see `gone/b.py`\n- see `gone/c.py`\n"})
    assert repo.run(do_fix=True, delete=True).applied == 3


def test_fix_is_noop_when_nothing_fixable(repo):
    repo.write({"CLAUDE.md": "# C\n\n- Never run deploy from a branch\n"})
    r = repo.run(do_fix=True, delete=True)
    assert r.applied == 0 and r.refused == []


def test_fix_without_delete_leaves_dead_units_and_dups_in_place(repo):
    repo.write({"src/a.py": "", "CLAUDE.md": "# C\n\n- see `a.py`\n- see `gone.py` for history\n- same rule written twice here\n- same rule written twice here\n"})
    r = repo.run(do_fix=True)
    assert r.applied == 1
    assert repo.read("CLAUDE.md") == "# C\n\n- see `src/a.py`\n- see `gone.py` for history\n- same rule written twice here\n- same rule written twice here\n"
