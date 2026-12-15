"""One test per row of the README checks table. Test names are the spec."""
from conftest import kinds, removed_kinds

RULE = "- Push is manual. Report the commit and stop; David pushes.\n"


# ---- whole-file checks ----

def test_path_moved_with_unique_basename_match_is_moved_ref(repo):
    repo.write({"src/voice/models.ts": "", "CLAUDE.md": "# C\n\n- see `models.ts`\n"})
    r = repo.run()
    assert kinds(r) == ["moved ref"]
    assert r.findings[0].fix == ("rewrite", [("models.ts", "src/voice/models.ts")])


def test_several_moved_paths_in_one_unit_is_one_finding(repo):
    repo.write({"src/a/x.ts": "", "src/b/y.ts": "", "CLAUDE.md": "# C\n\n- see `x.ts` and `y.ts`\n"})
    r = repo.run(do_fix=True)
    assert len(r.findings) == 1 and r.applied == 1
    assert repo.read("CLAUDE.md") == "# C\n\n- see `src/a/x.ts` and `src/b/y.ts`\n"


def test_path_moved_with_ambiguous_basename_is_ambiguous_ref(repo):
    repo.write({"a/models.ts": "", "b/models.ts": "", "CLAUDE.md": "# C\n\n- see `models.ts`\n"})
    assert kinds(repo.run()) == ["ambiguous ref"]


def test_nonexistent_path_is_dead_ref_and_deletable_when_unit_has_no_live_refs(repo):
    repo.write({"CLAUDE.md": "# C\n\n- see `docs/gone.md` for history\n"})
    r = repo.run()
    assert kinds(r) == ["dead ref"]
    assert r.findings[0].fix == ("delete",)


def test_dead_ref_beside_live_ref_is_reported_but_not_deletable(repo):
    repo.write({"src/a.py": "", "CLAUDE.md": "# C\n\n- `src/a.py` replaced `src/old.py`\n"})
    r = repo.run()
    assert kinds(r) == ["dead ref"]
    assert r.findings[0].fix is None


def test_npm_script_missing_from_package_json_is_dead_ref(repo):
    repo.write({"package.json": '{"scripts": {"test": "x"}}', "CLAUDE.md": "# C\n\n- run `npm run typecheck`\n"})
    assert kinds(repo.run()) == ["dead ref"]


def test_make_target_missing_from_makefile_is_dead_ref(repo):
    repo.write({"Makefile": "build:\n\techo\n", "CLAUDE.md": "# C\n\n- run `make deploy`\n"})
    assert kinds(repo.run()) == ["dead ref"]


def test_exact_duplicate_within_a_file_is_dup_and_later_copy_deletable(repo):
    repo.write({"CLAUDE.md": "# C\n\n- Prefer small functions over large ones always\n- Prefer small functions over large ones always\n"})
    r = repo.run()
    assert kinds(r) == ["dup"]
    assert r.findings[0].unit.start == 4 and r.findings[0].fix == ("delete",)


def test_duplicate_across_claude_and_imported_file_is_dup(repo):
    repo.write({"AGENTS.md": "# A\n\n" + RULE, "CLAUDE.md": "# C\n\n@AGENTS.md\n\n" + RULE})
    assert kinds(repo.run()) == ["dup"]


def test_duplicate_across_claude_and_unimported_agents_is_not_dup(repo):
    """The 58-line incident. AGENTS.md and CLAUDE.md are different consumers."""
    repo.write({"AGENTS.md": "# A\n\n" + RULE, "CLAUDE.md": "# C\n\n" + RULE})
    r = repo.run()
    assert kinds(r) == []
    assert r.unloaded == ["AGENTS.md"]


def test_short_units_are_never_duplicates(repo):
    repo.write({"CLAUDE.md": "# C\n\n- Be terse\n- Be terse\n"})
    assert kinds(repo.run()) == []


# ---- removed (--base) checks ----

def test_removed_rule_still_present_in_loaded_file_is_silent(repo):
    repo.write({"CLAUDE.md": "# C\n\n## A\n" + RULE + "\n## B\n" + RULE}).commit()
    repo.write({"CLAUDE.md": "# C\n\n## A\n" + RULE})
    assert removed_kinds(repo.run(base="main")) == ([], [])


def test_removed_rule_surviving_only_in_unimported_agents_is_shown(repo):
    repo.write({"AGENTS.md": "# A\n\n" + RULE, "CLAUDE.md": "# C\n\n" + RULE}).commit()
    repo.write({"CLAUDE.md": "# C\n"})
    assert removed_kinds(repo.run(base="main")) == (["removed"], [])


def test_removed_rule_surviving_in_imported_agents_is_silent(repo):
    repo.write({"AGENTS.md": "# A\n\n" + RULE, "CLAUDE.md": "# C\n\n@AGENTS.md\n\n" + RULE}).commit()
    repo.write({"CLAUDE.md": "# C\n\n@AGENTS.md\n"})
    assert removed_kinds(repo.run(base="main")) == ([], [])


