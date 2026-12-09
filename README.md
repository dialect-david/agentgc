# agentgc

Finds dead weight in AGENTS.md / CLAUDE.md. One command, no config, no prompts, no LLM.

```
uv tool install .        # or: python -m agentgc

agentgc                  # whole file
agentgc --base main      # also: what this branch removed from what Claude Code loads
agentgc --fix            # apply mechanical fixes; git diff is the review, git is the undo
agentgc --fix --force    # allow deleting >25% of a file (breaker trips at 8+ lines)
agentgc --verbose        # list removed units that were classed silent
```

Exit 0 clean, 1 errors. Stdlib only.

Workflow: `agentgc` → read → `agentgc --fix` → `git diff` → commit.

## Checks

Every row is a test in `tests/`. Every verdict is something the filesystem or git can verify.

| Unit | Check | Output | `--fix` |
|---|---|---|---|
| any | path moved, basename matches exactly one file | ⚠ moved ref | rewrite path |
| any | path / `npm run x` / `make x` doesn't exist | ❌ dead ref | delete unit, only if all its refs are dead |
| any | exact duplicate within the same consumer group | ❌ dup of L<n> | delete later copy |
| removed (`--base`) | same text still in a loaded file | silent | — |
| removed (`--base`) | ≥60% token overlap with a current unit | silent: edited | — |
| removed (`--base`) | all refs dead | silent: dead refs | — |
| removed (`--base`) | anything else | ⚠ removed — read it | — |

**Unit** = one bullet or one blank-line-delimited paragraph. Headings split; fenced code stays inside its unit.

**Consumer group** = the files one agent loads. Claude Code: CLAUDE.md plus transitive `@imports`.
Any other rule file is its own group. Duplicates and "still present" are judged within a group only.
AGENTS.md without an import is reported once as not loaded. With no CLAUDE.md at all, every rule file is loaded.

**Reference** = backticked token with a slash or known extension; bare prose token with both;
`@import`; `npm run x` / `yarn x` / `pnpm x`; `make x`. Not references: URLs, domains, `@scope/pkg`,
`.ts`-style extension mentions, templates, versions, `/slash-commands`, git `refs/`.

**Breaker** = `--fix` refuses to delete ≥8 lines that are also >25% of a file. `--force` overrides.

## Layout

```
agentgc/units.py    parse → Unit
agentgc/refs.py     extract refs, Repo oracle
agentgc/groups.py   consumer groups
agentgc/checks.py   Finding, check_units, check_removed
agentgc/fix.py      the only writer
agentgc/run.py      orchestration → Report
agentgc/cli.py      printing
tests/              spec, one test per table row
docs/design.md      why
```
