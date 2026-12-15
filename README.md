# agentgc

Finds dead weight in AGENTS.md / CLAUDE.md. One command, no config, no prompts, no LLM.

```
uv tool install .        # or: python -m agentgc

agentgc                  # whole file
agentgc --base main      # also: what this branch removed from what Claude Code loads, and code symbols it deleted
agentgc --fix            # rewrite moved paths in place; git diff is the review, git is the undo
agentgc --fix --delete   # also delete dead-ref units and duplicates
agentgc --fix --delete --force   # allow deleting >25% of a file (breaker trips at 8+ lines)
agentgc --verbose        # also list ambiguous refs and removed units that were classed silent
agentgc --base main --llm   # ask Claude whether each removed unit survives in the new file
agentgc --format md         # summary + bullets, paste into a PR comment
agentgc --base main --annotate   # write a copy of the OLD file with each verdict as a comment under its rule
```

Output is grouped by what you do next, one `path:line: message` per finding so IDE terminals make it
clickable. Removed-rule lines refer to the `--base` file; `--annotate` writes that file with the verdicts
inlined as `<!-- agentgc: … -->` comments to a temp path, for a side-by-side in your editor. Unknown
`--base` ref exits 2.

Exit 0 clean, 1 errors. Stdlib only.

Workflow: `agentgc` → read → `agentgc --fix [--delete]` → `git diff` → commit.

## Checks

Every row is a test in `tests/`. Every verdict is something the filesystem or git can verify.

| Unit | Check | Output | `--fix` |
|---|---|---|---|
| any | path moved, basename matches exactly one file | ⚠ moved ref | rewrite path |
| any | path gone, basename matches several files | `--verbose` only: ambiguous ref | — |
| any | path / `npm run x` / `make x` doesn't exist | ❌ dead ref | `--delete`: unit, only if all its refs are dead |
| any | exact duplicate within the same consumer group | ❌ dup of L<n> | `--delete`: later copy |
| any (`--base`) | backticked code symbol was in the code at base, is nowhere now | ❌ dead symbol | — |
| removed (`--base`) | same text still in a loaded file | silent | — |
| removed (`--base`) | ≥60% token overlap with a current unit | silent: edited | — |
| removed (`--base`) | all refs dead | silent: dead refs | — |
| removed (`--base`) | anything else | ⚠ removed — read it | — |

**Unit** = one bullet or one blank-line-delimited paragraph. Headings split; fenced code stays inside its unit.

**Consumer group** = the files one agent loads. Claude Code: CLAUDE.md plus transitive `@imports`. Every file in the group is checked, including imported docs outside the rule-file names.
Any other rule file is its own group. Duplicates and "still present" are judged within a group only.
AGENTS.md without an import is reported once as not loaded. With no CLAUDE.md at all, every rule file is loaded.

**Reference** = backticked token with a slash or known extension; bare prose token with both;
`@import`; `npm run x` / `yarn x` / `pnpm x`; `make x`. Not references: URLs, domains, `@scope/pkg`,
`.ts`-style extension mentions, templates (incl. `...`), versions, `/slash-commands`, git `refs/`, `@imports` inside
code spans, and slash-only tokens like `tools/list` whose first segment is not a directory in the repo.
**Symbol** = backticked `CamelCase`, `snake_case`, or `@Annotation`. Checked only with `--base`: dead when
`git grep -w` finds it at the base ref and not in the working tree, rule files excluded. Grep alone can't tell
a deleted symbol from a library one, so whole-file mode never reports symbols. Build-plugin tasks (Gradle) are
never checked.

**Breaker** = `--delete` refuses to delete ≥8 lines that are also >25% of a file. `--force` overrides.

## `--llm` (optional)

For rewrites, where text matching can't pair old rules with new. Runs `claude -p` (your Claude Code
auth, no API key) once, over exactly the units the core classed as removed, against the line-numbered
new file. One JSON verdict per old rule:

| Verdict | Shown as | Meaning |
|---|---|---|
| absent | ❌ | no equivalent in the new file |
| weakened | ⚠ + cited line | present but softer, narrower, or lost its reason |
| covered | ✓ only with `--verbose` | same obligation at the cited line |
| no verdict | ⚠ | model skipped it; never assumed covered |

Spot-check a few `covered` citations; if one is wrong, distrust the run. Never part of `--fix`.

## Layout

```
agentgc/units.py    parse → Unit
agentgc/refs.py     extract refs, Repo oracle
agentgc/groups.py   consumer groups
agentgc/checks.py   Finding, check_units, check_removed
agentgc/fix.py      the only writer
agentgc/llm.py      --llm coverage audit via claude -p
agentgc/run.py      orchestration → Report
agentgc/cli.py      printing
tests/              spec, one test per table row
```
