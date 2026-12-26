# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this repository is

`harness-interview` is a single Claude Code / Codex **skill package** (Korean-language, MIT) version 0.11.0, located in the `harness-interview/` subdirectory of this repository. The skill interviews a user to decide what agent harness a project needs, freezes the decisions into `harness-seed.yaml` (or `spec-seed.yaml` for spec work), and deterministically renders harness files (`CLAUDE.md`/`AGENTS.md`, `.claude/` or `.codex/` config, hooks, `verify.sh`, rules, agents, etc.) into a target project. It is not an application: there is no build step, and all runtime code is Python 3.8+ standard library only.

Authoritative runtime instructions live in `harness-interview/SKILL.md` (the interview protocol followed by an agent) and `harness-interview/README.md` (user-facing behavior and limitations). `harness-interview/references/*.md` hold the question banks, schemas, and generation rules that `SKILL.md` points to. The latest entry in `harness-interview/CHANGELOG.md` is the single source of truth for the package version; version strings in README/SKILL prose are tested to match it.

## Common commands

Run from the package root (`harness-interview/`):

```bash
python3 -m unittest discover -s tests -v     # full suite (CI uses: python -m unittest discover -s tests)
python3 tests/test_harness.py                # single test file (all test modules have unittest.main)
python3 tests/test_harness.py HarnessTest.test_...   # single test case
python3 scripts/coverage_report.py           # line coverage via sys.settrace (stdlib only)
```

Scripts are standalone CLIs (`--help` on each). The skill protocol runs them against a target project directory:

```bash
python3 scripts/scan_repo.py .                              # Phase 0 profiler
python3 scripts/init_seed.py .                              # create seed/state only if missing
python3 scripts/validate_seed.py harness-seed.yaml          # ambiguity/decision gate
python3 scripts/render_harness.py harness-seed.yaml --project-dir . --dry-run --diff
python3 scripts/render_harness.py harness-seed.yaml --project-dir .
python3 scripts/render_harness.py harness-seed.yaml --project-dir . --reject <relpath>
python3 scripts/doctor.py .                                 # post-render integrity check (FAIL/WARN)
python3 scripts/audit_spec.py .                             # structural spec gaps (TBD/missing sections)
python3 scripts/req_check.py spec-seed.yaml [--project-dir .]
python3 scripts/render_specs.py spec-seed.yaml --project-dir . --tasks
python3 scripts/ralph_loop.py --project-dir . --dry-run
```

Requirements/gotchas: Python >= 3.8 (`_pyversion.py` enforces; `shlex.join` is the floor). PyYAML is optional — `_yaml_lite.py` is the fallback parser. All scripts call `ensure_python_version()`, which also forces UTF-8 stdout/stderr to avoid Windows cp949 crashes on Korean/em-dash output. Windows paths and Git Bash shell resolution are first-class concerns (`tests/test_windows_*.py`).

## Architecture

**Two-stage deterministic pipeline behind an interview protocol.**

1. **Skill layer (non-deterministic, agent-driven):** `SKILL.md` defines Phases 0–5 (scan → interview → seed freeze → approval gate → render → doctor). Interview dimensions/weights and question banks are in `references/interview-dimensions.md`, `spec-interview.md`, `requirement-create.md`, `requirement-grill.md`, `perspective-expansion.md`, `orchestration.md`; seed schema in `references/harness-seed-schema.md`; rendering/merge/PR/PM rules in `references/generation-rules.md`. Agents must not guess: decisions are written to `harness-seed.yaml` and all rendering reads only that seed.
2. **Script layer (deterministic, stdlib Python):** `scan_repo.py` → `init_seed.py` → `validate_seed.py` → `render_harness.py` → `doctor.py` for harnesses; `spec-seed.yaml` → `req_check.py` / `audit_spec.py` → `render_specs.py` for specs (renders requirements, SRS, architecture docs, `tasks.yaml` for the ralph loop, and `.harness/spec-snapshot.yaml`).

**Shared core modules** — changes to gate/policy rules belong here, not duplicated in callers:

