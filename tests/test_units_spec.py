from agentgc.units import parse


def units(text):
    return [u.text for u in parse(text, "CLAUDE.md")]


def test_bullets_are_separate_units():
    assert units("- a\n- b\n") == ["- a", "- b"]


def test_indented_continuation_belongs_to_its_bullet():
    assert units("- a\n  more a\n- b\n") == ["- a\n  more a", "- b"]


def test_paragraphs_split_on_blank_lines():
    assert units("one\n\ntwo\n") == ["one", "two"]


def test_headings_are_not_units_and_split_paragraphs():
    assert units("# H\ntext\n## H2\n- a\n") == ["text", "- a"]


def test_fenced_code_stays_inside_one_unit():
    assert units("- run:\n```\nx\n\ny\n```\n- b\n") == ["- run:\n```\nx\n\ny\n```", "- b"]


def test_norm_ignores_bullet_marker_punctuation_and_case():
    a, b = parse("- Push is Manual!\n* push is manual\n", "f")
    assert a.norm == b.norm