def test_removed_rule_with_high_token_overlap_to_current_unit_is_edited(repo):
    repo.write({"src/t/paths.ts": "", "CLAUDE.md": "# C\n\n- No generic names; name files by content (`paths.ts`)\n"}).commit()
    repo.write({"CLAUDE.md": "# C\n\n- No generic names; name files by content (`src/t/paths.ts`)\n"})
    assert removed_kinds(repo.run(base="main")) == ([], ["edited"])


def test_removed_unit_whose_refs_are_all_dead_is_silent_cleanup(repo):
    repo.write({"CLAUDE.md": "# C\n\n- See `docs/old-arch.md` for history\n"}).commit()
    repo.write({"CLAUDE.md": "# C\n"})
    assert removed_kinds(repo.run(base="main")) == ([], ["dead refs"])


def test_removed_unit_with_no_refs_is_shown(repo):
    repo.write({"CLAUDE.md": "# C\n\n" + RULE}).commit()
    repo.write({"CLAUDE.md": "# C\n"})
    assert removed_kinds(repo.run(base="main")) == (["removed"], [])


def test_removed_unit_with_live_refs_is_shown_with_refs(repo):
    repo.write({"scripts/migrate.sh": "", "CLAUDE.md": "# C\n\n- Run `scripts/migrate.sh` before seeding\n"}).commit()
    repo.write({"CLAUDE.md": "# C\n"})
    r = repo.run(base="main")
    assert removed_kinds(r) == (["removed"], [])
    assert r.removed.shown[0].detail == "scripts/migrate.sh"


def test_removed_from_unimported_agents_is_ignored(repo):
    repo.write({"AGENTS.md": "# A\n\n" + RULE, "CLAUDE.md": "# C\n"}).commit()
    repo.write({"AGENTS.md": "# A\n"})
    assert removed_kinds(repo.run(base="main")) == ([], [])


def test_without_claude_md_every_rule_file_is_loaded(repo):
    repo.write({"AGENTS.md": "# A\n\n" + RULE}).commit()
    repo.write({"AGENTS.md": "# A\n"})
    r = repo.run(base="main")
    assert r.unloaded == [] and removed_kinds(r) == (["removed"], [])


def test_dropping_an_import_is_one_finding_not_one_per_unit(repo):
    agents = "# A\n\n" + "".join(f"- Rule number {i} about something specific here\n" for i in range(20))
    repo.write({"AGENTS.md": agents, "CLAUDE.md": "# C\n\n@AGENTS.md\n"}).commit()
    repo.write({"CLAUDE.md": "# C\n"})
    r = repo.run(base="main")
    assert removed_kinds(r) == (["unloaded file"], [])
    assert "20 units" in r.removed.shown[0].detail


def test_unknown_base_ref_fails_loudly_instead_of_reporting_nothing_removed(repo):
    import pytest
    from agentgc.run import BadRef
    repo.write({"CLAUDE.md": "# C\n\n" + RULE}).commit()
    with pytest.raises(BadRef):
        repo.run(base="master")


# ---- imported docs are checked, not just counted as loaded ----

def test_units_in_transitively_imported_doc_are_checked(repo):
    repo.write({
        "scripts/lint.sh": "",
        "CLAUDE.md": "# C\n\n@AGENTS.md\n",
        "AGENTS.md": "# A\n\n@docs/agent/style.md\n",
        "docs/agent/style.md": "- Run `scripts/lint.sh` before every commit\n- Run `scripts/lint.sh` before every commit\n- see `docs/agent/gone.md`\n",
    })
    r = repo.run()
    assert r.unloaded == []
    assert kinds(r) == ["dead ref", "dup"]


def test_rule_removed_from_imported_doc_is_reported(repo):
    repo.write({"CLAUDE.md": "# C\n\n@docs/rules.md\n", "docs/rules.md": "# R\n\n" + RULE}).commit()
    repo.write({"docs/rules.md": "# R\n"})
    shown, silent = removed_kinds(repo.run(base="main"))
    assert shown == ["removed"] and silent == []


# ---- field false positives (Kotlin/Spring repo) ----

def test_annotation_in_code_span_is_not_an_import(repo):
    repo.write({"CLAUDE.md": "# C\n\n- DTOs take `@Validated` and `@JsonIgnoreProperties`\n"})
    assert kinds(repo.run()) == []


def test_bare_annotation_outside_code_span_is_still_an_import(repo):
    repo.write({"CLAUDE.md": "# C\n\n- see @Validated\n"})
    assert kinds(repo.run()) == ["dead ref"]


def test_basename_matching_several_files_is_ambiguous_not_dead(repo):
    repo.write({"a/application.yml": "", "b/application.yml": "", "CLAUDE.md": "# C\n\n- config lives in `application.yml`\n"})
    r = repo.run()
    assert kinds(r) == ["ambiguous ref"]
    assert r.findings[0].fix is None and "a/application.yml" in r.findings[0].detail


def test_slash_token_without_extension_needs_a_real_top_dir(repo):
    repo.write({"src/x.kt": "", "CLAUDE.md": "# C\n\n- handle `tools/list` and `src/missing`\n"})
    r = repo.run()
    assert kinds(r) == ["dead ref"] and "src/missing" in r.findings[0].detail
