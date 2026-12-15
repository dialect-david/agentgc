"""What counts as a reference. False positives here were the main source of noise on real repos."""
from agentgc.refs import _as_path


def ticked(s):
    return _as_path(s, ticked=True)


def bare(s):
    return _as_path(s, ticked=False)


def test_backticked_path_with_slash_or_extension_is_a_ref():
    assert ticked("src/a") == "src/a" and ticked("a.py") == "a.py"


def test_bare_prose_needs_slash_and_extension():
    assert bare("src/a.py") == "src/a.py"
    assert bare("tools/models") is None and bare("AI/LLM") is None


def test_domains_and_module_paths_are_not_refs():
    assert ticked("github.com/org/repo") is None


def test_scoped_packages_and_model_ids_are_not_refs():
    assert ticked("@cloudflare/voice-*") is None
    assert ticked("@cf/cloudflare/clef-flash") is None


def test_scoped_import_with_extension_is_a_ref():
    assert ticked("@docs/x.md") == "@docs/x.md"


def test_bare_extension_mention_is_not_a_ref():
    assert ticked(".ts") is None


def test_templates_and_versions_are_not_refs():
    assert ticked("docs/README.<locale>") is None and ticked("1.2.3") is None


def test_slash_commands_and_git_refs_are_not_refs():
    assert ticked("/hooks") is None and ticked("refs/dolt/data") is None


def test_ellipsis_path_is_a_template_not_a_ref():
    assert ticked("src/test/.../conventions/*") is None
    assert bare("src/test/.../conventions/*") is None