- `scripts/_gate.py` — the single source of truth shared by `validate_seed.py`, `render_harness.py`, `render_specs.py`, `doctor.py`. Holds dimension weights (`HARNESS_WEIGHTS`, `SPEC_WEIGHTS`), gate thresholds (`GATE = 0.20`, gate-dimension min clarity 0.80), `evaluate()` ambiguity recomputation, `validate_seed_structure()` (all enum/type/decision/risk-acceptance/approval-evidence/PR/PM gates), normalizers (`normalize_targets`, `normalize_pr`, `normalize_pm`, `normalize_model_policy`, `normalize_implementation`, interview mode/preset), and `check_write_path()` realpath-based path-escape rejection. Generated hooks/verify and `doctor` reuse pieces of this module.
- `scripts/_spec_schema.py` — structured acceptance-criteria schema (AC/POL/MET/EXC/TEST IDs, BDD decisions and required categories) with normalization that keeps legacy string acceptance readable.
- `scripts/_yaml_guard.py` + `scripts/_yaml_lite.py` — size/depth/node/string limits and anchor-expansion guards applied to every YAML load path; fallback parser when PyYAML is absent.
- `scripts/_pyversion.py` — version check and UTF-8 stream setup for every script entrypoint.

**Renderer is the largest component** (`render_harness.py`, ~6.5k lines): it builds seed-derived instruction bodies (`CLAUDE.md` / `AGENTS.md` share one body, host sections differ), `settings.json` / `.codex/config.toml` / `.codex/hooks.json` (targets `claude-code` / `codex` / both), rules, agents, skills, `verify.sh`, CI workflow, `protect_paths` hook logic (shell parsing/expansion to detect forbidden paths and commands), and `.harness/policy.json` + `manifest.yaml` (hashes). It must never overwrite existing user files: differs → `.new` proposal (with diff/backups). Exceptions: `.harness/manifest.yaml` is rewritten each render; `settings.json` and `.codex/hooks.json` are deep-merged; `.mcp.json` additive merge; `.gitignore` line merge. Rejected `.new` proposals are recorded in `.harness/rejected.yaml` keyed by path + content hash; `--reject` exists for that. Backups under `.harness-backup/` keep the last 5.

**Templates copied into target projects** (`*_template.py`): `create_pr_template.py`, `pm_report_template.py`, `sync_issues_template.py`, `nag_on_start_template.py`, `execution_event_template.py`. Each is rendered into a standalone script (e.g. `scripts/pm_report.py`) with the seed's `pr`/`pm` config embedded via `_gate.render_pm_script`-style replacement, so they must remain single-file and stdlib-only. `pm_report_template.py` is the largest (~3.4k lines) and contains the single-file HTML dashboard/server (`--html`, `--serve` on 127.0.0.1).

**Analysis/check scripts** (heuristics, mostly report-only, non-zero exit on findings): `req_check.py` (requirement consistency: ids, duplicates, AC/BDD links, perspective coverage), `audit_spec.py` (structural gaps), `impact_check.py` (REQ `code_paths` reverse lookup from git diff), `code_map.py` (opt-in module/import graph, off by default), `reward_hack_check.py` (detects test weakening/gate-file tampering in a diff vs base/merge-base), `check_k8s_policy.py`.

**`ralph_loop.py`** — autonomous task loop: reads `tasks.yaml`, runs one ready task at a time through an agent CLI (`claude -p` / `codex exec`, prompts via stdin by default), runs `verify.sh`, optional reviewer verdict, optional read-only cross-review via Codex, reward-hack and impact checks, optional commit and PR via generated `create_pr.py`. Preflight checks the ledger, verify shell/script, agent CLI; it snapshots gate files (`verify.sh`, hooks, seed/policy) at loop start and aborts on tamper. It writes execution events to `reports/execution-events.jsonl`.

**Trust boundary conventions:** seed/spec/tasks/snapshots and all YAML inputs are untrusted (repo-committed), hence the YAML limits, structured-only `risk_acceptance`/`approval_evidence` gates, fail-closed hook parsing, and realpath write checks. Error messages and user-facing output are Korean; tests invoke scripts as subprocesses in temp directories and assert both behavior and Korean messages. When changing gate behavior, update `_gate.py` and the tests that encode the policy (e.g. `test_gate_hardening.py`, `test_security_hardening.py`, `test_review*_p*.py`, `test_ac_bdd.py`).

## Herdr 위임 규칙 ($HC_TERMINAL_ID 있을 때만)
- 시작 시 `hc --skill`을 읽고 위임·대기·보고는 `hc`로 처리한다.
- Claude: 설계·구현·테스트·PR (`gh pr create` / `gh pr checks --watch`)
- Codex: `hc run --bg`로 `codex --no-daemon` 읽기 전용 실행 (설계 검증·diff 리뷰), 끝나면 `hc send $HC_TERMINAL_ID` 보고
- CI 실패 시 로그 확인→최소 수정→push (최대 3회, 초과 시 중단·보고)
- 금지: `main` 직접 push, 자동 머지, 테스트 삭제/skip/약화, 승인 없는 배포
- 종료 전 추가 질문 없는 Codex 세션은 `hc kill` → `hc rm`