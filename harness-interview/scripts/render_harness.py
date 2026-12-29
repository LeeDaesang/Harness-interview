#!/usr/bin/env python3
"""harness-seed.yaml → 프로젝트 하네스 결정적 렌더.

- 대상 호스트는 seed targets(claude-code/codex/opencode 조합,
  both=[claude-code, codex])가 정한다. 없으면 구버전 seed로 보고
  claude-code만 생성한다.
  Claude Code: CLAUDE.md, .claude/settings.json·rules·agents·skills, .mcp.json.
  Codex: AGENTS.md, .codex/config.toml, .codex/hooks.json, .agents/skills.
  OpenCode: AGENTS.md(Codex와 공유), opencode.json(permission/mcp),
  .opencode/skills·agents·plugins/harness.js. opencode.json은 병합하지
  않는다 — 기존 파일이 다르면 .new로 제안한다.
  공통(seed/policy/manifest/verify/pm/pr 스크립트/훅 스크립트)은 한 벌만 만든다.
  공통 훅 스크립트 위치는 .claude/hooks/다 (codex만인 프로젝트에도 이 경로에
  protect_paths.py/stop_verify.sh가 생기고 .codex/hooks.json이 이를 가리킨다).
  targets를 바꿔 재렌더해도 이전 호스트 잔존 파일은 자동 삭제하지 않고
  경고만 한다 (doctor WARN).
- 기존 파일은 덮어쓰지 않고 <파일>.new 로 제안한다.
  예외(직접 병합/갱신): .claude/settings.json deep merge, .codex/hooks.json
  deep merge(사용자 훅 보존, 구조 충돌 시 .new), .mcp.json additive 병합,
  .gitignore additive 병합, .harness/policy.json·manifest.yaml (기계 판독 기록).
  .codex/config.toml은 병합하지 않는다 — 기존 파일이 다르면 .new로 제안한다.
- settings.json deep merge: 기존 allow/model/미지 키 보존, deny/ask/hooks union.
  sandbox·defaultMode 등 스칼라가 충돌하면 병합 후보를 .new로 제안한다.
- .new 거부: --reject <상대경로>로 현재 .new 해시를 .harness/rejected.yaml에
  기록하고 .new를 지운다. 거부된 동일 제안은 재렌더 때 재생성하지 않고,
  제안 내용이 바뀌면 다시 제안한다.
- 모호성 게이트 + 결정 기록(permission/verification 근거) + 위험 수용
  (sandbox off/deny 비움 시 interview.risk_acceptance)을 코드로 강제한다.
  (--force는 게이트류만 명시적으로 우회한다. 타입/이름/경로 탈출 오류는
  --force로도 우회할 수 없다.)
- seed 유래 모든 출력 경로와 병합·백업·.new·policy/manifest 쓰기 경로는
  실경로(realpath) 기준 프로젝트 안에 있어야 하며, 밖을 가리키는 symlink면
  렌더를 거부한다 (프로젝트 내부 symlink는 허용).
- 기계 판독용 핵심 결정은 .harness/policy.json에 기록해 doctor가 대조한다.
- PR 자동화(pr.automation draft/ready/auto-merge)면 scripts/create_pr.py를
  생성한다. auto-merge는 위험 수용+승인자 없이는 거부한다 (_gate.py).
- 요구사항 PM(pm.mode basic/full)이면 scripts/pm_report.py를, full이면
  scripts/sync_issues.py도 생성한다. none이면 만들지 않는다.
  HTML 대시보드(docs/pm-dashboard.html)는 세션 시작 시 자동 최신화/브라우저
  열기를 하지 않는다 (v0.9.7에서 자동 열기 제거 — pm_report.py --html
  수동 생성). 같은 대시보드의 로컬 서버는 pm.dashboard_server(auto
  기본/off)가 켜지면 SessionStart 훅이 --ensure-server로 자동 실행해
  주소만 출력한다 (127.0.0.1 전용, 브라우저 자동 열기 없음, 이미 떠
  있으면 중복 실행 없음, --server-status/--stop-server로 확인·종료).
  수동 --serve와 에이전트 탭(오피스/타임라인,
  reports/execution-events.jsonl 원장)도 함께 생성된다. 일반 세션
  서브에이전트 선택 연동 훅 .claude/hooks/execution_event.py는 기본
  생성·배선하지 않는다 (템플릿은 패키지에 남아 수동 생성 가능).
  구버전 생성본이 남아 있으면 자동 삭제하지 않고 WARN만 하며,
  수동 배선은 병합 때 보존한다.
  구버전 seed의 pm.dashboard_on_start/dashboard_on_start_consent는 읽되
  무시하고 경고한다. 기존 프로젝트의 scripts/dashboard_on_start.py와
  SessionStart 배선 잔존은 감지해 안내한다 (스크립트는 자동 삭제하지 않고,
  하네스 훅 배선은 병합으로 제거된다).
  pm.nag_on_start(off/summary/detail, 선권고 summary, 구버전 seed 기본
  summary)는 scripts/nag_on_start.py를 SessionStart 훅 경로에 배선해
  기한 초과·장기 차단·담당 미정·기한 임박을 텍스트로 상기시킨다
  (항목 없으면 무출력, 텍스트 출력만이라 동의 게이트 없음).
- --dry-run: 만들 파일 목록만 출력한다.
- YAML 입력(seed/rejected.yaml)은 _yaml_guard 상한(크기 1MiB/깊이 64/
  항목 100,000/문자열 100,000자, 앵커 폭주 포함)을 거친다. PyYAML이 없으면
  내장 최소 파서(_yaml_lite)로 동작한다 (폐쇄망 대응, 같은 상한 적용).
- 승인 외부 증거(interview.approval_evidence): auto-merge/pm full이면 필수,
  그 외 없으면 WARN (doctor WARN). seed 안 기록만으로는 증거가 부족하다.
- MCP 공급망(mcp.registry, https 사내 미러): 지정하면 npx MCP 설정
  (.mcp.json/.codex/config.toml)에 --registry로 반영하고 policy.json에
  기록한다. 미지정이면 npx 자동 설치·무결성 미검증을 경고한다.
"""
import argparse
from pathlib import Path
import copy
import datetime
import difflib
import hashlib
import json
import os
import re
import shlex
import shutil
import sys
import os as _os
sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
from _pyversion import ensure_python_version  # noqa: E402
ensure_python_version()
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _yaml_guard import load_yaml_file  # noqa: E402
from _gate import (HARNESS_DIM_MIN, HARNESS_WEIGHTS, NAME_RE,
                   is_weakening_rule,
                   SeedError, agent_is_verification, agent_model_for,
                   apply_mcp_registry, check_write_path, evaluate, load_seed,
                   implementation_confirmed, mcp_registry_of,
                   normalize_implementation, normalize_interview_mode,
                   normalize_code_map_tool,
                   normalize_frontend_design_skill,
                   normalize_product_kind, PRODUCT_KIND_LABELS,
                   normalize_interview_preset, normalize_stage, normalize_ux_depth,
                   normalize_ux_design_skill,
                   normalize_model_policy,
                   normalize_pm, normalize_platform, normalize_pr, normalize_targets,
                   normalize_tdd, render_pm_script, tdd_confirmed,
                   validate_seed_structure)

# 버전 단일 원본: manifest.yaml과 policy.json에 이 값을 기록한다.
SKILL_VERSION = "0.12.25"

PRESET_PATHS = {
    "private-aks": ["k8s/**", "helm/**", "charts/**", "**/Chart.yaml"],
    "spring": ["src/**", "build.gradle*", "pom.xml"],
    "python": ["**/*.py", "pyproject.toml"],
    "vm-onprem": ["docker-compose*.yml", "compose*.yml", "**/*.sh"],
    "blank-pm": ["docs/**", "traceability.yaml"],
}

PRESETS = {
    "private-aks": {
        "rules": ("aks.md", "Private AKS 규칙",
                  ["클러스터는 private endpoint만 사용, public IP 노출 금지",
                   "이미지는 사내 ACR에서만 pull, 태그는 digest 고정",
                   "네임스페이스별 NetworkPolicy 기본 deny에서 시작",
                   "시크릿은 Key Vault 연동, 매니페스트에 평문 금지"]),
        "skills": [("aks-deploy-check", "AKS 배포 전 매니페스트·정책 점검")],
    },
    "spring": {
        "rules": ("spring.md", "Spring 규칙",
                  ["레이어 경계 준수: controller → service → repository",
                   "트랜잭션 경계는 service 계층에만",
                   "설정값은 환경변수/시크릿으로, application.yml에 비밀값 금지",
                   "API 변경 시 계약 문서와 테스트를 함께 갱신"]),
        "skills": [("api-contract-check", "API 계약 변경 영향 점검")],
    },
    "python": {
        "rules": ("python.md", "Python 규칙",
                  ["가상환경 + 잠금 파일(requirements/uv.lock) 기준으로 재현 가능하게",
                   "타입 힌트와 lint(ruff) 통과를 완료 조건에 포함",
                   "스크립트는 종료 코드와 로그를 명확히"]),
        "skills": [("python-verify", "lint·타입·테스트 일괄 검증")],
    },
    "vm-onprem": {
        "rules": ("vm-onprem.md", "VM/온프레미스 규칙",
                  ["서버 직접 수정 금지, 변경은 스크립트/플레이북으로 기록",
                   "배포 전 백업·롤백 절차 확인",
                   "방화벽/포트 변경은 승인 후, 변경 이력 기록"]),
        "skills": [("ops-change-check", "운영 변경 전 백업·롤백 점검")],
    },
    "blank-pm": {
        "rules": ("pm.md", "백지(PM) 출발 규칙",
                  ["요구사항은 REQ ID로 등록한 뒤 작업 시작",
                   "결정은 ADR로, 미결은 open question으로 명시",
                   "주간 단위로 범위·일정·리스크를 재확인"]),
        "skills": [("req-elicitation", "요구사항 인터뷰와 REQ 등록"),
                   ("srs-review", "SRS 모호성·수용 기준 검토")],
    },
}

# 알려진 MCP 서버. context7은 버전을 핀한다 (@upstash/context7-mcp@1.0.0 존재 확인).
# 무핀 패키지(npx/uvx)·이미지(docker)·원격 URL은 실행 시점에 최신 코드가
# 내려받아지거나 배포가 바뀌므로, 핀 없는 항목은 경고 + policy.json 기록
# 대상으로 취급한다 (merge_mcp 참고).
KNOWN_MCP = {
    "context7": {"command": "npx", "args": ["-y", "@upstash/context7-mcp@1.0.0"]},
}

GITIGNORE_ENTRIES = [
    "reports/*",
    "!reports/.gitkeep",
    ".harness-backup/",
    "*.new",
    ".harness/handoff.md",
    ".harness/last-verify.json",
    ".harness/code-map.json",
    # 비밀 파일은 git add -A로도 커밋되지 않게 제외한다 (훅은
    # git add .env만 막고 add -A·commit -am은 통과한다).
    # 예시 파일만 예외로 되살린다 — 순서가 중요하다.
    ".env*",
    "!.env.example",
    "!.env.sample",
    "!.env.template",
    # 대시보드 서버 상태·로그(pid 포함)도 커밋 대상이 아니다.
    ".harness/dashboard-server.json",
    ".harness/dashboard-server.log",
]

# dashboard_on_start.py는 v0.9.7에서 제거된 자동실행의 잔존 배선을
# 재렌더 병합 때 걷어내기 위해 마커에 남긴다 (새로 배선하지는 않는다).
# execution_event.py는 기본 생성하지 않는 선택 연동이라 마커에 넣지
# 않는다 — 사용자가 수동 배선한 그룹을 병합 때 걷어내면 안 된다.
HARNESS_HOOK_MARKERS = ("protect_paths.py", "precompact_handoff.py", "stop_verify.sh",
                        "dashboard_on_start.py", "nag_on_start.py")
NETWORK_TOOLS = ("WebFetch", "WebSearch")
# network ask/deny를 Bash 전송 명령에도 반영한다.
# (보호 훅 템플릿에는 렌더 때 플레이스홀더로 주입) ask는 settings ask
# 규칙(Bash(<명령>:*))이, deny는 settings deny 규칙 + 보호 훅의 명령
# 위치 차단이 담당한다. allow는 기존 동작(WebFetch/WebSearch만 allow)을
# 유지한다 — 전송 명령을 allow에 넣으면 doctor의 추가 allow 검사와
# 어긋나고, 허용 정책에서 별도 확인 규칙이 필요하지도 않다.
NETWORK_COMMANDS = ("curl", "wget", "nc", "scp", "rsync", "ncat",
                    "netcat", "socat", "sftp", "ftp", "lftp", "telnet",
                    "ssh", "aria2c")
NETWORK_BASH_ENTRIES = tuple("Bash(%s:*)" % c for c in NETWORK_COMMANDS)
# 병합 때 정책 버킷이 소유하는 항목 (기존 버킷에서 걷어내고 재배치)
NETWORK_PERMISSION_ENTRIES = NETWORK_TOOLS + NETWORK_BASH_ENTRIES
BACKUP_KEEP = 5


# ---------------------------------------------------------------- seed 접근자

def preset_names(seed):
    return seed.get("presets") or ([seed["preset"]] if seed.get("preset") else [])


def verify_enabled(seed):
    return bool(seed.get("verification", {}).get("verify_script", True))


def reviewer_enabled(seed):
    return bool(seed.get("verification", {}).get("reviewer", True))


def ci_gate_enabled(seed):
    return bool(seed.get("verification", {}).get("ci_gate", False))


def managed_enabled(seed):
    team = seed.get("team", {})
    return bool(team.get("managed_settings")) or team.get("sharing") == "managed"


def network_policy(seed):
    return seed.get("permission", {}).get("network") or "ask"


def risk_level(seed):
    return seed.get("project", {}).get("risk") or "normal"


def risk_is_high(seed):
    return risk_level(seed) in ("high", "regulated", "sensitive-data")


def targets_of(seed):
    return normalize_targets(seed)


def has_claude(seed):
    return "claude-code" in targets_of(seed)


def has_codex(seed):
    return "codex" in targets_of(seed)


def has_opencode(seed):
    return "opencode" in targets_of(seed)


def tdd_mode(seed):
    return normalize_tdd(seed)


TDD_ASK_NOTICE = (
    "구현 착수 전 확인 — TDD 모드 선택: 요구사항·스펙 문서가 확정된 뒤 "
    "첫 구현 작업에 착수하기 전에 사용자에게 TDD 모드를 묻는다. 선택지는 "
    "off / recommended(선권고) / required이고, 현재 seed 값은 기본값일 뿐 "
    "아직 확정되지 않았다. 선택 결과를 seed `verification.tdd`에 기록하고 "
    "`verification.tdd_confirmed: true`로 바꿔 재렌더한 뒤 구현을 시작한다. "
    "이미 확정된 프로젝트(tdd_confirmed: true이거나 구버전 seed에 tdd 값이 "
    "있는 경우)에는 다시 묻지 않는다 (사용자가 바꾸고 싶을 때만 변경).")

IMPLEMENTATION_ASK_NOTICE = (
    "구현 착수 전 확인 — 구현 방식 선택: 스펙 확정 게이트를 통과한 시점에 "
    "사용자에게 구현 방식을 묻는다. 선택지는 "
    "일반 구현(선권고 — 사람이 방향을 잡으며 단계마다 확인) / 랄프 루프 "
    "자율 개발(작업 원장을 반복 실행)이고, 현재 seed 값은 기본값일 뿐 "
    "아직 확정되지 않았다. 랄프 루프는 반복마다 에이전트를 새로 실행해 "
    "토큰 소모가 일반 구현보다 훨씬 크다 — 선택지 설명에 이 경고를 "
    "반드시 표시한다. 랄프를 고르면 진행 상황 보고 주기(항목 완료마다 / "
    "N회 반복마다 / 종료·중단 시에만)도 그 자리에서 묻고, 시작 전에 "
    "예상 토큰 소모·보고 주기·중단 방법(Ctrl+C 또는 반복 상한)을 안내한 "
    "뒤 진행 여부를 한 번 더 확인한다. 선택 결과를 seed "
    "`implementation.mode`(interactive|ralph)와 "
    "`implementation.ralph_report_interval`(--report-every 값: "
    "0=종료·중단 시에만, 1=매 반복, N=N회 반복마다)에 기록하고 "
    "`implementation.mode_confirmed: true`로 바꿔 재렌더한 뒤 구현을 "
    "시작한다. 이미 확정된 프로젝트(mode_confirmed: true이거나 기존 "
    "seed에 mode 값이 있는 경우)에는 다시 묻지 않는다 (사용자가 바꾸고 "
    "싶을 때만 변경).")


CROSS_REVIEW_ASK_NOTICE = (
    "구현 착수 전 확인 — 교차 리뷰 선택: 스펙 확정 게이트에서 구현 "
    "방식을 물을 때 Codex 교차 리뷰 사용 여부도 함께 묻는다. 선택지는 "
    "사용(codex, 선권고 — 로컬에 codex CLI가 있으면 사용) / 사용 안 함"
    "(off)이고, 현재 seed 값은 기본값일 뿐 아직 확정되지 않았다. 교차 "
    "리뷰는 다른 모델이 읽기 전용으로 한 번 더 보는 절차라 토큰이 "
    "추가로 들고, 실세션 동작은 아직 미검증이다 — 선택지 설명에 이 "
    "고지를 표시한다. 선택 결과를 seed `implementation.cross_review`"
    "(codex|off)에 기록하고 `implementation.cross_review_confirmed: "
    "true`로 바꿔 재렌더한 뒤 구현을 시작한다. 이미 확정된 프로젝트"
    "(cross_review_confirmed: true이거나 기존 seed에 cross_review 값이 "
    "있는 경우)에는 다시 묻지 않는다 (사용자가 바꾸고 싶을 때만 변경).")

CROSS_REVIEW_PROCEDURE = (
    "교차 리뷰(Codex, 읽기 전용): 구현과 verify를 통과한 뒤 완료 선언·"
    "PR 전에 다른 모델의 교차 리뷰를 받는다. `codex exec -s read-only` "
    "또는 `codex review --uncommitted`로 호출해 읽기 전용 리뷰만 "
    "수행하고, 코덱스에게 파일 수정 권한을 주지 않는다. 기준은 "
    "AGENTS.md/REVIEW.md 규칙과 스펙(spec-seed·요구사항 문서·수용 "
    "기준)이며, 지적마다 파일:줄 번호, 실패 시나리오, 재현 테스트를 "
    "리포트받는다. 치명적 결함(P0/P1)이 있으면 구현 쪽이 수정한 뒤 "
    "verify와 교차 리뷰를 다시 수행하되, 수정-재리뷰 루프는 최대 "
    "2라운드를 넘기지 않는다 (메인 세션 절차이며, 랄프 자동 실행은 "
    "1회뿐이다). 2라운드를 넘기거나 판정이 갈리면 사람 "
    "확인으로 넘긴다. 확정된 교차 리뷰를 수행하지 못하면(CLI 없음·"
    "실행 실패·타임아웃·빈 출력·판정 줄 없음) 랄프는 완료로 선언하지 않고 후단 단계를 "
    "pending으로 남긴 채 비정상 종료해 재실행 때 재시도하며, 메인 "
    "세션에서는 사람 확인 후 PR 요약에 교차 리뷰 미수행을 표시한다. "
    "단 시작 SHA가 없어 fallback(codex review --uncommitted)으로 돌면 "
    "판정 줄 형식은 요구하지 않고 P0/P1 토큰 검사만 하며, 비고에 "
    "fallback으로 구분해 기록한다. 빈 출력과 인코딩 깨짐(NUL·UTF-16·"
    "대체 문자 과다)은 fallback에서도 pending이다. "
    "교차 리뷰는 토큰이 추가로 들고 실세션 동작은 아직 "
    "미검증이므로, 결과를 맹신하지 않고 지적의 근거를 직접 확인한다.")

ORCHESTRATION_ASK_NOTICE = (
    "구현 착수 전 확인 — 오케스트레이션 방식 선택: 스펙 확정 게이트에서 "
    "구현 방식을 물을 때 오케스트레이션 방식도 함께 묻는다. 선택지는 "
    "순차 랄프(sequential, 선권고 — depends_on ready-set 순서로 한 "
    "작업씩 실행) / 외부 오케스트레이터 연동(external — 외부 도구가 "
    "실행하고 하네스는 spec-seed·tasks.yaml 원장과 verify·게이트 계약만 "
    "제공) / 사용 안 함(off)이고, 현재 seed 값은 기본값일 뿐 아직 "
    "확정되지 않았다. 병렬 실행과 외부 연동은 에이전트 세션이 늘어 "
    "토큰 소모가 순차보다 훨씬 크다 — 선택지 설명에 이 경고를 반드시 "
    "표시한다. 선택 결과를 seed `implementation.orchestration`"
    "(sequential|external|off)에 기록하고 "
    "`implementation.orchestration_confirmed: true`로 바꿔 재렌더한 뒤 "
    "구현을 시작한다. 이미 확정된 프로젝트(orchestration_confirmed: "
    "true이거나 기존 seed에 orchestration 값이 있는 경우)에는 다시 "
    "묻지 않는다 (사용자가 바꾸고 싶을 때만 변경).")

ORCHESTRATION_EXTERNAL_NOTICE = (
    "오케스트레이션: 외부 오케스트레이터 연동 — 실행은 외부 도구가 "
    "맡고, 원본은 spec-seed.yaml과 tasks.yaml 원장이 유지한다(외부 "
    "도구의 DB를 원본으로 삼지 않는다). 외부 도구는 tasks 원장의 "
    "id·status·depends_on·priority·acceptance를 읽고, 완료 판정은 "
    "./verify.sh 종료 코드와 reviewer 판정을 따르며, 상태 변경은 "
    "원장에 기록한다. 병렬 실행 시 owned_paths가 겹치는 작업은 "
    "순차로 강등하고, 통합은 fan-in 순차 병합 후 병합마다 verify를 "
    "다시 실행한다. 자동 merge는 하지 않고 최종 머지는 사람 승인 "
    "대기로 멈춘다. 토큰 소모가 순차보다 훨씬 크므로 상한과 중단 "
    "조건을 먼저 정한다.")


def codex_policy(seed):
    """seed 결정 → Codex .codex/config.toml 매핑 (doctor 대조 공용).

    공식 확인된 키만 쓴다: approval_policy, sandbox_mode,
    [sandbox_workspace_write] network_access.
    - autonomy ask/gated → on-request. auto → never이되, bypass 금지
      (bypass_permissions=forbidden)면 never를 쓰지 않고 on-request로 제한한다.
    - permission.sandbox 켜짐 → workspace-write, 꺼짐 → danger-full-access
      (꺼짐은 위험 수용 게이트(_gate)가 이미 강제한다).
    - network deny → false, allow → true, ask → false (ask를 표현할 확인된
      키가 없어 차단 쪽으로 제한하고 config.toml 주석으로 안내한다).
    """
    level = seed.get("autonomy", {}).get("level")
    bypass = seed.get("autonomy", {}).get("bypass_permissions", "forbidden")
    if level == "auto" and bypass != "forbidden":
        approval = "never"
    else:
        approval = "on-request"
    sandbox_on = bool(seed.get("permission", {}).get("sandbox", True))
    return {
        "approval_policy": approval,
        "sandbox_mode": "workspace-write" if sandbox_on else "danger-full-access",
        "network_access": network_policy(seed) == "allow",
    }


# OpenCode 하네스 상태 파일 (edit deny + 보호 훅 상태 차단과 같은 목록)
OPENCODE_STATE_PATHS = (
    "opencode.json", ".opencode/plugins/harness.js",
    ".claude/settings.json", ".claude/settings.local.json",
    ".codex/hooks.json", ".codex/config.toml",
    ".harness/policy.json", ".harness/manifest.yaml",
    ".harness/improvements.yaml",
    ".mcp.json", "verify.sh",
)


def opencode_policy(seed):
    """seed 결정 → OpenCode opencode.json permission 매핑 (doctor 대조 공용).

    공식 확인된 형식만 쓴다: permission 도구별 allow/ask/deny, 패턴 객체는
    마지막 매칭 규칙 승리, mcp 로컬 서버 type/command (V1 형식이며 V2가
    정규화해 읽는다). sandbox 격리는 OpenCode permission으로 표현할 수
    없어 강제하지 않는다 — 보호 플러그인+permission이 방어선이고
    한계는 AGENTS.md 호스트 절에 명시한다.
    - autonomy ask → edit/bash ask. gated → edit allow, bash ask.
      auto+bypass 허용일 때만 bash allow (금지이면 ask로 제한).
    - deny_paths는 read/edit deny, 상태 파일은 edit deny,
      deny_commands는 bash "<명령> *" deny, network는 webfetch/
      websearch와 전송 명령 bash 규칙으로 반영한다.
    """
    perm = seed.get("permission", {})
    level = seed.get("autonomy", {}).get("level")
    bypass = seed.get("autonomy", {}).get("bypass_permissions", "forbidden")
    edit_default = "ask" if level == "ask" else "allow"
    bash_default = "allow" if level == "auto" and bypass != "forbidden" \
        else "ask"
    read_rules = {"*": "allow"}
    edit_rules = {"*": edit_default}
    deny_paths = [str(path) for path in perm.get("deny_paths") or []]
    for path in deny_paths:
        read_rules[path] = "deny"
        edit_rules[path] = "deny"
        # O-1: 리터럴 .env만으로는 .env.local·하위 폴더 .env가
        # 매칭되지 않는다. OpenCode 패턴의 *는 /를 포함하므로
        # *.env·*.env.*로 넓힌다 (플러그인 미로드 시에도 deny 유지).
        if path.rstrip("/").rsplit("/", 1)[-1].lower() in (
                ".env", ".envrc"):
            stem = path.rstrip("/").rsplit("/", 1)[-1].lower()
            for pattern in ("*" + stem, "*" + stem + ".*"):
                read_rules[pattern] = "deny"
                edit_rules[pattern] = "deny"
    # 보호 훅은 deny_paths와 무관하게 .env*를 항상 막으므로
    # permission도 같은 범위를 deny한다.
    for stem in (".env", ".envrc"):
        for pattern in ("*" + stem, "*" + stem + ".*"):
            read_rules[pattern] = "deny"
            edit_rules[pattern] = "deny"
    for path in OPENCODE_STATE_PATHS:
        edit_rules[path] = "deny"
    # 예시 파일은 보호 훅과 같이 허용한다. 마지막 매칭 우선이라
    # deny 뒤에 두되, seed가 명시로 deny한 예시는 되살리지 않는다.
    for example in (".env.example", ".env.sample", ".env.template"):
        if example not in deny_paths and \
                ("*" + example) not in deny_paths:
            read_rules["*" + example] = "allow"
            edit_rules["*" + example] = "allow"
    bash_rules = {"*": bash_default}
    network = network_policy(seed)
    if network in ("ask", "deny"):
        for cmd in NETWORK_COMMANDS:
            bash_rules[f"{cmd} *"] = network
    for cmd in perm.get("deny_commands") or []:
        bash_rules[f"{cmd} *"] = "deny"
        bash_rules[str(cmd)] = "deny"
    return {
        "permission": {
            "read": read_rules,
            "edit": edit_rules,
            "bash": bash_rules,
            "webfetch": network,
            "websearch": network,
            "external_directory": "ask",
        },
        "sandbox_enforced": False,
    }


def network_rule_desc(seed):
    """network 정책의 실제 강제 방식 설명 (생성 문구 정합용).

    settings 규칙·보호 훅이 실제로 하는 일만 적는다. ask는 확인
    규칙일 뿐 차단이 아니고, deny_commands에 있는 명령은 ask보다
    차단이 우선한다.
    """
    policy = network_policy(seed)
    commands = "/".join(NETWORK_COMMANDS[:5]) + " 등 전송 명령"
    if policy == "allow":
        return ("외부 네트워크 접근 허용 (WebFetch/WebSearch allow, "
                + commands + "에도 별도 ask/deny 규칙 없음)")
    if policy == "deny":
        return ("외부 네트워크 접근 차단 (WebFetch/WebSearch와 "
                + commands + " deny 규칙, 보호 훅도 명령 위치의 "
                "전송 명령을 차단)")
    return ("외부 네트워크 접근은 확인 후 허용 (WebFetch/WebSearch와 "
            + commands + "은 settings ask 규칙으로 확인, "
            "deny_commands에 있는 명령은 차단이 우선)")


def build_guardrails(seed):
    """가드레일 bullet 목록 (호스트 중립 문구).

    CLAUDE.md/AGENTS.md 공통 본문과 .claude/rules/guardrails.md가 같은
    목록을 쓴다 — 한쪽만 바뀌어 어긋나는 일을 막는다.
    """
    cost = seed.get("cost", {})
    memory = seed.get("memory", {})
    guardrails = ["금지 경로/명령은 호스트 설정의 차단 정책과 PreToolUse 보호 훅이 강제한다. 우회 시도 금지.",
                  f"네트워크 정책은 {network_policy(seed)}다 — "
                  f"{network_rule_desc(seed)}. 정책을 우회하는 외부 전송 금지."]
    if verify_enabled(seed):
        guardrails.append("완료 선언 전 ./verify.sh 통과를 확인한다. 실행 기록은 "
                          ".harness/last-verify.json에 남으며, 기록이 없거나 오래됐으면 "
                          "통과를 최신으로 보지 않는다. REQ를 done으로 바꿀 때는 "
                          "HARNESS_EVIDENCE_SRS=<ID> ./verify.sh로 지문 일치 증거 "
                          "레코드를 남기거나 links.pr와 links.ci를 함께 남긴다 "
                          "(PR 링크만·verify 문자열만은 증거 없음 P2).")
    else:
        guardrails.append("verify.sh가 없는 프로젝트다. 완료 선언 전 seed의 테스트/린트 명령을 직접 실행해 확인한다.")
    if tdd_mode(seed) == "recommended":
        guardrails.append(
            "TDD 권고: 구현 전에 실패하는 테스트를 먼저 작성하고 실패를 확인한 뒤 "
            "최소 구현으로 통과시킨다. 건너뛰면 사유를 기록한다 (위반 시 경고 수준).")
    elif tdd_mode(seed) == "required":
        guardrails.append(
            "TDD 필수: 실패하는 테스트를 먼저 작성해 실패를 확인한 뒤에만 구현한다. "
            "단계(실패 테스트 작성→실패 확인→최소 구현→통과→리팩터)와 실패→통과 "
            "기록을 남긴다. 테스트 선행 증거가 없으면 완료로 선언하지 않는다.")
    if not tdd_confirmed(seed):
        guardrails.append(TDD_ASK_NOTICE)
    if not implementation_confirmed(seed):
        guardrails.append(IMPLEMENTATION_ASK_NOTICE)
    _impl = normalize_implementation(seed)
    if not _impl["cross_review_confirmed"]:
        guardrails.append(CROSS_REVIEW_ASK_NOTICE)
    elif _impl["cross_review"] == "codex":
        guardrails.append(CROSS_REVIEW_PROCEDURE)
    if not _impl["orchestration_confirmed"]:
        guardrails.append(ORCHESTRATION_ASK_NOTICE)
    elif _impl["orchestration"] == "external":
        guardrails.append(ORCHESTRATION_EXTERNAL_NOTICE)
    if reviewer_enabled(seed):
        guardrails.append("완료 선언 전 reviewer 판정(PASS)을 받는다. FAIL이면 보완 후 재검증.")
    if seed.get("traceability", {}).get("req_id_required"):
        guardrails.append("REQ ID 없이 작업을 시작하지 않는다. 변경·커밋에 REQ ID를 연결한다.")
    if memory.get("enabled", True):
        guardrails.append(f"메모리 파일은 {memory.get('max_lines') or '정해진'}줄 상한을 넘기지 않는다. "
                          "넘치면 오래된 항목부터 요약/삭제한다.")
    else:
        guardrails.append("메모리 비활성 프로젝트다. 별도 메모리 파일을 만들거나 누적하지 않는다.")
    if cost.get("max_turns") is not None:
        guardrails.append(f"최대 턴 {cost['max_turns']}을 넘기기 전에 진행 상황을 정리하고 보고한다.")
    _impl_caps = normalize_implementation(seed)
    if _impl_caps["ralph_max_iterations"] is not None or \
            _impl_caps["ralph_max_attempts"] is not None:
        guardrails.append(
            "비용 상한: 랄프 반복은 "
            f"최대 {_impl_caps['ralph_max_iterations']}회, 항목당 시도는 "
            f"최대 {_impl_caps['ralph_max_attempts']}회까지다. "
            "CLI 값이 더 커도 seed 상한까지만 실행하고, 상한에 닿으면 "
            "멈추고 보고한다. 반복 횟수 상한이지 토큰 금액 상한이 아니다.")
    if cost.get("require_cost_confirmation") is True:
        guardrails.append(
            "비용 확인: 랄프 실제 실행 전에는 상한을 사용자에게 쉬운 말로 "
            "보여주고 확인받은 뒤에만 --confirm-cost를 붙인다. 사용자 확인 "
            "없이 모델이 임의로 붙이지 않는다.")
    if normalize_interview_preset(seed) == "beginner":
        guardrails.append(
            "초보자 프리셋: 쉬운 말로 설명하고, 경고는 에이전트가 바로 "
            "고치는 것과 사람이 눌러야 하는 것(권한·훅 신뢰 승인)으로 "
            "나눠 안내한다. 권한 승인은 대행하지 않으며, 게이트 기준은 "
            "낮추지 않는다.")
    if cost.get("context_policy"):
        guardrails.append(f"컨텍스트 정책({cost['context_policy']})을 따르고, 압축 전 핸드오프를 남긴다.")
    if risk_is_high(seed):
        guardrails.append("고위험 프로젝트: 외부 전송·배포·데이터 삭제는 건별 승인 없이 하지 않고, "
                          "시크릿·개인정보를 코드/로그에 남기지 않는다. 승인 외부 증거"
                          "(approval_evidence)와 감리 관점 검토 기록이 필수이고, "
                          "interviewer와 approver를 분리한다 (직무 분리).")
    pr = normalize_pr(seed)
    provider = normalize_platform(seed)["provider"]
    if pr["automation"] != "none":
        kind = "MR" if provider == "gitlab" else "PR"
        guardrails.append(
            f"{kind} 자동화 단계는 {pr['automation']}다. scripts/create_pr.py로만 {kind}을 열고, "
            "단계보다 높은 동작(예: draft 단계에서 리뷰 요청/머지)을 임의로 하지 않는다.")
    pm = normalize_pm(seed)
    if pm["mode"] != "none":
        guardrails.append(
            f"요구사항 PM 모드는 {pm['mode']}다. 작업 시작/완료 시 tasks.yaml의 "
            "status와 owner/due/milestone을 갱신하고, 진행현황은 scripts/pm_report.py로 보고한다.")
        if pm["mode"] == "full":
            guardrails.append(
                "PM full 모드: spec-seed 승인(approval) 기록 없이 요구사항을 확정하지 않고, "
                f"{'GitLab' if provider == 'gitlab' else 'GitHub'} 이슈는 scripts/sync_issues.py --execute로만 만든다 (기본 dry-run).")
    guardrails.append("테스트/단언을 약화시켜 통과시키는 행위는 금지, 필요하면 보고 후 승인.")
    return guardrails


def agent_model(agent, seed, warnings):
    """frontmatter model. 기본 inherit, 승인 없는 상향도 inherit."""
    return agent_model_for(agent, seed, warnings)


def model_description(agent, seed, model=None):
    """생성 문서용 모델 설명. 상속과 승인된 티어를 구분한다."""
    model = model or agent_model_for(agent, seed)
    if model == "inherit":
        return "inherit (현재 사용자가 쓰는 모델 상속)"
    policy = normalize_model_policy(seed)
    if (agent_is_verification(agent)
            and policy["verification_upgrade_approved"]):
        return (f"{model} (승인된 검증 역할 상향: "
                f"{policy['verification_model_tier']})")
    return f"{model} (승인된 티어 구분: {agent.get('model_tier', 'standard')})"


def model_policy_lines(seed):
    """CLAUDE.md/AGENTS.md 공통 모델 정책 설명."""
    policy = normalize_model_policy(seed)
    requested = policy["model_policy"]
    effective = policy["effective_model_policy"]
    if effective == "tiered":
        first = ("- 모델 정책: tiered (명시 승인 기록 있음 — 작업 난이도별 "
                 "티어 fast=haiku/standard=sonnet/deep=opus. 승인 범위 "
                 "밖의 상위 모델은 쓰지 않는다)")
    elif requested == "tiered":
        first = ("- 모델 정책: tiered 요청이나 명시 승인 기록이 없어 현재 "
                 "사용자가 쓰는 모델 상속(inherit)으로 적용한다. 상위 "
                 "모델을 쓰려면 인터뷰에서 승인받고 "
                 "cost.model_upgrade_approval에 기록한 뒤 재렌더한다")
    elif requested == "single":
        first = ("- 모델 정책: single (구버전 표기 — 현재 사용자가 쓰는 "
                 "모델 하나로 상속, sonnet 고정 아님)")
    else:
        first = ("- 모델 정책: inherit (선권고 — 서브에이전트도 현재 "
                 "사용자가 쓰는 모델로 실행)")
    lines = [first]
    tier = policy["verification_model_tier"]
    if tier != "inherit" and policy["verification_upgrade_approved"]:
        lines.append(
            f"- 검증 역할 모델: {tier} 티어 상향 승인됨 — reviewer와 "
            "verification: true 역할에만 적용하고, 그 외 역할은 현재 "
            "모델을 상속한다")
    elif tier != "inherit":
        lines.append(
            f"- 검증 역할 모델: {tier} 티어 상향 요청이나 명시 승인이 "
            "없어 reviewer도 현재 모델을 상속한다. 현재 모델이 낮은 "
            "모델이면 reviewer 같은 검증 역할 품질이 떨어질 수 있으니, "
            "상향하려면 인터뷰에서 승인받고 seed에 기록한다")
    else:
        lines.append(
            "- 검증 역할 모델: inherit — 현재 모델이 낮은 모델이면 "
            "reviewer 같은 검증 역할 품질이 떨어질 수 있다. 검증 역할만 "
            "standard/deep로 올리려면 인터뷰에서 명시 승인받고 "
            "cost.verification_model_tier와 "
            "cost.model_upgrade_approval(scope=verification/all)에 "
            "기록한다. 승인 없으면 상위 모델을 쓰지 않는다")
    return lines


def build_policy(seed, seed_sha256, mcp_info=None):
    """doctor 대조용 기계 판독 결정 기록 (.harness/policy.json)."""
    perm = seed.get("permission", {})
    ver = seed.get("verification", {})
    cost = seed.get("cost", {})
    memory = seed.get("memory", {})
    trace = seed.get("traceability", {})
    team = seed.get("team", {})
    stack = seed.get("stack", {})
    warnings = []
    return {
        "skill_version": SKILL_VERSION,
        "seed_sha256": seed_sha256,
        "targets": targets_of(seed),
        "codex": codex_policy(seed) if has_codex(seed) else None,
        "opencode": opencode_policy(seed) if has_opencode(seed) else None,
        "project": seed.get("project", {}).get("name"),
        "risk": risk_level(seed),
        "presets": list(preset_names(seed)),
        "stack": {
            "languages": list(stack.get("languages") or []),
            "frameworks": list(stack.get("frameworks") or []),
        },
        "autonomy": {
            "level": seed.get("autonomy", {}).get("level"),
            "bypass_permissions": seed.get("autonomy", {}).get("bypass_permissions", "forbidden"),
        },
        "permission": {
            "sandbox": bool(perm.get("sandbox", True)),
            "sandbox_auto_allow": bool(perm.get("sandbox_auto_allow", False)),
            "network": network_policy(seed),
            "deny_paths": list(perm.get("deny_paths") or []),
            "deny_commands": list(perm.get("deny_commands") or []),
        },
        "verification": {
            "verify_script": verify_enabled(seed),
            "ci_gate": ci_gate_enabled(seed),
            "reviewer": reviewer_enabled(seed),
            "tdd": tdd_mode(seed),
            "tdd_confirmed": tdd_confirmed(seed),
            "review_lenses": list(ver.get("review_lenses") or []),
        },
        "implementation": normalize_implementation(seed),
        "traceability": {
            "enabled": bool(trace.get("enabled")),
            "ledger": trace.get("ledger", "traceability.yaml"),
            "adr_dir": trace.get("adr_dir", "docs/adr"),
            "req_id_required": bool(trace.get("req_id_required")),
        },
        "team": {
            "sharing": team.get("sharing"),
            "managed_settings": managed_enabled(seed),
        },
        "cost": dict(
            normalize_model_policy(seed),
            max_turns=cost.get("max_turns"),
            require_cost_confirmation=bool(
                cost.get("require_cost_confirmation") is True),
            context_policy=cost.get("context_policy"),
            reviewer_model=agent_model_for({"name": "reviewer"}, seed),
        ),
        "memory": {
            "enabled": bool(memory.get("enabled", True)),
            "max_lines": memory.get("max_lines"),
        },
        "services": [
            {"name": s.get("name"), "path": s.get("path", f"services/{s.get('name')}")}
            for s in seed.get("topology", {}).get("services") or []
            if isinstance(s, dict)
        ],
        "agents": [
            {"name": a.get("name"), "model_tier": a.get("model_tier", "standard"),
             "verification": a.get("verification") is True,
             "model": agent_model(a, seed, warnings)}
            for a in seed.get("agents") or [] if isinstance(a, dict)
        ],
        "skills": [s.get("name") for s in seed.get("skills") or [] if isinstance(s, dict)],
        "platform": normalize_platform(seed),
        "pr": normalize_pr(seed),
        "pm": normalize_pm(seed),
        "interview_mode": normalize_interview_mode(seed),
        "interview_preset": normalize_interview_preset(seed),
        "ux_depth": normalize_ux_depth(seed),
        "ux_design_skill": normalize_ux_design_skill(seed)["mode"],
        "ux_design_skill_name": normalize_ux_design_skill(seed)["name"],
        "frontend_design_skill":
            normalize_frontend_design_skill(seed)["mode"],
        "frontend_design_skill_name":
            normalize_frontend_design_skill(seed)["name"],
        "code_map_tool": normalize_code_map_tool(seed)["mode"],
        "code_map_tool_name": normalize_code_map_tool(seed)["name"],
        "product_kind": normalize_product_kind(seed)["kind"],
        "product_kind_detail": normalize_product_kind(seed)["detail"],
        "approval_evidence": (seed.get("interview") or {}).get(
            "approval_evidence") if isinstance(
            seed.get("interview"), dict) else None,
        "mcp": mcp_info or {"servers": [], "conflicts": [], "unpinned": [],
                            "registry": mcp_registry_of(seed)},
    }


# ---------------------------------------------------------------- 렌더 조각

COMMON_START = "<!-- harness:common:start — CLAUDE.md/AGENTS.md 공통 본문 (같은 렌더 소스, seed에서 재생성) -->"
COMMON_END = "<!-- harness:common:end -->"


def render_instruction_body(seed, skill_specs):
    """CLAUDE.md/AGENTS.md 공통 본문 (호스트 중립).

    두 파일이 어긋나지 않게 이 함수 하나에서 생성한다. 호스트별 차이
    (설정 파일 경로, 차단 강제 방식, 에이전트 파일 유무)는 각 파일의
    호스트 절에만 적는다.
    """
    s = seed.get("stack", {})
    perm = seed.get("permission", {})
    ver = seed.get("verification", {})
    cost = seed.get("cost", {})
    memory = seed.get("memory", {})
    lines = ["## 스택"]
    if s.get("languages"):
        lines.append(f"- 언어: {', '.join(s['languages'])}")
    if s.get("frameworks"):
        lines.append(f"- 프레임워크: {', '.join(s['frameworks'])}")
    if preset_names(seed):
        lines.append(f"- 하네스 프리셋: {', '.join(preset_names(seed))}")
    lines.append(f"- 대상 호스트(targets): {', '.join(targets_of(seed))}")
    lines += ["", "## 명령",
              f"- 빌드: `{s.get('build_cmd', 'TODO')}`",
              f"- 테스트: `{s.get('test_cmd', 'TODO')}`"]
    if s.get("lint_cmd"):
        lines.append(f"- 린트: `{s['lint_cmd']}`")
    if verify_enabled(seed):
        lines.append("- 검증 단일 진입점: `./verify.sh` (로컬 훅과 CI가 같은 스크립트 사용)")
    else:
        lines.append("- 검증: verify.sh 없음 (seed verification.verify_script=false). "
                     "위 테스트/린트 명령을 직접 실행해 확인한다. Stop 훅 자동 검증도 없다.")
    if ci_gate_enabled(seed):
        if normalize_platform(seed)["provider"] == "gitlab":
            lines.append("- CI 게이트: `.gitlab-ci.yml` (push/MR 파이프라인에서 검증 실행)")
        else:
            lines.append("- CI 게이트: `.github/workflows/harness-verify.yml` (push/PR에서 검증 실행)")
    network_desc = network_rule_desc(seed)
    lines += ["", "## 운영 규칙",
              f"- 자율성 수준: {seed['autonomy']['level']} (위험 작업: 삭제/배포/계약 변경은 승인 필요)",
              f"- 확인 우회(bypass permissions): {seed['autonomy'].get('bypass_permissions', 'forbidden')}"
              + (" — 호스트 설정에서 우회 모드 자체를 비활성화/제한했다."
                 if seed['autonomy'].get('bypass_permissions', 'forbidden') == 'forbidden'
                 else " — 일회용(disposable) 환경에서만 허용, 공유/운영 환경 금지."),
              f"- 네트워크: {network_policy(seed)} ({network_desc})",
              f"- 샌드박스: {'켜짐' if perm.get('sandbox', True) else '꺼짐 (위험 수용 기록 참조)'}",
              "- 금지 경로/명령은 호스트 설정의 차단 정책과 PreToolUse 보호 훅이 강제한다. 이 문서는 안내일 뿐이다."]
    if perm.get("deny_paths"):
        lines.append(f"- 금지 경로(deny_paths): {', '.join(perm['deny_paths'])} "
                     "(.env* 비밀 파일은 항상 차단, .env.example/.env.sample/.env.template만 허용)")
    if perm.get("deny_commands"):
        lines.append(f"- 금지 명령(deny_commands): {', '.join(perm['deny_commands'])}")
    lines.append(f"- 리스크 등급: {risk_level(seed)}")
    if risk_is_high(seed):
        lines += ["- **고위험 프로젝트**: 변경 전 승인 게이트를 거치고, 시크릿·개인정보를 "
                  "코드/로그/프롬프트에 남기지 않으며, 감사 가능한 기록(결정·승인·검증 결과)을 남긴다. "
                  "외부 전송·배포·데이터 삭제는 건별 승인 없이는 하지 않는다."]
    lines += ["", "## 가드레일"]
    lines += [f"- {g}" for g in build_guardrails(seed)]
    ux_skill = normalize_ux_design_skill(seed)
    fe_skill = normalize_frontend_design_skill(seed)
    kind = normalize_product_kind(seed)
    if normalize_ux_depth(seed) in ("simple", "detailed") or \
            ux_skill["mode"] == "auto" or fe_skill["mode"] == "auto" or \
            kind["kind"] != "unset":
        lines += ["", "## 디자인 스킬 참고"]
        if kind["kind"] != "unset":
            lines.append(
                "- 제품 종류: "
                + PRODUCT_KIND_LABELS[kind["kind"]]
                + (f" ({kind['detail']})" if kind["detail"] else "")
                + " — UX 인터뷰 질문과 파생 후보, 화면 구성은 이 "
                "종류의 분기(종류별 대표 질문·주의점)를 따른다.")
        if ux_skill["mode"] == "auto":
            lines.append(
                "- UX 설계 스킬: UX 인터뷰·요구사항 파생 때 설치된 외부 "
                "UX 설계 스킬"
                + (f"({ux_skill['name']})" if ux_skill["name"]
                   else "(예: ui-ux-pro-max)")
                + "의 스타일·팔레트·폰트·UX 규칙을 근거로 참고한다. "
                "스킬은 동봉·복사하지 않으며, 설치돼 있지 않으면 내장 "
                "질문으로 폴백해 인터뷰를 막지 않는다. 실제로 참고한 "
                "스킬 이름은 seed interview.ux_design_skill_name과 "
                "design 기록 skill에 남긴다.")
        elif ux_skill["mode"] == "none":
            lines.append(
                "- UX 설계 스킬: 참고 안 함(내장 질문만 사용).")
        if fe_skill["mode"] == "auto":
            lines.append(
                "- 화면 구성 스킬: 화면을 구현할 때 설치된 외부 화면 "
                "구성 스킬"
                + (f"({fe_skill['name']})" if fe_skill["name"]
                   else "(예: frontend-design)")
                + "을 참고해 화면 방향·구성을 잡는다. 스킬은 "
                "동봉·복사하지 않으며, 설치돼 있지 않으면 내장 규칙으로 "
                "폴백해 구현을 막지 않는다. 실제로 참고한 스킬 이름은 "
                "seed interview.frontend_design_skill_name에 남긴다.")
        elif fe_skill["mode"] == "none":
            lines.append(
                "- 화면 구성 스킬: 참고 안 함(내장 규칙만 사용).")
    code_map_tool = normalize_code_map_tool(seed)
    if code_map_tool["mode"] in ("builtin", "spannercg"):
        lines += ["", "## 코드 지도 (조언 전용)"]
        if code_map_tool["mode"] == "builtin":
            lines.append(
                "- 내장 코드 지도: 사람이 `scripts/code_map.py "
                "generate`를 수동 실행한 프로젝트에서만 import 관계 "
                "조언으로 참고한다. 기본 꺼짐·자동 생성 없음이며, "
                "낡은 지도(HEAD·작업 트리 지문 불일치)는 추론에 쓰지 "
                "않는다. 게이트·완료 판정 근거로 쓰지 않는다.")
        else:
            lines += [
                "- SpannerCG(조언 전용): 용도는 심볼·호출 경로·영향 "
                "범위(blast radius) 조회와, 팀 공용 인스턴스가 있으면 "
                "클론하지 않은 저장소까지 보는 다중 저장소 조회다. 큰 "
                "브라운필드 저장소에서 \"이 함수 바꾸면 어디가 깨지나\"를 "
                "물을 때 쓰면 좋고, 검색 몇 번으로 끝나는 작은 "
                "저장소에서는 이득이 없을 수 있다.",
                "- 동봉·자동 설치하지 않는다. 먼저 설치 여부를 확인한다"
                "(`spannercg` 명령 또는 MCP 도구 `spannercg_explore` "
                "사용 가능 여부). 없으면 아래 다운로드·설치 안내를 "
                "사용자에게 제시하고 직접 설치할지 확인한다. 임의로 "
                "설치·인덱싱·클라우드 자원 생성을 실행하지 않는다.",
                "- 다운로드: npm 패키지 `@google-cloud/spannercg`"
                "(예: `npm i -g @google-cloud/spannercg@<버전 핀>`, "
                "Node.js 22.16+ 필요), 소스·문서 "
                "https://github.com/cloudspannerecosystem/spannercg . "
                "버전은 확인한 값으로 고정하고 무핀 `npx -y` 설치는 "
                "피한다. 전역 설치기 `spannercg install`은 전역 설정을 "
                "건드리므로 프로젝트 MCP 설정 방식을 권한다.",
                "- 설치 형태: 팀 공용이면 플랫폼 팀의 Spanner "
                "Enterprise 인스턴스(과금·IAM·CI 동기화 운영)에 "
                "`spannercg connect`와 gcloud 인증으로 붙고, 로컬 "
                "단독이면 Docker Spanner Omni 컨테이너(자원 부담 큼, "
                "Windows 공식 지원 없음)가 필요하다. 어느 쪽이든 "
                "설치·인증·비용은 사용자가 결정한다.",
                "- 설치 확인 후에만 참고하고, 실제로 참고했으면 seed "
                "`interview.code_map_tool_name`에 `spannercg`를 "
                "기록한다. 설치돼 있지 않거나 사용자가 설치하지 않으면 "
                "내장 코드 지도(`scripts/code_map.py`, 수동 생성)로 "
                "폴백하고 이름은 빈 값으로 둔다. 폴백해도 구현은 "
                "막히지 않는다.",
                "- 조언 전용이다: 게이트·완료 판정·영향 목록 추론의 "
                "근거로 쓰지 않는다. 그래프는 마지막 동기화 기준이라 "
                "낡을 수 있으므로 수정 전 원본 파일을 직접 확인한다. "
                "`--store-source`는 기본 끔을 유지하고, 비밀 파일"
                "(.env류·키 파일) 제외 패턴을 `spannercg.json`에 "
                "명시해 제외를 확인하기 전에는 민감 저장소에 붙이지 "
                "않는다(MCP 조회 결과는 보호 훅을 거치지 않는다).",
            ]
    for name in preset_names(seed):
        _fname, title, bullets = PRESETS[name]["rules"]
        lines += ["", f"## 프리셋 규칙 — {title} ({name})"]
        lines += [f"- {b}" for b in bullets]
    lines += ["", "## 비용·컨텍스트 정책"]
    lines += model_policy_lines(seed)
    lines += [
              f"- 최대 턴(max_turns): {cost.get('max_turns') if cost.get('max_turns') is not None else '미정'}"
              " — 상한에 가까워지면 진행 상황을 정리하고 멈춰서 보고한다.",
              f"- 컨텍스트 정책: {cost.get('context_policy') or '미정'}"
              " — 압축 전 핸드오프(.harness/handoff.md)를 남긴다."]
    lines += ["", "## 메모리 정책"]
    if memory.get("enabled", True):
        lines.append(f"- 메모리 사용: 켜짐. 메모리 파일은 {memory.get('max_lines') or '미정'}줄 이하로 유지하고, "
                     "오래된 항목은 지우거나 요약해 상한을 넘기지 않는다.")
    else:
        lines.append("- 메모리 사용: 꺼짐. 별도 메모리 파일을 만들거나 누적하지 않는다. "
                     "필요한 맥락은 이 파일과 seed에 명시한다.")
    lines += ["", "## 검증"]
    if ver.get("review_lenses"):
        lines.append(f"- 리뷰 렌즈: {', '.join(ver['review_lenses'])} "
                     "(reviewer가 이 관점들로 판정한다)" if reviewer_enabled(seed)
                     else f"- 리뷰 렌즈: {', '.join(ver['review_lenses'])} (셀프 리뷰 관점)")
    lines.append(f"- 검증 리뷰어(reviewer): {'포함 (완료 선언 전 PASS 필요)' if reviewer_enabled(seed) else '제외'}")
    if tdd_mode(seed) == "recommended":
        lines.append("- TDD: 권고 — 실패하는 테스트를 먼저 작성하고 실패를 확인한 뒤 "
                     "구현한다. reviewer 점검 항목이며 위반 시 경고 수준이다.")
    elif tdd_mode(seed) == "required":
        lines.append("- TDD: 필수 — 실패하는 테스트 작성→실패 확인→최소 구현→통과→"
                     "리팩터 순서를 지키고 각 단계를 기록한다. 테스트 선행 증거가 "
                     "없으면 reviewer가 FAIL로 판정한다.")
    # 미확정 게이트 안내 전문은 '가드레일' 절(build_guardrails)에 한 번만
    # 싣고, 여기 검증 절에서는 요약·참조만 남긴다 (같은 파일 안 중복 축소).
    if not tdd_confirmed(seed):
        lines.append("- TDD 모드 미확정: 위 '가드레일' 절의 구현 착수 전 확인 안내를 따른다.")
    impl = normalize_implementation(seed)
    if not impl["mode_confirmed"]:
        lines.append("- 구현 방식 미확정: 위 '가드레일' 절의 구현 착수 전 확인 안내를 따른다.")
    elif impl["mode"] == "ralph":
        lines.append(
            "- 구현 방식: 랄프 루프 자율 개발 — "
            "`python3 scripts/ralph_loop.py --report-every "
            f"{impl['ralph_report_interval']}`로 실행한다 (보고 주기는 "
            "스펙 확정 게이트에서 확정). 랄프 루프는 반복마다 에이전트를 "
            "새로 실행해 토큰 소모가 일반 구현보다 훨씬 크다. 시작 전에 "
            "예상 토큰 소모·보고 주기·중단 방법(Ctrl+C 또는 반복 상한)을 "
            "안내하고 진행 여부를 한 번 더 확인한다.")
    else:
        lines.append("- 구현 방식: 일반 구현 — 사람이 방향을 잡으며 "
                     "단계마다 확인한다 (스펙 확정 게이트에서 확정).")
    if not impl["cross_review_confirmed"]:
        lines.append("- 교차 리뷰 미확정: 위 '가드레일' 절의 구현 착수 전 확인 안내를 따른다.")
    elif impl["cross_review"] == "codex":
        lines.append("- " + CROSS_REVIEW_PROCEDURE)
    else:
        lines.append("- 교차 리뷰: 사용 안 함 (스펙 확정 게이트에서 "
                     "확정). reviewer 판정과 verify 게이트로 검증한다.")
    if not impl["orchestration_confirmed"]:
        lines.append("- 오케스트레이션 미확정: 위 '가드레일' 절의 구현 착수 전 확인 안내를 따른다.")
    elif impl["orchestration"] == "external":
        lines.append("- " + ORCHESTRATION_EXTERNAL_NOTICE)
    elif impl["orchestration"] == "sequential":
        lines.append("- 오케스트레이션: 순차 랄프 — depends_on 선행이 "
                     "완료된 ready 작업만 priority 순으로 한 번에 하나씩 "
                     "실행한다 (스펙 확정 게이트에서 확정).")
    else:
        lines.append("- 오케스트레이션: 사용 안 함 (스펙 확정 게이트에서 "
                     "확정).")
    if seed.get("traceability", {}).get("enabled"):
        trace = seed["traceability"]
        lines += ["", "## 추적",
                  f"- 요구사항 추적 원장: `{trace.get('ledger', 'traceability.yaml')}`",
                  f"- 설계 결정 기록: `{trace.get('adr_dir', 'docs/adr')}/`",
                  "- REQ ID: " + ("필수 — REQ ID 없이 작업을 시작하지 않는다. 커밋/변경에 REQ ID를 연결한다."
                                   if trace.get("req_id_required")
                                   else "권장 — 가능하면 REQ ID를 연결한다.")]
    services = seed.get("topology", {}).get("services") or []
    if services:
        lines += ["", "## 서비스"]
        for svc in services:
            if isinstance(svc, dict):
                lines.append(f"- {svc.get('name')} (`{svc.get('path', 'services/' + str(svc.get('name')))}`, "
                             f"소유: {svc.get('owner', 'TODO')})")
    agents = [a for a in seed.get("agents") or [] if isinstance(a, dict)]
    if agents or reviewer_enabled(seed):
        lines += ["", "## 에이전트 역할"]
        for agent in agents:
            marker = ", 검증 역할" if agent_is_verification(agent) else ""
            lines.append(
                f"- {agent['name']} (model: {model_description(agent, seed)}{marker}): "
                f"{agent.get('role', '')}")
        if reviewer_enabled(seed):
            reviewer = {"name": "reviewer", "verification": True}
            lines.append(
                f"- reviewer (model: {model_description(reviewer, seed)}, 검증 역할): "
                "구현 결과 독립 검증. 완료 선언 전 verify를 직접 재실행하고 "
                "요구사항별 충족 여부를 근거와 함께 PASS/FAIL로 판정한다. "
                "수정은 하지 않는다.")
    if skill_specs:
        lines += ["", "## 스킬"]
        for skill in skill_specs:
            lines.append(f"- {skill['name']}: {skill.get('purpose', '')}")
    pr = normalize_pr(seed)
    provider = normalize_platform(seed)["provider"]
    if pr["automation"] != "none":
        kind = "MR" if provider == "gitlab" else "PR"
        cli = "glab" if provider == "gitlab" else "gh"
        platform_name = "GitLab" if provider == "gitlab" else "GitHub"
        stage_desc = {
            "draft": f"1단계(draft): push + Draft {kind}까지 자동, Ready 전환·리뷰 요청·머지는 사람",
            "ready": f"2단계(ready): {kind} + 리뷰어/라벨 + CI 체크 대기까지 자동, 머지는 사람",
            "auto-merge": f"3단계(auto-merge): CI 체크 통과 시 자동 머지 (위험 수용 기록 참조)",
        }[pr["automation"]]
        lines += ["", f"## {kind} 자동화 ({platform_name})",
                  f"- 단계: {stage_desc}",
                  f"- 실행: `python3 scripts/create_pr.py` (미리보기: `--dry-run`), "
                  f"베이스 `{pr['base_branch']}`, 브랜치 접두사 `{pr['branch_prefix']}`, "
                  f"머지 방식 {pr['merge_method']}",
                  f"- 전제: {platform_name} + {cli} CLI 로그인(사용자 계정 연결, 토큰은 저장하지 않음) + push 권한."]
    pm = normalize_pm(seed)
    if pm["mode"] != "none":
        mode_desc = {
            "basic": "basic: 담당·기한·마일스톤·진행현황 보고",
            "full": "full: basic + 승인 게이트 + "
                    + ("GitLab" if provider == "gitlab" else "GitHub")
                    + " Issues 연동",
        }[pm["mode"]]
        lines += ["", "## 요구사항 PM",
                  f"- 모드: {mode_desc}",
                  "- 요구사항(spec-seed)과 작업 원장(tasks.yaml)에 owner/due(YYYY-MM-DD)/"
                  "milestone/status(todo|in-progress|in-review|done|blocked)를 기록한다.",
                  f"- 진행현황: `python3 scripts/pm_report.py` (저장: `--write` → "
                  f"`{pm['report_path']}`, 기한 임박 기준 {pm['overdue_warn_days']}일). "
                  "HTML 대시보드: `python3 scripts/pm_report.py --html` → "
                  "`docs/pm-dashboard.html` (정적 파일, 생성 시점 스냅샷·실시간 아님).",
                  (f"- 대시보드 로컬 서버: dashboard_server={pm['dashboard_server']} "
                   + ("— 세션 시작 훅이 로컬 서버(127.0.0.1)를 자동 실행해 "
                      "접속 주소를 콘솔에 출력한다. 브라우저는 자동으로 "
                      "열지 않는다. 이미 떠 있으면 중복 실행하지 않고, "
                      "다른 프로젝트가 기본 포트를 쓰면 다음 포트를 쓴다. "
                      "상태 확인 `python3 scripts/pm_report.py "
                      "--server-status`, 종료 `python3 scripts/pm_report.py "
                      "--stop-server`. 끄려면 seed pm.dashboard_server를 "
                      "off로 바꾸고 재렌더한다 (이미 떠 있는 서버는 "
                      "--stop-server로 종료). "
                      if pm["dashboard_server"] == "auto" else
                      "— 세션 시작 시 로컬 서버를 자동 실행하지 않는다. "
                      "필요할 때 `python3 scripts/pm_report.py --serve`로 "
                      "띄워 주소(http://127.0.0.1:8765/)로 접속한다. "
                      "브라우저는 자동으로 열지 않으며 수동 서버 종료는 "
                      "Ctrl+C다. ")
                   + "정적 파일은 `--html`로 생성해 연다. REQ 행/노드를 "
                     "선택하면 상세 패널이 열린다."),
                  "- 에이전트 탭은 `reports/execution-events.jsonl` 원장을 "
                  "오피스/카드/타임라인으로 보여준다. 랄프 루프가 작업·"
                  "verify·reviewer·교차 리뷰·blocked·게이트·PR 단계를 "
                  "기록하며 프롬프트 본문·비밀·파일 내용은 기록하지 않는다. "
                  "일반 세션 서브에이전트는 `.claude/hooks/execution_event.py`를 "
                  "수동 생성해 SubagentStart/SubagentStop에 직접 배선한 "
                  "경우에만 표시되는 선택 연동이다 (기본 생성·배선 없음, "
                  "실세션 미검증).",
                  f"- 세션 시작 잔소리: nag_on_start={pm['nag_on_start']} "
                  "(summary=건수·가장 오래된 항목·다음 행동 한 줄, detail=항목 "
                  "목록까지, off=끔. 기한 "
                  "초과·장기 차단(3일 이상)·담당 미정·기한 임박이 없으면 "
                  "아무것도 출력하지 않는다. 끄려면 seed pm.nag_on_start를 "
                  "off로 바꾸고 재렌더)."]
        if pm["mode"] == "full":
            lines += ["- 승인 게이트: spec-seed approval(approver/approved_at) 기록 없이는 "
                      "render_specs가 거부한다.",
                      f"- {'GitLab' if provider == 'gitlab' else 'GitHub'} Issues: `python3 scripts/sync_issues.py`는 dry-run이 기본이며 "
                      "`--execute`일 때만 실제로 만든다. 계정 연결은 사용자 CLI 로그인을 쓰고 토큰은 저장하지 않는다."]
    # 직접 편집 우회 방어: 완화 문구는 승인 기록이 있어도 주입 거부.
    # 패턴 단일 원본은 improvements.WEAKENING (_gate 재노출).
    applied = [i for i in (seed.get("_improvements") or [])
               if isinstance(i, dict)
               and i.get("status") in ("approved", "applied") and i.get("rule")
               and not is_weakening_rule(i["rule"])]
    if applied:
        lines += ["", "## 자기개선 규칙 (승인됨)",
                  "<!-- IMP:START — .harness/improvements.yaml 렌더 입력, 직접 편집 금지 -->"]
        for i in applied:
            lines.append(f"<!-- {i.get('id', 'IMP')} -->")
            lines.append(f"- {i['rule']}")
        lines.append("<!-- IMP:END -->")
    lines += ["", "## 하네스 소스 오브 트루스",
              "- 결정 기록: `harness-seed.yaml` (변경 시 재인터뷰 후 갱신)",
              "- 기계 판독 정책: `.harness/policy.json` (doctor 대조용, 직접 수정 금지)",
              f"- 생성 도구 버전: harness-interview {SKILL_VERSION}"]
    return "\n".join(lines)


def render_claude_host_section(seed):
    lines = ["", "## 호스트 설정 — Claude Code",
             "- 지침 파일: `CLAUDE.md` (이 파일). 설정: `.claude/settings.json` "
             "(permissions deny/ask, sandbox, hooks 배선).",
             "- 경로 스코프 규칙: `.claude/rules/`, 전문가 에이전트: `.claude/agents/`, "
             "프로젝트 스킬: `.claude/skills/`, MCP: `.mcp.json`.",
             "- 서브에이전트 모델: 기본 model: inherit로 현재 사용자가 "
             "쓰는 모델을 상속한다. 티어 구분(fast=haiku, "
             "standard=sonnet, deep=opus)과 reviewer 등 검증 역할 상향은 "
             "seed에 명시 승인 기록이 있을 때만 frontmatter model에 "
             "반영하고, 승인 없으면 inherit로 되돌린다.",
             "- 훅: PreToolUse 보호 훅(`.claude/hooks/protect_paths.py`), "
             "PreCompact 핸드오프, Stop verify(verify_script 켜진 경우), "
             "SessionStart 대시보드 서버 자동 실행(PM dashboard_server=auto인 경우)과 "
             "잔소리(PM nag_on_start 켜진 경우). "
             "서브에이전트 실행 이벤트 훅(.claude/hooks/execution_event.py)은 "
             "기본 생성·배선하지 않는다 (수동 생성 선택 연동)."]
    if managed_enabled(seed):
        lines += ["- managed settings 배포본: `.harness/managed-settings.json` "
                  "(배포 안내는 `.harness/managed-settings.README.md`). 프로젝트 안에 있는 것만으로는 적용되지 않는다."]
    if has_codex(seed) or has_opencode(seed):
        lines.append("- Codex/OpenCode용 지침은 `AGENTS.md`에 같은 공통 본문으로 "
                     "생성된다. 한쪽만 직접 고치지 말고 seed를 바꿔 재렌더한다.")
    return lines


def render_codex_host_section(seed):
    policy = codex_policy(seed)
    lines = ["", "## 호스트 설정 — Codex",
             "- 지침 파일: `AGENTS.md` (이 파일). 설정: `.codex/config.toml`, "
             "훅: `.codex/hooks.json`, 프로젝트 스킬: `.agents/skills/`.",
             f"- config.toml 매핑: approval_policy={policy['approval_policy']}, "
             f"sandbox_mode={policy['sandbox_mode']}, "
             f"network_access={str(policy['network_access']).lower()} "
             "(seed autonomy/permission 결정에서 변환. 직접 고치지 말고 seed를 바꿔 재렌더).",
             "- 적용 전제: 프로젝트 신뢰(trust)가 필요하고, 훅은 Codex `/hooks`에서 "
             "훅 신뢰 승인을 받아야 동작한다. 승인 전에는 보호 훅이 돌지 않는다.",
             "- 훅: PreToolUse 보호 훅(`.claude/hooks/protect_paths.py` — 공통 훅 스크립트 "
             "위치이며 Bash/apply_patch 입력을 모두 검사), Stop verify"
             "(verify_script 켜진 경우), SessionStart 대시보드 서버 "
             "자동 실행(PM dashboard_server=auto인 경우)과 잔소리"
             "(PM nag_on_start 켜진 경우). 서브에이전트 실행 이벤트 훅"
             "(.claude/hooks/execution_event.py)은 기본 생성·배선하지 "
             "않는다 (수동 생성 선택 연동).",
             "- 에이전트/규칙 한계: Codex용 에이전트·경로 스코프 규칙 파일 형식은 "
             "공식 확인하지 못해 생성하지 않는다. reviewer/전문가 역할은 위 "
             "'에이전트 역할' 절의 기술로 수행하며 기본은 현재 사용자가 "
             "쓰는 모델을 그대로 사용한다. 사용자가 지정한 모델보다 상위 "
             "모델은 seed에 명시 승인 기록이 있을 때만 승인 범위 안에서 "
             "쓸 수 있고, 승인 없으면 현재 모델로 수행한다. 승인된 티어의 "
             "Codex 모델 매핑은 자동 생성하지 않으므로 필요하면 Codex "
             "설정에서 승인 범위대로 직접 지정한다."]
    if has_claude(seed):
        lines.append("- Claude Code용 지침은 `CLAUDE.md`에 같은 공통 본문으로 생성된다. "
                     "한쪽만 직접 고치지 말고 seed를 바꿔 재렌더한다.")
    return lines


def render_instruction_md(seed, skill_specs, host):
    """host: "claude-code" → CLAUDE.md, 그 외 → AGENTS.md.

    AGENTS.md는 Codex와 OpenCode가 공유한다 — targets에 있는 호스트 절을
    모두 붙인다 (한쪽만 있으면 그 절만).
    """
    p = seed["project"]
    if host == "claude-code":
        host_label = "Claude Code"
    else:
        labels = []
        if has_codex(seed):
            labels.append("Codex")
        if has_opencode(seed):
            labels.append("OpenCode")
        host_label = "/".join(labels) or "Codex"
    lines = [f"# {p['name']}", "", p.get("goal", ""), "",
             f"<!-- harness-interview {SKILL_VERSION} 생성 — {host_label} 지침. "
             "직접 수정하면 재렌더 때 .new 제안으로 돌아옵니다. 변경은 harness-seed.yaml에서 하세요. -->",
             "", COMMON_START, render_instruction_body(seed, skill_specs), COMMON_END]
    if host == "claude-code":
        lines += render_claude_host_section(seed)
    else:
        if has_codex(seed):
            lines += render_codex_host_section(seed)
        if has_opencode(seed):
            lines += render_opencode_host_section(seed)
    lines.append("")
    return "\n".join(lines)


def render_claude_md(seed, skill_specs):
    return render_instruction_md(seed, skill_specs, "claude-code")


def render_agents_md(seed, skill_specs):
    return render_instruction_md(seed, skill_specs, "codex")

def _env_deny_patterns(deny_paths):
    """Claude settings/sandbox용 .env 계열 패턴 확장.

    리터럴 .env만으로는 .env.local·하위 폴더 .env가 매칭되지
    않는다. 보호 훅은 deny_paths와 무관하게 .env*를 항상 막으므로
    settings도 같은 범위를 패턴으로 deny한다 (훅 미신뢰·미로드 시
    최종 방어선). Claude deny는 allow보다 우선해 .env.example류
    예외를 settings에서 되살릴 수 없다 — 예시 파일도 settings
    단계에서는 막히고, 훅 허용과 다름을 문서에 명시한다.
    seed가 명시로 deny한 예시는 그대로 둔다.
    """
    patterns = []
    for stem in (".env", ".envrc"):
        patterns += [f"**/{stem}", f"**/{stem}.*"]
    return patterns


def render_settings(seed):
    perm = seed["permission"]
    deny = []
    deny_paths = [str(p) for p in perm.get("deny_paths") or []]
    for path in deny_paths:
        deny += [f"Read({path})", f"Edit({path})", f"Write({path})"]
    for pattern in _env_deny_patterns(deny_paths):
        deny += [f"Read({pattern})", f"Edit({pattern})",
                 f"Write({pattern})"]
    deny = list(dict.fromkeys(deny))
    deny += [f"Bash({c}:*)" for c in perm.get("deny_commands") or []]
    permissions = {"deny": deny}
    network = network_policy(seed)
    if network == "allow":
        permissions["allow"] = list(NETWORK_TOOLS)
    elif network == "ask":
        # WebFetch/WebSearch + Bash 전송 명령을 확인 규칙으로 둔다.
        # deny_commands로 이미 차단된 명령은 ask에 중복해 넣지 않는다
        # (차단이 우선).
        permissions["ask"] = [entry for entry in NETWORK_PERMISSION_ENTRIES
                              if entry not in permissions["deny"]]
    else:  # deny
        for entry in NETWORK_PERMISSION_ENTRIES:
            if entry not in permissions["deny"]:
                permissions["deny"].append(entry)
    level = seed.get("autonomy", {}).get("level")
    permissions["defaultMode"] = "default" if level == "ask" else "acceptEdits"
    if seed.get("autonomy", {}).get("bypass_permissions", "forbidden") == "forbidden":
        permissions["disableBypassPermissionsMode"] = "disable"
    hooks = {
        "PreToolUse": [{
            "matcher": "Read|Edit|Write|NotebookEdit|MultiEdit|Grep|Glob|Bash",
            "hooks": [{"type": "command",
                       "command": "python3 \"${CLAUDE_PROJECT_DIR:-.}/.claude/hooks/protect_paths.py\""}],
        }],
        "PreCompact": [{
            "hooks": [{"type": "command",
                       "command": "python3 \"${CLAUDE_PROJECT_DIR:-.}/.claude/hooks/precompact_handoff.py\""}],
        }],
    }
    pm = normalize_pm(seed)
    session_hooks = []
    if pm["mode"] != "none" and pm["dashboard_server"] == "auto":
        session_hooks.append({"hooks": [{"type": "command",
            "command": "python3 \"${CLAUDE_PROJECT_DIR:-.}/scripts/pm_report.py\" --ensure-server --project-dir \"${CLAUDE_PROJECT_DIR:-.}\"",
            "timeout": 10}]})
    if pm["mode"] != "none" and pm["nag_on_start"] != "off":
        session_hooks.append({"hooks": [{"type": "command",
            "command": "python3 \"${CLAUDE_PROJECT_DIR:-.}/scripts/nag_on_start.py\"",
            "timeout": 10}]})
    if session_hooks:
        hooks["SessionStart"] = session_hooks
    if verify_enabled(seed):
        hooks["Stop"] = [{
            "hooks": [{"type": "command",
                       "command": "bash \"${CLAUDE_PROJECT_DIR:-.}/.claude/hooks/stop_verify.sh\""}],
        }]
    sandbox = {
        "enabled": bool(perm.get("sandbox", True)),
        "autoAllowBashIfSandboxed": bool(perm.get("sandbox_auto_allow", False)),
    }
    # 최종 방어: sandbox filesystem denyRead에 deny_paths를 렌더한다.
    # 설정 반영(enabled)만으로는 workspace 안 .env 읽기가 막히지
    # 않는다. 실제 강제는 플랫폼/세션이 결정하므로 doctor가 설정
    # 반영까지 검증하고, 실제 active 여부는 세션에서 확인한다.
    deny_read = [str(p) for p in perm.get("deny_paths") or []]
    # .env.local·하위 .env까지 패턴으로 넓힌다 (settings deny와 동일 범위)
    deny_read = list(dict.fromkeys(
        deny_read + _env_deny_patterns(deny_read)))
    if deny_read:
        sandbox["filesystem"] = {"denyRead": deny_read}
    return {
        "permissions": permissions,
        "sandbox": sandbox,
        "hooks": hooks,
    }


def settings_json(seed):
    return json.dumps(render_settings(seed), ensure_ascii=False, indent=2) + "\n"


def resolve_mcp_entries(allowlist, registry=None):
    """mcp.allowlist → {서버명: 설정 dict}. 실행 설정을 모르는 이름은 경고 후 제외.

    Claude Code(.mcp.json)와 Codex(.codex/config.toml [mcp_servers])가
    같은 해석을 쓴다. context7은 KNOWN_MCP의 버전 핀을 그대로 유지한다.
    registry(mcp.registry, https 사내 미러)가 있으면 npx 서버 args 앞에
    --registry=<url>을 넣는다 (서버별 --registry 명시가 있으면 존중).
    """
    entries = {}
    for entry in allowlist or []:
        if isinstance(entry, dict):
            name = entry.get("name")
            desired = {k: v for k, v in entry.items() if k != "name"}
        else:
            name = entry
            desired = KNOWN_MCP.get(entry)
            if desired is None:
                print(f"WARN: {entry}의 실행 설정을 몰라 건너뜁니다. "
                      "seed mcp.allowlist에 {name, command, args} 또는 {name, url}로 직접 적어주세요.")
                continue
        entries[name] = copy.deepcopy(desired)
    return apply_mcp_registry(entries, registry)


def _toml_str(value):
    return json.dumps(str(value), ensure_ascii=False)


def render_codex_config(seed, mcp_entries, warnings):
    """Codex .codex/config.toml 렌더.

    공식 확인된 키만 쓴다: approval_policy, sandbox_mode,
    [sandbox_workspace_write] network_access, [mcp_servers.<name>] command/args.
    url 방식 MCP는 확인된 키로 변환할 수 없어 주석+경고로 남긴다.
    기존 config.toml 병합은 하지 않는다 — 다르면 apply 단계에서 .new 제안.
    """
    policy = codex_policy(seed)
    level = seed.get("autonomy", {}).get("level")
    bypass = seed.get("autonomy", {}).get("bypass_permissions", "forbidden")
    lines = [f"# harness-interview {SKILL_VERSION} 생성 — seed 결정 반영 (Codex 프로젝트 설정).",
             "# 직접 수정하면 재렌더 때 .new 제안으로 돌아옵니다. 변경은 harness-seed.yaml에서 하세요.",
             "# 적용 전제: 프로젝트 신뢰(trust) 후에만 읽히고, 훅(.codex/hooks.json)은",
             "# Codex /hooks에서 훅 신뢰 승인을 받아야 동작합니다."]
    if level == "auto" and bypass == "forbidden":
        lines.append("# autonomy=auto이지만 bypass_permissions=forbidden이라 "
                     "approval_policy=never를 쓰지 않고 on-request로 제한했습니다.")
    lines.append(f"approval_policy = {_toml_str(policy['approval_policy'])}")
    if not seed.get("permission", {}).get("sandbox", True):
        lines.append("# permission.sandbox=false (위험 수용 기록 전제) — 샌드박스 제한 없음.")
    lines.append(f"sandbox_mode = {_toml_str(policy['sandbox_mode'])}")
    lines += ["", "[sandbox_workspace_write]"]
    if network_policy(seed) == "ask":
        lines.append("# network=ask는 확인된 Codex 키로 표현할 수 없어 network_access=false로 "
                     "제한했습니다. 허용이 필요하면 seed permission.network를 allow로 바꿔 재렌더하세요.")
    lines.append(f"network_access = {str(policy['network_access']).lower()}")
    for name, config in (mcp_entries or {}).items():
        if not isinstance(config, dict) or not config.get("command"):
            warnings.append(
                f"MCP {name}: command/args가 없어 Codex [mcp_servers]로 변환하지 못했습니다 "
                "(url 방식은 확인된 키 범위 밖 — Codex 설정에 수동으로 추가하세요).")
            lines += ["", f"# MCP {name}: url 방식이라 [mcp_servers]로 변환하지 않음 "
                          "(확인된 키는 command/args뿐) — 필요하면 수동 설정하세요."]
            continue
        key = name if NAME_RE.match(str(name)) else _toml_str(name)
        lines += ["", f"[mcp_servers.{key}]",
                  f"command = {_toml_str(config['command'])}"]
        args = config.get("args") or []
        lines.append("args = [" + ", ".join(_toml_str(a) for a in args) + "]")
    lines.append("")
    return "\n".join(lines)


# Codex 훅 명령의 경로 기준: Codex가 훅을 어느 cwd에서 실행하는지 공식
# 확인하지 못해 상대 경로에 의존하지 않는다. git 루트를 기준으로 스크립트
# 절대 경로를 만들고, git 레포가 아니면 현재 폴더로 폴백한다.
CODEX_HOOK_ROOT = '"$(git rev-parse --show-toplevel 2>/dev/null || pwd)"'


def render_codex_hooks(seed):
    """Codex .codex/hooks.json 렌더 (Claude Code와 같은 hooks.json 형태).

    SessionStart 잔소리/Stop verify는 pm/verification 정책이 Claude 쪽과
    동일하게 켜고 끈다. PreToolUse 보호 훅은 Bash|apply_patch 매처로 건다
    (Codex 파일 편집은 apply_patch, 셸은 Bash로 들어온다).
    """
    hooks = {
        "PreToolUse": [{
            "matcher": "Bash|apply_patch",
            "hooks": [{"type": "command",
                       "command": f"python3 {CODEX_HOOK_ROOT}/.claude/hooks/protect_paths.py"}],
        }],
    }
    pm = normalize_pm(seed)
    session_hooks = []
    if pm["mode"] != "none" and pm["dashboard_server"] == "auto":
        session_hooks.append({"hooks": [{"type": "command",
            "command": f"python3 {CODEX_HOOK_ROOT}/scripts/pm_report.py --ensure-server --project-dir {CODEX_HOOK_ROOT}",
            "timeout": 10}]})
    if pm["mode"] != "none" and pm["nag_on_start"] != "off":
        session_hooks.append({"hooks": [{"type": "command",
            "command": f"python3 {CODEX_HOOK_ROOT}/scripts/nag_on_start.py",
            "timeout": 10}]})
    if session_hooks:
        hooks["SessionStart"] = session_hooks
    if verify_enabled(seed):
        hooks["Stop"] = [{
            "hooks": [{"type": "command",
                       "command": f"bash {CODEX_HOOK_ROOT}/.claude/hooks/stop_verify.sh"}],
        }]
    return json.dumps({"hooks": hooks}, ensure_ascii=False, indent=2) + "\n"


def render_opencode_host_section(seed):
    pm = normalize_pm(seed)
    lines = ["", "## 호스트 설정 — OpenCode",
             "- 지침 파일: `AGENTS.md` (이 파일). 설정: `opencode.json` "
             "(permission allow/ask/deny, mcp). 프로젝트 스킬: "
             "`.opencode/skills/`, 에이전트: `.opencode/agents/`, "
             "플러그인: `.opencode/plugins/harness.js`.",
             "- 플러그인 훅: tool 실행 전 보호 훅"
             "(`.claude/hooks/protect_paths.py` 공통 스크립트에 위임 — "
             "read/edit/write/bash/grep/glob 입력을 검사하고 차단 시 "
             "도구 실행을 막는다), session.created에서 잔소리"
             "(PM nag_on_start 켜진 경우)와 대시보드 로컬 서버 자동 실행"
             "(PM dashboard_server=auto인 경우, 주소만 출력하고 브라우저는 "
             "열지 않는다), session.idle에서 Stop verify"
             "(verify_script 켜진 경우).",
             "- 플러그인 형식 한계: OpenCode V1(named export 함수)과 "
             "V2(default export id/setup)는 플러그인 API가 달라 한 파일에 "
             "둘 다 넣었다. 실세션에서 어느 쪽이 로드되는지는 아직 "
             "미검증이니, 보호 훅이 실제로 막는지(.env 읽기 시도 등) "
             "세션에서 한 번 확인한다. 로드되지 않으면 permission 규칙만 "
             "남는다.",
             "- sandbox 한계: OpenCode permission에는 샌드박스 격리가 없어 "
             "seed permission.sandbox를 강제하지 못한다. 방어선은 "
             "permission deny 규칙과 보호 플러그인이며, 최종 방어는 "
             "OS/컨테이너 격리나 다른 호스트의 sandbox다.",
             "- 에이전트 모델: `.opencode/agents/` 파일에 모델을 고정하지 "
             "않고 현재 사용자가 쓰는 모델을 상속한다. 승인된 티어 상향의 "
             "OpenCode 모델 매핑(provider/model)은 자동 생성하지 않으므로 "
             "필요하면 승인 범위대로 직접 지정한다.",
             "- 경로 스코프 규칙 파일은 공식 확인하지 못해 생성하지 않는다. "
             "가드레일은 이 AGENTS.md 공통 본문이 담당한다."]
    if pm["mode"] == "none" or pm["dashboard_server"] != "auto":
        lines.append("- 대시보드 서버 자동 실행은 꺼져 있다 "
                     "(pm.mode=none이거나 dashboard_server=off). "
                     "필요하면 `python3 scripts/pm_report.py --serve`로 "
                     "수동 실행한다.")
    if has_claude(seed):
        lines.append("- Claude Code용 지침은 `CLAUDE.md`에 같은 공통 "
                     "본문으로 생성된다. 한쪽만 직접 고치지 말고 seed를 "
                     "바꿔 재렌더한다.")
    return lines


def render_opencode_config(seed, mcp_entries, warnings):
    """OpenCode opencode.json 렌더 (permission + mcp).

    V1 형식(permission 객체, mcp 이름 직접 배치)으로 쓴다 — V2도 V1
    설정을 정규화해 읽는다고 공식 문서가 밝힌다. 기존 파일 병합은
    하지 않는다 — 다르면 apply 단계에서 .new로 제안한다.
    """
    config = {
        "$schema": "https://opencode.ai/config.json",
        "permission": opencode_policy(seed)["permission"],
    }
    mcp = {}
    for name, entry in (mcp_entries or {}).items():
        if not isinstance(entry, dict):
            continue
        if entry.get("command"):
            mcp[name] = {
                "type": "local",
                "command": [entry["command"]] + list(entry.get("args") or []),
                "enabled": True,
            }
            if entry.get("env"):
                mcp[name]["environment"] = dict(entry["env"])
        elif entry.get("url"):
            mcp[name] = {"type": "remote", "url": entry["url"],
                         "enabled": True}
        else:
            warnings.append(
                f"MCP {name}: command/url이 없어 OpenCode mcp로 변환하지 "
                "못했습니다 — opencode.json에 수동으로 추가하세요.")
    if mcp:
        config["mcp"] = mcp
    return json.dumps(config, ensure_ascii=False, indent=2) + "\n"


# OpenCode 플러그인: V1(named export 함수 → 훅 객체)과 V2(default export
# {id, setup})를 한 파일에 둔다. 어느 쪽이 로드되는지는 실세션 미검증이며
# AGENTS.md 호스트 절과 가이드에 한계로 명시한다. 보호 판정은 공통
# protect_paths.py에 위임해 호스트마다 규칙이 갈라지지 않게 한다.
OPENCODE_PLUGIN_TEMPLATE = r'''// harness-interview __SKILL_VERSION__ 생성 — OpenCode 하네스 플러그인.
// 직접 수정하면 재렌더 때 .new 제안으로 돌아옵니다. 변경은 harness-seed.yaml에서 하세요.
// V1(named export)과 V2(default export id/setup) 형식을 함께 둡니다.
// 보호 판정은 .claude/hooks/protect_paths.py(공통 훅 스크립트)에 위임합니다.
import { spawnSync } from "node:child_process";
import { existsSync } from "node:fs";
import { join } from "node:path";

const NAG_ON_START = __NAG_ON_START__;
const DASHBOARD_SERVER = __DASHBOARD_SERVER__;
const VERIFY_ENABLED = __VERIFY_ENABLED__;

function runPython(root, rel, args, input) {
  const script = join(root, rel);
  if (!existsSync(script)) return null;
  return spawnSync("python3", [script, ...args], {
    cwd: root,
    input: input ?? "",
    encoding: "utf-8",
    timeout: 30000,
  });
}

function protectPayload(tool, args) {
  const a = args && typeof args === "object" ? args : {};
  const filePath = a.filePath ?? a.file_path ?? a.path ?? "";
  switch (tool) {
    case "read":
      return { tool_name: "Read", tool_input: { file_path: filePath } };
    case "edit":
      return { tool_name: "Edit", tool_input: { file_path: filePath } };
    case "write":
      return { tool_name: "Write", tool_input: { file_path: filePath } };
    case "bash":
    case "shell":
      return { tool_name: "Bash",
               tool_input: { command: a.command ?? "" } };
    case "grep":
      return { tool_name: "Grep",
               tool_input: { path: a.path ?? ".",
                             glob: a.include ?? a.glob ?? null } };
    case "glob":
      return { tool_name: "Glob",
               tool_input: { pattern: a.pattern ?? "" } };
    default:
      return null;
  }
}

function guardTool(root, tool, args) {
  const payload = protectPayload(tool, args);
  if (!payload) return;
  const result = runPython(root, ".claude/hooks/protect_paths.py", [],
                           JSON.stringify(payload));
  if (!result) {
    // 보호 스크립트가 없으면 검사할 수 없다 — fail-closed로 막는다.
    throw new Error("하네스 보호 훅(.claude/hooks/protect_paths.py)이 "
      + "없어 도구 실행을 막습니다. 재렌더하세요.");
  }
  if (result.status !== 0) {
    const reason = (result.stderr || result.stdout || "").trim()
      || "보호 훅 차단";
    throw new Error(reason);
  }
}

function onSessionCreated(root) {
  if (NAG_ON_START) {
    const nag = runPython(root, "scripts/nag_on_start.py", []);
    const text = nag && nag.stdout ? nag.stdout.trim() : "";
    if (text) console.log(text);
  }
  if (DASHBOARD_SERVER) {
    // 로컬 서버만 자동 실행해 주소를 출력한다. 브라우저는 열지 않는다.
    const server = runPython(root, "scripts/pm_report.py",
      ["--ensure-server", "--project-dir", root]);
    const text = server && server.stdout ? server.stdout.trim() : "";
    if (text) console.log(text);
  }
}

function onSessionIdle(root) {
  if (!VERIFY_ENABLED) return;
  const script = join(root, ".claude/hooks/stop_verify.sh");
  if (!existsSync(script)) return;
  spawnSync("bash", [script], { cwd: root, encoding: "utf-8",
                                timeout: 180000 });
}

// OpenCode V1: named export 함수가 훅 객체를 반환한다.
export const HarnessPlugin = async ({ directory }) => {
  const root = directory || process.cwd();
  return {
    "tool.execute.before": async (input, output) => {
      guardTool(root, input.tool, output.args);
    },
    event: async ({ event }) => {
      if (event.type === "session.created") onSessionCreated(root);
      if (event.type === "session.idle") onSessionIdle(root);
    },
  };
};

// OpenCode V2: default export {id, setup}가 훅을 등록한다.
export default {
  id: "harness",
  async setup(ctx) {
    const root = (ctx.location && ctx.location.directory)
      || process.cwd();
    await ctx.tool.hook("execute.before", (event) => {
      guardTool(root, event.tool, event.input);
    });
    const controller = new AbortController();
    void (async () => {
      for await (const event of ctx.event.subscribe(
          { signal: controller.signal })) {
        if (event.type === "session.created") onSessionCreated(root);
        if (event.type === "session.idle") onSessionIdle(root);
      }
    })();
    return () => controller.abort();
  },
};
'''


def render_opencode_plugin(seed):
    pm = normalize_pm(seed)
    return (OPENCODE_PLUGIN_TEMPLATE
            .replace("__SKILL_VERSION__", SKILL_VERSION)
            .replace("__NAG_ON_START__", json.dumps(
                pm["mode"] != "none" and pm["nag_on_start"] != "off"))
            .replace("__DASHBOARD_SERVER__", json.dumps(
                pm["mode"] != "none" and pm["dashboard_server"] == "auto"))
            .replace("__VERIFY_ENABLED__",
                     json.dumps(bool(verify_enabled(seed)))))


def render_opencode_agent(agent, seed, warnings):
    """OpenCode .opencode/agents/<name>.md (mode: subagent).

    모델은 고정하지 않는다 — 현재 사용자가 쓰는 모델 상속이 기본이고,
    승인된 티어 상향의 provider/model 매핑은 자동 생성하지 않는다.
    수정 금지 역할이라 edit/bash permission을 deny로 둔다.
    """
    role = _fm_text(agent.get("role", ""))
    model = agent_model(agent, seed, warnings)
    return (f"---\n"
            f"description: Use when {role} 작업이 필요할 때. "
            f"{role}을(를) 독립적으로 수행하고 근거와 함께 보고한다.\n"
            f"mode: subagent\n"
            f"permission:\n  edit: deny\n  bash: deny\n---\n\n"
            f"# {agent['name']}\n\n역할: {role or 'TODO'}\n"
            f"모델: {model_description(agent, seed, model)} "
            "(OpenCode 파일에는 모델을 고정하지 않는다)\n\n"
            "## 작업 방식\n"
            "1. 관련 파일과 계약/문서를 먼저 읽고 근거를 인용한다.\n"
            "2. 발견 사항은 심각도 순으로, 파일#심볼 단위로 보고한다.\n"
            "3. 확신 없는 판단은 '미확인'으로 표시하고 확인 방법을 제시한다.\n"
            "4. 수정은 하지 않는다. 제안만 하고 승인을 기다린다.\n")


def render_opencode_reviewer(seed, warnings=None):
    """reviewer 본문은 Claude용과 같은 소스를 쓰고 frontmatter만 바꾼다."""
    body = render_reviewer(seed, warnings)
    _front, _sep, rest = body.partition("\n---\n")
    return ("---\n"
            "description: Use when 구현 결과를 완료로 선언하기 전, 독립 "
            "검증 판정이 필요할 때. verify 통과 주장, 요구사항 충족, "
            "회귀 위험을 근거와 함께 판정한다.\n"
            "mode: subagent\n"
            "permission:\n  edit: deny\n  bash: ask\n---\n"
            + rest)


def render_managed_readme(seed):
    return f"""# Managed settings 배포 안내

이 프로젝트는 team.sharing/managed_settings 결정에 따라 관리형(managed) 설정을 씁니다.

- 배포본: `.harness/managed-settings.json` (harness-interview {SKILL_VERSION} 생성,
  seed의 permission/autonomy/verification 결정 반영)
- **프로젝트 폴더 안에 있는 것만으로는 적용되지 않습니다.** 조직 관리자가
  아래 OS별 managed settings 경로에 배포해야 Claude Code가 강제합니다.
  - macOS: `/Library/Application Support/ClaudeCode/managed-settings.json`
  - Linux/WSL: `/etc/claude-code/managed-settings.json`
  - Windows: `C:\\Program Files\\ClaudeCode\\managed-settings.json`
  (경로는 배포 시점에 Claude Code 공식 문서로 다시 확인하세요.)
- 배포 절차: seed 변경 → 재렌더 → `.harness/managed-settings.json` diff 검토 →
  관리자 승인 후 위 경로에 복사/구성관리 도구로 배포 → 각 머신에서
  doctor.py로 정책 일치 확인.
- 주의: managed settings는 사용자/프로젝트 설정보다 우선합니다. deny를
  완화하는 변경은 seed의 permission 결정과 risk_acceptance를 함께 갱신하세요.
"""


# 생성 CI의 checkout 액션은 이동 가능한 태그(@v4)가 아니라 커밋 SHA로
# 핀한다. SHA는 v4.4.0 태그가 가리키는 커밋으로 웹에서 교차 확인한 값
# (2026-12-26). 올릴 때는 새 태그의 커밋 SHA를 확인해 주석과 함께 바꾼다.
CHECKOUT_ACTION = ("actions/checkout@"
                   "11d5960a326750d5838078e36cf38b85af677262 # v4.4.0")


def render_ci_workflow(seed, warnings=None):
    if verify_enabled(seed):
        run_lines = ["        run: ./verify.sh"]
    else:
        stack = seed.get("stack", {}) if isinstance(
            seed.get("stack"), dict) else {}
        cmds = [c for c in (stack.get("lint_cmd"), stack.get("test_cmd")) if c]
        vacuous = [c for c in cmds if _vacuous_cmd(c)]
        if vacuous:
            if warnings is not None:
                warnings.append(
                    "CI 폴백 명령이 공허합니다 (" + ", ".join(vacuous)
                    + ") — verify.sh와 같은 공허 검사를 적용해 CI가 "
                    "실패하도록 생성합니다. 실제 검사 명령으로 바꾸세요.")
            run_lines = ["        run: echo '[ci] 공허한 검증 명령 거부' && exit 1"]
        elif cmds:
            run_lines = ["        run: |"] + [f"          {c}" for c in cmds]
        else:
            run_lines = ["        run: echo '[ci] 실행할 검증 명령이 seed에 없습니다 — stack.lint_cmd/test_cmd를 채우세요' && exit 1"]
    return "\n".join([
        "# harness-interview 생성 — seed verification.ci_gate=true",
        "# 직접 수정하면 재렌더 때 .new 제안으로 돌아옵니다. 변경은 seed에서 하세요.",
        "name: harness-verify",
        "on: [push, pull_request]",
        # 최소 권한: 검증만 하므로 읽기 전용. checkout 자격증명도
        # 워크스페이스에 남기지 않는다 (후속 스텝·스크립트 유출 방지).
        "permissions:",
        "  contents: read",
        "jobs:",
        "  verify:",
        "    runs-on: ubuntu-latest",
        "    timeout-minutes: 30",
        "    steps:",
        f"      - uses: {CHECKOUT_ACTION}",
        "        with:",
        "          persist-credentials: false",
        "      - name: verify",
        *run_lines,
        "",
    ])


def render_gitlab_ci(seed, warnings=None):
    """GitLab CI 게이트(.gitlab-ci.yml): MR·브랜치 파이프라인 verify."""
    if verify_enabled(seed):
        script_lines = ["    - ./verify.sh"]
    else:
        stack = seed.get("stack", {}) if isinstance(
            seed.get("stack"), dict) else {}
        cmds = [c for c in (stack.get("lint_cmd"), stack.get("test_cmd")) if c]
        vacuous = [c for c in cmds if _vacuous_cmd(c)]
        if vacuous:
            if warnings is not None:
                warnings.append(
                    "CI 폴백 명령이 공허합니다 (" + ", ".join(vacuous)
                    + ") — verify.sh와 같은 공허 검사를 적용해 CI가 "
                    "실패하도록 생성합니다. 실제 검사 명령으로 바꾸세요.")
            script_lines = ["    - echo '[ci] 공허한 검증 명령 거부' && exit 1"]
        elif cmds:
            script_lines = [f"    - {c}" for c in cmds]
        else:
            script_lines = ["    - echo '[ci] 실행할 검증 명령이 seed에 없습니다 — stack.lint_cmd/test_cmd를 채우세요' && exit 1"]
    return "\n".join([
        "# harness-interview 생성 — seed verification.ci_gate=true",
        "# 직접 수정하면 재렌더 때 .new 제안으로 돌아옵니다. 변경은 seed에서 하세요.",
        "workflow:",
        "  rules:",
        '    - if: $CI_PIPELINE_SOURCE == "merge_request_event"',
        "    - if: $CI_COMMIT_BRANCH && $CI_OPEN_MERGE_REQUESTS",
        "      when: never",
        "    - if: $CI_COMMIT_BRANCH",
        "stages: [verify]",
        "harness-verify:",
        "  stage: verify",
        "  timeout: 30m",
        "  script:",
        *script_lines,
        "",
    ])


PROTECT_PATHS_TEMPLATE = r'''#!/usr/bin/env python3
"""PreToolUse: 보호 경로 접근과 위험 Bash를 차단한다 (exit 2).

Claude Code·Codex·OpenCode 입력 형식을 모두 처리한다:
- Claude Code: tool_name Read/Edit/Write/NotebookEdit + tool_input.file_path
  (NotebookEdit은 notebook_path), 셸은 Bash + tool_input.command.
- OpenCode: 플러그인(.opencode/plugins/harness.js)이 read/edit/write/
  bash/grep/glob 입력을 위 Claude 형식으로 바꿔 이 스크립트에 넘긴다.
- Codex: 파일 편집은 apply_patch로 들어오고 tool_input.command에 패치 본문이
  들어 있다. 패치 헤더(*** Add File:/Update File:/Delete File:/Move to:)에서
  대상 경로를 추출해 검사한다. 셸은 Claude Code와 같은 Bash 형식이다.

fail-closed: 입력 JSON을 파싱할 수 없으면 통과시키지 않고 차단한다.
.env* 비밀 파일(.env, .env.local, .env.production 등)은 항상 차단하고
.env.example/.env.sample/.env.template만 허용한다. 경로 비교는 대소문자를
구분하지 않고(.ENV, .SSH도 차단), symlink는 실경로(realpath)로 풀어 검사한다.

Bash 검사는 "명령 위치" 기준이다. 따옴표/이스케이프 분할('curl', cu''rl,
c\\url, $'\\x63url'), 서브셸/그룹/함수/케이스, 환경변수 경유(X=curl; $X,
${X}rl, curl${IFS}...), 래퍼(sudo/env/command/exec/eval/timeout/nice/
xargs/find -exec/busybox/setsid 등), bash -c 안쪽, 셸 here-doc/here-string
본문, 프로세스 치환으로 셸에 먹이는 echo 리터럴, 인코딩 파이프
(base64 -d | sh, echo 리터럴 | sh)까지 따라가며 검사한다.
반대로 echo/printf 인자, git commit/tag 메시지, which/command -v 조회,
mycurl 같은 부분 문자열, cat here-doc 본문(문서 데이터)은 오탐이라 통과한다.

재귀 검색(Grep 도구, Bash grep -r/-R/--recursive, 기본 재귀인
rg/ag/ack, git grep)은 범위 안에 보호 파일이 실제로 있으면
차단한다. git 히스토리 패치 출력(log -p/pickaxe, show, diff)은
명령별 기준으로 판정한다 — diff/show는 인덱스·비교 트리에,
log는 과거 커밋 이력에 보호 파일이 추적돼 있을 때만 차단하고,
미추적·gitignore된 .env만 있으면 일상 명령을 막지 않는다. glob/type/include/exclude 규칙이 보호 파일을 확실히
제외하면 허용하고, 애매하면 fail-closed로 차단한다. 래퍼가 파일을
암묵적으로 공급하는 경우(find -exec {} / xargs stdin 목록)도 같은
범위 판정을 적용한다 — find 시작 경로와 -name/-path 필터가 보호
파일을 확실히 제외하면 허용하고, xargs는 공급 목록을 알 수 없어
cwd 범위로 판정한다 (목록이 안전하면 경로를 직접 지정하라). network=deny면 명령 위치의 전송 명령
(curl/wget/nc/scp/rsync/ssh 등)도 차단한다. network=ask에서는 직접
형태(wget URL)만 settings ask 규칙이 승인 요청을 담당하고, 래퍼·
변수·복합 명령으로 감싼 형태(bash -c, env/sudo/xargs 경유, 앞
명령 뒤 연결)는 ask 규칙에 걸리지 않아 승인 우회가 되므로 이 훅이
차단한다 — 필요하면 전송 명령을 직접 형태로 실행해 승인을 받아라.

하네스 상태 파일(.claude/settings.json·settings.local.json·훅,
.codex/hooks.json·config.toml, opencode.json·.opencode/plugins/harness.js,
verify.sh, .harness/policy.json·manifest.yaml, .mcp.json)은 직접
편집(Edit/Write/apply_patch)과
셸 쓰기(리다이렉션·cp/mv/rm/tee/sed -i 등)를 차단한다. 읽기는
허용한다. 변경은 seed를 고쳐 재렌더하는 선언 경로로만 한다
(harness-seed.yaml 자체는 인터뷰 기록 경로라 편집을 막지 않는다).

한계(명시): 이 훅은 셸 전체를 실행해 보지 않는 정적 검사다.
- 인터프리터 경유 실행(python3 -c, perl -e, node -e, awk system 등)과
  스크립트 파일 내용(bash script.sh, source script.sh, cat script.sh | sh)은
  잡을 수 없다.
- 값을 알 수 없는 변수/명령 치환 결과($UNKNOWN, $(cat file))를 명령 위치에
  쓰는 경우, 파일/네트워크에서 읽은 내용을 실행하는 경우는 잡을 수 없다.
- 변수 조립 중 일부(간접 참조의 동적 이름, 배열 전체 확장, 틸드
  확장 결과, alias/함수 재정의로 바뀐 의미)는 근사 검사에 그친다.
  짧은 글롭·브레이스 확장·파라미터 확장 조립은 패턴이 보호 파일에
  닿을 수 있는지로 판정하므로, 따옴표로 감싼 리터럴 글롭도 차단될
  수 있다.
- 미리 만들어 둔 하드링크 별칭은 이름만으로 원본과 구분할 수 없어
  잡을 수 없다 (ln으로 새로 만드는 것은 차단한다).
결정적 차단은 settings.json deny와 샌드박스가 담당하고, 이 훅은 이중 방어다.
"""
import fnmatch
import json
import os
import re
import subprocess
import sys

for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
MIN_PYTHON = (3, 8)
if sys.version_info[:2] < MIN_PYTHON:
    print(f"보호 훅 차단: Python 3.8 이상이 필요합니다 "
          f"(현재 {sys.version_info[0]}.{sys.version_info[1]}).", file=sys.stderr)
    raise SystemExit(2)  # fail-closed

DENY_PATHS = __DENY_PATHS__
DENY_COMMANDS = __DENY_COMMANDS__
NETWORK_POLICY = __NETWORK_POLICY__
# render_harness.NETWORK_COMMANDS를 렌더 때 주입한다 (복제 없음)
NETWORK_COMMANDS = __NETWORK_COMMANDS__
ENV_EXAMPLES = {".env.example", ".env.sample", ".env.template"}
SHELLS = {"bash", "sh", "zsh", "dash", "ksh", "ash"}
KEYWORDS = {"if", "then", "else", "elif", "fi", "while", "until", "do",
            "done", "case", "esac", "for", "select", "coproc", "!", "in"}
LONG_FLAG_EQUIV = {"--recursive": "r", "--force": "f", "--interactive": "i",
                   "--verbose": "v", "--dir": "d"}
MAX_COMMAND_CHARS = 200000
MAX_DEPTH = 6
PLACEHOLDER_RE = re.compile("\x01([A-Za-z0-9_]+)\x02")


def _norm_path_text(path):
    """경로 문자열 정규화: 백슬래시, //, /./, ..를 접어 비교한다.

    .claude/./settings.json이나 .claude//settings.json, src/../.env
    같은 형태가 접미사·패턴 매칭을 비껴가지 않게 한다. 선행 ~/·/·
    드라이브 문자와 끝 슬래시는 유지하고, 상대 경로의 선행 ..는
    접지 않는다 (상위 이동 자체가 판정 근거인 경우가 있다).
    """
    text = str(path).replace(chr(92), "/")
    prefix = ""
    if text.startswith("~/"):
        prefix, text = "~/", text[2:]
    elif text.startswith("/"):
        prefix, text = "/", text.lstrip("/")
    elif re.match(r"^[A-Za-z]:/", text):
        prefix, text = text[:3], text[3:]
    trailing = text.endswith("/") and len(text) > 1
    parts = []
    for segment in text.split("/"):
        if segment in ("", "."):
            continue
        if segment == "..":
            if parts and parts[-1] != "..":
                parts.pop()
            elif not prefix:
                parts.append(segment)
            continue
        parts.append(segment)
    result = prefix + "/".join(parts)
    if trailing and parts:
        result += "/"
    return result


def is_env_secret(path):
    base = _norm_path_text(path).rstrip("/").rsplit("/", 1)[-1].lower()
    if base in ENV_EXAMPLES:
        return False
    return base in (".env", ".envrc") or base.startswith(".env.") \
        or base.startswith(".envrc.")


def _path_blocked_text(target):
    """문자열 경로 자체에 대한 대소문자 비구분 차단 판정."""
    if not target:
        return None
    if is_env_secret(target):
        return ".env* 비밀 파일"
    lowered = _norm_path_text(target).lower()
    for pattern in DENY_PATHS:
        pat = _norm_path_text(pattern).replace("~/", "").lstrip("/").lower()
        core = pat.replace("/**", "").replace("**/", "")
        if (fnmatch.fnmatch(lowered, pat)
                or fnmatch.fnmatch(lowered, "**/" + pat)
                or (core and ("/" + core + "/") in lowered)
                or (core and lowered.endswith("/" + core))
                or lowered == core):
            return pattern
    return None


def path_blocked(target):
    """차단 사유(패턴) 또는 None. symlink 실경로도 함께 검사한다."""
    hit = _path_blocked_text(target)
    if hit:
        return hit
    if target:
        try:
            ancestor = os.path.abspath(str(target))
            suffix = []
            while not os.path.lexists(ancestor):
                parent = os.path.dirname(ancestor)
                if parent == ancestor:
                    break
                suffix.append(os.path.basename(ancestor))
                ancestor = parent
            real = os.path.realpath(ancestor)
            if suffix:
                real = os.path.join(real, *reversed(suffix))
            if real != os.path.abspath(str(target)):
                return _path_blocked_text(real)
        except Exception:
            pass
    return None


# 하네스 상태 파일: 생성물이거나 승인·정책 기록이라 직접 편집하면
# 게이트를 우회할 수 있다. 쓰기만 차단하고 읽기는 허용한다.
STATE_SUFFIXES = (
    ".claude/settings.json", ".claude/settings.local.json",
    ".codex/hooks.json", ".codex/config.toml",
    "opencode.json", ".opencode/plugins/harness.js",
    ".harness/policy.json", ".harness/manifest.yaml",
    ".harness/improvements.yaml",
    ".mcp.json", "verify.sh",
)
STATE_DIRS = (".claude/hooks/",)


def _state_path_blocked_one(target):
    """하네스 상태 파일 경로면 차단 사유, 아니면 None."""
    if not target:
        return None
    lowered = _norm_path_text(target).lower().strip(",;:)\"\'")
    for suffix in STATE_SUFFIXES:
        if suffix == "verify.sh":
            # 루트 생성물만 보호한다. 상대 하위 경로(services/x/verify.sh)는
            # 다른 서비스 자체 스크립트일 수 있어 허용하고, 슬래시 없는
            # 이름·./·../·절대 경로는 루트 생성물로 보고 차단한다.
            if lowered in ("verify.sh", "./verify.sh"):
                return suffix
            if lowered.endswith("/verify.sh") and (
                    lowered.startswith(("/", "~/"))
                    or re.match(r"^[a-z]:/", lowered)
                    or ".." in lowered.split("/")):
                return suffix
            continue
        if lowered == suffix or lowered.endswith("/" + suffix):
            return suffix
    for directory in STATE_DIRS:
        core = directory.rstrip("/")
        if lowered.rstrip("/") == core or \
                ("/" + core + "/") in ("/" + lowered.rstrip("/") + "/"):
            return core
    return None


def state_path_blocked(target):
    """브레이스 대안과 글롭 패턴까지 포함해 상태 파일 경로를 검사한다."""
    if not target:
        return None
    for alternative in _word_alternatives(str(target)):
        hit = _state_path_blocked_one(alternative) or \
            _state_glob_blocked(alternative)
        if hit:
            return hit
    return None


def _git_subcommand(effective):
    """git 전역 옵션을 건너뛴 서브커맨드와 검색 기준 경로.

    (서브커맨드, 인자 시작 인덱스, -C 누적 경로, 범위 확정 불가 여부)
    반환. 서브커맨드를 못 찾으면 (None, len, 경로, False).
    -C는 누적되고, --work-tree/core.worktree는 기준 경로를 바꾼다.
    .git이 아닌 --git-dir는 다른 레포를 가리킬 수 있어 범위를
    확정할 수 없는 것으로 본다 (fail-closed).
    """
    chdir = "."
    work_tree = None
    ambiguous = False
    i = 1
    no_arg = ("--no-pager", "--paginate", "-p", "--bare",
              "--no-replace-objects", "--literal-pathspecs",
              "--glob-pathspecs", "--noglob-pathspecs",
              "--icase-pathspecs", "--no-optional-locks",
              "--no-advice")
    with_arg = ("-C", "-c", "--git-dir", "--work-tree", "--namespace",
                "--exec-path", "--super-prefix", "--config-env",
                "--attr-source")
    while i < len(effective):
        token = effective[i]
        if token == "--":
            i += 1
            break
        if not token.startswith("-") or token == "-":
            break
        name, eq, value = token.partition("=")
        if name in no_arg and not eq:
            i += 1
            continue
        if name in with_arg:
            if not eq:
                value = effective[i + 1] if i + 1 < len(effective) else ""
                i += 1
            i += 1
            if name == "-C" and value:
                chdir = value if os.path.isabs(value) else \
                    os.path.normpath(os.path.join(chdir, value))
            elif name in ("--work-tree",) and value:
                work_tree = value
            elif name == "-c" and value.lower().startswith(
                    "core.worktree="):
                work_tree = value.split("=", 1)[1]
            elif name == "--git-dir" and value not in (
                    ".git", "./.git"):
                ambiguous = True
            continue
        if token.startswith("-C") and len(token) > 2:
            value = token[2:]
            chdir = value if os.path.isabs(value) else \
                os.path.normpath(os.path.join(chdir, value))
            i += 1
            continue
        if token.startswith("-c") and len(token) > 2:
            value = token[2:]
            if value.lower().startswith("core.worktree="):
                work_tree = value.split("=", 1)[1]
            i += 1
            continue
        # 모르는 전역 옵션: 서브커맨드 위치를 확정할 수 없다.
        # 뒤에 grep이 있으면 범위를 확정할 수 없는 것으로 본다.
        if "grep" in effective[i + 1:]:
            return "grep", i + 1, chdir, True
        break
    if i >= len(effective):
        return None, i, chdir, ambiguous
    base = chdir
    if work_tree:
        base = work_tree if os.path.isabs(work_tree) else \
            os.path.normpath(os.path.join(chdir, work_tree))
    return effective[i], i + 1, base, ambiguous


def _copy_destination_blocked(head, args):
    """cp/install/ln/dd 목적지가 상태 파일이면 차단 사유.

    원본이 상태 파일인 읽기(백업)는 허용한다. -t/--target-directory면
    목적지 디렉터리와 원본 basename을 합쳐 판정한다.
    """
    if head == "dd":
        for token in args:
            if token.startswith("of="):
                dest = token[3:]
                if state_path_blocked(dest):
                    return dest
        return None
    arg_flags = {"cp": "tS", "install": "mogtS", "ln": "tS"}.get(head, "")
    long_arg = ("--target-directory", "--mode", "--owner", "--group",
                "--suffix", "--context")
    operands = []
    target_dir = None
    make_dirs = False
    end_opts = False
    i = 0
    while i < len(args):
        token = args[i]
        i += 1
        if end_opts or token == "-" or not token.startswith("-"):
            operands.append(token)
            continue
        if token == "--":
            end_opts = True
            continue
        if token.startswith("--"):
            name, eq, value = token.partition("=")
            if name in long_arg:
                if not eq:
                    value = args[i] if i < len(args) else ""
                    i += 1
                if name == "--target-directory":
                    target_dir = value
            continue
        cluster = token[1:]
        j = 0
        while j < len(cluster):
            ch = cluster[j]
            if head == "install" and ch == "d":
                make_dirs = True
            if ch in arg_flags:
                value = cluster[j + 1:]
                if not value:
                    value = args[i] if i < len(args) else ""
                    i += 1
                if ch == "t":
                    target_dir = value
                break
            j += 1
    if make_dirs:
        # install -d DIR...: 만드는 디렉터리 자체가 목적지다.
        for dest in operands:
            if state_path_blocked(dest) or state_path_blocked(
                    dest.rstrip("/") + "/x"):
                return dest
        return None
    if target_dir is not None:
        for source in operands:
            dest = target_dir.rstrip("/") + "/" + \
                source.rstrip("/").rsplit("/", 1)[-1]
            if state_path_blocked(dest):
                return dest
        return None
    if len(operands) < 2:
        return None  # 목적지가 cwd 아래 basename이라 상태 파일이 아니다
    dest = operands[-1]
    if dest.endswith("/"):
        for source in operands[:-1]:
            joined = dest + source.rstrip("/").rsplit("/", 1)[-1]
            if state_path_blocked(joined):
                return joined
        return None
    if state_path_blocked(dest):
        return dest
    return None


def _brace_alternatives(word, cap=128):
    """브레이스·extglob 확장을 대안 목록으로. 너무 많으면 None.

    쉼표 없는 {env}는 리터럴이고 {a..z}/{1..9} 범위 확장은 펼친다.
    @(a|b)·?(a|b)는 대안으로 펼치고 *(..)·+(..)·!(..)는 반복·부정
    의미를 *로 과대근사한다 (fail-closed 쪽).
    """
    i = 0
    while i < len(word):
        ch = word[i]
        if ch == "{":
            depth = 0
            end = None
            for j in range(i, len(word)):
                if word[j] == "{":
                    depth += 1
                elif word[j] == "}":
                    depth -= 1
                    if depth == 0:
                        end = j
                        break
            if end is None:
                return [word]
            inner = word[i + 1:end]
            parts = []
            depth = 0
            last = 0
            for j, c in enumerate(inner):
                if c == "{":
                    depth += 1
                elif c == "}":
                    depth -= 1
                elif c == "," and depth == 0:
                    parts.append(inner[last:j])
                    last = j + 1
            parts.append(inner[last:])
            if len(parts) < 2:
                m = re.fullmatch(
                    r"(-?\d+|[A-Za-z])\.\.(-?\d+|[A-Za-z])"
                    r"(?:\.\.(-?\d+))?", inner)
                if not m:
                    i = end + 1  # 리터럴 그룹, 뒤쪽 그룹을 계속 본다
                    continue
                lo, hi, step = m.groups()
                step = abs(int(step)) if step else 1
                if lo.lstrip("-").isdigit() and hi.lstrip("-").isdigit():
                    start, stop = int(lo), int(hi)
                    width = max(len(lo.lstrip("-")), len(hi.lstrip("-"))) \
                        if lo.startswith("0") or hi.startswith("0") else 0
                    values = list(range(
                        start, stop + (1 if stop >= start else -1),
                        step if stop >= start else -step))
                    parts = [str(v).zfill(width) if width and v >= 0
                             else str(v) for v in values]
                elif len(lo) == 1 and len(hi) == 1 and \
                        lo.isalpha() and hi.isalpha():
                    start, stop = ord(lo), ord(hi)
                    parts = [chr(v) for v in range(
                        start, stop + (1 if stop >= start else -1),
                        step if stop >= start else -step)]
                else:
                    i = end + 1
                    continue
            if len(parts) > cap:
                return None
            out = []
            for part in parts:
                expanded = _brace_alternatives(
                    word[:i] + part + word[end + 1:], cap)
                if expanded is None:
                    return None
                out.extend(expanded)
                if len(out) > cap:
                    return None
            return out
        if ch in "@?*+!" and i + 1 < len(word) and word[i + 1] == "(":
            depth = 0
            end = None
            for j in range(i + 1, len(word)):
                if word[j] == "(":
                    depth += 1
                elif word[j] == ")":
                    depth -= 1
                    if depth == 0:
                        end = j
                        break
            if end is None:
                return [word]
            inner = word[i + 2:end]
            parts = []
            depth = 0
            last = 0
            for j, c in enumerate(inner):
                if c == "(":
                    depth += 1
                elif c == ")":
                    depth -= 1
                elif c == "|" and depth == 0:
                    parts.append(inner[last:j])
                    last = j + 1
            parts.append(inner[last:])
            if ch == "@":
                options = parts
            elif ch == "?":
                options = [""] + parts
            else:
                options = ["*"]
            if len(options) > cap:
                return None
            out = []
            for option in options:
                expanded = _brace_alternatives(
                    word[:i] + option + word[end + 1:], cap)
                if expanded is None:
                    return None
                out.extend(expanded)
                if len(out) > cap:
                    return None
            return out
        i += 1
    return [word]


def _brace_fallback(word):
    """대안이 너무 많을 때 브레이스·extglob 그룹을 *로 과대근사한다."""
    out = []
    i = 0
    while i < len(word):
        ch = word[i]
        if ch == "{" or (ch in "@?*+!" and i + 1 < len(word)
                         and word[i + 1] == "("):
            opener = "{" if ch == "{" else "("
            closer = "}" if ch == "{" else ")"
            start = i if ch == "{" else i + 1
            depth = 0
            end = None
            for j in range(start, len(word)):
                if word[j] == opener:
                    depth += 1
                elif word[j] == closer:
                    depth -= 1
                    if depth == 0:
                        end = j
                        break
            if end is None:
                out.append(word[i:])
                break
            out.append("*")
            i = end + 1
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def _word_alternatives(word):
    alternatives = _brace_alternatives(word)
    if alternatives is None:
        return [_brace_fallback(word)]
    return alternatives


def _glob_meta(text):
    return any(ch in text for ch in "*?[")


_POSIX_CLASSES = {
    "alpha": "a-zA-Z", "digit": "0-9", "alnum": "a-zA-Z0-9",
    "lower": "a-z", "upper": "A-Z", "space": " \\t",
    "xdigit": "0-9a-fA-F", "punct": "!-/:-@\\[-`{-~",
    "cntrl": "\\x00-\\x1f\\x7f", "print": " -~", "graph": "!-~",
    "blank": " \\t",
}


def _glob_tokens(pattern):
    """글롭 패턴을 (종류, 값) 토큰 목록으로. 종류: lit/*/?/class."""
    tokens = []
    i = 0
    while i < len(pattern):
        ch = pattern[i]
        if ch == "*":
            if not tokens or tokens[-1][0] != "*":
                tokens.append(("*", ""))
            i += 1
        elif ch == "?":
            tokens.append(("?", ""))
            i += 1
        elif ch == "[":
            j = i + 1
            if j < len(pattern) and pattern[j] in "!^":
                j += 1
            if j < len(pattern) and pattern[j] == "]":
                j += 1
            while j < len(pattern) and pattern[j] != "]":
                j += 1
            if j >= len(pattern):
                tokens.append(("lit", "["))
                i += 1
                continue
            raw = pattern[i:j + 1]
            if raw.startswith("[^"):
                raw = "[!" + raw[2:]
            for name, chars in _POSIX_CLASSES.items():
                raw = raw.replace("[:%s:]" % name, chars)
            tokens.append(("class", raw))
            i = j + 1
        else:
            tokens.append(("lit", ch))
            i += 1
    return tokens


def _token_matches(token, ch):
    kind, value = token
    if kind == "lit":
        return value == ch
    if kind == "?":
        return ch != "/"
    if kind == "class":
        return ch != "/" and fnmatch.fnmatchcase(ch, value)
    return False


# .env 비밀 이름 오토마톤: .env / .envrc 뒤에 선택적 .접미사.
# 상태 4·6·7·8이 수락 상태이고 7·8에서는 임의 문자를 받는다.
_ENV_SECRET_NEXT = {
    0: {".": 1}, 1: {"e": 2}, 2: {"n": 3}, 3: {"v": 4},
    4: {"r": 5, ".": 7}, 5: {"c": 6}, 6: {".": 7}, 7: {}, 8: {},
}
_ENV_SECRET_ACCEPT = {4, 6, 7, 8}


def _glob_might_be_env_secret(segment):
    """글롭 세그먼트가 .env 비밀 이름에 닿을 수 있는지.

    선행 점은 리터럴 점으로만 매칭된다는 셸 규칙을 적용해
    *env*·?env·[.e]nv는 닿지 않는 것으로 본다. .env.example류만
    매칭하는 패턴(.env.exampl[e])은 허용 쪽으로 판정한다.
    """
    pattern = segment.lower()
    if not pattern.startswith("."):
        return False
    tokens = _glob_tokens(pattern)
    examples = sorted(ENV_EXAMPLES)
    max_len = max(len(e) for e in examples) + 1
    # (토큰 위치, 비밀 상태, 예제 접두사 마스크, 길이 상한 적용)
    start = (0, 0, (1 << len(examples)) - 1, 0)
    seen = {start}
    stack = [start]
    while stack:
        pos, state, mask, length = stack.pop()
        if pos == len(tokens) and state in _ENV_SECRET_ACCEPT:
            exact_example = any(
                mask & (1 << k) and length == len(examples[k])
                for k in range(len(examples)))
            if not exact_example:
                return True
            continue
        if pos >= len(tokens):
            continue
        token = tokens[pos]
        if token[0] == "*":
            nxt = (pos + 1, state, mask, length)
            if nxt not in seen:
                seen.add(nxt)
                stack.append(nxt)
        candidates = set(_ENV_SECRET_NEXT[state])
        if token[0] == "lit":
            candidates.add(token[1])
        else:
            candidates.update("ex.-_a0rcnvs tmpl")
        for ch in candidates:
            if not _token_matches(token, ch) and token[0] != "*":
                continue
            if token[0] == "*" and ch == "/":
                continue
            if ch in _ENV_SECRET_NEXT[state]:
                next_state = _ENV_SECRET_NEXT[state][ch]
            elif state in (7, 8):
                next_state = 8
            else:
                continue
            next_mask = 0
            for k, example in enumerate(examples):
                if mask & (1 << k) and length < len(example) \
                        and example[length] == ch:
                    next_mask |= 1 << k
            next_pos = pos if token[0] == "*" else pos + 1
            nxt = (next_pos, next_state, next_mask,
                   min(length + 1, max_len))
            if nxt not in seen:
                seen.add(nxt)
                stack.append(nxt)
    return False


def _segment_pattern_matches(pattern_seg, literal_seg):
    """글롭 세그먼트가 리터럴 세그먼트에 닿는지 (선행 점 규칙 포함)."""
    if literal_seg.startswith(".") and not pattern_seg.startswith("."):
        return False
    return fnmatch.fnmatchcase(literal_seg.lower(), pattern_seg.lower())


def _glob_glob_intersects(pat_a, pat_b):
    """두 글롭 세그먼트 패턴이 공통 문자열을 가질 수 있는지."""
    tokens_a = _glob_tokens(pat_a.lower())
    tokens_b = _glob_tokens(pat_b.lower())
    pool = set("abcdefghijklmnopqrstuvwxyz0123456789.-_")
    for token in tokens_a + tokens_b:
        if token[0] == "lit":
            pool.add(token[1])
    seen = {(0, 0)}
    stack = [(0, 0)]
    while stack:
        i, j = stack.pop()
        if i == len(tokens_a) and j == len(tokens_b):
            return True
        if i < len(tokens_a) and tokens_a[i][0] == "*":
            nxt = (i + 1, j)
            if nxt not in seen:
                seen.add(nxt)
                stack.append(nxt)
        if j < len(tokens_b) and tokens_b[j][0] == "*":
            nxt = (i, j + 1)
            if nxt not in seen:
                seen.add(nxt)
                stack.append(nxt)
        if i >= len(tokens_a) or j >= len(tokens_b):
            continue
        for ch in pool:
            a_ok = tokens_a[i][0] == "*" or _token_matches(tokens_a[i], ch)
            b_ok = tokens_b[j][0] == "*" or _token_matches(tokens_b[j], ch)
            if not (a_ok and b_ok):
                continue
            nxt = (i if tokens_a[i][0] == "*" else i + 1,
                   j if tokens_b[j][0] == "*" else j + 1)
            if nxt not in seen:
                seen.add(nxt)
                stack.append(nxt)
    return False


def _deny_core_segments(pattern):
    core = _norm_path_text(pattern).replace("~/", "").lstrip("/")
    core = core.replace("/**", "").replace("**/", "")
    return [s for s in core.split("/") if s]


def _word_glob_blocked(candidate):
    """글롭 메타가 든 단어 대안이 보호 경로에 닿을 수 있으면 사유."""
    tokens = re.split(r"[/=:,;\"'{}()<>|&]+", candidate)
    for token in tokens:
        if not token or PLACEHOLDER_RE.search(token):
            continue
        if _glob_meta(token):
            if _glob_might_be_env_secret(token):
                return ".env*"
        elif is_env_secret(token):
            return ".env*"
        for pattern in DENY_PATHS:
            core_segs = _deny_core_segments(pattern)
            if len(core_segs) != 1:
                continue
            core = core_segs[0]
            if _glob_meta(token):
                hit = _glob_glob_intersects(token, core) \
                    if _glob_meta(core) else \
                    _segment_pattern_matches(token, core)
            else:
                hit = token.lower() == core.lower()
            if hit:
                return pattern
    segs = [s for s in re.split(r"[/=:]+", candidate)
            if s not in ("", "~", ".")]
    for pattern in DENY_PATHS:
        core_segs = _deny_core_segments(pattern)
        if len(core_segs) < 2 or len(segs) < len(core_segs):
            continue
        for start in range(len(segs) - len(core_segs) + 1):
            if all(_segment_pattern_matches(segs[start + k], core_segs[k])
                   if not _glob_meta(core_segs[k])
                   else _glob_glob_intersects(segs[start + k],
                                              core_segs[k])
                   for k in range(len(core_segs))):
                return pattern
    return None


def _state_glob_blocked(candidate):
    """글롭 단어가 하네스 상태 파일(또는 그 상위 디렉터리)에 닿는지."""
    if not _glob_meta(candidate):
        return None
    lowered = _norm_path_text(candidate).lower().strip(",;:)'\"")
    segs = [s for s in lowered.split("/") if s not in ("", "~", ".")]
    if not segs:
        return None
    for suffix in STATE_SUFFIXES:
        suffix_segs = suffix.split("/")
        if suffix == "verify.sh":
            # 루트 생성물만 보호한다 (리터럴 판정과 같은 기준).
            if _segment_pattern_matches(segs[-1], suffix) and (
                    len(segs) == 1 or lowered.startswith(("/", "~/"))
                    or re.match(r"^[a-z]:/", lowered)
                    or ".." in segs):
                return suffix
            continue
        if len(suffix_segs) == 1:
            if _segment_pattern_matches(segs[-1], suffix):
                return suffix
            continue
        if len(segs) >= len(suffix_segs) and all(
                _segment_pattern_matches(
                    segs[len(segs) - len(suffix_segs) + k], suffix_segs[k])
                for k in range(len(suffix_segs))):
            return suffix
        if len(segs) < len(suffix_segs) and all(
                _segment_pattern_matches(segs[k], suffix_segs[k])
                for k in range(len(segs))):
            return suffix  # 상위 디렉터리 자체를 가리킬 수 있다
    for directory in STATE_DIRS:
        dir_segs = directory.rstrip("/").split("/")
        for start in range(len(segs)):
            remaining = segs[start:]
            if len(remaining) >= len(dir_segs) and all(
                    _segment_pattern_matches(remaining[k], dir_segs[k])
                    for k in range(len(dir_segs))):
                return directory.rstrip("/")
            if len(remaining) < len(dir_segs) and all(
                    _segment_pattern_matches(remaining[k], dir_segs[k])
                    for k in range(len(remaining))):
                return directory.rstrip("/")
    return None


def _word_path_blocked_one(word):
    """명령 인자 단어 하나가 보호 경로를 가리키는지 검사."""
    if not word or PLACEHOLDER_RE.fullmatch(word):
        return None
    candidate = word.strip(",;:)")
    if not candidate or candidate.startswith("-") and "=" not in candidate:
        # -rf 같은 플래그는 경로가 아니다. --file=.env는 아래에서 검사한다.
        if not candidate.startswith("--"):
            return None
    if path_blocked(candidate):
        return candidate
    scrubbed = _norm_path_text(candidate)
    for example in ENV_EXAMPLES:
        scrubbed = re.sub(re.escape(example), " ", scrubbed,
                          flags=re.IGNORECASE)
    if re.search(r"(?<![\w.-])\.env(?:rc)?(?:\.[\w-]+)?(?![\w-])", scrubbed,
                 re.IGNORECASE):
        return ".env*"
    for pattern in DENY_PATHS:
        core = _norm_path_text(pattern).replace("~/", "").lstrip("/").replace("/**", "")
        if core and core.lower() != ".env" and re.search(
                r"(?<![\w.-])" + re.escape(core) + r"(?![\w-])",
                scrubbed, re.IGNORECASE):
            return core
    # symlink 실경로: cat link.txt(→.env) 차단
    if candidate and not candidate.startswith("-") \
            and os.path.lexists(candidate) and path_blocked(candidate):
        return candidate
    return None


def word_path_blocked(word):
    """브레이스 대안을 펼치고 글롭 패턴까지 포함해 단어를 검사한다."""
    if not word or PLACEHOLDER_RE.fullmatch(word):
        return None
    for alternative in _word_alternatives(word):
        if _glob_meta(alternative):
            hit = _word_glob_blocked(alternative)
        else:
            hit = _word_path_blocked_one(alternative)
        if hit:
            return hit
    return None


# ---------------------------------------------------------------- 셸 스캐너

def _matching_paren(text, start):
    """text[start]가 '('일 때 짝이 맞는 ')' 인덱스. 없으면 len(text)."""
    depth = 0
    i = start
    in_s = in_d = False
    while i < len(text):
        ch = text[i]
        if in_s:
            if ch == "'":
                in_s = False
            i += 1
            continue
        if in_d:
            if ch == "\\" and i + 1 < len(text):
                i += 2
                continue
            if ch == '"':
                in_d = False
            elif text.startswith("$(", i) or text.startswith("<(", i) \
                    or text.startswith(">(", i):
                depth += 1
                i += 2
                continue
            elif ch == ")" and depth > 0:
                depth -= 1
            i += 1
            continue
        if ch == "\\" and i + 1 < len(text):
            i += 2
            continue
        if ch == "'":
            in_s = True
        elif ch == '"':
            in_d = True
        elif ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
            if depth == 0:
                return i
        i += 1
    return len(text)


def _decode_ansi_c(body):
    """$'...' 본문의 이스케이프를 실제 문자열로 바꾼다."""
    out = []
    i = 0
    simple = {"n": "\n", "t": "\t", "r": "\r", "a": "\a", "b": "\b",
              "f": "\f", "v": "\v", "e": "\x1b", "\\": "\\", "'": "'",
              '"': '"', "?": "?"}
    while i < len(body):
        ch = body[i]
        if ch != "\\" or i + 1 >= len(body):
            out.append(ch)
            i += 1
            continue
        esc = body[i + 1]
        if esc in simple:
            out.append(simple[esc])
            i += 2
        elif esc == "x":
            m = re.match(r"[0-9a-fA-F]{1,2}", body[i + 2:])
            if m:
                out.append(chr(int(m.group(0), 16)))
                i += 2 + len(m.group(0))
            else:
                out.append("x")
                i += 2
        elif esc in "uU":
            width = 4 if esc == "u" else 8
            m = re.match(r"[0-9a-fA-F]{1,%d}" % width, body[i + 2:])
            if m:
                try:
                    out.append(chr(int(m.group(0), 16)))
                except (ValueError, OverflowError):
                    pass
                i += 2 + len(m.group(0))
            else:
                i += 2
        elif esc in "01234567":
            m = re.match(r"[0-7]{1,3}", body[i + 1:])
            out.append(chr(int(m.group(0), 8) & 0xFF))
            i += 1 + len(m.group(0))
        elif esc == "c" and i + 2 < len(body):
            out.append(chr(ord(body[i + 2].upper()) & 0x1F))
            i += 3
        else:
            out.append(esc)
            i += 2
    return "".join(out)


class _Context:
    """재귀 검사 공유 상태: here-doc 본문, 치환 정보, 깊이."""

    def __init__(self):
        self.heredocs = []      # [{body, quoted}]
        self.substs = {}        # placeholder 이름 -> {inner, literal, decoder}
        self.counter = 0
        self.top_segment = 0
        self.top_prefix_env = False

    def next_id(self, prefix):
        self.counter += 1
        return "%s%d" % (prefix, self.counter)


def _extract_heredocs(cmd, ctx):
    """here-doc 본문을 분리한다. (본문이 제거된 명령, 본문 목록) 반환.

    본문은 placeholder 리다이렉션 대상(__HEREDOC_n__)으로 연결되며,
    셸/source가 읽는 경우에만 명령으로 검사한다. cat 등 데이터로 읽는
    본문은 문서 내용이라 검사하지 않는다 (따옴표 없는 구분자면 본문 안
    명령 치환은 실행되므로 따로 검사한다 — bash_blocked에서 처리).
    """
    found = []  # (line_end_index, delimiter, strip_tabs, quoted)
    i = 0
    in_s = in_d = False
    arith = 0
    while i < len(cmd):
        ch = cmd[i]
        if in_s:
            if ch == "'":
                in_s = False
            i += 1
            continue
        if in_d:
            if ch == "\\" and i + 1 < len(cmd):
                i += 2
                continue
            if ch == '"':
                in_d = False
            i += 1
            continue
        if ch == "\\" and i + 1 < len(cmd):
            i += 2
            continue
        if ch == "'":
            in_s = True
            i += 1
            continue
        if ch == '"':
            in_d = True
            i += 1
            continue
        if ch == "#" and (i == 0 or cmd[i - 1] in " \t\n;|&("):
            nl = cmd.find("\n", i)
            i = len(cmd) if nl < 0 else nl
            continue
        if cmd.startswith("$((", i) or cmd.startswith("((", i):
            arith += 1
            i += 3 if cmd.startswith("$((", i) else 2
            continue
        if arith and cmd.startswith("))", i):
            arith -= 1
            i += 2
            continue
        if cmd.startswith("$(", i) or cmd.startswith("<(", i) \
                or cmd.startswith(">(", i):
            # 치환 안 here-doc은 재귀 검사에서 처리한다 (여기서는 건너뜀).
            # 단, 본문 줄이 바깥 줄 구조와 섞이면 근사 처리한다.
            i += 2
            continue
        if not arith and cmd.startswith("<<", i) \
                and not cmd.startswith("<<<", i) \
                and (i == 0 or cmd[i - 1] != "<"):
            m = re.match(r"<<(-)?[ \t]*(['\"\\]?)([A-Za-z0-9_][A-Za-z0-9_.-]*)\2",
                         cmd[i:])
            if m:
                line_end = cmd.find("\n", i)
                if line_end < 0:
                    line_end = len(cmd)
                found.append((i, i + m.end(), line_end, m.group(3),
                              bool(m.group(1)), bool(m.group(2))))
                i += m.end()
                continue
        i += 1
    if not found:
        return cmd, []
    # 줄 단위로 본문을 걷어낸다. 같은 줄의 here-doc은 순서대로 본문이 온다.
    lines = cmd.split("\n")
    # 각 found가 속한 줄 번호 계산
    offsets = []
    pos = 0
    for line in lines:
        offsets.append(pos)
        pos += len(line) + 1

    def line_of(index):
        lo = 0
        for idx, off in enumerate(offsets):
            if off <= index:
                lo = idx
        return lo

    by_line = {}
    for item in found:
        by_line.setdefault(line_of(item[0]), []).append(item)
    out_lines = []
    bodies = []
    idx = 0
    while idx < len(lines):
        line = lines[idx]
        if idx in by_line:
            # 연산자를 placeholder 대상으로 바꾼다 (뒤에서부터 치환)
            items = sorted(by_line[idx], key=lambda x: -x[0])
            new_line = line
            placeholders = {}
            for start, end, _le, delim, strip_tabs, quoted in items:
                rel_start = start - offsets[idx]
                rel_end = end - offsets[idx]
                placeholder = "__HEREDOC_%d__" % (len(ctx.heredocs)
                                                  + len(placeholders))
                placeholders[start] = placeholder
                new_line = (new_line[:rel_start] + "<< " + placeholder
                            + new_line[rel_end:])
            out_lines.append(new_line)
            idx += 1
            for start, _end, _le, delim, strip_tabs, quoted in \
                    sorted(by_line[idx - 1], key=lambda x: x[0]):
                body_lines = []
                while idx < len(lines):
                    candidate = lines[idx].lstrip("\t") if strip_tabs \
                        else lines[idx]
                    if candidate.strip() == delim:
                        idx += 1
                        break
                    body_lines.append(lines[idx])
                    idx += 1
                body = "\n".join(body_lines)
                if body_lines:
                    body += "\n"
                entry = {"body": body, "quoted": quoted,
                         "placeholder": placeholders[start]}
                ctx.heredocs.append(entry)
                bodies.append(entry)
            continue
        out_lines.append(line)
        idx += 1
    return "\n".join(out_lines), bodies


def split_segments(cmd):
    """명령을 세그먼트로 나눈다. [(텍스트, 앞_구분자)] 반환.

    구분자: ; & | || && 개행 ( ) { } ;; 등. 따옴표·명령 치환·프로세스
    치환·${}·산술·[[ ]]·배열 대입 안의 구분자는 나누지 않는다.
    """
    segments = []
    cur = []
    sep_before = None
    i = 0
    in_s = in_d = False
    subst_depth = 0     # $( <( >( ${ 깊이
    arith_depth = 0
    test_depth = 0      # [[ ]]
    array_depth = 0     # name=( ... )
    extglob_depth = 0   # @(a|b) 등 extglob 그룹 깊이
    at_word_start = True

    def flush(sep):
        nonlocal cur, sep_before
        text = "".join(cur).strip()
        if text:
            segments.append((text, sep_before))
        cur = []
        sep_before = sep

    while i < len(cmd):
        ch = cmd[i]
        if in_s:
            cur.append(ch)
            if ch == "'":
                in_s = False
            i += 1
            continue
        if in_d:
            cur.append(ch)
            if ch == "\\" and i + 1 < len(cmd):
                cur.append(cmd[i + 1])
                i += 2
                continue
            if ch == '"':
                in_d = False
            elif cmd.startswith("$(", i) or cmd.startswith("<(", i) \
                    or cmd.startswith(">(", i) or cmd.startswith("${", i):
                subst_depth += 1
                cur.append(cmd[i + 1])
                i += 2
                continue
            elif ch == ")" and subst_depth > 0:
                subst_depth -= 1
            elif ch == "}" and subst_depth > 0:
                subst_depth -= 1
            i += 1
            continue
        if subst_depth > 0 or arith_depth > 0 or array_depth > 0:
            if ch == "\\" and i + 1 < len(cmd):
                cur.append(cmd[i:i + 2])
                i += 2
                continue
            if ch == "'":
                in_s = True
            elif ch == '"':
                in_d = True
            elif cmd.startswith("$(", i) or cmd.startswith("<(", i) \
                    or cmd.startswith(">(", i) or cmd.startswith("${", i):
                subst_depth += 1
                cur.append(cmd[i:i + 2])
                i += 2
                continue
            elif ch == "(" and (arith_depth > 0 or array_depth > 0):
                if arith_depth > 0:
                    arith_depth += 1
                else:
                    array_depth += 1
            elif ch == ")":
                if subst_depth > 0:
                    subst_depth -= 1
                elif arith_depth > 0:
                    arith_depth -= 1
                elif array_depth > 0:
                    array_depth -= 1
            elif ch == "}" and subst_depth > 0:
                subst_depth -= 1
            cur.append(ch)
            i += 1
            continue
        if ch == "\\" and i + 1 < len(cmd):
            if cmd[i + 1] == "\n":
                cur.append(" ")
            else:
                cur.append(cmd[i:i + 2])
            at_word_start = False
            i += 2
            continue
        if ch == "'":
            in_s = True
            cur.append(ch)
            at_word_start = False
            i += 1
            continue
        if ch == '"':
            in_d = True
            cur.append(ch)
            at_word_start = False
            i += 1
            continue
        if ch == "#" and at_word_start:
            nl = cmd.find("\n", i)
            i = len(cmd) if nl < 0 else nl
            continue
        if cmd.startswith("$((", i):
            arith_depth += 1
            cur.append("$((")
            at_word_start = False
            i += 3
            continue
        if cmd.startswith("((", i) and at_word_start:
            arith_depth += 1
            cur.append("((")
            at_word_start = False
            i += 2
            continue
        if cmd.startswith("$(", i) or cmd.startswith("<(", i) \
                or cmd.startswith(">(", i) or cmd.startswith("${", i):
            subst_depth += 1
            cur.append(cmd[i:i + 2])
            at_word_start = False
            i += 2
            continue
        if cmd.startswith("[[", i) and at_word_start:
            test_depth += 1
            cur.append("[[")
            at_word_start = False
            i += 2
            continue
        if test_depth > 0 and cmd.startswith("]]", i):
            test_depth -= 1
            cur.append("]]")
            i += 2
            continue
        if ch == "(" and cur and "".join(cur).rstrip().endswith("="):
            array_depth += 1
            cur.append(ch)
            at_word_start = False
            i += 1
            continue
        if extglob_depth > 0:
            # extglob 그룹 안의 |·괄호는 구분자가 아니다
            if ch == "\\" and i + 1 < len(cmd):
                cur.append(cmd[i:i + 2])
                i += 2
                continue
            if ch == "'":
                in_s = True
            elif ch == '"':
                in_d = True
            elif ch == "(":
                extglob_depth += 1
            elif ch == ")":
                extglob_depth -= 1
            cur.append(ch)
            at_word_start = False
            i += 1
            continue
        if ch == "(" and cur and cur[-1] in "@?*+!" and test_depth == 0:
            extglob_depth = 1
            cur.append(ch)
            at_word_start = False
            i += 1
            continue
        if test_depth == 0:
            two = cmd[i:i + 2]
            if two in ("&&", "||", ";;", ";&", "|&"):
                flush(two)
                at_word_start = True
                i += 2
                continue
            if ch in ";\n":
                flush(ch)
                at_word_start = True
                i += 1
                continue
            if ch == "&":
                if cmd.startswith("&>", i) or (cur and cur[-1] in "<>"):
                    cur.append(ch)
                    i += 1
                    continue
                flush("&")
                at_word_start = True
                i += 1
                continue
            if ch == "|":
                flush("|")
                at_word_start = True
                i += 1
                continue
            if ch in "()":
                flush(ch)
                at_word_start = True
                i += 1
                continue
            if ch == "{" and at_word_start and \
                    (i + 1 >= len(cmd) or cmd[i + 1] in " \t\n;"):
                flush("{")
                at_word_start = True
                i += 1
                continue
            if ch == "}" and at_word_start:
                flush("}")
                at_word_start = True
                i += 1
                continue
        cur.append(ch)
        at_word_start = ch in " \t"
        i += 1
    flush(None)
    return segments


class _Segment:
    def __init__(self):
        self.words = []       # 확장된 단어 문자열 목록
        self.redirs = []      # [(연산자, 대상 단어)]
        self.substs = []      # 명령 치환 placeholder 이름 목록
        self.procsubsts = []  # 프로세스 치환 placeholder 이름 목록


def _expand_var(name, env, ctx):
    """변수 이름 → 값 또는 placeholder."""
    if name == "IFS":
        return env.get("IFS", " \t\n")
    if name in env:
        return env[name]
    return "\x01%s\x02" % name


def _param_pattern_match(text, pattern):
    """파라미터 확장 패턴 매칭. *·?는 /도 매칭한다 (셸 의미)."""
    pattern = re.sub(r"\\(.)", r"[\1]", pattern, flags=re.S)
    pattern = pattern.replace("[^", "[!")
    return fnmatch.fnmatchcase(text, pattern)



def _glob_regex(pattern, lazy=False):
    """글롭 패턴 → 정규식. extglob 등 못 바꾸면 None (fail-closed)."""
    if "(" in pattern:
        return None
    out = []
    i = 0
    while i < len(pattern):
        c = pattern[i]
        if c == "*":
            out.append(".*?" if lazy else ".*")
        elif c == "?":
            out.append(".")
        elif c == "[":
            j = pattern.find("]", i + 1)
            if j <= i + 1:
                out.append(re.escape(c))
            else:
                inner = pattern[i + 1:j]
                if inner.startswith("!"):
                    inner = "^" + inner[1:]
                out.append("[" + inner.replace(chr(92), chr(92) * 2) + "]")
                i = j
        elif c == chr(92) and i + 1 < len(pattern):
            out.append(re.escape(pattern[i + 1]))
            i += 1
        else:
            out.append(re.escape(c))
        i += 1
    return "".join(out)


_PARAM_MAX = 512


def _param_trim(value, pattern, op):
    """${VAR#pat}/${VAR##pat}/${VAR%pat}/${VAR%%pat} 실제 제거.

    긴 값은 O(n^2) 매칭을 피한다. 리터럴 패턴은 선형으로 처리하고,
    단순 글롭은 실제로 계산하고, 복잡한 글롭(* 2개 이상)은
    fail-closed placeholder로 바꿔 조립 우회와 백트래킹을 막는다.
    중간 길이 값의 다중 *도 구버전 Python 백트래킹을 피해 같은 경로로 보낸다."""
    if (len(value) > _PARAM_MAX or len(pattern) > _PARAM_MAX
            or (pattern.count("*") >= 2 and len(value) > 64)):
        if any(c in pattern for c in "*?["):
            # 긴 값+글롭도 실제로 계산한다. placeholder로 넘기면
            # .env 조립이 그대로 통과한다 (fail-open).
            rx = None if len(pattern) > _PARAM_MAX or pattern.count("*") >= 2 else _glob_regex(
                pattern, lazy=(op == "#"))
            if rx is None:
                return "\x01BRACED\x02.env"
            try:
                if op in ("#", "##"):
                    m = re.match("(?s)(?:" + rx + ")(.*)$", value)
                    return m.group(1) if m else value
                prefix = "(.*?)" if op == "%%" else "(.*)"
                m = re.match("(?s)" + prefix + "(?:" + rx + ")$", value)
                return m.group(1) if m else value
            except re.error:
                return "\x01BRACED\x02.env"
        if op in ("#", "##") and value.startswith(pattern):
            return value[len(pattern):]
        if op in ("%", "%%") and pattern and value.endswith(pattern):
            return value[:-len(pattern)]
        return value
    if op in ("#", "##"):
        indices = range(len(value) + 1) if op == "#" else \
            range(len(value), -1, -1)
        for i in indices:
            if _param_pattern_match(value[:i], pattern):
                return value[i:]
        return value
    indices = range(len(value), -1, -1) if op == "%" else \
        range(len(value) + 1)
    for i in indices:
        if _param_pattern_match(value[i:], pattern):
            return value[:i]
    return value


def _param_substitute(value, pattern, replacement, replace_all, anchor):
    """${VAR/pat/repl} 치환. 각 위치에서 가장 긴 매칭을 바꾼다.

    긴 값은 O(n^2) 매칭을 피한다 (리터럴 선형, 단순 글롭 계산,
    복잡한 글롭은 fail-closed). 중간 길이 값의 다중 *도 같은 경로로 보낸다."""
    if (len(value) > _PARAM_MAX or len(pattern) > _PARAM_MAX
            or (pattern.count("*") >= 2 and len(value) > 64)):
        if any(c in pattern for c in "*?["):
            rx = None if len(pattern) > _PARAM_MAX or pattern.count("*") >= 2 else _glob_regex(pattern)
            if rx is None:
                return "\x01BRACED\x02.env"
            try:
                if anchor == "start":
                    return re.sub("(?s)^(?:" + rx + ")",
                                  lambda m: replacement, value, count=1)
                if anchor == "end":
                    return re.sub("(?s)(?:" + rx + ")$",
                                  lambda m: replacement, value, count=1)
                return re.sub("(?s)(?:" + rx + ")",
                              lambda m: replacement, value,
                              count=0 if replace_all else 1)
            except re.error:
                return "\x01BRACED\x02.env"
        if pattern == "":
            return value + replacement if anchor == "end" else replacement + value
        if anchor == "start":
            return replacement + value[len(pattern):] \
                if value.startswith(pattern) else value
        if anchor == "end":
            return value[:-len(pattern)] + replacement \
                if value.endswith(pattern) else value
        return value.replace(pattern, replacement) if replace_all \
            else value.replace(pattern, replacement, 1)
    if pattern == "":
        return value + replacement if anchor == "end" \
            else replacement + value
    out = []
    pos = 0
    while pos <= len(value):
        found = None
        starts = [0] if anchor == "start" else range(pos, len(value) + 1)
        for start in starts:
            for end in range(len(value), start - 1, -1):
                if anchor == "end" and end != len(value):
                    continue
                if _param_pattern_match(value[start:end], pattern):
                    found = (start, end)
                    break
            if found:
                break
        if not found:
            out.append(value[pos:])
            break
        start, end = found
        out.append(value[pos:start])
        out.append(replacement)
        if not replace_all or anchor in ("start", "end"):
            out.append(value[end:])
            break
        if end == start:
            if end >= len(value):
                break
            out.append(value[end])
            pos = end + 1
        else:
            pos = end
    return "".join(out)


def _expand_braced(body, env, ctx):
    """${...} 본문 확장 (기본값/대체/부분문자열 등 흔한 형태)."""
    if body.startswith("#") and re.fullmatch(r"#[A-Za-z_][A-Za-z0-9_]*", body):
        return "\x01LEN\x02"
    indirect = body.startswith("!")
    if indirect:
        body = body[1:]
    m = re.match(r"^([A-Za-z_][A-Za-z0-9_]*)(\[([^\]]+)\])?(.*)$", body, re.S)
    if not m:
        if re.fullmatch(r"[0-9@*#?$!_-]", body or ""):
            return "\x01SPECIAL\x02"
        return "\x01BRACED\x02"
    name, _bracket, index, rest = m.groups()
    key = "%s[%s]" % (name, index) if index is not None else name
    value = env.get(key)
    if value is None and index is not None and index in ("@", "*"):
        value = env.get(name)
    if indirect and value is not None:
        value = env.get(value)
        key = value if value is not None else key
    if not rest:
        if value is not None:
            return value
        return _expand_var(key, env, ctx)
    for op in (":-", ":=", ":+", ":?", "-", "=", "+", "?"):
        if rest.startswith(op):
            arg = rest[len(op):]
            arg_value = _expand_fragment(arg, env, ctx)
            empty = value is None or (op.startswith(":") and value == "")
            if op.endswith("-"):
                return arg_value if empty else value
            if op.endswith("="):
                if empty:
                    env[key] = arg_value
                    return arg_value
                return value
            if op.endswith("+"):
                return arg_value if not empty else ""
            return value if not empty else "\x01UNSET\x02"
    if rest.startswith(":") and re.match(r"^:\s*-?\d+", rest):
        # 부분 문자열 ${VAR:offset[:length]}
        if value is None:
            return _expand_var(key, env, ctx)
        parts = rest[1:].split(":")
        try:
            offset = int(parts[0].strip())
            start = offset if offset >= 0 else max(0, len(value) + offset)
            if len(parts) > 1 and parts[1].strip():
                return value[start:start + int(parts[1].strip())]
            return value[start:]
        except ValueError:
            return value
    if rest in ("^^", ",,"):
        if value is None:
            return _expand_var(key, env, ctx)
        return value.upper() if rest == "^^" else value.lower()
    if value is None or PLACEHOLDER_RE.search(value):
        return _expand_var(key, env, ctx)
    if rest.startswith(("##", "#", "%%", "%")):
        # 접두/접미 제거 ${VAR#pat} 등 — 조립 결과가 .env가 될 수 있다
        op = rest[:2] if rest[:2] in ("##", "%%") else rest[:1]
        pattern = _expand_fragment(rest[len(op):], env, ctx)
        if PLACEHOLDER_RE.search(pattern):
            return "\x01BRACED\x02"
        return _param_trim(value, pattern, op)
    if rest.startswith("/"):
        replace_all = rest.startswith("//")
        body = rest[2:] if replace_all else rest[1:]
        anchor = None
        if body.startswith("#"):
            anchor, body = "start", body[1:]
        elif body.startswith("%"):
            anchor, body = "end", body[1:]
        split = None
        in_class = False
        i = 0
        while i < len(body):
            ch = body[i]
            if ch == "\\":
                i += 2
                continue
            if ch == "[":
                in_class = True
            elif ch == "]":
                in_class = False
            elif ch == "/" and not in_class:
                split = i
                break
            i += 1
        pattern = body if split is None else body[:split]
        replacement = "" if split is None else body[split + 1:]
        pattern = _expand_fragment(pattern, env, ctx)
        replacement = _expand_fragment(replacement, env, ctx)
        if PLACEHOLDER_RE.search(pattern) or \
                PLACEHOLDER_RE.search(replacement):
            return "\x01BRACED\x02"
        return _param_substitute(value, pattern, replacement,
                                  replace_all, anchor)
    case_match = re.match(r"^(\^\^?|,,?)(.*)$", rest, re.S)
    if case_match:
        op, pattern = case_match.groups()
        pattern = _expand_fragment(pattern, env, ctx)
        if PLACEHOLDER_RE.search(pattern):
            return "\x01BRACED\x02"
        chars = list(value)
        limit = len(chars) if len(op) == 2 else min(1, len(chars))
        for i in range(limit):
            if not pattern or _param_pattern_match(chars[i], pattern):
                chars[i] = chars[i].upper() if op.startswith("^") \
                    else chars[i].lower()
        return "".join(chars)
    if rest == "@L":
        return value.lower()
    if rest == "@U":
        return value.upper()
    return value


def _expand_fragment(text, env, ctx):
    """${VAR:-기본값} 안쪽 같은 짧은 조각의 변수 확장."""
    out = []
    i = 0
    while i < len(text):
        if text.startswith("${", i):
            end = text.find("}", i)
            if end < 0:
                out.append(text[i:])
                break
            out.append(_expand_braced(text[i + 2:end], env, ctx))
            i = end + 1
            continue
        m = re.match(r"\$([A-Za-z_][A-Za-z0-9_]*)", text[i:])
        if m:
            out.append(_expand_var(m.group(1), env, ctx))
            i += m.end()
            continue
        if text[i] not in "\"'":
            out.append(text[i])
        i += 1
    return "".join(out)


def _printf_literal(words):
    """printf 인자 → 리터럴 출력 근사. 알 수 없으면 None."""
    if not words:
        return None
    fmt = words[0]
    args = list(words[1:])
    if PLACEHOLDER_RE.search(fmt):
        return None
    out = []
    i = 0
    arg_index = 0
    while i < len(fmt):
        ch = fmt[i]
        if ch == "\\" and i + 1 < len(fmt):
            esc = fmt[i + 1]
            if esc == "x":
                m = re.match(r"[0-9a-fA-F]{1,2}", fmt[i + 2:])
                if m:
                    out.append(chr(int(m.group(0), 16)))
                    i += 2 + len(m.group(0))
                    continue
            if esc in "01234567":
                m = re.match(r"[0-7]{1,3}", fmt[i + 1:])
                out.append(chr(int(m.group(0), 8) & 0xFF))
                i += 1 + len(m.group(0))
                continue
            out.append(_decode_ansi_c(fmt[i:i + 2]))
            i += 2
            continue
        if ch == "%" and i + 1 < len(fmt):
            spec = fmt[i + 1]
            if spec == "%":
                out.append("%")
            elif spec in "sdq":
                if arg_index < len(args):
                    if PLACEHOLDER_RE.search(args[arg_index]):
                        return None
                    out.append(args[arg_index])
                    arg_index += 1
            else:
                out.append("%" + spec)
            i += 2
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def _echo_literal(words):
    """echo 인자 → 리터럴 출력 근사. 알 수 없으면 None."""
    args = list(words)
    interpret = False
    while args and re.fullmatch(r"-[neE]+", args[0]):
        if "e" in args[0]:
            interpret = True
        args = args[1:]
    if any(PLACEHOLDER_RE.search(a) for a in args):
        return None
    text = " ".join(args)
    if interpret:
        text = _decode_ansi_c(text)
    return text


def _is_decoder(words):
    """base64 -d / xxd -r / openssl enc -d 같은 디코더 명령인지."""
    if not words:
        return False
    head = os.path.basename(words[0]).lower()
    args = words[1:]
    if head in ("base64", "base32", "basenc"):
        return any(a in ("-d", "--decode") or
                   (a.startswith("-") and not a.startswith("--")
                    and "d" in a[1:]) for a in args)
    if head == "xxd":
        return any(a.startswith("-") and "r" in a[1:] for a in args
                   if not a.startswith("--"))
    if head == "openssl":
        return "enc" in args and "-d" in args or \
            ("base64" in args and "-d" in args)
    if head in ("gzip", "gunzip", "zcat", "xz", "bzip2", "unzip"):
        return True
    if head == "rev":
        return True
    return False


def _decode_literal(text, words):
    """디코더 명령으로 리터럴을 디코딩한 결과. 실패하면 None."""
    import base64 as _b64
    head = os.path.basename(words[0]).lower() if words else ""
    compact = re.sub(r"\s+", "", text)
    try:
        if head in ("base64", "openssl"):
            return _b64.b64decode(compact, validate=False).decode(
                "utf-8", "replace")
        if head == "base32":
            return _b64.b32decode(compact).decode("utf-8", "replace")
        if head == "xxd":
            return bytes.fromhex(compact).decode("utf-8", "replace")
        if head == "rev":
            return text[::-1]
    except Exception:
        return None
    return None


def _pipeline_literal(cmd, env, ctx, depth):
    """명령 치환/프로세스 치환 안쪽이 리터럴 출력이면 그 문자열.

    echo/printf 리터럴, which/command -v 조회, 디코더 파이프
    (echo <b64> | base64 -d)를 따라간다. 알 수 없으면 None.
    """
    segments = split_segments(cmd)
    if not segments:
        return None
    literal = None
    for index, (text, sep) in enumerate(segments):
        seg = tokenize(text, dict(env), ctx, depth)
        words = seg.words
        if not words:
            return None
        head = os.path.basename(words[0]).lower()
        if index == 0:
            if head == "echo":
                literal = _echo_literal(words[1:])
            elif head == "printf":
                literal = _printf_literal(words[1:])
            elif head in ("which", "type") and len(words) >= 2:
                literal = words[-1]
            elif head == "command" and len(words) >= 3 \
                    and words[1] in ("-v", "-V"):
                literal = words[2]
            else:
                return None
            if literal is None:
                return None
        else:
            if sep != "|":
                return None
            if _is_decoder(words):
                literal = _decode_literal(literal, words)
                if literal is None:
                    return None
            elif head in ("cat", "tee"):
                pass
            elif head == "tr" and len(words) >= 3:
                literal = literal.translate(str.maketrans(
                    "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ",
                    "nopqrstuvwxyzabcdefghijklmNOPQRSTUVWXYZABCDEFGHIJKLM")) \
                    if "a-z" in words[1] else None
                if literal is None:
                    return None
            else:
                return None
    return literal


def _pipeline_is_decoder(cmd, env, ctx, depth):
    segments = split_segments(cmd)
    if not segments:
        return False
    text = segments[-1][0]
    seg = tokenize(text, dict(env), ctx, depth)
    return _is_decoder(seg.words)


def tokenize(text, env, ctx, depth=0):
    """세그먼트 텍스트 → _Segment (단어 확장·리다이렉션·치환 수집)."""
    seg = _Segment()
    words = []
    cur = []
    cur_active = False
    pending_redir = None
    i = 0

    def flush_word():
        nonlocal cur, cur_active, pending_redir
        if not cur_active:
            return
        word = "".join(cur)
        cur = []
        cur_active = False
        if pending_redir is not None:
            seg.redirs.append((pending_redir, word))
            pending_redir = None
        else:
            words.append(word)

    def append_text(value, split=False):
        nonlocal cur, cur_active
        cur_active = True
        if not split:
            cur.append(value)
            return
        # 따옴표 없는 확장 결과는 단어 분리된다 ($X, ${IFS} 등)
        parts = re.split(r"[ \t\n]+", value)
        for index, part in enumerate(parts):
            if index > 0:
                flush_word()
                cur_active = True
            if part:
                cur.append(part)
        if value and value[-1] in " \t\n":
            flush_word()

    def read_dollar(pos, quoted):
        """$ 확장 하나를 읽어 (값, 다음 위치, 분리 여부) 반환."""
        rest = text[pos:]
        if rest.startswith("$'"):
            end = pos + 2
            while end < len(text):
                if text[end] == "\\":
                    end += 2
                    continue
                if text[end] == "'":
                    break
                end += 1
            return _decode_ansi_c(text[pos + 2:end]), min(end + 1, len(text)), False
        if rest.startswith('$"'):
            return None, pos + 1, False  # $"..."는 큰따옴표로 이어서 처리
        if rest.startswith("$(("):
            end = text.find("))", pos)
            end = len(text) if end < 0 else end + 2
            return "\x01ARITH\x02", end, False
        if rest.startswith("$("):
            close = _matching_paren(text, pos + 1)
            inner = text[pos + 2:close]
            name = ctx.next_id("SUBST")
            literal = _pipeline_literal(inner, env, ctx, depth)
            ctx.substs[name] = {
                "inner": inner, "literal": literal,
                "decoder": _pipeline_is_decoder(inner, env, ctx, depth)}
            seg.substs.append(name)
            value = literal if literal is not None else "\x01%s\x02" % name
            return value, min(close + 1, len(text)), not quoted
        if rest.startswith("${"):
            end = pos + 2
            nest = 1
            while end < len(text) and nest:
                if text.startswith("${", end):
                    nest += 1
                    end += 2
                    continue
                if text[end] == "}":
                    nest -= 1
                    if nest == 0:
                        break
                end += 1
            value = _expand_braced(text[pos + 2:end], env, ctx)
            return value, min(end + 1, len(text)), not quoted
        m = re.match(r"\$([A-Za-z_][A-Za-z0-9_]*)", rest)
        if m:
            return _expand_var(m.group(1), env, ctx), pos + m.end(), not quoted
        if len(rest) >= 2 and rest[1] in "0123456789@*#?$!_-":
            return "\x01SPECIAL\x02", pos + 2, False
        return "$", pos + 1, False

    while i < len(text):
        ch = text[i]
        if ch in " \t":
            flush_word()
            i += 1
            continue
        if ch == "#" and not cur_active:
            break
        if ch == "'":
            end = text.find("'", i + 1)
            if end < 0:
                end = len(text)
            append_text(text[i + 1:end])
            i = min(end + 1, len(text))
            continue
        if ch == '"':
            i += 1
            cur_active = True
            while i < len(text) and text[i] != '"':
                if text[i] == "\\" and i + 1 < len(text) \
                        and text[i + 1] in '$`"\\\n':
                    if text[i + 1] != "\n":
                        cur.append(text[i + 1])
                    i += 2
                    continue
                if text[i] == "$":
                    value, i, _split = read_dollar(i, quoted=True)
                    if value is not None:
                        cur.append(value)
                    continue
                if text[i] == "`":
                    end = text.find("`", i + 1)
                    if end < 0:
                        end = len(text)
                    inner = text[i + 1:end]
                    name = ctx.next_id("SUBST")
                    literal = _pipeline_literal(inner, env, ctx, depth)
                    ctx.substs[name] = {
                        "inner": inner, "literal": literal,
                        "decoder": _pipeline_is_decoder(inner, env, ctx, depth)}
                    seg.substs.append(name)
                    cur.append(literal if literal is not None
                               else "\x01%s\x02" % name)
                    i = min(end + 1, len(text))
                    continue
                cur.append(text[i])
                i += 1
            i = min(i + 1, len(text))
            continue
        if ch == "`":
            end = text.find("`", i + 1)
            if end < 0:
                end = len(text)
            inner = text[i + 1:end]
            name = ctx.next_id("SUBST")
            literal = _pipeline_literal(inner, env, ctx, depth)
            ctx.substs[name] = {
                "inner": inner, "literal": literal,
                "decoder": _pipeline_is_decoder(inner, env, ctx, depth)}
            seg.substs.append(name)
            append_text(literal if literal is not None
                        else "\x01%s\x02" % name, split=True)
            i = min(end + 1, len(text))
            continue
        if text.startswith("<(", i) or text.startswith(">(", i):
            close = _matching_paren(text, i + 1)
            inner = text[i + 2:close]
            name = ctx.next_id("PROCSUBST")
            literal = _pipeline_literal(inner, env, ctx, depth)
            ctx.substs[name] = {
                "inner": inner, "literal": literal,
                "decoder": _pipeline_is_decoder(inner, env, ctx, depth)}
            seg.procsubsts.append(name)
            append_text("\x01%s\x02" % name)
            i = min(close + 1, len(text))
            continue
        if ch == "$":
            value, i, split = read_dollar(i, quoted=False)
            if value is None:
                continue  # $"..." — 다음 큰따옴표 처리로
            append_text(value, split=split)
            continue
        if ch == "\\" and i + 1 < len(text):
            if text[i + 1] != "\n":
                append_text(text[i + 1])
            i += 2
            continue
        # 리다이렉션: [fd]> >> < <<< << >& <& >| <> &> &>>
        redir = None
        redir_len = 0
        if not cur_active or re.fullmatch(r"\d+", "".join(cur)):
            m = re.match(r"(\d*)(<<<|<<|>>|>&|<&|>\||<>|>|<)", text[i:])
            if m and (not cur_active or m.group(1)):
                redir = m.group(2)
                redir_len = m.end()
            elif text.startswith("&>>", i) or text.startswith("&>", i):
                redir = "&>>" if text.startswith("&>>", i) else "&>"
                redir_len = len(redir)
        if redir is not None:
            cur = []
            cur_active = False
            pending_redir = redir
            i += redir_len
            # >&2 같은 fd 복제는 대상이 숫자/-
            m = re.match(r"[0-9-]+", text[i:])
            if redir in (">&", "<&") and m:
                seg.redirs.append((redir, m.group(0)))
                pending_redir = None
                i += m.end()
            continue
        append_text(ch)
        i += 1
    flush_word()
    seg.words = words
    return seg


def _flag_letters(tokens):
    letters = set()
    for token in tokens:
        if token == "--":
            break
        if token.startswith("--"):
            name = token.split("=", 1)[0].lower()
            if name in LONG_FLAG_EQUIV:
                letters.add(LONG_FLAG_EQUIV[name])
        elif token.startswith("-") and len(token) > 1:
            # rm -R은 -r의 동의어다 (BSD/GNU 모두 재귀)
            letters.update("r" if c == "R" else c for c in token[1:])
    return letters


ASSIGN_RE = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*)(\[([^\]]+)\])?(\+?=)(.*)$",
                       re.S)


def _apply_assignment(word, env):
    m = ASSIGN_RE.match(word)
    if not m:
        return False
    name, _b, index, op, value = m.groups()
    key = "%s[%s]" % (name, index) if index is not None else name
    if op == "+=":
        env[key] = env.get(key, "") + value
    else:
        env[key] = value
    return True


def _skip_flags(words, i, with_arg=(), long_with_arg=()):
    """래퍼 플래그를 건너뛴 인덱스 반환. -- 뒤는 명령이다."""
    while i < len(words):
        token = words[i]
        if token == "--":
            return i + 1
        if token.startswith("--"):
            name = token.split("=", 1)[0]
            if name in long_with_arg and "=" not in token:
                i += 2
            else:
                i += 1
            continue
        if token.startswith("-") and token != "-":
            # -u root 처럼 인자를 받는 짧은 플래그가 끝에 있으면 다음도 건너뜀
            consumed_next = False
            for flag in with_arg:
                if token == "-" + flag:
                    consumed_next = True
                elif re.match(r"^-[A-Za-z]*%s$" % flag, token):
                    consumed_next = True
            i += 2 if consumed_next else 1
            continue
        break
    return i


def _deny_hit(words):
    """명령 위치 단어들이 deny 명령과 일치하면 차단 사유."""
    if not words:
        return None
    head = os.path.basename(words[0]).lower()
    if head.endswith(".exe"):
        head = head[:-4]
    normalized = [head] + list(words[1:])
    for bad in DENY_COMMANDS:
        # 명령명 대소문자 변형(CURL, RM)은 Windows/macOS에서 실제 실행된다
        bad_tokens = bad.lower().split()
        if not bad_tokens:
            continue
        if [w.lower() for w in normalized[:len(bad_tokens)]] == bad_tokens:
            return "위험 명령 차단: " + bad + " (명령 위치에서 실행)"
        if len(bad_tokens) >= 2 and head == bad_tokens[0] \
                and all(t.startswith("-") for t in bad_tokens[1:]):
            needed = _flag_letters(bad_tokens[1:])
            if needed and needed <= _flag_letters(normalized[1:]):
                return "위험 명령 차단: " + bad + " (플래그 변형)"
    return None


def _check_substs(seg, env, ctx, depth):
    """명령/프로세스 치환 안쪽 명령을 재귀 검사한다."""
    for name in seg.substs + seg.procsubsts:
        info = ctx.substs.get(name) or {}
        inner = info.get("inner")
        if inner:
            hit = bash_blocked(inner, dict(env), ctx, depth + 1)
            if hit:
                return hit
    return None


def _segment_literal(words):
    if not words:
        return None
    head = os.path.basename(words[0]).lower()
    if head == "echo":
        return _echo_literal(words[1:])
    if head == "printf":
        return _printf_literal(words[1:])
    return None


def bash_blocked(cmd, env=None, ctx=None, depth=0):
    if depth > MAX_DEPTH:
        return "위험 명령 차단: 셸 중첩이 너무 깊습니다 (재귀 검사 한계)"
    if env is None:
        env = {}
    if ctx is None:
        ctx = _Context()
    if cmd is None:
        return None
    cmd = str(cmd)
    if len(cmd) > MAX_COMMAND_CHARS:
        return "위험 명령 차단: 명령이 너무 길어 정적 검사를 할 수 없습니다"
    cmd, bodies = _extract_heredocs(cmd, ctx)
    heredoc_by_placeholder = {b["placeholder"]: b for b in bodies}
    # 따옴표 없는 here-doc 본문의 명령 치환은 데이터로 읽혀도 실행된다.
    for body in bodies:
        if not body["quoted"]:
            for m in re.finditer(r"\$\(", body["body"]):
                close = _matching_paren(body["body"], m.start() + 1)
                hit = bash_blocked(body["body"][m.start() + 2:close],
                                   dict(env), ctx, depth + 1)
                if hit:
                    return hit
    segments = split_segments(cmd)
    prev = None  # {literal, decoder, words}
    in_case = False
    expect_pattern = False
    for index, (text, sep) in enumerate(segments):
        next_sep = segments[index + 1][1] if index + 1 < len(segments) \
            else None
        seg = tokenize(text, env, ctx, depth)
        hit = _check_substs(seg, env, ctx, depth)
        if hit:
            return hit
        words = list(seg.words)
        # 리다이렉션 대상 검사 (<<< 문자열과 fd 복제 제외)
        for op, target in seg.redirs:
            if op == "<<<":
                continue
            if op == "<<" and target in heredoc_by_placeholder:
                continue  # 본문은 명령 종류에 따라 아래에서 검사
            if target in ("-",) or re.fullmatch(r"\d+", target or ""):
                continue
            if word_path_blocked(target):
                return "보호 경로 셸 리다이렉션 차단: " + target
            if op in (">", ">>", "&>", ">&") and state_path_blocked(target):
                return ("하네스 상태 파일 셸 쓰기 차단: " + target
                        + " — seed를 고쳐 재렌더하세요")
        if not words:
            prev = None
            continue
        # case 패턴 위치는 명령이 아니다
        if expect_pattern and next_sep == ")":
            expect_pattern = False
            prev = None
            continue
        # 키워드 제거
        while words and words[0] in KEYWORDS:
            keyword = words.pop(0)
            if keyword == "case":
                in_case = True
                expect_pattern = True
                words = []
                break
            if keyword == "esac":
                in_case = False
                expect_pattern = False
            if keyword in ("for", "select"):
                # for f in ... — 경로 언급만 검사하고 명령으로 보지 않는다
                for word in words:
                    if word_path_blocked(word):
                        return "보호 경로 셸 접근 차단: " + word
                words = []
                break
        if sep == ";;" and in_case:
            expect_pattern = True
        if not words:
            prev = None
            continue
        if words[0] == "function":
            prev = None
            continue
        if len(words) == 1 and next_sep == "(":
            prev = None  # 함수 정의 이름
            continue
        # 배열 대입 name=(a b c)
        array_match = re.match(
            r"^([A-Za-z_][A-Za-z0-9_]*)=\((.*)\)$", text.strip(), re.S)
        if array_match:
            inner = tokenize(array_match.group(2), env, ctx, depth)
            hit = _check_substs(inner, env, ctx, depth)
            if hit:
                return hit
            for pos, value in enumerate(inner.words):
                env["%s[%d]" % (array_match.group(1), pos)] = value
            if inner.words:
                env[array_match.group(1)] = inner.words[0]
            prev = None
            continue
        # 앞쪽 대입: 환경에 기록하고, 명령이 이어지면 그 환경으로 검사한다
        prefix_env = {}
        while words and ASSIGN_RE.match(words[0]):
            _apply_assignment(words[0], env)
            _apply_assignment(words[0], prefix_env)
            words = words[1:]
        if not words:
            prev = None
            continue
        if depth == 0:
            ctx.top_segment = index
            ctx.top_prefix_env = bool(prefix_env)
        hit = _analyze_command(words, seg, env, prefix_env, ctx, depth,
                               prev if sep == "|" else None,
                               heredoc_by_placeholder)
        if hit:
            return hit
        # 다음 파이프 세그먼트용 정보
        effective = _effective_words(words, env)
        literal = _segment_literal(effective)
        if literal is None and effective and os.path.basename(
                effective[0]) in ("cat", "tee"):
            for op, target in seg.redirs:
                if op == "<<" and target in heredoc_by_placeholder:
                    literal = heredoc_by_placeholder[target]["body"]
                if op == "<<<":
                    literal = target
        prev = {"literal": literal,
                "decoder": _is_decoder(effective),
                "words": effective}
    return None


def _effective_words(words, env):
    """래퍼를 벗긴 명령 단어들 (파이프 정보·리터럴 판정용 근사)."""
    words = list(words)
    while words and ASSIGN_RE.match(words[0]):
        words = words[1:]
    return words


def _analyze_command(words, seg, env, prefix_env, ctx, depth, pipe_prev,
                     heredoc_by_placeholder):
    """세그먼트 하나를 검사한다. 차단 사유 또는 None."""
    i = 0
    extra_env = dict(prefix_env)
    implicit_supply = False  # xargs가 stdin 목록을 암묵 피연산자로 공급
    # 래퍼 벗기기
    while i < len(words):
        head = os.path.basename(words[i]).lower()
        if head.endswith(".exe"):
            head = head[:-4]
        rest = words[i + 1:]
        if NETWORK_POLICY == "deny" and head in NETWORK_COMMANDS:
            return ("네트워크 차단: " + head
                    + " (network=deny, 전송 명령은 명령 위치에서 차단)")
        if NETWORK_POLICY == "ask" and head in NETWORK_COMMANDS and (
                i > 0 or depth > 0
                or getattr(ctx, "top_segment", 0) > 0
                or getattr(ctx, "top_prefix_env", False)
                or words[i] != head):
            # 직접 형태만 settings ask 규칙에 걸린다. 감싼 형태는
            # 승인 요청 없이 실행되므로 차단하고 직접 실행을 안내한다.
            return ("네트워크 승인 우회 차단: " + head
                    + " (network=ask에서는 전송 명령을 직접 형태로"
                    " 실행해 승인을 받으세요)")
        if head in ("export", "declare", "local", "readonly", "typeset"):
            for word in rest:
                if ASSIGN_RE.match(word):
                    _apply_assignment(word, env)
            return None
        if head == "read":
            names = [w for w in rest if re.fullmatch(
                r"[A-Za-z_][A-Za-z0-9_]*", w)]
            herestring = [t for op, t in seg.redirs if op == "<<<"]
            if names and herestring:
                env[names[0]] = herestring[0]
            return None
        if head in ("sudo", "doas"):
            i = _skip_flags(words, i + 1, with_arg="ughpCTtrU",
                            long_with_arg=("--user", "--group", "--host",
                                           "--prompt", "--chdir"))
            continue
        if head == "env":
            j = i + 1
            while j < len(words):
                token = words[j]
                if token == "--":
                    j += 1
                    break
                if token in ("-S", "--split-string") and j + 1 < len(words):
                    return bash_blocked(words[j + 1],
                                        {**env, **extra_env}, ctx, depth + 1)
                if token.startswith("--split-string="):
                    return bash_blocked(token.split("=", 1)[1],
                                        {**env, **extra_env}, ctx, depth + 1)
                if token in ("-u", "--unset", "-C", "--chdir"):
                    j += 2
                    continue
                if token.startswith("-"):
                    j += 1
                    continue
                if ASSIGN_RE.match(token):
                    _apply_assignment(token, extra_env)
                    j += 1
                    continue
                break
            i = j
            continue
        if head in ("command", "builtin"):
            if rest and rest[0] in ("-v", "-V"):
                return None  # 조회만 한다 (which와 같음)
            i = _skip_flags(words, i + 1)
            continue
        if head == "exec":
            j = i + 1
            while j < len(words):
                if words[j] == "-a" and j + 1 < len(words):
                    j += 2
                elif words[j].startswith("-"):
                    j += 1
                else:
                    break
            if j >= len(words):
                return None  # 리다이렉션만 바꾸는 exec
            i = j
            continue
        if head == "eval":
            if not rest:
                return None
            joined = " ".join(rest)
            for name in PLACEHOLDER_RE.findall(joined):
                info = ctx.substs.get(name) or {}
                if info.get("decoder"):
                    return ("위험 명령 차단: eval로 디코딩 결과를 "
                            "실행합니다 (인코딩 우회)")
            return bash_blocked(joined, {**env, **extra_env}, ctx, depth + 1)
        if head == "timeout":
            j = _skip_flags(words, i + 1, with_arg="ks",
                            long_with_arg=("--kill-after", "--signal"))
            if j < len(words):
                j += 1  # duration
            i = j
            continue
        if head == "nice":
            j = i + 1
            while j < len(words) and words[j].startswith("-"):
                if words[j] in ("-n", "--adjustment"):
                    j += 2
                else:
                    j += 1
            i = j
            continue
        if head in ("nohup", "setsid", "stdbuf", "ionice", "chrt",
                    "taskset", "prlimit", "unshare", "nsenter"):
            j = _skip_flags(words, i + 1, with_arg="ioe cpt".replace(" ", ""),
                            long_with_arg=("--input", "--output", "--error"))
            if head in ("chrt", "taskset") and j < len(words) \
                    and re.fullmatch(r"[0-9a-fA-Fx,.-]+", words[j]):
                j += 1  # 우선순위/마스크
            i = j
            continue
        if head == "time":
            i = _skip_flags(words, i + 1)
            continue
        if head == "xargs":
            implicit_supply = True
            j = i + 1
            while j < len(words):
                token = words[j]
                if token == "--":
                    j += 1
                    break
                if token in ("-a", "--arg-file", "-I", "-i", "-n", "-P",
                             "-d", "--delimiter", "-E", "-s", "-L",
                             "--max-args", "--max-procs", "--replace",
                             "--max-chars", "--max-lines"):
                    j += 2
                    continue
                if token.startswith("-"):
                    j += 1
                    continue
                break
            if j >= len(words):
                return None  # 기본 명령은 echo
            i = j
            continue
        if head in ("busybox", "toybox"):
            if not rest:
                return None
            i += 1
            continue
        if head == "flock":
            j = _skip_flags(words, i + 1, with_arg="wE",
                            long_with_arg=("--timeout", "--conflict-exit-code"))
            if j < len(words) and words[j] in ("-c", "--command") \
                    and j + 1 < len(words):
                return bash_blocked(words[j + 1], {**env, **extra_env},
                                    ctx, depth + 1)
            if j < len(words):
                j += 1  # 잠금 파일/디렉터리
            i = j
            continue
        if head == "watch":
            i = _skip_flags(words, i + 1, with_arg="n",
                            long_with_arg=("--interval",))
            continue
        if head in ("docker", "podman"):
            j = i + 1
            if j < len(words) and words[j] == "compose":
                j += 1
            if j < len(words) and words[j] in ("run", "exec", "create"):
                sub = words[j]
                j += 1
                entrypoint = None
                while j < len(words):
                    token = words[j]
                    if token == "--":
                        j += 1
                        break
                    if token.startswith("--entrypoint="):
                        entrypoint = token.split("=", 1)[1]
                        j += 1
                        continue
                    if token == "--entrypoint" and j + 1 < len(words):
                        entrypoint = words[j + 1]
                        j += 2
                        continue
                    if token in ("-e", "--env", "-v", "--volume", "-p",
                                 "--publish", "--name", "--network", "-w",
                                 "--workdir", "-u", "--user", "--platform",
                                 "--label", "-l", "--mount", "--add-host",
                                 "--dns", "--hostname", "-h", "--memory",
                                 "--cpus", "--restart", "--env-file",
                                 "--cidfile", "--log-driver", "--pull"):
                        j += 2
                        continue
                    if token.startswith("-"):
                        j += 1
                        continue
                    break
                if j < len(words):
                    j += 1  # 이미지/컨테이너/서비스 이름
                if entrypoint:
                    return _analyze_command(
                        [entrypoint] + words[j:], seg, env, extra_env,
                        ctx, depth + 1, None, heredoc_by_placeholder)
                if j < len(words):
                    return _analyze_command(
                        words[j:], seg, env, extra_env, ctx, depth + 1,
                        None, heredoc_by_placeholder)
                return None
            return None
        if head == "kubectl":
            j = i + 1
            if j < len(words) and words[j] in ("exec", "run", "debug"):
                j += 1
                while j < len(words) and words[j] != "--":
                    j += 1
                if j + 1 < len(words):
                    return _analyze_command(
                        words[j + 1:], seg, env, extra_env, ctx, depth + 1,
                        None, heredoc_by_placeholder)
                return None
            return None
        if head == "ssh":
            j = _skip_flags(words, i + 1, with_arg="bcDEeFIiJLlmOopQRSWw",
                            long_with_arg=())
            if j < len(words):
                j += 1  # 호스트
            if j < len(words):
                return bash_blocked(" ".join(words[j:]),
                                    {**env, **extra_env}, ctx, depth + 1)
            return None
        break
    if i >= len(words):
        return None
    effective = words[i:]
    head = os.path.basename(effective[0]).lower()
    if head.endswith(".exe"):
        head = head[:-4]
    # find -exec/-execdir/-ok/-okdir 안쪽 명령. {}로 공급되는 파일은
    # 암묵 피연산자라 find 시작 경로·-name/-path 필터 범위로 판정한다.
    if head == "find":
        j = 1
        while j < len(effective):
            if effective[j] in ("-exec", "-execdir", "-ok", "-okdir"):
                sub = []
                j += 1
                while j < len(effective) and effective[j] not in (";", "+"):
                    sub.append(effective[j])
                    j += 1
                if sub:
                    hit = _find_exec_blocked(effective, sub, ctx)
                    if hit:
                        return hit
                    hit = _analyze_command(sub, seg, env, extra_env, ctx,
                                           depth + 1, None,
                                           heredoc_by_placeholder)
                    if hit:
                        return hit
            j += 1
    # 셸 인터프리터
    if head in SHELLS or head in ("source", "."):
        return _analyze_shell(effective, seg, env, extra_env, ctx, depth,
                              pipe_prev, heredoc_by_placeholder)
    # 오탐 제외: echo/printf 인자, 조회 명령, git 메시지
    if head in ("echo", "printf"):
        if head == "printf" and len(effective) >= 3 \
                and effective[1] == "-v" and re.fullmatch(
                    r"[A-Za-z_][A-Za-z0-9_]*", effective[2]):
            literal = _printf_literal(effective[3:])
            if literal is not None:
                env[effective[2]] = literal
        return None
    if head in ("which", "type", "hash", "man", "info", "alias",
                "unalias", "declare", "export"):
        return None
    git_sub = git_args_at = git_base = None
    git_ambiguous = False
    if head == "git":
        git_sub, git_args_at, git_base, git_ambiguous = \
            _git_subcommand(effective)
        if git_sub in ("commit", "tag"):
            return None
    # 명령 위치 deny 검사
    hit = _deny_hit(effective)
    if hit:
        return hit
    for name in PLACEHOLDER_RE.findall(effective[0]):
        info = ctx.substs.get(name) or {}
        if info.get("decoder"):
            return ("위험 명령 차단: 디코딩 결과를 명령으로 실행합니다 "
                    "(인코딩 우회)")
    # 재귀 검색(grep -r/-R, rg 기본 재귀) 범위 안 보호 파일 차단.
    # Grep 도구와 같은 기준이다 (확실한 제외 규칙이면 허용).
    skip_words = set()
    if head == "git" and git_sub in ("grep", "log", "show", "diff",
                                     "stash", "archive",
                                     "format-patch", "diff-tree",
                                     "diff-index", "diff-files",
                                     "cat-file"):
        if git_ambiguous or PLACEHOLDER_RE.search(git_base or ""):
            # -C/--work-tree 값이 변수·치환이면 기준 경로를 확정할
            # 수 없다 (합친 뒤 경로에 placeholder가 남는 형태 포함).
            return ("보호 경로 차단: git " + git_sub + " 범위를 확정할 "
                    "수 없습니다 (전역 옵션·변수 경로). 경로를 직접 "
                    "지정하세요.")
        if implicit_supply and git_sub == "grep":
            # xargs 공급 목록을 알 수 없어 cwd 범위로 판정한다.
            hit = _scope_blocked(".", None, [], [], False)
            if hit:
                return hit
        if git_sub == "grep":
            hit = _git_grep_blocked(effective[git_args_at:], git_base)
        else:
            # log/show/diff는 공급 목록이 있어도 이력·추적 기준으로
            # 판정한다 (미추적 .env만 있으면 막지 않는다).
            hit = _git_history_blocked(
                git_sub, effective[git_args_at:], git_base,
                supplied=implicit_supply,
                supply_scope=getattr(ctx, "git_supply_scope", None),
                segment_env={**env, **extra_env})
        if hit:
            return hit
        skip_words = {idx for idx, w in enumerate(effective)
                      if w.startswith(":(exclude)") or w.startswith(":!")
                      or w.startswith(":^")}
    if head in _SEARCH_HEADS:
        hit = _search_blocked(head, effective[1:])
        if hit:
            return hit
        skip_words = _search_option_value_indices(head, effective[1:])
    if implicit_supply and head in _READER_HEADS:
        # xargs stdin 목록은 피연산자로 나타나지 않는다. 공급 범위를
        # 알 수 없으므로 cwd 범위에 보호 파일이 있으면 차단한다.
        hit = _scope_blocked(".", None, [], [], False)
        if hit:
            return hit
    # 하네스 상태 파일 셸 쓰기 차단 (읽기는 허용)
    # cp/install/ln/dd는 목적지가 상태 파일일 때만 차단하고 원본
    # 읽기(백업)는 허용한다. chmod는 내용 변경이 아니라 허용한다.
    if head in ("cp", "install", "ln", "dd"):
        hit_dest = _copy_destination_blocked(head, effective[1:])
        if hit_dest:
            return ("하네스 상태 파일 셸 쓰기 차단: " + hit_dest
                    + " — seed를 고쳐 재렌더하세요")
    _writers = ("tee", "mv", "rm", "truncate", "chown")
    if head in _writers or (
            head in ("sed", "perl", "ruby")
            and any(a.startswith("-i") for a in effective[1:])):
        for word in effective[1:]:
            hit_state = state_path_blocked(word)
            if hit_state:
                return ("하네스 상태 파일 셸 쓰기 차단: " + word
                        + " — seed를 고쳐 재렌더하세요")
    # 경로 언급 검사 (명령 이름 자체와 인자). 검색 패턴 옵션 값
    # (--exclude='.env*' 등)은 접근 경로가 아니라 제외 패턴이라 뺀다.
    for index, word in enumerate(effective):
        if index in skip_words:
            continue
        blocked = word_path_blocked(word)
        if blocked:
            return "보호 경로 셸 접근 차단: " + blocked
    return None


def _analyze_shell(words, seg, env, extra_env, ctx, depth, pipe_prev,
                   heredoc_by_placeholder):
    """bash/sh/source 세그먼트 검사."""
    head = os.path.basename(words[0]).lower()
    args = words[1:]
    merged_env = {**env, **extra_env}
    # 프로세스 치환을 셸/source가 실행하는 경우
    for name in seg.procsubsts:
        info = ctx.substs.get(name) or {}
        if info.get("decoder"):
            return ("위험 명령 차단: 디코딩 결과를 셸로 실행합니다 "
                    "(인코딩 우회)")
        if info.get("literal") is not None:
            hit = bash_blocked(info["literal"], dict(merged_env), ctx,
                               depth + 1)
            if hit:
                return hit
    # here-doc 본문을 셸/source가 읽으면 명령으로 검사
    for op, target in seg.redirs:
        if op == "<<" and target in heredoc_by_placeholder:
            hit = bash_blocked(heredoc_by_placeholder[target]["body"],
                               dict(merged_env), ctx, depth + 1)
            if hit:
                return hit
        if op == "<<<":
            if PLACEHOLDER_RE.search(target):
                for name in PLACEHOLDER_RE.findall(target):
                    info = ctx.substs.get(name) or {}
                    if info.get("decoder"):
                        return ("위험 명령 차단: 디코딩 결과를 셸로 "
                                "실행합니다 (인코딩 우회)")
                continue
            hit = bash_blocked(target, dict(merged_env), ctx, depth + 1)
            if hit:
                return hit
    if head in ("source", "."):
        for word in args:
            if word.startswith("-"):
                continue
            if word in ("/dev/stdin", "/dev/fd/0", "-"):
                return _stdin_shell_hit(pipe_prev, merged_env, ctx, depth)
            blocked = word_path_blocked(word)
            if blocked:
                return "보호 경로 셸 접근 차단: " + blocked
            break
        return None
    # bash -c '...' / bash -lc '...'
    for index, token in enumerate(args):
        if token == "-c" or (token.startswith("-")
                             and not token.startswith("--")
                             and "c" in token[1:]):
            if index + 1 < len(args):
                script = args[index + 1]
                for name in PLACEHOLDER_RE.findall(script):
                    info = ctx.substs.get(name) or {}
                    if info.get("decoder"):
                        return ("위험 명령 차단: 디코딩 결과를 셸로 "
                                "실행합니다 (인코딩 우회)")
                return bash_blocked(script, dict(merged_env), ctx, depth + 1)
            return None
        if token == "--":
            args = args[index + 1:]
            break
        if not token.startswith("-"):
            break
    else:
        args = []
    # 스크립트 파일 인자: 보호 경로만 검사 (내용은 한계로 문서화)
    script_args = [a for a in args if not a.startswith("-")]
    if script_args:
        script = script_args[0]
        if script in ("/dev/stdin", "/dev/fd/0", "-"):
            return _stdin_shell_hit(pipe_prev, merged_env, ctx, depth)
        blocked = word_path_blocked(script)
        if blocked:
            return "보호 경로 셸 접근 차단: " + blocked
        return None
    # 인자 없이 stdin을 읽는 셸: 파이프 앞단 검사
    return _stdin_shell_hit(pipe_prev, merged_env, ctx, depth)


def _stdin_shell_hit(pipe_prev, env, ctx, depth):
    if not pipe_prev:
        return None
    if pipe_prev.get("decoder"):
        return ("위험 명령 차단: 디코딩 출력을 셸로 파이프합니다 "
                "(인코딩 우회)")
    literal = pipe_prev.get("literal")
    if literal is not None:
        return bash_blocked(literal, dict(env), ctx, depth + 1)
    return None


def _protected_in_scope(root):
    """검색 루트 안 보호 파일 목록. (상대경로 목록, 완전탐색 여부,
    symlink 디렉터리 존재 여부) 반환.

    깊이·개수 상한을 넘으면 완전탐색이 아니다 — 호출자가 제외 규칙이
    확실할 때만 허용하고 아니면 fail-closed로 차단한다.
    .git/node_modules는 가지치기한다 (명시 루트로 지정하면 그 안은 본다).
    """
    protected = []
    complete = True
    has_symlink_dir = False
    count = 0
    for base, dirs, files in os.walk(root):
        rel_base = os.path.relpath(base, root)
        depth = 0 if rel_base == "." else rel_base.count(os.sep) + 1
        kept = []
        for name in dirs:
            if name in (".git", "node_modules"):
                continue
            if os.path.islink(os.path.join(base, name)):
                has_symlink_dir = True
            kept.append(name)
        dirs[:] = kept
        if depth > 12:
            dirs[:] = []
            complete = False
            continue
        for name in files:
            count += 1
            if count > 20000:
                return protected, False, has_symlink_dir
            full = os.path.join(base, name)
            if path_blocked(full):
                rel = os.path.relpath(full, root)
                protected.append(rel.replace(os.sep, "/"))
    return protected, complete, has_symlink_dir


# 제외 규칙이 .env류 이름 자체를 확실히 거르는지 보는 대표 이름들.
# 실제 파일 목록만 보면 깊이·개수 상한 너머의 .env를 놓칠 수 있다.
_ENV_PROBES = (".env", ".env.local", ".envrc", "a/.env",
               "a/.env.local", "a/b/.env.production")

# rg/Grep type 이름 → 확장자 glob. 실제 rg 정의보다 넓게 잡아
# (과차단 쪽) 확실한 제외 판정에만 쓴다. 모르는 type은 애매로 본다.
_TYPE_GLOBS = {
    "py": ("*.py", "*.pyi", "*.pyx", "*.pxd", "*.rpy", "*.gyp",
           "*.vpy", "*.wsgi"),
    "js": ("*.js", "*.mjs", "*.cjs", "*.jsx"),
    "ts": ("*.ts", "*.mts", "*.cts", "*.tsx"),
    "java": ("*.java", "*.jsp", "*.jspx"),
    "kt": ("*.kt", "*.kts"),
    "md": ("*.md", "*.markdown", "*.mdown", "*.mkd"),
    "json": ("*.json", "*.jsonl", "*.ndjson"),
    "yaml": ("*.yaml", "*.yml"),
    "toml": ("*.toml",),
    "rs": ("*.rs",),
    "go": ("*.go",),
    "rb": ("*.rb", "*.rake", "*.gemspec", "Gemfile", "Rakefile"),
    "php": ("*.php", "*.phtml"),
    "c": ("*.c", "*.h"),
    "cpp": ("*.cpp", "*.cc", "*.cxx", "*.hpp", "*.hh", "*.hxx"),
    "sh": ("*.sh", "*.bash", "*.zsh", "*.ksh"),
    "html": ("*.html", "*.htm"),
    "css": ("*.css", "*.scss", "*.sass", "*.less"),
    "xml": ("*.xml", "*.xsd", "*.xsl"),
    "sql": ("*.sql",),
    "txt": ("*.txt",),
}


def _expand_braces(pattern):
    """{a,b} 확장을 목록으로. 균형이 깨졌거나 너무 많으면 None."""
    start = pattern.find("{")
    if start < 0:
        return [pattern]
    depth = 0
    end = None
    for i in range(start, len(pattern)):
        if pattern[i] == "{":
            depth += 1
        elif pattern[i] == "}":
            depth -= 1
            if depth == 0:
                end = i
                break
    if end is None:
        return None
    inner = pattern[start + 1:end]
    parts = []
    depth = 0
    last = 0
    for i, ch in enumerate(inner):
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
        elif ch == "," and depth == 0:
            parts.append(inner[last:i])
            last = i + 1
    parts.append(inner[last:])
    if len(parts) < 2:
        return None
    out = []
    for part in parts:
        expanded = _expand_braces(
            pattern[:start] + part + pattern[end + 1:])
        if expanded is None:
            return None
        out.extend(expanded)
        if len(out) > 32:
            return None
    return out


def _glob_segments_match(pat_segs, path_segs):
    """세그먼트 단위 glob 매칭. True/False/None(애매).

    패턴이 부모 디렉터리까지만 맞아도 그 아래 파일이 검색 대상이
    될 수 있어 True로 본다 (과차단 쪽). **는 0개 이상 세그먼트.
    """
    if not pat_segs:
        return True
    head = pat_segs[0]
    if head == "**":
        results = [_glob_segments_match(pat_segs[1:], path_segs[i:])
                   for i in range(len(path_segs) + 1)]
        if any(r is True for r in results):
            return True
        if any(r is None for r in results):
            return None
        return False
    if "**" in head:
        return None  # 세그먼트 안 **는 의미가 도구마다 달라 애매
    if not path_segs:
        return False
    if not fnmatch.fnmatchcase(path_segs[0].lower(), head.lower()):
        return False
    return _glob_segments_match(pat_segs[1:], path_segs[1:])


def _glob_might_match(pattern, rel_path):
    """glob이 rel_path 파일을 검색 대상에 넣을 수 있는지.

    True(넣을 수 있음)/False(확실히 제외)/None(애매 — fail-closed).
    rg식 의미: /가 없으면 basename 매칭, 있으면 경로 매칭이며
    앵커 위치가 애매해 모든 접미 경로와 대조한다 (과차단 쪽).
    문자 클래스([])·이스케이프는 도구별 의미 차이가 있어 애매로 본다.
    """
    if not pattern or not isinstance(pattern, str):
        return None
    if "\\" in pattern or "[" in pattern or "]" in pattern:
        return None
    if pattern.startswith("!"):
        return None  # 부정 glob은 호출자가 따로 처리한다
    expanded = _expand_braces(pattern)
    if expanded is None:
        return None
    if len(expanded) > 1:
        results = [_glob_might_match(p, rel_path) for p in expanded]
        if any(r is True for r in results):
            return True
        if any(r is None for r in results):
            return None
        return False
    pat = pattern.lstrip("/")
    if pat.endswith("/"):
        pat += "**"
    rel = rel_path.replace(chr(92), "/").lstrip("/")
    if rel.startswith("./"):
        rel = rel[2:]
    if "/" not in pat:
        return fnmatch.fnmatchcase(
            rel.rsplit("/", 1)[-1].lower(), pat.lower())
    pat_segs = [s for s in pat.split("/") if s not in ("", ".")]
    segs = [s for s in rel.split("/") if s not in ("", ".")]
    results = []
    for i in range(len(segs)):
        results.append(_glob_segments_match(pat_segs, segs[i:]))
    if any(r is True for r in results):
        return True
    if any(r is None for r in results):
        return None
    return False


def _exclusion_definite(protected, includes, excludes, exclude_dirs,
                        complete=False):
    """include/exclude 규칙이 보호 파일을 확실히 제외하는지.

    includes=None이면 포함 제한 없음. 실제 보호 파일 전부가 검색
    대상에서 빠질 때만 True. 애매하면 False. 스캔이 완전하면 실제
    보호 파일만으로 판정해 정확 제외(--exclude=.env)를 허용하고,
    불완전하면 상한 너머를 놓칠 수 있어 .env 대표 이름까지 본다.
    """
    if includes is not None and not includes:
        return False
    targets = list(protected) if complete else \
        list(dict.fromkeys(list(protected) + list(_ENV_PROBES)))
    for target in targets:
        searched = True
        if includes is not None:
            results = [_glob_might_match(g, target) for g in includes]
            if all(r is False for r in results):
                searched = False
            elif not any(r is True for r in results):
                return False  # 애매한 include
        if searched and excludes:
            results = [_glob_might_match(g, target) for g in excludes]
            if any(r is True for r in results):
                searched = False
            elif any(r is None for r in results):
                return False  # 애매한 exclude
        if searched and exclude_dirs:
            comps = target.split("/")[:-1]
            for pat in exclude_dirs:
                if not pat or "/" in pat or "[" in pat or "\\" in pat:
                    return False
                if any(fnmatch.fnmatchcase(c.lower(), pat.lower())
                       for c in comps):
                    searched = False
                    break
        if searched:
            return False
    return True


def _git_pathspec_match(pattern, rel_path):
    """git 제외 pathspec 패턴이 rel_path를 확실히 제외하는지.

    git pathspec은 cwd 기준 경로에 앵커된다: ':!.env*'는 루트
    .env만 제외하고 services/order/.env는 제외하지 않는다 (EX-1).
    basename 기준(_glob_might_match)으로 보면 중첩 비밀이 샌다.
    ** 세그먼트는 1개 이상 디렉터리를 요구한다 (루트 파일은
    ':!.env*'가 따로 필요하다). 대소문자는 구분한다. 애매하면
    None(fail-closed).
    """
    if not pattern or not isinstance(pattern, str):
        return None
    if "\\" in pattern or "[" in pattern or "]" in pattern:
        return None
    pat = pattern.replace(chr(92), "/")
    while pat.startswith("./"):
        pat = pat[2:]
    if pat.startswith("/") or pat.startswith("../") or pat == "..":
        return None
    rel = rel_path.replace(chr(92), "/").lstrip("/")
    while rel.startswith("./"):
        rel = rel[2:]
    if not any(c in pat for c in "*?"):
        base = pat.rstrip("/")
        return rel == base or rel.startswith(base + "/")
    pat_segs = [seg for seg in pat.split("/") if seg not in ("", ".")]
    segs = [seg for seg in rel.split("/") if seg not in ("", ".")]
    if not pat_segs:
        return None

    def match(pat_rest, path_rest):
        if not pat_rest:
            return not path_rest
        head = pat_rest[0]
        if head == "**":
            if len(pat_rest) == 1:
                return bool(path_rest)
            # **는 1개 이상 세그먼트 (루트 파일 제외로 보지 않는다)
            return any(match(pat_rest[1:], path_rest[i:])
                       for i in range(1, len(path_rest) + 1))
        if "**" in head:
            return None
        if not path_rest:
            return False
        if not fnmatch.fnmatchcase(path_rest[0], head):
            return False
        if len(pat_rest) == 1:
            # 마지막 세그먼트가 디렉터리에 맞으면 그 아래도 제외된다
            return True
        return match(pat_rest[1:], path_rest[1:])

    return match(pat_segs, segs)


def _git_exclusion_definite(protected, excludes, prefix="",
                            name_prefix=""):
    """git 제외 pathspec이 보호 파일 전부를 확실히 제외하는지.

    protected는 저장소 루트 기준 이름, 패턴은 cwd(prefix) 기준이다.
    name_prefix가 있으면 protected 이름 앞에 붙여 같은 좌표로 본다
    (git grep 스캔 루트 기준 이름을 명령 cwd 기준으로 바꿀 때).
    name_prefix=None이면 좌표를 확정할 수 없어 제외로 보지 않는다.
    """
    if not excludes or name_prefix is None:
        return False
    prefix = (prefix or "").replace(chr(92), "/")
    if prefix and not prefix.endswith("/"):
        prefix += "/"
    for name in protected:
        full = (name_prefix + name) if name_prefix else name
        if prefix:
            if not full.startswith(prefix):
                return False  # cwd 밖 파일은 상대 패턴이 제외 못 한다
            rel = full[len(prefix):]
        else:
            rel = full
        results = [_git_pathspec_match(pat, rel) for pat in excludes]
        if not any(r is True for r in results):
            return False
    return True


def _scope_blocked(root, includes, excludes, exclude_dirs, follow,
                   git_excludes=None, git_name_prefix=""):
    """재귀 검색 범위 root가 보호 파일을 읽을 수 있으면 차단 사유."""
    protected, complete, has_symlink_dir = _protected_in_scope(root)
    if not protected and complete and not (follow and has_symlink_dir):
        return None
    # symlink 디렉터리를 따라가는 검색은 스캔 밖 파일까지 읽을 수
    # 있어 완전 스캔으로 보지 않는다.
    definite_complete = complete and not (follow and has_symlink_dir)
    if git_excludes is not None:
        # git pathspec 제외는 basename이 아니라 경로 기준이다 (EX-1).
        # 스캔이 불완전하면 상한 너머를 놓칠 수 있어 대표 이름까지
        # 제외될 때만 확정으로 본다.
        if includes and _exclusion_definite(
                protected, includes, [], [], definite_complete):
            return None
        targets = protected if definite_complete else \
            list(dict.fromkeys(list(protected) + list(_ENV_PROBES)))
        if _git_exclusion_definite(targets, git_excludes, "",
                                   git_name_prefix):
            return None
    elif _exclusion_definite(protected, includes, excludes, exclude_dirs,
                             definite_complete):
        return None
    return ("보호 경로 차단: 재귀 검색 범위(" + str(root)
            + ") 안에 보호 파일이 있습니다. 검색 경로를 좁히거나 "
            "보호 파일을 확실히 제외하는 glob/include/exclude를 쓰세요.")


_SEARCH_HEADS = ("grep", "egrep", "fgrep", "rg", "ripgrep", "ag", "ack")

# 암묵 피연산자(xargs/find {})로 파일 내용을 읽는 명령들.
# echo/ls/stat처럼 이름·메타데이터만 다루는 명령은 제외한다.
_READER_HEADS = frozenset(_SEARCH_HEADS) | {
    "cat", "head", "tail", "less", "more", "strings", "xxd", "od",
    "base64", "sed", "awk", "gawk", "mawk", "tac", "nl", "fold",
    "cut", "sort", "uniq", "tr", "rev", "dd", "cp", "mv", "tee",
    "sh", "bash", "zsh", "dash", "python", "python3", "perl", "ruby",
    "node",
}

# 값을 받는 긴 옵션 (검색 판정에 직접 쓰지 않는 것 포함).
_GREP_LONG_WITH_ARG = {
    "--regexp", "--file", "--max-count", "--after-context",
    "--before-context", "--context", "--label", "--binary-files",
    "--devices", "--directories", "--include", "--exclude",
    "--exclude-dir", "--exclude-from", "--group-separator",
}
_RG_LONG_WITH_ARG = {
    "--regexp", "--file", "--glob", "--iglob", "--type", "--type-not",
    "--max-count", "--max-depth", "--max-filesize", "--threads",
    "--sort", "--sortr", "--encoding", "--replace", "--after-context",
    "--before-context", "--context", "--max-columns", "--path-separator",
    "--ignore-file", "--pre", "--hostname-bin",
    # ag/ack
    "--ignore", "--ignore-dir", "--file-search-regex", "--type-add",
    "--depth", "--max-count", "--pager", "--match", "--output",
}


def _parse_search_args(head, args):
    """grep/rg 인자 해석. 재귀 여부·검색 루트·제외 규칙을 돌려준다.

    정보 조회(--help/--version, rg --files 등)면 None.
    모르는 옵션은 ambiguous로 표시해 호출자가 cwd 범위까지 본다.
    """
    is_rg = head in ("rg", "ripgrep", "ag", "ack")
    recursive = is_rg  # rg/ag/ack는 기본 재귀, grep은 -r/-R일 때만
    follow = False
    includes = []
    excludes = []
    exclude_dirs = []
    operands = []
    pattern_given = False
    ambiguous = False
    unknown_exclusion = False
    end_opts = False
    i = 0
    while i < len(args):
        token = args[i]
        i += 1
        if end_opts or token == "-" or not token.startswith("-"):
            operands.append(token)
            continue
        if token == "--":
            end_opts = True
            continue
        if token.startswith("--"):
            name, eq, value = token.partition("=")
            with_arg = _RG_LONG_WITH_ARG if is_rg else _GREP_LONG_WITH_ARG
            if is_rg and name == "--files":
                return None  # 파일명 목록만 (내용을 읽지 않음)
            if name in ("--help", "--version", "--type-list"):
                return None
            if eq:
                opt_value = value
            elif name in with_arg:
                if i < len(args):
                    opt_value = args[i]
                    i += 1
                else:
                    opt_value = ""
                    ambiguous = True
            else:
                opt_value = None
                if name not in (
                        "--recursive", "--dereference-recursive",
                        "--follow", "--hidden", "--no-ignore",
                        "--no-ignore-vcs", "--ignore-case", "--word-regexp",
                        "--line-regexp", "--fixed-strings",
                        "--extended-regexp", "--basic-regexp",
                        "--perl-regexp", "--invert-match", "--count",
                        "--files-with-matches", "--files-without-match",
                        "--quiet", "--silent", "--no-messages",
                        "--line-number", "--with-filename",
                        "--no-filename", "--only-matching",
                        "--byte-offset", "--text", "--binary",
                        "--null", "--null-data", "--color", "--colour",
                        "--no-color", "--heading", "--no-heading",
                        "--smart-case", "--case-sensitive", "--multiline",
                        "--multiline-dotall", "--crlf", "--trim",
                        "--no-config", "--debug", "--stats", "--json",
                        "--vimgrep", "--column", "--no-column",
                        "--with-filename", "--initial-tab",
                        "--line-buffered", "--mmap", "--no-mmap",
                        "--one-file-system", "--follow-symlinks"):
                    ambiguous = True
            if name in ("--recursive",):
                recursive = True
            elif name == "--dereference-recursive":
                recursive = True
                follow = True
            elif name == "--follow" or name == "--follow-symlinks":
                follow = True
            elif name == "--directories":
                if opt_value == "recurse":
                    recursive = True
                elif opt_value in ("skip", "read"):
                    recursive = False
            elif name in ("--include", "--glob", "--iglob"):
                if opt_value is not None and opt_value.startswith("!"):
                    excludes.append(opt_value[1:])
                elif opt_value is not None:
                    includes.append(opt_value)
            elif name == "--exclude":
                if opt_value is not None:
                    excludes.append(opt_value)
            elif name == "--exclude-dir":
                if opt_value is not None:
                    exclude_dirs.append(opt_value)
            elif name in ("--ignore", "--ignore-dir"):
                if opt_value is not None:
                    excludes.append(opt_value)
            elif name == "--ignore-file" and head in ("ag", "ack"):
                # ack: --ignore-file=match:PAT / is:PAT 형태만 해석한다
                value = opt_value or ""
                kind, sep, pat = value.partition(":")
                if sep and kind in ("match", "is") and pat:
                    excludes.append(pat)
                else:
                    unknown_exclusion = True
            elif name in ("--exclude-from", "--ignore-file"):
                unknown_exclusion = True
            elif name == "--type":
                globs = _TYPE_GLOBS.get((opt_value or "").lower())
                if globs:
                    includes.extend(globs)
                else:
                    unknown_exclusion = True
            elif name == "--type-not":
                globs = _TYPE_GLOBS.get((opt_value or "").lower())
                if globs:
                    excludes.extend(globs)
                else:
                    unknown_exclusion = True
            elif name in ("--regexp", "--file"):
                pattern_given = True
            continue
        # 짧은 옵션 클러스터
        cluster = token[1:]
        j = 0
        while j < len(cluster):
            ch = cluster[j]
            rest = cluster[j + 1:]
            with_arg = "efmABC" + ("gtTjrEMG" if is_rg else "dD")
            if ch in with_arg:
                # 값을 받는 옵션: 붙어 있으면 그 값, 아니면 다음 토큰
                if rest:
                    opt_value = rest
                elif i < len(args):
                    opt_value = args[i]
                    i += 1
                else:
                    opt_value = ""
                    ambiguous = True
                if ch in "ef":
                    pattern_given = True
                elif ch in "gG" and is_rg:
                    if opt_value.startswith("!"):
                        excludes.append(opt_value[1:])
                    else:
                        includes.append(opt_value)
                elif ch == "t" and is_rg:
                    globs = _TYPE_GLOBS.get(opt_value.lower())
                    if globs:
                        includes.extend(globs)
                    else:
                        unknown_exclusion = True
                elif ch == "T" and is_rg:
                    globs = _TYPE_GLOBS.get(opt_value.lower())
                    if globs:
                        excludes.extend(globs)
                    else:
                        unknown_exclusion = True
                elif ch == "d" and not is_rg:
                    if opt_value == "recurse":
                        recursive = True
                    elif opt_value in ("skip", "read"):
                        recursive = False
                break  # 값으로 클러스터가 끝난다
            if ch == "V":
                return None  # 버전 출력만
            if not is_rg and ch == "r":
                recursive = True
            elif not is_rg and ch == "R":
                recursive = True
                follow = True
            elif is_rg and ch == "L":
                follow = True
            elif ch not in "ivnlLcqshHoxwFGEEPzabIUTynNSFzup0Z":
                ambiguous = True
            j += 1
    if pattern_given:
        roots = operands
    elif operands:
        roots = operands[1:]
    else:
        roots = []
    if recursive and not roots:
        roots = ["."]
    return {
        "recursive": recursive,
        "follow": follow,
        "roots": roots,
        "includes": includes if includes else None,
        "excludes": excludes,
        "exclude_dirs": exclude_dirs,
        "ambiguous": ambiguous or unknown_exclusion,
    }


def _search_blocked(head, args):
    """Bash grep/rg 재귀 검색이 보호 파일을 읽으면 차단 사유."""
    parsed = _parse_search_args(head, args)
    if parsed is None or not parsed["recursive"]:
        return None
    roots = list(parsed["roots"])
    if parsed["ambiguous"] and "." not in roots:
        roots.append(".")  # 해석 못 한 옵션은 cwd까지 fail-closed
    for root in roots:
        if root == "-":
            continue
        if PLACEHOLDER_RE.search(root):
            return ("보호 경로 차단: 재귀 검색 범위를 확정할 수 "
                    "없습니다 (" + root + "). 경로를 직접 지정하세요.")
        if any(c in root for c in "*?["):
            # 셸 글로브 루트: 고정 접두 디렉터리를 범위로 본다.
            prefix = []
            for segment in root.replace(chr(92), "/").split("/"):
                if any(c in segment for c in "*?["):
                    break
                prefix.append(segment)
            scope_root = "/".join(prefix) or "."
            hit = _scope_blocked(
                os.path.expanduser(scope_root), parsed["includes"],
                parsed["excludes"], parsed["exclude_dirs"],
                parsed["follow"])
            if hit:
                return hit
            continue
        expanded = os.path.expanduser(root)
        if os.path.isdir(expanded):
            hit = _scope_blocked(
                expanded, parsed["includes"], parsed["excludes"],
                parsed["exclude_dirs"], parsed["follow"])
            if hit:
                return hit
        elif path_blocked(root) or path_blocked(expanded):
            return "보호 경로 셸 접근 차단: " + root
        # 없는 경로는 grep/rg가 오류로 끝나 내용을 읽지 않는다.
    return None


def _find_exec_blocked(effective, sub, ctx=None):
    """find -exec {} 암묵 피연산자가 보호 파일을 읽으면 차단 사유.

    시작 경로(기본 .)와 -name/-iname/-path/-ipath 필터로 범위를
    정한다. -o가 있으면 필터가 OR로 묶여 확실한 제외로 보지 않는다.
    이름만 다루는 명령(echo/ls/stat 등)은 허용한다.
    """
    if ctx is not None:
        ctx.git_supply_scope = None
    if not any("{}" in token for token in sub):
        return None
    git_sub = None
    sub_head = os.path.basename(sub[0]).lower()
    if sub_head.endswith(".exe"):
        sub_head = sub_head[:-4]
    if sub_head == "git":
        git_sub, _at, _base, _amb = _git_subcommand(sub)
        if git_sub not in ("grep", "log", "show", "diff", "stash",
                           "archive", "format-patch", "diff-tree",
                           "diff-index", "diff-files", "cat-file"):
            return None
    elif sub_head not in _READER_HEADS:
        return None
    roots = []
    includes = []
    excludes = []
    has_or = False
    follow = False
    i = 1
    # 전역 옵션(-H/-L/-P 등) 건너뛰기
    while i < len(effective) and effective[i] in (
            "-H", "-L", "-P", "-O", "-D"):
        if effective[i] == "-L":
            follow = True
        if effective[i] in ("-O", "-D"):
            i += 1
        i += 1
    # 시작 경로: 표현식 토큰(-, !, ()이 나오기 전까지
    while i < len(effective) and not effective[i].startswith("-") \
            and effective[i] not in ("!", "(", ")"):
        roots.append(effective[i])
        i += 1
    negated = False
    while i < len(effective):
        token = effective[i]
        if token in ("-exec", "-execdir", "-ok", "-okdir"):
            break
        if token in ("-o", "-or"):
            has_or = True
        elif token == "!":
            negated = True
            i += 1
            continue
        elif token in ("-name", "-iname", "-path", "-ipath",
                       "-wholename", "-iwholename") \
                and i + 1 < len(effective):
            pattern = effective[i + 1]
            (excludes if negated else includes).append(pattern)
            i += 1
        negated = False
        i += 1
    if not roots:
        roots = ["."]
    use_includes = includes if includes and not has_or else None
    if git_sub in ("log", "show", "diff", "stash", "archive",
                   "format-patch", "diff-tree", "diff-index",
                   "diff-files", "cat-file"):
        # 패치 명령은 파일시스템 범위가 아니라 추적·이력 기준으로
        # 판정하므로, find 범위를 공급 범위로 넘기고 여기서 막지
        # 않는다 (미추적 .env만 있으면 허용, 이력에 있으면 차단).
        if ctx is not None:
            ctx.git_supply_scope = (roots, use_includes, excludes)
        return None
    for root in roots:
        if PLACEHOLDER_RE.search(root):
            return ("보호 경로 차단: find 검색 범위를 확정할 수 "
                    "없습니다 (" + root + "). 경로를 직접 지정하세요.")
        expanded = os.path.expanduser(root)
        if os.path.isdir(expanded):
            hit = _scope_blocked(expanded, use_includes, excludes,
                                 [], follow)
            if hit:
                return hit
        elif path_blocked(root) or path_blocked(expanded):
            return "보호 경로 셸 접근 차단: " + root
    return None


def _git_run(base, argv, git_env=None):
    """읽기 전용 git plumbing 실행. (rc, 줄 목록, stderr).

    rc=-1이면 실행 자체 실패(바이너리 없음·타임아웃·출력 상한 초과).
    패치 본문은 읽지 않고 파일 이름 목록만 가져온다.
    """
    env = dict(os.environ)
    env["GIT_TERMINAL_PROMPT"] = "0"
    env["LC_ALL"] = "C"
    for key, value in (git_env or {}).items():
        env[key] = value
    cmd = ["git", "--no-pager", "-C", base or ".",
           "-c", "core.fsmonitor=false", "-c", "core.quotepath=false",
           "-c", "core.pager=cat"] + list(argv)
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True,
                              encoding="utf-8", errors="replace",
                              timeout=5, env=env,
                              stdin=subprocess.DEVNULL)
    except Exception:
        return -1, [], ""
    lines = proc.stdout.splitlines()
    if len(lines) > 300000:
        return -1, [], "output too large"
    return proc.returncode, lines, proc.stderr or ""


def _git_cat_file_blocked(args, base=".", segment_env=None,
                          supplied=False):
    """git cat-file이 보호 파일 내용을 출력하면 차단 사유.

    -p/--batch만 내용을 출력한다 (-t/-s/-e/--batch-check는 정보만).
    blob 해시는 rev-list --objects --all과 인덱스(ls-files --stage)
    로 경로에 매핑해 판정하고, 매핑이 안 되는데 보호 파일이
    추적·이력에 있으면 fail-closed다. --batch는 stdin 해시 목록을
    알 수 없어 같은 기준으로 막는다. commit/tree/tag 출력은
    이름·해시뿐이라 허용한다.
    """
    content = False
    batch = False
    operands = []
    end_opts = False
    for token in args:
        if end_opts or not token.startswith("-") or token == "-":
            operands.append(token)
            continue
        if token == "--":
            end_opts = True
            continue
        name = token.partition("=")[0]
        if name == "--help":
            return None
        if name in ("--batch", "--batch-command"):
            content = True
            batch = True
        elif name in ("--batch-check", "--batch-all-objects",
                      "--unordered", "--buffer", "--follow-symlinks",
                      "--filters", "--textconv"):
            if name == "--batch-all-objects":
                batch = True  # --batch와 함께면 전체 객체 출력
        elif name.startswith("--path"):
            pass
        elif token.startswith("--"):
            pass  # 모르는 긴 옵션은 git이 오류로 끝낸다
        else:
            for ch in token[1:]:
                if ch == "p":
                    content = True
    if not content:
        return None
    message = ("보호 경로 차단: git cat-file로 보호 파일 내용을 "
               "출력할 수 있습니다. 경로를 직접 지정해 안전한 "
               "파일만 읽으세요 (예: git cat-file -p HEAD:src/app.py).")
    git_env = {}
    for key in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE",
                "GIT_OBJECT_DIRECTORY",
                "GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_NAMESPACE"):
        value = (segment_env or {}).get(key)
        if value is None:
            continue
        if PLACEHOLDER_RE.search(str(value)):
            return message
        git_env[key] = str(value)
    base_expanded = os.path.expanduser(base or ".")
    if not os.path.isdir(base_expanded) and not git_env:
        return None
    rc, _lines, err = _git_run(base, ["rev-parse", "--git-dir"],
                               git_env)
    if rc != 0:
        if "not a git repository" in err:
            return None
        return message

    def protected_exists():
        rc2, lines, _e = _git_run(
            base, ["log", "--pretty=format:", "--name-only",
                   "--all"], git_env)
        names = [line.strip() for line in lines if line.strip()]
        rc3, lines3, _e3 = _git_run(
            base, ["ls-files", "--cached"], git_env)
        names += [line.strip() for line in lines3 if line.strip()]
        return any(_path_blocked_text(name) for name in names)

    if batch or (supplied and not operands):
        # stdin 해시 목록·전체 객체·xargs 공급 목록은 범위를
        # 확정할 수 없다
        return message if protected_exists() else None
    # 해시 → 경로 매핑 (이력 전체 + 인덱스)
    hash_paths = {}
    rc2, lines, _e = _git_run(
        base, ["rev-list", "--objects", "--all"], git_env)
    for line in lines:
        parts = line.split(None, 1)
        if len(parts) == 2:
            hash_paths.setdefault(parts[0], []).append(parts[1])
    rc3, lines3, _e3 = _git_run(
        base, ["ls-files", "--stage"], git_env)
    for line in lines3:
        meta, _tab, path = line.partition("\t")
        fields = meta.split()
        if len(fields) >= 2 and path:
            hash_paths.setdefault(fields[1], []).append(path)
    for operand in operands:
        if PLACEHOLDER_RE.search(operand):
            return message
        if ":" in operand and not re.match(r"^[A-Za-z]:[\\/]",
                                           operand):
            # rev:경로 / :단계:경로 — 경로 부분으로 판정
            path = operand.rsplit(":", 1)[-1]
            if path and _path_blocked_text(path):
                return message
            continue
        rc4, type_lines, _e4 = _git_run(
            base, ["cat-file", "-t", operand], git_env)
        if rc4 != 0 or not type_lines:
            continue  # 없는 객체는 명령 자체가 오류로 끝난다
        if type_lines[0].strip() != "blob":
            continue  # commit/tree/tag는 이름·해시만 출력
        rc5, hash_lines, _e5 = _git_run(
            base, ["rev-parse", "--verify", "--quiet",
                   operand + "^{blob}"], git_env)
        full = hash_lines[0].strip() if rc5 == 0 and hash_lines \
            else operand
        paths = hash_paths.get(full) or hash_paths.get(operand) or []
        if any(_path_blocked_text(path) for path in paths):
            return message
        if not paths and protected_exists():
            return message  # 매핑 불가 blob은 fail-closed
    return None


def _git_history_blocked(sub, args, base=".", supplied=False,
                         supply_scope=None, segment_env=None):
    """git log/show/diff/stash/archive/format-patch가 보호 파일을
    읽으면 차단 사유.

    명령별 기준(UX-1): 미추적·gitignore된 .env만 있는 프로젝트의
    일상 명령은 막지 않는다.
    - diff: 인덱스·비교 rev 트리에 보호 파일이 추적돼 있을 때만
    - show: 해당 rev와 부모 트리에 있을 때만
    - log -p/pickaxe: 과거 커밋 이력에 보호 파일이 있을 때만
      (현재 추적 목록만으로는 삭제된 .env가 이력에 남는 경우를
      놓치므로 이력 파일 이름 목록으로 판정한다)
    --stat 계열은 명시 패치와 병행 출력되므로 --stat -p도 패치로
    판정한다. --name-only/--name-status/--check는 패치를 억제하므로
    -p와 함께 써도 허용한다. 안전한 pathspec으로 좁힌 형태도
    허용한다. rev:경로 형태는 경로 자체로 판정한다.
    패치 유발 옵션은 명령별로 다르다(r4 R-1 실측). --binary는
    log/show/diff/stash 모두에서 stat·앞선 --no-patch를 덮는 명시
    패치다. --cc/-c/--remerge-diff는 log 단독에서만 패치를 켜고
    stat·name-only·check·--no-patch에 억제된다. stash show는
    기본 diffstat이지만 안전 목록(stat 계열·name-only·check·
    --no-patch·--quiet·include-untracked) 밖 옵션이 붙으면 암묵
    패치가 켜지므로, 열거 대신 안전 목록 방식으로 판정한다.
    --quiet는 diff/stash에서만 패치를 억제한다.
    git 저장소가 아니면 명령 자체가 오류로 끝나므로 허용하고,
    저장소인데 판정에 실패하면 fail-closed로 차단한다.
    plumbing(diff-tree/diff-index/diff-files)도 같은 기준으로
    판정하고, cat-file은 _git_cat_file_blocked가 맡는다.
    """
    if sub == "cat-file":
        return _git_cat_file_blocked(args, base, segment_env,
                                     supplied=supplied)
    patch = sub in ("show", "diff", "archive", "format-patch")
    explicit_patch = False
    weak_patch = False  # --cc/-c/--remerge-diff: log 단독 유발
    stash_trigger = False  # stash show 안전 목록 밖 옵션
    no_patch = False
    quiet = False
    parallel_metadata = False
    patch_suppressed = False
    pickaxe = False
    cached = False
    no_index = False
    all_refs = False
    include_untracked = False
    list_only = False
    remote = False
    stdin_input = False  # diff-tree --stdin: 커밋 목록을 알 수 없음
    operands = []
    excludes = []
    end_opts = False
    i = 0
    with_arg = {"-n", "--max-count", "--skip", "--since", "--until",
                "--author", "--committer", "--grep", "--format",
                "--pretty", "-U", "--unified", "--stat-width",
                "--stat-name-width", "--stat-graph-width", "-S", "-G",
                "--pickaxe-regex", "-O", "--output", "--diff-filter",
                "-M", "-C", "-l", "--find-renames", "--find-copies",
                "--src-prefix", "--dst-prefix", "--line-prefix",
                "--notes", "--decorate-refs", "--exclude", "-o",
                "--open-files-in-pager", "--glob", "--exclude-glob",
                # archive/format-patch 값 옵션 (피연산자로 오인하면
                # roots로 좁혀져 누출 판정을 피할 수 있다)
                "--prefix", "--remote", "--exec", "--add-file",
                "--add-virtual-file", "--output-directory",
                "--subject-prefix", "--reroll-count", "--to", "--cc",
                "--from", "--signature", "--suffix", "--in-reply-to",
                "--base", "--range-diff", "--creation-factor",
                "--interdiff", "--encoding", "--filename-max-length"}
    while i < len(args):
        token = args[i]
        i += 1
        if end_opts or token == "-" or not token.startswith("-"):
            operands.append(token)
            continue
        if token == "--":
            end_opts = True
            continue
        name, eq, _value = token.partition("=")
        if name in ("--help",):
            return None
        if name == "--cc" and sub != "format-patch":
            # format-patch의 --cc는 메일 수신자 값 옵션이지만,
            # log/show/diff/stash에서는 combined diff 유발 옵션이다.
            weak_patch = True
            stash_trigger = True
            continue
        if name in with_arg:
            if name == "--remote":
                remote = True
            if name in ("-S", "-G"):
                pickaxe = True
            if name in ("-U", "--unified"):
                patch = True
                explicit_patch = True
            if name in ("--glob",):
                all_refs = True
            if sub == "stash" and name not in (
                    "--stat-width", "--stat-name-width",
                    "--stat-graph-width", "-S", "-G", "-U",
                    "--unified"):
                # --output 포함: stash show는 안전 목록 밖 옵션이
                # 붙으면 패치를 낸다(파일로 써도 누출이다).
                stash_trigger = True
            if not eq:
                i += 1  # 값 토큰 건너뛰기
            continue
        if token.startswith("--"):
            if name in ("--patch", "--unified", "--patch-with-stat",
                        "--patch-with-raw", "--binary"):
                patch = True
                explicit_patch = True
            elif name == "--remerge-diff":
                weak_patch = True
                stash_trigger = True
            elif name == "--list":
                list_only = True
            elif name == "--stdin":
                stdin_input = True
            elif name in ("--include-untracked", "--only-untracked"):
                include_untracked = True
            elif name in ("--cached", "--staged"):
                cached = True
                stash_trigger = True
            elif name == "--no-index":
                no_index = True
                stash_trigger = True
            elif name in ("--all", "--branches", "--tags", "--remotes"):
                all_refs = True
                stash_trigger = True
            elif name in ("--no-patch", "--stat", "--shortstat",
                          "--name-only", "--name-status", "--summary",
                          "--raw", "--numstat", "--check", "--quiet",
                          "--exit-code", "--oneline", "--graph",
                          "--decorate", "--source", "--full-history"):
                if name in ("--stat", "--shortstat", "--summary",
                            "--raw", "--numstat"):
                    parallel_metadata = True
                if name in ("--name-only", "--name-status",
                            "--check"):
                    patch_suppressed = True
                if name == "--quiet":
                    quiet = True
                if name == "--no-patch":
                    patch = False
                    explicit_patch = False
                    no_patch = True
                if name in ("--exit-code", "--oneline", "--graph",
                            "--decorate", "--source",
                            "--full-history"):
                    stash_trigger = True
            elif sub == "stash" and name != "--stat-count":
                # 안전 목록 밖 옵션은 암묵 패치를 켠다. 모르는
                # 옵션도 fail-closed로 같은 취급을 한다.
                stash_trigger = True
            continue
        # 짧은 옵션 클러스터: p/u는 패치, S/G는 pickaxe
        cluster = token[1:]
        j = 0
        while j < len(cluster):
            ch = cluster[j]
            if ch == "p":
                patch = True
                explicit_patch = True
            elif ch == "s" and sub == "diff":
                patch_suppressed = True  # diff -s는 --quiet
            elif ch == "s" and sub in ("log", "show", "stash"):
                patch = False  # -s는 --no-patch, 뒤의 -p가 이긴다
                explicit_patch = False
                no_patch = True
            elif ch == "u" and sub == "stash":
                include_untracked = True  # stash의 -u는 패치가 아니다
            elif ch == "u":
                patch = True
                explicit_patch = True
            elif ch == "c":
                weak_patch = True
                stash_trigger = True
            elif ch in "SG":
                pickaxe = True
                break  # 나머지는 값
            elif ch == "U":
                patch = True
                explicit_patch = True
                break  # 나머지는 값
            elif ch in "nOMClvo":
                stash_trigger = True
                break  # 나머지는 값
            elif sub == "stash":
                # -W/-w/-b/-m/-a 등 안전 목록 밖 짧은 옵션
                stash_trigger = True
            j += 1
    if sub == "archive" and list_only:
        return None  # 형식 목록만 출력한다
    if sub == "stash":
        # stash show 기본은 diffstat이지만 안전 목록 밖 옵션이
        # 붙으면 암묵 패치가 켜진다. 명시 패치(-p/--binary 등)는
        # stat·앞선 --no-patch를 덮고, 약한 유발 옵션은 stat·
        # --no-patch에 억제된다. name-only 계열·--check·--quiet는
        # 명시 패치도 억제한다.
        if not operands or operands[0] != "show":
            return None
        operands = operands[1:]
        if (patch_suppressed or quiet) and not pickaxe:
            return None
        if explicit_patch or pickaxe:
            patch = True
        elif (weak_patch or stash_trigger) \
                and not parallel_metadata and not no_patch:
            patch = True
        else:
            return None
    elif sub in ("log", "show", "diff", "diff-tree", "diff-index",
                 "diff-files") and not pickaxe:
        if patch_suppressed or (quiet and sub == "diff"):
            patch = False
        elif parallel_metadata and not explicit_patch:
            patch = False
        elif weak_patch and not no_patch and not explicit_patch:
            patch = True
    if not patch and not pickaxe:
        return None

    def blocked_message(example_path="src"):
        if sub == "stash":
            # stash show는 pathspec을 받지 않으므로 부모와의 diff로
            # 경로를 좁히는 형태를 안내한다.
            example = ("git diff 'stash@{0}^' 'stash@{0}' -- " +
                       example_path)
            return ("보호 경로 차단: git stash 패치에 보호 파일이 "
                    "포함될 수 있습니다. 경로를 좁혀 실행하세요 "
                    "(git diff 'stash@{0}^' 'stash@{0}' -- <경로>, "
                    "예: " + example + ").")
        if sub == "archive":
            template = "git archive HEAD -- <경로>"
            example = "git archive HEAD -- " + example_path
        elif sub == "format-patch":
            template = "git format-patch -1 -- <경로>"
            example = "git format-patch -1 -- " + example_path
        else:
            template = "git " + sub + " -- <경로>"
            example = "git " + sub + " -- " + example_path
        return ("보호 경로 차단: git " + sub + " 패치에 보호 파일이 "
                "포함될 수 있습니다. 경로를 좁혀 실행하세요 "
                "(" + template + ", 예: " + example + ", 또는 "
                "':!.env*' ':!**/.env*' 제외 pathspec).")

    # GIT_DIR 등 환경 변수가 기준 저장소를 바꾸면 그 값으로 판정한다.
    # 값을 확정할 수 없으면 fail-closed.
    git_env = {}
    for key in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE",
                "GIT_OBJECT_DIRECTORY",
                "GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_NAMESPACE"):
        value = (segment_env or {}).get(key)
        if value is None:
            continue
        if PLACEHOLDER_RE.search(str(value)):
            return blocked_message()
        git_env[key] = str(value)

    if remote:
        # 원격 archive 내용은 로컬에서 확정할 수 없다
        return blocked_message()

    roots = []
    revs = []
    rev_paths = []
    archive_tree = None
    for spec in operands:
        if spec.startswith(":(exclude)") or spec.startswith(":!") \
                or spec.startswith(":^"):
            pat = spec.split(")", 1)[-1] if spec.startswith(":(") \
                else spec[2:]
            excludes.append(pat)
        elif "{}" in spec:
            supplied = True
        elif sub == "archive" and archive_tree is None:
            archive_tree = spec  # 첫 피연산자는 tree-ish다
        elif ":" in spec and not os.path.exists(
                os.path.join(base, spec)) and \
                not re.match(r"^[A-Za-z]:[\\/]", spec):
            # rev:경로 — 경로 부분만 판정한다 (HEAD:.env는 차단,
            # HEAD:src/app.py는 허용). 경로가 비면 트리 전체다.
            rev_part, rev_path = spec.split(":", 1)
            if rev_path:
                rev_paths.append(rev_path)
            else:
                revs.append(rev_part or "HEAD")
        else:
            revs.append(spec)  # rev/pathspec 분류는 저장소 확인 뒤
    for rev_path in rev_paths:
        if path_blocked(rev_path):
            return "보호 경로 셸 접근 차단: " + rev_path
    if rev_paths and not revs and not supplied:
        return None

    if no_index:
        # 저장소 밖 파일 비교는 파일시스템 범위로 판정한다.
        for root in revs or ["."]:
            if PLACEHOLDER_RE.search(root):
                return blocked_message()
            expanded = os.path.expanduser(
                root if os.path.isabs(root)
                else os.path.join(base, root))
            if os.path.isdir(expanded):
                rel_root = os.path.normpath(root).replace(chr(92), "/")
                if rel_root == ".":
                    name_prefix = ""
                elif rel_root.startswith("../") or os.path.isabs(root):
                    name_prefix = None
                else:
                    name_prefix = rel_root + "/"
                hit = _scope_blocked(expanded, None, [], [], False,
                                     git_excludes=excludes,
                                     git_name_prefix=name_prefix)
                if hit:
                    return blocked_message()
            elif path_blocked(root) or path_blocked(expanded):
                return "보호 경로 셸 접근 차단: " + root
        return None

    base_expanded = os.path.expanduser(base or ".")
    if not os.path.isdir(base_expanded) and not git_env:
        return None  # git -C 대상이 없으면 명령 자체가 오류로 끝난다
    rc, _lines, err = _git_run(base, ["rev-parse", "--git-dir"],
                               git_env)
    if rc != 0:
        if "not a git repository" in err:
            return None  # 명령 자체가 오류로 끝나 내용을 읽지 않는다
        return blocked_message()
    _rc, prefix_lines, _err = _git_run(
        base, ["rev-parse", "--show-prefix"], git_env)
    prefix = prefix_lines[0] if prefix_lines else ""
    _rc, top_lines, _err = _git_run(
        base, ["rev-parse", "--show-toplevel"], git_env)
    toplevel = top_lines[0] if top_lines else ""

    def is_rev(spec):
        if ".." in spec:
            return True
        rc2, _l, _e = _git_run(
            base, ["rev-parse", "--verify", "--quiet",
                   spec + "^{commit}"], git_env)
        return rc2 == 0

    if archive_tree is not None and PLACEHOLDER_RE.search(archive_tree):
        return blocked_message()
    classified_revs = []
    for spec in revs:
        if PLACEHOLDER_RE.search(spec):
            return blocked_message()
        if any(c in spec for c in "*?[") or spec.startswith(":("):
            roots.append(spec)
        elif os.path.exists(os.path.expanduser(spec)
                            if os.path.isabs(spec)
                            else os.path.join(base, spec)):
            # 파일·디렉터리로 존재하면 pathspec으로 본다. 같은 이름의
            # rev와 겹치면 git도 pathspec을 우선하는 경우가 많다.
            roots.append(spec)
        elif is_rev(spec):
            classified_revs.append(spec)
        else:
            roots.append(spec)  # 삭제된 파일 등 pathspec
    revs = classified_revs

    candidates = []
    failed = False

    # ls-files/ls-tree는 cwd 아래만, 상대 이름으로 낸다. 저장소
    # 루트에서 실행해 전체 추적 파일을 루트 기준 이름으로 본다.
    candidate_base = toplevel or base

    def add_names(argv, tolerate=False):
        nonlocal failed
        rc2, lines, _e = _git_run(candidate_base, argv, git_env)
        if rc2 != 0:
            if not tolerate:
                failed = True
            return []
        names = [line.strip() for line in lines if line.strip()]
        candidates.extend(names)
        return names

    def add_tree(rev, tolerate=False):
        return add_names(
            ["ls-tree", "-r", "--name-only", rev], tolerate=tolerate)

    def add_history(rev_args):
        argv = ["log", "--pretty=format:", "--name-only"] + rev_args
        if roots or excludes:
            argv += ["--"] + roots + [":!" + pat for pat in excludes]
        rc2, lines, _e = _git_run(base, argv, git_env)
        if rc2 != 0:
            # 커밋이 아직 없으면 원래 명령도 오류로 끝난다.
            rc3, _l, _e3 = _git_run(
                base, ["rev-parse", "--verify", "--quiet", "HEAD"],
                git_env)
            if rc3 != 0 and not rev_args:
                return
            nonlocal_failed[0] = True
            return
        candidates.extend(
            line.strip() for line in lines if line.strip())

    nonlocal_failed = [False]
    if supplied:
        # 공급 목록을 알 수 없으므로 이력 전체를 후보로 본다.
        # find 범위(supply_scope)가 있으면 아래에서 좁힌다.
        add_history(["--all"])
    elif sub in ("log", "format-patch"):
        if all_refs:
            add_history(["--all"])
        elif revs:
            add_history(revs)
        else:
            add_history([])
    elif sub == "stash":
        rev = revs[0] if revs else "stash@{0}"
        if not revs:
            rc2, _l, _e = _git_run(
                base, ["rev-parse", "--verify", "--quiet",
                       rev + "^{commit}"], git_env)
            if rc2 != 0:
                return None  # stash가 없으면 명령 자체가 오류로 끝난다
        add_tree(rev)
        add_tree(rev + "^", tolerate=True)
        add_tree(rev + "^2", tolerate=True)
        if include_untracked:
            add_tree(rev + "^3", tolerate=True)
    elif sub == "archive":
        tree = archive_tree or (revs[0] if revs else "HEAD")
        add_tree(tree, tolerate=(archive_tree is None and not revs))
    elif sub == "show":
        if revs and any(".." in rev for rev in revs):
            add_history(revs)
        else:
            for rev in revs or ["HEAD"]:
                names = add_tree(rev, tolerate=(rev == "HEAD"))
                if names or rev != "HEAD":
                    add_tree(rev + "^", tolerate=True)
    elif sub == "diff-tree":
        if stdin_input or not revs:
            # 커밋 목록을 stdin으로 받거나 rev가 없으면 이력 전체
            add_history(["--all"])
        elif any(".." in rev for rev in revs):
            add_history(revs)
        else:
            for rev in revs:
                add_tree(rev)
                add_tree(rev + "^", tolerate=True)
    elif sub in ("diff-index", "diff-files"):
        add_names(["ls-files", "--cached"])
        if sub == "diff-index":
            add_tree(revs[0] if revs else "HEAD",
                     tolerate=not revs)
    else:  # diff
        range_revs = [rev for rev in revs if ".." in rev]
        plain_revs = [rev for rev in revs if ".." not in rev]
        if range_revs:
            for rev in range_revs:
                sep = "..." if "..." in rev else ".."
                left, _s, right = rev.partition(sep)
                if left:
                    add_tree(left)
                if right:
                    add_tree(right)
                if sep == "..." and left and right:
                    rc2, lines, _e = _git_run(
                        base, ["merge-base", left, right], git_env)
                    if rc2 == 0 and lines:
                        add_tree(lines[0].strip(), tolerate=True)
        elif cached:
            add_names(["ls-files", "--cached"])
            add_tree(plain_revs[0] if plain_revs else "HEAD",
                     tolerate=not plain_revs)
        elif plain_revs:
            for rev in plain_revs:
                add_tree(rev)
            if len(plain_revs) == 1:
                add_names(["ls-files", "--cached"])
        else:
            add_names(["ls-files", "--cached"])
    if failed or nonlocal_failed[0]:
        return blocked_message()

    protected = []
    for name in dict.fromkeys(candidates):
        if _path_blocked_text(name):
            protected.append(name)
    if not protected:
        return None

    def root_rel(root):
        if os.path.isabs(root):
            if toplevel and root.startswith(toplevel.rstrip("/") + "/"):
                return root[len(toplevel.rstrip("/")) + 1:]
            return None
        joined = os.path.normpath(os.path.join(prefix, root)) \
            if prefix else os.path.normpath(root)
        return "" if joined == "." else joined.replace(chr(92), "/")

    if roots:
        narrowed = []
        for name in protected:
            for root in roots:
                rel = root_rel(root)
                if rel is None:
                    continue
                if rel == "" or name == rel or \
                        name.startswith(rel.rstrip("/") + "/"):
                    narrowed.append(name)
                    break
                if any(c in rel for c in "*?[") and \
                        _glob_might_match(rel, name) is not False:
                    narrowed.append(name)
                    break
        protected = narrowed
        if not protected:
            return None
    if supply_scope:
        scope_roots, scope_includes, scope_excludes = supply_scope
        scoped = []
        for name in protected:
            for root in scope_roots:
                rel = root_rel(root)
                if rel is None:
                    continue
                if rel == "" or name == rel or \
                        name.startswith(rel.rstrip("/") + "/"):
                    scoped.append(name)
                    break
        protected = scoped
        if not protected:
            return None
        if _exclusion_definite(protected, scope_includes,
                               scope_excludes, [], True):
            return None
    if excludes and _git_exclusion_definite(protected, excludes,
                                            prefix):
        return None
    return blocked_message()


def _git_name_prefix(root, base):
    """스캔 루트 기준 이름을 git 명령 cwd 기준 이름으로 바꾸는 접두.

    좌표를 확정할 수 없으면 None (제외 확정으로 보지 않는다).
    """
    root_norm = os.path.normpath(root).replace(chr(92), "/")
    base_norm = os.path.normpath(base or ".").replace(chr(92), "/")
    if root_norm == base_norm:
        return ""
    if base_norm == ".":
        if root_norm.startswith("../") or os.path.isabs(root):
            return None
        return root_norm + "/"
    if root_norm.startswith(base_norm + "/"):
        return root_norm[len(base_norm) + 1:] + "/"
    return None


def _git_grep_blocked(args, base="."):
    """git grep이 보호 파일을 읽으면 차단 사유.

    기본 범위는 기준 경로(-C 누적, 기본 cwd) 아래 추적 파일
    전체다. pathspec으로 좁히거나 :(exclude) pathspec으로 확실히
    제외하면 허용한다. 상대 pathspec은 기준 경로 기준으로 본다.
    """
    with_arg = {"-e", "--regexp", "-f", "--file", "-O",
                "--open-files-in-pager", "-m", "--max-count",
                "-A", "-B", "-C", "--after-context", "--before-context",
                "--context", "--max-depth", "--threads",
                "--pathspec-from-file"}
    operands = []
    pattern_given = False
    ambiguous = False
    end_opts = False
    i = 0
    while i < len(args):
        token = args[i]
        i += 1
        if end_opts or token == "-" or not token.startswith("-"):
            operands.append(token)
            continue
        if token == "--":
            end_opts = True
            continue
        name, eq, _value = token.partition("=")
        if name in ("--help",):
            return None
        if name in with_arg:
            if name in ("-e", "--regexp", "-f", "--file"):
                pattern_given = True
            if name == "--pathspec-from-file":
                ambiguous = True
            if not eq:
                i += 1  # 값 토큰 건너뛰기
            continue
        if token.startswith("--"):
            if name not in ("--cached", "--untracked", "--no-index",
                            "--recurse-submodules", "--ignore-case",
                            "--word-regexp", "--line-regexp",
                            "--fixed-strings", "--extended-regexp",
                            "--basic-regexp", "--perl-regexp",
                            "--invert-match", "--count",
                            "--files-with-matches", "--files-without-match",
                            "--quiet", "--line-number", "--full-name",
                            "--name-only", "--null", "--text",
                            "--binary", "--color", "--no-color",
                            "--heading", "--break", "--show-function",
                            "--function-context", "--all-match",
                            "--and", "--or", "--not", "--open-files-in-pager"):
                ambiguous = True
            continue
        # 짧은 옵션 클러스터
        cluster = token[1:]
        j = 0
        while j < len(cluster):
            ch = cluster[j]
            if ch in "efOmABC":
                if ch in "ef":
                    pattern_given = True
                break  # 나머지는 값
            if ch not in "iwEFGPvclLqnhHszabIUTynNSFzup0Z":
                ambiguous = True
            j += 1
    pathspecs = operands if pattern_given else operands[1:]
    roots = []
    excludes = []
    rev_seen = False
    supplied = False
    for spec in pathspecs:
        if spec.startswith(":(exclude)") or spec.startswith(":!") \
                or spec.startswith(":^"):
            pat = spec.split(")", 1)[-1] if spec.startswith(":(") \
                else spec[2:]
            excludes.append(pat)
        elif spec.startswith(":(") and ")" in spec:
            roots.append(spec.split(")", 1)[1])
        elif spec.startswith(":"):
            ambiguous = True
        elif "{}" in spec:
            supplied = True
            continue  # find -exec 공급분은 find 범위로 이미 판정했다
        elif spec == "--" or os.path.exists(
                os.path.expanduser(spec) if os.path.isabs(spec)
                else os.path.join(base, spec)) or \
                any(c in spec for c in "*?["):
            roots.append(spec)
        else:
            # 실재 경로가 아닌 피연산자는 rev(HEAD·브랜치 등)로 본다.
            # rev 트리 안 보호 파일은 현재 작업 트리 스캔으로 확정할
            # 수 없어 fail-closed다. 경로를 직접 지정하면 허용된다.
            rev_seen = True
    if rev_seen:
        return ("보호 경로 차단: git grep rev 인자 범위를 확정할 수 "
                "없습니다. 검색 경로(pathspec)를 직접 지정하세요.")
    if not roots and not supplied:
        roots = ["."]
    if ambiguous and "." not in roots:
        roots.append(".")
    for root in roots:
        if PLACEHOLDER_RE.search(root):
            return ("보호 경로 차단: git grep 범위를 확정할 수 "
                    "없습니다 (" + root + "). 경로를 직접 지정하세요.")
        if not os.path.isabs(root):
            root = os.path.normpath(os.path.join(base, root))
        if any(c in root for c in "*?["):
            prefix = []
            for segment in root.replace(chr(92), "/").split("/"):
                if any(c in segment for c in "*?["):
                    break
                prefix.append(segment)
            scope_root = "/".join(prefix) or "."
            hit = _scope_blocked(
                os.path.expanduser(scope_root),
                [root.rsplit("/", 1)[-1]], [], [], False,
                git_excludes=excludes,
                git_name_prefix=_git_name_prefix(scope_root, base))
            if hit:
                return hit
            continue
        expanded = os.path.expanduser(root)
        if os.path.isdir(expanded):
            hit = _scope_blocked(
                expanded, None, [], [], False,
                git_excludes=excludes,
                git_name_prefix=_git_name_prefix(root, base))
            if hit:
                return hit
        elif path_blocked(root) or path_blocked(expanded):
            return "보호 경로 셸 접근 차단: " + root
    return None


def _search_option_value_indices(head, args):
    """경로 언급 검사에서 뺄 검색 패턴 옵션 값의 위치 집합.

    --exclude='.env*' 같은 값은 접근 경로가 아니라 제외 패턴이다.
    실제 검색 범위는 _search_blocked가 따로 판정한다.
    """
    skip = set()
    pattern_opts = ("--exclude", "--include", "--exclude-dir",
                    "--glob", "--iglob", "--type", "--type-not",
                    "--ignore", "--ignore-dir", "--ignore-file")
    i = 0
    while i < len(args):
        token = args[i]
        name, eq, _value = token.partition("=")
        if name in pattern_opts:
            skip.add(i + 1)
            if not eq and i + 1 < len(args):
                skip.add(i + 2)
                i += 1
        elif head in ("rg", "ripgrep", "ag", "ack") \
                and (token.startswith("-g") or token.startswith("-G")) \
                and not token.startswith("--"):
            skip.add(i + 1)
            if token == "-g" and i + 1 < len(args):
                skip.add(i + 2)
                i += 1
        i += 1
    return skip


def main():
    try:
        raw = sys.stdin.buffer.read() if hasattr(sys.stdin, "buffer") \
            else sys.stdin.read().encode("utf-8", "replace")
        try:
            payload = json.loads(raw.decode("utf-8"))
        except UnicodeDecodeError:
            payload = json.loads(raw.decode("cp949"))
        if not isinstance(payload, dict):
            raise ValueError("payload가 객체가 아님")
    except Exception:
        print("보호 훅 입력 파싱 실패 — fail-closed로 차단", file=sys.stderr)
        return 2
    tool = payload.get("tool_name", "")
    args = payload.get("tool_input", {})
    if tool == "apply_patch" and isinstance(args, str):
        args = {"command": args}
    if not isinstance(tool, str) or not isinstance(args, dict):
        # 형식이 깨진 입력은 통과시키지 않는다 (fail-closed)
        print("보호 훅 입력 형식 오류 — fail-closed로 차단", file=sys.stderr)
        return 2
    if tool in ("Read", "Edit", "Write", "NotebookEdit", "MultiEdit"):
        targets = [args.get("file_path") or args.get("notebook_path") or ""]
        edits = args.get("edits")
        if isinstance(edits, list):
            targets += [e.get("file_path", "") for e in edits
                        if isinstance(e, dict)]
        for target in targets:
            if not isinstance(target, str):
                print("보호 훅 입력 형식 오류 — fail-closed로 차단",
                      file=sys.stderr)
                return 2
            hit = path_blocked(target)
            if hit:
                print("보호 경로 차단: " + str(target) + " (패턴 " + hit + ")",
                      file=sys.stderr)
                return 2
            if tool != "Read" and state_path_blocked(target):
                print("하네스 상태 파일 직접 편집 차단: " + str(target)
                      + " — seed를 고쳐 재렌더하세요", file=sys.stderr)
                return 2
    if tool == "Grep":
        search_path = args.get("path") or "."
        glob_arg = args.get("glob")
        type_arg = args.get("type")
        if not isinstance(search_path, str) \
                or not (glob_arg is None or isinstance(glob_arg, str)) \
                or not (type_arg is None or isinstance(type_arg, str)):
            print("보호 훅 입력 형식 오류 — fail-closed로 차단", file=sys.stderr)
            return 2
        hit = path_blocked(search_path)
        if hit:
            print("보호 경로 차단: " + search_path + " (패턴 " + hit + ")",
                  file=sys.stderr)
            return 2
        # 경로 없는/루트 재귀 검색은 .env 내용까지 읽어 온다.
        # 검색 범위 안에 보호 파일이 실제로 있으면 차단하되,
        # glob/type이 보호 파일을 확실히 제외하면 허용한다.
        # 애매한 glob·모르는 type은 fail-closed로 차단한다.
        if os.path.isdir(search_path):
            includes = []
            unknown_type = False
            if glob_arg:
                includes.append(glob_arg)
            if type_arg:
                globs = _TYPE_GLOBS.get(type_arg.lower())
                if globs:
                    includes.extend(globs)
                else:
                    unknown_type = True
            if unknown_type:
                protected, complete, _sym = _protected_in_scope(search_path)
                blocked = bool(protected) or not complete
            else:
                blocked = _scope_blocked(
                    search_path, includes if includes else None,
                    [], [], False) is not None
            if blocked:
                print("보호 경로 차단: 재귀 검색 범위(" + search_path
                      + ") 안에 보호 파일이 있습니다. 검색 경로를 "
                      "좁히거나 보호 파일을 확실히 제외하는 "
                      "glob/type을 쓰세요.", file=sys.stderr)
                return 2
    if tool == "Glob":
        pattern = args.get("pattern") or ""
        if not isinstance(pattern, str):
            print("보호 훅 입력 형식 오류 — fail-closed로 차단", file=sys.stderr)
            return 2
        for alternative in _word_alternatives(
                pattern.replace(chr(92), "/")):
            for segment in alternative.split("/"):
                if not segment:
                    continue
                if _glob_meta(segment):
                    # 짧은 글롭(.e*)도 .env에 닿으면 차단하고,
                    # .env.example만 매칭하는 패턴은 허용한다.
                    if _glob_might_be_env_secret(segment):
                        print("보호 경로 차단: Glob 패턴 " + pattern,
                              file=sys.stderr)
                        return 2
                    continue
                if path_blocked(segment):
                    print("보호 경로 차단: Glob 패턴 " + pattern,
                          file=sys.stderr)
                    return 2
                if segment.lower().startswith(".env") and \
                        segment.lower() not in ENV_EXAMPLES:
                    print("보호 경로 차단: Glob 패턴 " + pattern,
                          file=sys.stderr)
                    return 2
    if tool == "apply_patch":
        # 실제 필드는 command가 기준이나 형식 변경에 대비해 후보 필드를
        # 모두 본다. 어느 후보에서도 패치 본문을 못 찾거나 파일 헤더가
        # 0건이면 검사할 수 없는 입력이므로 fail-closed로 차단한다.
        patch = None
        for key in ("command", "input", "patch", "content"):
            if isinstance(args.get(key), str) and args[key].strip():
                patch = args[key]
                break
        if patch is None:
            print("보호 훅 apply_patch 본문 없음 — fail-closed로 차단",
                  file=sys.stderr)
            return 2
        headers = list(re.finditer(
            r"^\*\*\* (?:Add File|Update File|Delete File|Move to): (.+)$",
            patch, re.M))
        if not headers:
            print("보호 훅 apply_patch 파일 헤더 없음 — fail-closed로 차단",
                  file=sys.stderr)
            return 2
        for match in headers:
            target = match.group(1).strip()
            hit = path_blocked(target)
            if hit:
                print("보호 경로 차단: " + target + " (패턴 " + hit + ")",
                      file=sys.stderr)
                return 2
            if state_path_blocked(target):
                print("하네스 상태 파일 직접 편집 차단: " + target
                      + " — seed를 고쳐 재렌더하세요", file=sys.stderr)
                return 2
    if tool == "Bash":
        command = args.get("command", "")
        if not isinstance(command, str):
            print("보호 훅 입력 형식 오류 — fail-closed로 차단", file=sys.stderr)
            return 2
        hit = bash_blocked(command)
        if hit:
            print(hit, file=sys.stderr)
            return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
'''


def render_protect_paths(seed):
    return (PROTECT_PATHS_TEMPLATE
            .replace("__DENY_PATHS__", repr(list(seed["permission"].get("deny_paths") or [])))
            .replace("__DENY_COMMANDS__", repr(list(seed["permission"].get("deny_commands") or [])))
            .replace("__NETWORK_POLICY__", repr(network_policy(seed)))
            .replace("__NETWORK_COMMANDS__",
                     "{" + ", ".join(repr(c) for c in NETWORK_COMMANDS)
                     + "}"))


STOP_VERIFY_TEMPLATE = '''#!/usr/bin/env bash
# Stop 훅: 변경이 있을 때만 verify.sh를 실행한다. 세션 종료를 막지 않는다 (항상 exit 0).
# 변경 서명은 staged(git diff --cached)+unstaged diff+untracked 파일 내용 해시를 포함한다.
# 서명은 verify 성공 시에만 저장한다 — 실패하면 다음 Stop에서 다시 검증한다.
# GNU timeout이 없는 macOS에서도 동작하도록 python3로 timeout을 건다.
set -u
cd "$(dirname "$0")/../.." || exit 0
# reports/로그/서명 파일이 프로젝트 밖 symlink면 쓰지 않고 종료 (실경로 검사)
python3 - <<'PYEOF' || exit 0
import os, sys
root = os.path.realpath(".")
for rel in ("reports", "reports/hook-last.log", "reports/.verify-signature"):
    dest = os.path.join(root, rel)
    ancestor = dest
    while not os.path.lexists(ancestor):
        parent = os.path.dirname(ancestor)
        if parent == ancestor:
            break
        ancestor = parent
    real = os.path.realpath(ancestor)
    if not (real == root or real.startswith(root + os.sep)):
        sys.exit(1)
sys.exit(0)
PYEOF
mkdir -p reports

SIG=$(python3 - <<'PYEOF'
import hashlib, os, subprocess
h = hashlib.sha256()
EXCLUDE = ("reports/", ".harness-backup/", ".harness/handoff.md",
           ".harness/last-verify.json")
def excluded(path):
    return any(path == e.rstrip("/") or path.startswith(e) for e in EXCLUDE)
try:
    status = subprocess.run(["git", "status", "--porcelain"], capture_output=True, text=True, encoding="utf-8", timeout=10)
    if status.returncode == 0:
        for line in status.stdout.splitlines():
            path = line[3:].strip().strip('"')
            if " -> " in path:
                path = path.split(" -> ")[-1]
            if excluded(path):
                continue
            h.update(line.encode())
            if line.startswith("??") and os.path.isfile(path):
                try:
                    if os.path.getsize(path) <= 5 * 1024 * 1024:
                        with open(path, "rb") as f:
                            h.update(f.read())
                    else:
                        st = os.stat(path)
                        h.update("{}:{}".format(st.st_size, int(st.st_mtime)).encode())
                except OSError:
                    pass
        for args in (["git", "diff"], ["git", "diff", "--cached"],
                     ["git", "rev-parse", "HEAD"]):
            out = subprocess.run(args, capture_output=True, text=True, encoding="utf-8", timeout=10)
            h.update(out.stdout.encode())
        print(h.hexdigest())
        raise SystemExit
except SystemExit:
    raise
except Exception:
    pass
for root, dirs, files in os.walk("."):
    dirs[:] = [d for d in dirs if d not in (".git", "reports", "node_modules", ".harness-backup")]
    for name in sorted(files):
        path = os.path.join(root, name)
        try:
            st = os.stat(path)
            h.update("{}:{}:{}".format(path, st.st_size, int(st.st_mtime)).encode())
        except OSError:
            pass
print(h.hexdigest())
PYEOF
)
SIG_FILE="reports/.verify-signature"
if [ -f "$SIG_FILE" ] && [ "$(cat "$SIG_FILE")" = "$SIG" ]; then
  echo "verify: 변경 없음 — 건너뜀"
  exit 0
fi

python3 - "$@" <<'PYEOF' > reports/hook-last.log 2>&1
import os, shutil, subprocess, sys

def _is_wsl_bash(path):
    if not path:
        return False
    norm = path.replace("/", chr(92)).lower()
    return norm.endswith(chr(92) + "system32" + chr(92) + "bash.exe") or \
        norm.endswith(chr(92) + "syswow64" + chr(92) + "bash.exe") or \
        (chr(92) + "windowsapps" + chr(92) + "bash.exe") in norm

def resolve_verify_shell():
    # ralph_loop.resolve_verify_shell과 같은 순서:
    # HARNESS_VERIFY_SHELL > Git Bash > PATH bash(WSL 제외) > sh
    override = os.environ.get("HARNESS_VERIFY_SHELL")
    if override:
        if os.path.exists(override):
            return override
        found = shutil.which(override)
        return found if found and not _is_wsl_bash(found) else None
    if os.name == "nt":
        roots = [os.environ.get("ProgramFiles"),
                 os.environ.get("ProgramFiles(x86)")]
        local = os.environ.get("LOCALAPPDATA")
        if local:
            roots.append(os.path.join(local, "Programs"))
        for root in roots:
            if not root:
                continue
            for rel in ("Git/bin/bash.exe", "Git/usr/bin/bash.exe"):
                candidate = os.path.join(root, rel)
                if os.path.exists(candidate):
                    return candidate
    for name in ("bash", "sh"):
        found = shutil.which(name)
        if found and not _is_wsl_bash(found):
            return found
    return None

shell = resolve_verify_shell()
if shell is None:
    print("[verify] 적합한 셸 없음 — Git Bash를 설치하거나 "
          "HARNESS_VERIFY_SHELL에 셸 경로를 지정하세요 "
          "(WSL bash는 Windows 경로 스크립트를 실행하지 못해 제외). "
          "verify를 건너뛰지 않습니다.")
    sys.exit(2)
try:
    r = subprocess.run([shell, "./verify.sh"], timeout=__TIMEOUT__)
    sys.exit(r.returncode)
except subprocess.TimeoutExpired:
    print("[verify] TIMEOUT (__TIMEOUT__s)")
    sys.exit(124)
PYEOF
CODE=$?
if [ "$CODE" = "0" ]; then
  echo "$SIG" > "$SIG_FILE"
  echo "verify: OK (reports/hook-last.log)"
elif [ "$CODE" = "124" ]; then
  echo "verify: TIMEOUT (reports/hook-last.log) — 서명을 저장하지 않아 다음 Stop에서 재검증합니다"
else
  echo "verify: exit=$CODE (reports/hook-last.log) — 서명을 저장하지 않아 다음 Stop에서 재검증합니다"
fi
exit 0
'''


def render_stop_verify(seed):
    timeout = seed.get("verification", {}).get("stop_hook_timeout_sec", 120)
    if isinstance(timeout, float) and timeout.is_integer():
        timeout = int(timeout)
    return STOP_VERIFY_TEMPLATE.replace("__TIMEOUT__", str(timeout))


HELM_LINT_CMD = (
    "if ! command -v helm >/dev/null 2>&1; then "
    "echo '[verify] helm 없음 — helm lint 건너뜀'; "
    "elif ! find . -name Chart.yaml -not -path './.git/*' | grep -q .; then "
    "echo '[verify] Chart.yaml 없음 — helm lint 건너뜀'; "
    "else find . -name Chart.yaml -not -path './.git/*' -print0 | "
    "while IFS= read -r -d '' chart; do "
    "echo \"[verify] helm lint $(dirname \"$chart\")\"; "
    "helm lint \"$(dirname \"$chart\")\" || exit 1; done; fi"
)

PRESET_VERIFY = {
    "private-aks": [
        ("k8s 정책 검사", "python3 scripts/check_k8s_policy.py ."),
        ("helm lint", HELM_LINT_CMD),
    ],
    "vm-onprem": [
        ("k8s/VM 정책 검사", "python3 scripts/check_k8s_policy.py ."),
        ("compose 검증", "if command -v docker >/dev/null; then docker compose config -q; else echo '[verify] docker 없음 — 건너뜀'; fi"),
        ("셸 문법", "for f in $(find . -name '*.sh' -not -path './.git/*'); do bash -n \"$f\" || exit 1; done"),
    ],
}


def render_precompact():
    return '''#!/usr/bin/env python3
"""PreCompact: 컨텍스트 압축 전에 작업 상태를 .harness/handoff.md에 남긴다."""
import datetime
import os
import subprocess
import sys

for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass


def sh(cmd):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", timeout=10).stdout.strip()
    except Exception:
        return ""


def main():
    root = os.environ.get("CLAUDE_PROJECT_DIR", ".")
    # .harness가 프로젝트 밖 symlink면 쓰지 않는다 (실경로 검사)
    _dest = os.path.join(root, ".harness/handoff.md")
    _ancestor = _dest
    while not os.path.lexists(_ancestor):
        _parent = os.path.dirname(_ancestor)
        if _parent == _ancestor:
            break
        _ancestor = _parent
    _real_root = os.path.realpath(root)
    _real = os.path.realpath(_ancestor)
    if _real != _real_root and not _real.startswith(_real_root + os.sep):
        print("핸드오프 경로가 프로젝트 밖 symlink라 쓰지 않습니다", file=sys.stderr)
        return 0
    os.makedirs(os.path.join(root, ".harness"), exist_ok=True)
    lines = [
        "# 세션 핸드오프 (PreCompact 자동 기록)",
        f"- 시각: {datetime.datetime.now().isoformat(timespec='seconds')}",
        f"- 브랜치: {sh(['git', '-C', root, 'branch', '--show-current']) or '미확인'}",
        "",
        "## 변경 파일 (git status)",
        "```",
        sh(["git", "-C", root, "status", "--porcelain"]) or "(없음 또는 git 아님)",
        "```",
        "",
        "## 이어서 할 일",
        "- [ ] 위 변경 파일 중 미완성 작업 확인",
        "- [ ] traceability.yaml의 진행 중 REQ 확인",
        "- [ ] harness-seed.yaml open_questions 확인",
        "- [ ] ./verify.sh 통과 확인",
        "",
    ]
    with open(os.path.join(root, ".harness/handoff.md"), "w", encoding="utf-8", newline=chr(10)) as f:
        f.write(chr(10).join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main())
'''


def _gradle_task(cmd):
    """gradle/maven 명령의 대표 태스크 추출 (중복 제거 판단용).

    -x test/--exclude-task test처럼 하위 태스크를 제외한 명령은
    상위 태스크로 세지 않는다 (제외했는데 포함으로 보고 테스트
    단계를 생략하면 검사가 사라진다).
    """
    if not cmd:
        return None
    if re.search(r"(?:-x|--exclude-task)[ =](?:test|check|verify)\b", cmd) \
            or re.search(r"-D(?:skipTests|maven\.test\.skip)\b", cmd):
        return None
    match = re.search(r"(gradlew|gradle|mvnw|mvn)\b.*?\b(build|check|verify|test)\b", cmd)
    if not match:
        return None
    tool = "gradle" if "gradle" in match.group(1) else "maven"
    return tool, match.group(2)


_OK = "ok"
_FAIL = "fail"
_BOTH = frozenset((_OK, _FAIL))


def _shell_tokens(text):
    """한 줄 셸 명령을 토큰으로 나눈다 (따옴표·주석·명령 치환 존중).

    반환: [(종류, 값)] — WORD/AND/OR/SEMI/AMP/PIPE/LPAREN/RPAREN/
    BANG/LBRACE/RBRACE. 파싱할 수 없으면 None.
    """
    tokens = []
    i, n = 0, len(text)
    while i < n:
        c = text[i]
        if c in " \t":
            i += 1
            continue
        if c == "#":
            break  # 토큰 시작 위치의 #부터는 주석이다
        if text.startswith("&&", i):
            tokens.append(("AND", "&&")); i += 2; continue
        if text.startswith("||", i):
            tokens.append(("OR", "||")); i += 2; continue
        if c == ";":
            tokens.append(("SEMI", ";")); i += 1; continue
        if c == "&":
            tokens.append(("AMP", "&")); i += 1; continue
        if c == "|":
            tokens.append(("PIPE", "|")); i += 1; continue
        if c == "(":
            tokens.append(("LPAREN", "(")); i += 1; continue
        if c == ")":
            tokens.append(("RPAREN", ")")); i += 1; continue
        if c == "!" and i + 1 < n and text[i + 1] in " \t(":
            tokens.append(("BANG", "!")); i += 1; continue
        if c == "{" and i + 1 < n and text[i + 1] in " \t;":
            tokens.append(("LBRACE", "{")); i += 1; continue
        if c == "}" and (i + 1 >= n or text[i + 1] in " \t;&|"):
            tokens.append(("RBRACE", "}")); i += 1; continue
        # 단어 하나: 따옴표·이스케이프·$(...)·리다이렉션을 포함한다
        word = []
        while i < n:
            c = text[i]
            if c in " \t;|()":
                break
            if c == "&" and not (word and word[-1] == ">") \
                    and not text.startswith("&>", i):
                break
            if c in "\"'":
                quote = c
                i += 1
                while i < n and text[i] != quote:
                    if quote == '"' and text[i] == "\\" and i + 1 < n:
                        i += 1
                    word.append(text[i])
                    i += 1
                if i >= n:
                    return None  # 닫히지 않은 따옴표
                i += 1
                continue
            if text.startswith("$(", i):
                depth = 0
                while i < n:
                    word.append(text[i])
                    if text[i] == "(":
                        depth += 1
                    elif text[i] == ")":
                        depth -= 1
                        if depth == 0:
                            i += 1
                            break
                    i += 1
                continue
            if c == "\\" and i + 1 < n:
                word.append(text[i + 1])
                i += 2
                continue
            word.append(c)
            i += 1
        tokens.append(("WORD", "".join(word)))
    return tokens


def _python_c_vacuous(body):
    """python -c 본문이 항상 종료 코드 0인지 (pass·sys.exit(0) 등)."""
    trivial_prefix = ("pass", "...", "import sys", "import os",
                      "from sys import exit", "assert True",
                      "assert 1 == 1", "assert 1==1",
                      "exit", "quit", "sys.exit", "os._exit")
    for stmt in body.split(";"):
        stmt = stmt.strip()
        if not stmt or stmt in trivial_prefix:
            continue
        if re.fullmatch(r"(?:sys\.)?exit\(\s*0?\s*\)", stmt) \
                or re.fullmatch(r"quit\(\s*0?\s*\)", stmt) \
                or re.fullmatch(r"os\._exit\(\s*0\s*\)", stmt) \
                or re.fullmatch(r"raise SystemExit(?:\(\s*0?\s*\))?",
                                stmt):
            return True  # 이후 문장은 도달 불가
        if re.fullmatch(r"import sys as \w+", stmt):
            continue
        return False
    return True


def _python_c_discards_exit(body):
    """python -c가 자식 종료 코드를 버리는지 (os.system 등).

    `os.system("pytest")`·`subprocess.run([...])`는 자식이 실패해도
    파이썬 자체는 0으로 끝나 검사가 가려진다. check=True나
    sys.exit(...returncode)처럼 결과를 전파하면 정상이다.
    """
    if not re.search(r"\bos\.system\s*\(|\bsubprocess\."
                     r"(?:run|call|Popen|check_call|check_output)\s*\(",
                     body):
        return False
    if "check=True" in body.replace(" ", ""):
        return False
    if re.search(r"(?:sys\.)?exit\s*\(.*returncode", body):
        return False
    if re.search(r"raise\s+SystemExit\s*\(.*returncode", body):
        return False
    if re.search(r"assert\b[^;]*returncode", body):
        return False
    return True


# 종료(셸 자체가 끝남) 가능성: exit/exec 뒤 명령은 도달할 수 없다.
_TERM_NEVER = 0
_TERM_MAYBE = 1
_TERM_ALWAYS = 2


def _test_outcomes(args):
    """test/[ ]/[[ ]] 인자의 가능한 종료 결과. 모르면 _BOTH."""
    args = list(args)
    if args and args[0] == "!":
        inner = _test_outcomes(args[1:])
        return frozenset(_FAIL if o == _OK else _OK for o in inner)
    for op, combine in (("-o", "or"), ("-a", "and")):
        if op in args[1:-1]:
            idx = args.index(op)
            left = _test_outcomes(args[:idx])
            right = _test_outcomes(args[idx + 1:])
            if combine == "or":
                out = set()
                if _OK in left or _OK in right:
                    out.add(_OK)
                if _FAIL in left and _FAIL in right:
                    out.add(_FAIL)
            else:
                out = set()
                if _OK in left and _OK in right:
                    out.add(_OK)
                if _FAIL in left or _FAIL in right:
                    out.add(_FAIL)
            return frozenset(out)
    if len(args) == 1:
        if "$" in args[0] or "`" in args[0]:
            return _BOTH
        return frozenset((_OK if args[0] else _FAIL,))
    if len(args) == 2 and args[0] in ("-n", "-z"):
        if "$" in args[1] or "`" in args[1]:
            return _BOTH
        ok = bool(args[1]) if args[0] == "-n" else not args[1]
        return frozenset((_OK if ok else _FAIL,))
    if len(args) == 3:
        left, op, right = args
        if op in ("=", "==", "!="):
            if "$" in left + right or "`" in left + right:
                return _BOTH
            ok = left == right
            if op == "!=":
                ok = not ok
            return frozenset((_OK if ok else _FAIL,))
        if op in ("-eq", "-ne", "-lt", "-le", "-gt", "-ge") \
                and re.fullmatch(r"-?\d+", left) \
                and re.fullmatch(r"-?\d+", right):
            a, b = int(left), int(right)
            ok = {"-eq": a == b, "-ne": a != b, "-lt": a < b,
                  "-le": a <= b, "-gt": a > b, "-ge": a >= b}[op]
            return frozenset((_OK if ok else _FAIL,))
    return _BOTH


# 검사 명령 분류: verify 명령의 종료 코드가 실제 검사 결과를
# 반영하는지 의미로 판정한다. leaf 목록을 늘리는 방식은 목록 밖
# 무조건 성공 명령(cat/env/sleep/git status 등)에 뚫리므로,
# (1) 읽기 전용 정보 명령은 성공해도 검사가 아니고, (2) 검사 실패를
# 가리는 fallback/후속 명령(다른 검사·미지의 명령·trap·부정)은
# 구조적으로 공허하다고 본다. 같은 검사의 재시도(pytest || pytest
# --lf)와 명시적 실패(pytest || exit 1), 실패할 수 있는 알려진
# 명령은 가림으로 보지 않는다. 단 cd뿐인 fallback은 예외다.
_INFO_HEADS = {"ls", "dir", "whoami", "hostname", "date", "uname",
               "id", "groups", "basename", "dirname", "seq", "cat",
               "head", "tail", "wc", "stat", "file", "env", "printenv",
               "sleep", "which", "type", "pwd", "echo", "true", ":",
               "umask", "history", "tty", "arch", "nproc", "uptime"}
_GIT_INFO_SUB = {"status", "log", "show", "branch", "remote",
                 "rev-parse", "describe", "tag", "stash"}
_CHECK_HEADS = {
    "pytest": "pytest", "py.test": "pytest",
    "jest": "jest", "vitest": "vitest", "playwright": "playwright",
    "cypress": "cypress", "mocha": "mocha", "ava": "ava",
    "tox": "tox", "nox": "nox", "ruff": "ruff", "flake8": "flake8",
    "mypy": "mypy", "eslint": "eslint", "tsc": "tsc",
    "shellcheck": "shellcheck", "pylint": "pylint",
    "make": "make", "gmake": "make",
    "gradle": "gradle", "gradlew": "gradle",
    "mvn": "maven", "mvnw": "maven",
    "cargo": "cargo", "go": "go", "dotnet": "dotnet",
    "npm": "npm", "yarn": "yarn", "pnpm": "pnpm", "bun": "bun",
    "grep": "grep", "egrep": "grep", "fgrep": "grep", "rg": "grep",
}
# 부정(!)해도 되는 단언형 검사: ! grep -q 패턴 파일 은 정상 단언이다.
_NEGATABLE_FAMILIES = {"grep", "assert"}


class _ShellNode:
    """셸 명령 조각의 의미 판정 결과.

    outcomes: 가능한 종료 결과 집합, term: 셸 종료 가능성,
    masked: 검사 실패가 성공으로 가려질 수 있음,
    families: 포함된 검사 종류, is_check: 종료가 검사를 반영함,
    has_check: 검사 명령 포함, unknown: 분류 못 한 명령 포함.
    """

    __slots__ = ("outcomes", "term", "masked", "families", "is_check",
                 "has_check", "unknown", "is_cd")

    def __init__(self, outcomes, term=_TERM_NEVER, masked=False,
                 families=frozenset(), is_check=False, has_check=None,
                 unknown=False, is_cd=False):
        self.outcomes = outcomes
        self.term = term
        self.masked = masked
        self.families = frozenset(families)
        self.is_check = is_check
        self.has_check = is_check if has_check is None else has_check
        self.unknown = unknown
        self.is_cd = is_cd

    def derive(self, **kw):
        values = {name: getattr(self, name) for name in self.__slots__}
        values.update(kw)
        return _ShellNode(**values)


def _merge_nodes(left, right, outcomes, term, masked):
    return _ShellNode(
        outcomes, term, masked=masked,
        families=left.families | right.families,
        is_check=left.is_check or right.is_check,
        has_check=left.has_check or right.has_check,
        unknown=left.unknown or right.unknown,
        is_cd=left.is_cd and right.is_cd)


def _is_retry(left, right):
    """오른쪽이 왼쪽과 같은 검사의 재시도인지."""
    return bool(right.families) and right.families <= left.families


def _fallback_masks(left, right):
    """left 검사 실패를 right 성공이 가리는 구조인지."""
    if not left.has_check or _FAIL not in left.outcomes \
            or _OK not in right.outcomes:
        return False
    if _is_retry(left, right):
        return False
    # 단언형 fallback([ -f README.md ], grep -q . 파일)도 가림이다.
    # 항상 참인 단언을 고르면 검사 실패에도 전체가 exit 0이 된다.
    # 같은 단언끼리의 대안(test -f a || test -f b)은 재시도로 허용되고,
    # ! grep 같은 단언 부정은 파이프라인 부정에서 따로 허용한다.
    # 다른 검사·미지의 명령이 성공하면 왼쪽 실패가 사라진다.
    # test/printf처럼 실패할 수 있는 알려진 비검사 명령은 제외.
    # 단 cd뿐인 fallback은 목적지 존재와 무관하게 공허다 — 검증
    # 명령이 `pytest || cd 무엇`으로 끝나는 정상 형태는 없고, 존재
    # 여부는 렌더 기계와 실행 기계가 달라 판정이 흔들린다.
    return right.is_cd or right.is_check or right.unknown


def _leaf_node(words):
    """명령 하나(파이프·연산자 제외)의 의미 판정."""
    words = list(words)
    env_assigns = {}
    while words and re.fullmatch(r"[A-Za-z_]\w*=.*", words[0], re.S):
        name, _, value = words.pop(0).partition("=")
        env_assigns[name] = value.strip("'\"")  # 환경 변수 대입 접두사
    if words and words[0] == "command" and "-v" in words[1:]:
        return _ShellNode(frozenset((_OK,)))  # command -v: 조회 전용
    exec_prefix = False
    while words and words[0] in ("command", "builtin", "exec", "time"):
        if words[0] == "exec":
            exec_prefix = True
        words.pop(0)
        while words and re.fullmatch(r"[A-Za-z_]\w*=.*", words[0], re.S):
            words.pop(0)
    if not words:
        return _ShellNode(frozenset((_OK,)))
    head = words[0].rsplit("/", 1)[-1].rsplit(chr(92), 1)[-1].lower()
    args = words[1:]
    joined = " ".join(words)
    term = _TERM_ALWAYS if exec_prefix else _TERM_NEVER

    def node(outcomes, **kw):
        kw.setdefault("term", term)
        return _ShellNode(outcomes, **kw)

    # 의미적 공허: 수집만·제외·건너뛰기·버전/도움말 출력은 검사가
    # 아니다. -DskipTests=false처럼 끄지 않는 값은 제외한다.
    if re.search(r"--collect-only\b|--co\b|--ignore(?:=|\s+)"
                 r"|--ignore-glob(?:=|\s+)|--passWithNoTests\b"
                 r"|--setup-only\b|--setup-plan\b|--fixtures(?![-\w])"
                 r"|--listTests\b|--list-tests\b|--showConfig\b"
                 r"|(?:^|\s)--list(?:\s|$)"
                 r"|-D(?:skipTests|maven\.test\.skip)(?!=false\b)"
                 r"(?:=\S+)?\b"
                 r"|-D(?:surefire\.)?failIfNo(?:Specified)?Tests=false\b"
                 r"|(?:^|\s)-x\s+(?:test|check|verify)\b"
                 r"|(?:^|\s)--exclude-task[= ](?:test|check|verify)\b"
                 r"|--cov-fail-under[= ]0\b"
                 r"|-D(?:maven\.test\.failure\.ignore|testFailureIgnore)"
                 r"(?!=false\b)(?:=\S+)?\b"
                 r"|--exit-zero\b", joined):
        return node(frozenset((_OK,)))
    addopts = env_assigns.get("PYTEST_ADDOPTS", "")
    if addopts and re.search(
            r"--collect-only\b|--co\b|--ignore(?:=|\s+)"
            r"|--ignore-glob(?:=|\s+)|--deselect(?:=|\s+)"
            r"|-k\s*['\"]?not\s+test_?\b", addopts):
        return node(frozenset((_OK,)))  # 수집/제외만 하는 PYTEST_ADDOPTS
    if head in ("pip", "pip3") and args[:1] and args[0] in (
            "list", "show", "freeze", "--version"):
        return node(frozenset((_OK,)))  # pip list 등 정보 전용
    if head in ("docker", "podman") and args[:1] and args[0] in (
            "ps", "images", "version", "info", "inspect", "logs"):
        return node(frozenset((_OK,)))  # docker ps 등 정보 전용
    if head == "find" and not any(
            a in ("-exec", "-execdir", "-ok", "-okdir", "-delete")
            for a in args):
        return node(frozenset((_OK,)))  # find 목록만으로는 검사가 아니다
    # 필터 0건이어도 exit 0인 러너: 필터만 걸린 실행은 검사가 아니다.
    # 전체 실행과 &&로 묶으면 전체 쪽이 검사를 담당해 허용된다.
    if head == "go" and args[:1] == ["test"] and any(
            a == "-run" or a.startswith("-run=") for a in args):
        return node(frozenset((_OK,)))
    if head == "cargo" and args[:1] == ["test"]:
        positional = [a for a in args[1:]
                      if not a.startswith("-") and a != "--"]
        if positional:
            return node(frozenset((_OK,)))
    if head in ("jest", "vitest") and any(
            a in ("-t", "--testNamePattern")
            or a.startswith("--testNamePattern=") for a in args):
        return node(frozenset((_OK,)))
    if head == "mocha" and any(
            a in ("--grep", "-g") or a.startswith("--grep=")
            for a in args):
        return node(frozenset((_OK,)))
    if head == "dotnet" and args[:1] == ["test"] and any(
            a == "--filter" or a.startswith("--filter=")
            for a in args):
        return node(frozenset((_OK,)))
    if head == "go" and args[:1] == ["test"] and any(
            a == "-list" or a.startswith("-list=") for a in args):
        return node(frozenset((_OK,)))  # go test -list: 목록만 출력
    if head == "vitest" and args[:1] == ["list"]:
        return node(frozenset((_OK,)))  # vitest list: 목록만 출력
    if head not in ("echo", "printf", "test", "[", "[[") and any(
            a in ("--version", "--help", "-h") for a in args):
        return node(frozenset((_OK,)))  # 버전/도움말만 찍고 끝난다
    if head in ("pytest", "py.test"):
        for i, arg in enumerate(args):
            value = None
            if arg == "-k" and i + 1 < len(args):
                value = args[i + 1]
            elif arg.startswith("-k") and len(arg) > 2:
                value = arg[2:]
            # -k 'not test_'처럼 테스트 전체를 제외하는 선택은 공허.
            # 복합 부정('not test_a and not test_b')도 전체 제외다.
            # -k 'not slow'·'not test_slow' 같은 부분 제외는 정상이다.
            if value:
                atoms = [a.strip() for a in
                         re.split(r"\band\b", value.strip())]
                if atoms and all(re.fullmatch(
                        r"not\s+(?:test|test_|tests|test_\w+)", a)
                        and not re.fullmatch(r"not\s+test_\w{3,}", a)
                        for a in atoms) and len(atoms) > 1:
                    return node(frozenset((_OK,)))
                if re.fullmatch(r"not\s+(?:test|test_|tests)",
                                value.strip()):
                    return node(frozenset((_OK,)))
    if head == "trap":
        body = " ".join(args)
        if re.search(r"\bEXIT\b|\b0\s*$", body) and \
                re.search(r"\bexit\s+0\b", body):
            # 종료 코드를 0으로 덮는 trap: 뒤 검사가 실패해도 통과.
            return node(frozenset((_OK,)), masked=True)
        return node(frozenset((_OK,)))
    if head in _INFO_HEADS:
        return node(frozenset((_OK,)))
    if head == "git":
        sub = next((a for a in args if not a.startswith("-")), "")
        if sub in _GIT_INFO_SUB:
            return node(frozenset((_OK,)))
        if sub == "diff" and not any(
                a in ("--exit-code", "--quiet") for a in args):
            return node(frozenset((_OK,)))
        return node(_BOTH, families={"git"}, is_check=True)
    if head == "false":
        return node(frozenset((_FAIL,)))
    if head == "printf":
        fmt = args[0] if args else None
        if fmt is None:
            return node(_BOTH)
        convs = re.findall(r"%[-+ #0]*\d*(?:\.\d+)?([a-zA-Z%])", fmt)
        stray = re.sub(r"%[-+ #0]*\d*(?:\.\d+)?[a-zA-Z%]", "", fmt)
        if "%" not in stray and all(c in "sbcq%" for c in convs):
            return node(frozenset((_OK,)))
        return node(_BOTH)
    if head == "export":
        if all(re.fullmatch(r"-[a-zA-Z]+|[A-Za-z_]\w*(=.*)?", a, re.S)
               for a in args):
            return node(frozenset((_OK,)))
        return node(_BOTH)
    if head == "cd":
        # cd 자체는 검사가 아니다. 단독·fallback으로는 공허로 보고
        # (is_cd), `cd src && pytest`처럼 뒤 검사가 종료 코드를
        # 정하는 형태는 && 결합에서 그대로 허용된다.
        return node(_BOTH, is_cd=True)
    if head == "wait":
        return node(frozenset((_OK,)) if not args else _BOTH)
    if head == "exit":
        if args and re.fullmatch(r"\d+", args[0]):
            outcomes = frozenset((_OK if int(args[0]) == 0 else _FAIL,))
        else:
            outcomes = _BOTH  # 직전 명령의 종료 코드 등
        return _ShellNode(outcomes, _TERM_ALWAYS)
    if head == "eval":
        if not args:
            return node(frozenset((_OK,)))
        return _cmd_eval(" ".join(args))
    if head in ("bash", "sh", "zsh", "dash"):
        body = None
        for i, arg in enumerate(args):
            if re.fullmatch(r"-[a-zA-Z]*c[a-zA-Z]*", arg) \
                    and i + 1 < len(args):
                body = args[i + 1]
                break
        if body is not None:
            # 서브셸이라 안쪽 exit가 바깥 셸을 끝내지 않는다
            return _cmd_eval(body).derive(term=_TERM_NEVER)
        script = next((a for a in args if not a.startswith("-")), None)
        if script:
            return node(_BOTH, families={f"script:{script}"},
                        is_check=True)
        return node(_BOTH, unknown=True)
    if head in ("test", "[", "[["):
        targs = args
        if targs and targs[-1] in ("]", "]]"):
            targs = targs[:-1]
        return node(_test_outcomes(targs), families={"assert"},
                    is_check=True)
    if re.fullmatch(r"python3?(?:\.\d+)?(?:\.exe)?|py(?:\.exe)?", head):
        if "-c" in words:
            idx = words.index("-c")
            body = words[idx + 1] if idx + 1 < len(words) else None
            if body is not None and (_python_c_vacuous(body)
                                     or _python_c_discards_exit(body)):
                return node(frozenset((_OK,)))
            return node(_BOTH, families={"python-c"}, is_check=True)
        if "-m" in words:
            idx = words.index("-m")
            module = words[idx + 1] if idx + 1 < len(words) else ""
            family = {"pytest": "pytest",
                      "unittest": "unittest"}.get(module, f"python-m:{module}")
            if module == "unittest" and "-k" in words:
                return node(frozenset((_OK,)))  # 0건이어도 exit 0
            return node(_BOTH, families={family}, is_check=True)
        script = next((a for a in args if not a.startswith("-")), None)
        if script:
            return node(_BOTH, families={f"script:{script}"},
                        is_check=True)
        return node(_BOTH, unknown=True)
    if head in _CHECK_HEADS:
        return node(_BOTH, families={_CHECK_HEADS[head]}, is_check=True)
    if "/" in words[0] or words[0].endswith((".sh", ".bash", ".py")):
        # 경로로 직접 실행하는 스크립트는 검사로 본다.
        return node(_BOTH, families={f"script:{words[0]}"},
                    is_check=True)
    return node(_BOTH, unknown=True)


class _ShellOutcomeParser:
    """&&/||/;/&/|/!/( )/if/while/for 조합의 의미 판정.

    실제 검사 명령은 성공·실패 모두 가능(_BOTH)으로 두고, 무조건
    성공 명령·정보 명령과 조합해 전체가 항상 성공이거나, 검사
    실패를 다른 명령 성공이 가리는 구조면 공허한 게이트다.
    예: `pytest || true`, `pytest || cat log`, `pytest; npm test`,
    `trap 'exit 0' EXIT; pytest`, `! pytest`는 거부하고,
    `echo hi && pytest`, `pytest || pytest --lf`(재시도),
    `pytest || exit 1`은 정상이다. 해석 못 하면 공허로 단정하지
    않는다.
    """

    def __init__(self, tokens):
        self.tokens = tokens
        self.pos = 0

    def peek(self):
        if self.pos < len(self.tokens):
            return self.tokens[self.pos][0]
        return None

    def peek_word(self):
        if self.pos < len(self.tokens) \
                and self.tokens[self.pos][0] == "WORD":
            return self.tokens[self.pos][1]
        return None

    def take(self, kind=None):
        if self.pos < len(self.tokens) and \
                (kind is None or self.tokens[self.pos][0] == kind):
            tok = self.tokens[self.pos]
            self.pos += 1
            return tok
        return None

    def parse(self):
        if not self.tokens:
            return _ShellNode(frozenset((_OK,)))
        result = self.parse_list()
        if result is None or self.pos != len(self.tokens):
            return _ShellNode(_BOTH)  # 해석 못 하면 공허로 단정하지 않는다
        return result

    def parse_list(self, stop_words=frozenset()):
        result = self.parse_and_or(stop_words)
        if result is None:
            return None
        while self.peek() in ("SEMI", "AMP"):
            sep = self.take()[0]
            if self.peek() is None or self.peek() in ("RPAREN", "RBRACE") \
                    or self.peek_word() in stop_words:
                # 뒤에 명령이 없으면 &는 백그라운드라 항상 성공,
                # ;는 앞 명령 결과를 그대로 둔다
                if sep == "AMP":
                    return result.derive(
                        outcomes=frozenset((_OK,)), term=_TERM_NEVER,
                        masked=result.masked or result.has_check)
                return result
            nxt = self.parse_and_or(stop_words)
            if nxt is None:
                return None
            if sep == "AMP":
                # 백그라운드 앞 명령 결과는 버려진다
                masked = result.masked or nxt.masked or \
                    _fallback_masks(result, nxt)
                result = _merge_nodes(result, nxt, nxt.outcomes,
                                      nxt.term, masked)
            elif result.term == _TERM_ALWAYS:
                pass  # exit/exec 뒤 명령은 도달 불가
            elif result.term == _TERM_MAYBE:
                masked = result.masked or nxt.masked or \
                    _fallback_masks(result, nxt)
                result = _merge_nodes(
                    result, nxt, result.outcomes | nxt.outcomes,
                    max(_TERM_MAYBE, nxt.term), masked)
            else:
                # `pytest; npm test`처럼 뒤 명령이 앞 검사 실패를
                # 가리면 공허다. 같은 검사 재실행은 허용한다.
                masked = result.masked or nxt.masked or \
                    _fallback_masks(result, nxt)
                result = _merge_nodes(result, nxt, nxt.outcomes,
                                      nxt.term, masked)
        return result

    def parse_and_or(self, stop_words=frozenset()):
        left = self.parse_pipeline(stop_words)
        if left is None:
            return None
        while self.peek() in ("AND", "OR"):
            op = self.take()[0]
            right = self.parse_pipeline(stop_words)
            if right is None:
                return None
            if left.term == _TERM_ALWAYS:
                continue  # 오른쪽은 도달 불가
            if op == "AND":
                out = set()
                if _FAIL in left.outcomes:
                    out.add(_FAIL)
                if _OK in left.outcomes:
                    out |= right.outcomes
                right_runs = left.outcomes == frozenset((_OK,))
                right_never = left.outcomes == frozenset((_FAIL,))
                masked = left.masked or right.masked
            else:
                out = set()
                if _OK in left.outcomes:
                    out.add(_OK)
                if _FAIL in left.outcomes:
                    out |= right.outcomes
                right_runs = left.outcomes == frozenset((_FAIL,))
                right_never = left.outcomes == frozenset((_OK,))
                masked = left.masked or right.masked or \
                    _fallback_masks(left, right)
            if right_never:
                term = left.term
            elif right_runs:
                term = max(left.term, right.term)
            else:
                term = max(left.term, _TERM_MAYBE if right.term else 0)
            left = _merge_nodes(left, right, frozenset(out), term, masked)
        return left

    def parse_pipeline(self, stop_words=frozenset()):
        negate = False
        while self.peek() == "BANG":
            self.take()
            negate = not negate
        result = self.parse_command(stop_words)
        if result is None:
            return None
        while self.peek() == "PIPE":
            self.take()
            right = self.parse_command(stop_words)
            if right is None:
                return None
            # verify.sh는 pipefail이라 하나라도 실패하면 실패다.
            # 파이프 안 명령은 서브셸이라 셸을 끝내지 못한다.
            out = set()
            if _OK in result.outcomes and _OK in right.outcomes:
                out.add(_OK)
            if _FAIL in result.outcomes or _FAIL in right.outcomes:
                out.add(_FAIL)
            result = _merge_nodes(
                result, right, frozenset(out), _TERM_NEVER,
                result.masked or right.masked)
        if negate and result.term != _TERM_ALWAYS:
            outcomes = frozenset(
                _FAIL if o == _OK else _OK for o in result.outcomes)
            # ! pytest처럼 검사를 부정하면 실패가 성공이 된다.
            # ! grep -q 같은 단언 부정은 정상이다.
            masked = result.masked or (
                result.has_check and bool(
                    result.families - _NEGATABLE_FAMILIES))
            result = result.derive(outcomes=outcomes, masked=masked)
        return result

    def _expect_word(self, word):
        if self.peek_word() == word:
            self.take()
            return True
        return False

    def _skip_redirections(self):
        while self.peek() == "WORD" and re.match(
                r"\d*(>>?|<|>&|&>)", self.peek_word()):
            self.take()

    def parse_if(self):
        self.take()  # if
        cond = self.parse_list(frozenset(("then",)))
        if cond is None or not self._expect_word("then"):
            return None
        branches = []
        body = self.parse_list(frozenset(("elif", "else", "fi")))
        if body is None:
            return None
        branches.append(body)
        has_else = False
        while self.peek_word() == "elif":
            self.take()
            sub_cond = self.parse_list(frozenset(("then",)))
            if sub_cond is None or not self._expect_word("then"):
                return None
            body = self.parse_list(frozenset(("elif", "else", "fi")))
            if body is None:
                return None
            branches.append(body)
        if self.peek_word() == "else":
            has_else = True
            self.take()
            body = self.parse_list(frozenset(("fi",)))
            if body is None:
                return None
            branches.append(body)
        if not self._expect_word("fi"):
            return None
        self._skip_redirections()
        if cond.outcomes == frozenset((_OK,)) \
                and cond.term != _TERM_ALWAYS:
            return branches[0]
        if cond.outcomes == frozenset((_FAIL,)) and has_else \
                and len(branches) == 2:
            return branches[1]
        outcomes = set()
        for branch in branches:
            outcomes |= branch.outcomes
        if not has_else:
            outcomes.add(_OK)  # 조건 거짓이면 종료 코드 0
        term = _TERM_NEVER
        if any(b.term for b in branches) or cond.term:
            term = _TERM_MAYBE
        if has_else and all(b.term == _TERM_ALWAYS for b in branches):
            term = _TERM_ALWAYS
        masked = cond.masked or any(b.masked for b in branches) or \
            (cond.has_check and not has_else)
        families = set(cond.families)
        for branch in branches:
            families |= branch.families
        return _ShellNode(
            frozenset(outcomes), term, masked=masked, families=families,
            is_check=cond.is_check or any(b.is_check for b in branches),
            has_check=cond.has_check or any(b.has_check for b in branches),
            unknown=cond.unknown or any(b.unknown for b in branches))

    def parse_loop(self, keyword):
        self.take()  # while/until
        cond = self.parse_list(frozenset(("do",)))
        if cond is None or not self._expect_word("do"):
            return None
        body = self.parse_list(frozenset(("done",)))
        if body is None or not self._expect_word("done"):
            return None
        self._skip_redirections()
        never_runs = (keyword == "while"
                      and cond.outcomes == frozenset((_FAIL,))) or \
            (keyword == "until"
             and cond.outcomes == frozenset((_OK,)))
        if never_runs and cond.term != _TERM_ALWAYS:
            return _ShellNode(frozenset((_OK,)))
        return _merge_nodes(cond, body, _BOTH,
                            _TERM_MAYBE if body.term or cond.term
                            else _TERM_NEVER,
                            cond.masked or body.masked)

    def parse_for(self):
        self.take()  # for
        header = []
        while self.peek() == "WORD" and self.peek_word() != "do":
            header.append(self.take()[1])
        if self.peek() == "SEMI":
            self.take()
        if not self._expect_word("do"):
            return None
        body = self.parse_list(frozenset(("done",)))
        if body is None or not self._expect_word("done"):
            return None
        self._skip_redirections()
        # for x in; do ... — 목록이 비어 본문이 한 번도 안 돈다
        if len(header) >= 2 and header[1] == "in" and len(header) == 2:
            return _ShellNode(frozenset((_OK,)))
        if len(header) >= 3 and header[1] == "in":
            term = _TERM_MAYBE if body.term else _TERM_NEVER
            return body.derive(term=term)
        return body.derive(outcomes=_BOTH,
                           term=_TERM_MAYBE if body.term else _TERM_NEVER)

    def parse_arithmetic(self):
        """((식)) — 정수 리터럴 식만 평가하고, 아니면 None(일반 파싱)."""
        if self.tokens[self.pos:self.pos + 2] != [("LPAREN", "("),
                                                  ("LPAREN", "(")]:
            return None
        depth = 0
        inner = []
        i = self.pos
        while i < len(self.tokens):
            kind, value = self.tokens[i]
            if kind == "LPAREN":
                depth += 1
                if depth > 2:
                    return None
            elif kind == "RPAREN":
                depth -= 1
                if depth == 0:
                    break
            elif depth == 2:
                if kind not in ("WORD", "AND", "OR"):
                    return None
                inner.append(value)
            i += 1
        if depth != 0 or not inner:
            return None
        expr = " ".join(inner)
        assign = re.fullmatch(r"([A-Za-z_]\w*)\s*=\s*(.+)", expr)
        if assign:
            expr = assign.group(2)
        if not re.fullmatch(r"[0-9\s+\-*/%<>=!&|]+", expr):
            return None
        self.pos = i + 1
        self._skip_redirections()
        # DoS 상한: 거듭제곱(**)·왼쪽 시프트(<<)는 지수/자릿수가
        # 폭발할 수 있어 평가하지 않는다 (9**9**9, 1<<100000000).
        # 긴 식·긴 리터럴의 곱셈 누적도 같은 이유로 포기한다.
        # 포기한 식은 성공/실패 모두 가능(_BOTH)으로 둬 공허로
        # 단정하지 않는다.
        if ("**" in expr or "<<" in expr or len(expr) > 256
                or any(len(n) > 18 for n in re.findall(r"\d+", expr))):
            return _ShellNode(_BOTH, families={"assert"}, is_check=True)
        try:
            value = eval(expr.replace("&&", " and ")  # noqa: S307
                         .replace("||", " or ")
                         .replace("/", "//"),
                         {"__builtins__": {}}, {})
        except ZeroDivisionError:
            return _ShellNode(frozenset((_FAIL,)),
                              families={"assert"}, is_check=True)
        except Exception:
            return _ShellNode(_BOTH, families={"assert"}, is_check=True)
        return _ShellNode(
            frozenset((_OK if value else _FAIL,)),
            families={"assert"}, is_check=True)

    def parse_command(self, stop_words=frozenset()):
        kind = self.peek()
        word = self.peek_word()
        if word == "if":
            return self.parse_if()
        if word in ("while", "until"):
            return self.parse_loop(word)
        if word == "for":
            return self.parse_for()
        if kind in ("LPAREN", "LBRACE"):
            if kind == "LPAREN":
                arith = self.parse_arithmetic()
                if arith is not None:
                    return arith
            self.take()
            inner = self.parse_list()
            close = "RPAREN" if kind == "LPAREN" else "RBRACE"
            if inner is None or not self.take(close):
                return None
            self._skip_redirections()
            if kind == "LPAREN":
                return inner.derive(term=_TERM_NEVER)  # 서브셸
            return inner
        words = []
        while self.peek() == "WORD" and self.peek_word() not in stop_words:
            words.append(self.take()[1])
        if not words:
            return None
        return _leaf_node(words)


def _cmd_eval(cmd):
    tokens = _shell_tokens(str(cmd or ""))
    if tokens is None:
        return _ShellNode(_BOTH)
    return _ShellOutcomeParser(tokens).parse()


def _vacuous_cmd(cmd):
    """항상 통과하거나 검사 실패를 가리는 공허한 검증 명령인지.

    셸 연산자(&&/||/;/&/|/!/괄호)와 if/while/for 조합까지 의미로
    평가한다. 종료 코드가 항상 0이거나, 검사 실패를 다른 명령의
    성공이 가릴 수 있으면(`pytest || cat log`, `pytest; npm test`,
    `trap 'exit 0' EXIT; pytest`, `! pytest`) 공허다. 같은 검사
    재시도·명시적 실패·앞부분 echo 같은 정상 명령은 공허하지
    않다. 개행이 든 명령은 verify.sh에 줄이 그대로 삽입돼 주입
    경로가 되므로 공허(거부)로 본다. CI 폴백도 같은 검사를 쓴다.
    """
    text = str(cmd or "").strip()
    if not text:
        return True
    # 검사 명령 이름의 함수 재정의/alias는 실제 검사를 가린다.
    for name in re.findall(
            r"(?:^|[;&|]\s*)(?:function\s+)?([A-Za-z_][\w-]*)"
            r"\s*\(\s*\)\s*\{", text) + re.findall(
            r"(?:^|[;&|]\s*)function\s+([A-Za-z_][\w-]*)\s*\{", text):
        if name.lower() in _CHECK_HEADS:
            return True
    for name in re.findall(
            r"(?:^|[;&|]\s*)alias\s+([A-Za-z_][\w-]*)=", text):
        if name.lower() in _CHECK_HEADS:
            return True
    if "\n" in text or "\r" in text:
        return True
    node = _cmd_eval(text)
    return node.is_cd or node.outcomes == frozenset((_OK,)) or \
        (node.masked and _OK in node.outcomes)


def _shell_comment_text(text):
    """주석/메시지에 넣을 값을 한 줄로 접는다 (개행 주입 방지)."""
    return " ".join(str(text or "").split())


# 테스트 0건 통과 판정 패턴. 명령이 종료 코드 0이어도 실제로는 테스트가
# 하나도 실행되지 않은 출력(gradle test NO-SOURCE, go [no test files] 등)은
# 검사가 아니다. 반대로 실제 실행 증거가 하나라도 있으면(멀티모듈 일부만
# 0건 등) 0건으로 보지 않는다. 패턴은 verify.sh의 grep -E와 파이썬 re가
# 같은 문자열을 공유하므로 양쪽에서 통하는 표기만 쓴다 ([[:space:]] 등).
_GRADLE_TEST_TASK = (r"> Task :([A-Za-z0-9_.-]+:)*"
                     r"([A-Za-z]*[Tt]ests?|[A-Za-z]*[Tt]est[A-Za-z]*UnitTest)")
_ZERO_TEST_PATTERNS = [
    _GRADLE_TEST_TASK + r" (NO-SOURCE|SKIPPED)([[:space:]]|$)",
    r"\[no test files\]",
    r"no tests to run",
    r"Ran 0 tests",
    r"collected 0 items",
    r"no tests ran",
    r"Tests run: 0([,[:space:]]|$)",
    r"No tests (were )?executed",
    r"running 0 tests",
    r"Tests:[[:space:]]+0 total",
    r"Tests: 0([,[:space:]]|$)",
    r"No tests found",
    r"(^|[^0-9])0 examples",
    r"No test is available",
    r"Total tests: 0([^0-9]|$)",
    r"(^|[^0-9])0 passed([[:space:],]|$)",
    r"(^|[^0-9])0 passing([[:space:],.]|$)",
    r"(^|[^0-9])0 tests? (completed|executed|found|run|ran|successful)"
    r"([[:space:].,]|$)",
    r"Executed 0 tests",
    r"^1\.\.0[[:space:]]*$",
]
_POSITIVE_TEST_PATTERNS = [
    _GRADLE_TEST_TASK
    + r"([[:space:]]+(UP-TO-DATE|FROM-CACHE))?[[:space:]]*$",
    # go ok 줄. [no tests to run]이 붙은 줄은 줄 끝 고정으로 제외된다
    r"^ok[[:space:]]+[^[:space:]]+[[:space:]]+"
    r"([0-9][0-9.]*s|\(cached\))([[:space:]]+coverage:.*)?[[:space:]]*$",
    r"--- PASS:",
    r"Ran [1-9][0-9]* tests",
    r"(^|[^0-9])[1-9][0-9]* passed",
    r"Tests run: [1-9]",
    r"running [1-9][0-9]* tests",
    r"Tests:.*[1-9][0-9]* (passed|total)",
    r"[1-9][0-9]* examples",
    r"OK \([1-9]",
    r"Total tests: [1-9]",
    r"Passed:[[:space:]]*[1-9]",
    r"[1-9][0-9]* tests? (completed|executed|passed|run|ran|successful)",
    r"Executed [1-9][0-9]* tests",
    r"[1-9][0-9]* passing",
    r"^ok [1-9][0-9]* -",
]
# 파이썬 re는 POSIX 클래스([[:space:]])를 모르므로 컴파일 때만 번역한다
_ZERO_TEST_RES = [re.compile(p.replace("[:space:]", r"\s"),
                             re.IGNORECASE | re.MULTILINE)
                  for p in _ZERO_TEST_PATTERNS]
_POSITIVE_TEST_RES = [re.compile(p.replace("[:space:]", r"\s"),
                                 re.IGNORECASE | re.MULTILINE)
                      for p in _POSITIVE_TEST_PATTERNS]


def _zero_test_output(output):
    """테스트 단계 출력이 '0건 통과'인지. 실제 실행 증거가 있으면 아니다."""
    text = str(output or "")
    if any(p.search(text) for p in _POSITIVE_TEST_RES):
        return False
    return any(p.search(text) for p in _ZERO_TEST_RES)


_TEST_STEP_RES = [re.compile(p) for p in (
    r"(^|[;&|]\s*)(?:\./)?(pytest|py\.test|jest|vitest|mocha|rspec|"
    r"phpunit|ctest)\b",
    r"\bpython[0-9.]*\s+-m\s+(pytest|unittest)\b",
    r"(^|[;&|]\s*)go\s+test\b",
    r"\bcargo\s+(test|nextest)\b",
    r"\bdotnet\s+test\b",
    r"\b(?:mvn|mvnw)\b[^;&|]*\b(test|verify|install)\b",
    r"\b(?:npm|yarn|pnpm|bun)\s+(?:run\s+)?test\b",
    r"\b(?:make|just)\s+test\b",
)]


def _is_test_step(name, cmd):
    """출력 0건 검사를 적용할 단계인지 (test 단계이거나 테스트 러너 명령).

    gradle check/build처럼 테스트를 포함하는 상위 태스크도 대상이다
    (상위 태스크가 하위 test 단계를 흡수해 lint 단계만 남을 수 있다).
    테스트를 명시 제외한 명령(-x test)은 정적 판정에서 이미 거부된다.
    """
    if name == "test":
        return True
    text = str(cmd or "")
    if any(p.search(text) for p in _TEST_STEP_RES):
        return True
    return bool(re.search(r"\bgradle(?:w)?\b", text)
                and re.search(r"(?:^|[\s:])(?:\w*[Tt]ests?|check|build)"
                              r"(?:\s|$)", text)
                and not re.search(r"(?:-x|--exclude-task)[=\s]\S*[Tt]est\b",
                                  text))


def render_verify(seed, warnings):
    s = seed.get("stack", {})
    steps = []
    if s.get("lint_cmd"):
        steps.append(("lint", s["lint_cmd"]))
    if s.get("test_cmd"):
        steps.append(("test", s["test_cmd"]))
    for name in preset_names(seed):
        steps += PRESET_VERIFY.get(name, [])
    notes = []
    # 정확한 중복 제거
    deduped, seen = [], set()
    for name, cmd in steps:
        if cmd in seen:
            notes.append(f"# 중복 명령 제거: {name} "
                             f"({_shell_comment_text(cmd)})")
            continue
        seen.add(cmd)
        deduped.append((name, cmd))
    steps = deduped
    # 상위 태스크가 하위를 포함하면 하위 생략 (gradle check ⊃ test, build ⊃ check/test,
    # maven verify ⊃ test)
    supersets = {"build": {"check", "test", "verify"}, "check": {"test"}, "verify": {"test"}}
    tasks = [(name, cmd, _gradle_task(cmd)) for name, cmd in steps]
    kept = []
    for name, cmd, task in tasks:
        covered_by = None
        if task:
            for other_name, other_cmd, other_task in tasks:
                if other_cmd == cmd or not other_task:
                    continue
                if other_task[0] == task[0] and task[1] in supersets.get(other_task[1], set()):
                    covered_by = other_cmd
                    break
        if covered_by:
            notes.append(f"# 중복 제거: {name} "
                             f"({_shell_comment_text(cmd)})는 "
                             f"{_shell_comment_text(covered_by)}에 포함돼 생략")
        else:
            kept.append((name, cmd))
    steps = kept
    body = ["#!/usr/bin/env bash", "set -u", "set -o pipefail",
            'cd "$(dirname "$0")"',
            "# 마지막 실행 기록: 검증 탭 신선도 표시용 "
            "(.harness/last-verify.json).",
            "# 기록 실패가 verify 결과를 바꾸지 않게 best-effort로 남기고,",
            "# .harness가 symlink면 프로젝트 밖 쓰기를 피하려 기록을 건너뛴다.",
            "_record_last_verify() {",
            '  _code=$1',
            '  [ -L .harness ] && return 0',
            '  [ -L .harness/last-verify.json ] && return 0',
            "  mkdir -p .harness 2>/dev/null || return 0",
            '  _result=pass; [ "$_code" != "0" ] && _result=fail',
            '  _commit=$(git rev-parse HEAD 2>/dev/null || echo "")',
            '  _finished=$(date -u +%Y-%m-%dT%H:%M:%SZ 2>/dev/null || echo "")',
            '  printf \'{"finished_at": "%s", "commit": "%s", '
            '"result": "%s", "exit_code": %s}\\n\' \\',
            '    "$_finished" "$_commit" "$_result" "$_code" \\',
            "    > .harness/last-verify.json 2>/dev/null || true",
            "}",
'# 증거 레코드: verify.sh 실행 자체가 reports/evidence.jsonl에',
            '# append한다 (신규 러너 없음). 지문은 HEAD가 아니라 작업 트리',
            '# 파일 내용 해시라 검증 통과 후 그대로 커밋해도 같고, 검증 후',
            '# 파일을 고치면 달라진다. 증거 파일 자신·.harness·스펙/추적',
            '# 메타(spec-seed.yaml·tasks.yaml·traceability.yaml)는 제외한다',
            '# — done 표시 편집이 증거를 낡게 만들지 않게(N68).',
            '# SRS/SC/TEST 연결은 HARNESS_EVIDENCE_SRS/_SC/_TESTS(쉼표 구분)로',
            '# 받는다. 연결이 없으면 레코드는 남지만 완료 증거로 인정되지 않는다.',
            '# python3가 없거나 기록에 실패해도 verify 결과는 바뀌지 않는다.',
            '_record_evidence() {',
            '  _code=$1',
            '  [ -L reports ] && return 0',
            '  [ -L reports/evidence.jsonl ] && return 0',
            '  command -v python3 >/dev/null 2>&1 || return 0',
            '  HARNESS_EVIDENCE_EXIT="$_code" python3 - <<\'PYEOF\' 2>/dev/null || true',
            'import datetime, hashlib, json, os, subprocess',
            "code = int(os.environ.get('HARNESS_EVIDENCE_EXIT') or '1')",
            'def ids(name):',
            "    return [v.strip() for v in os.environ.get(name, '').split(',') if v.strip()]",
            'def fingerprint():',
            '    try:',
            "        out = subprocess.run(['git', 'ls-files', '-co', '--exclude-standard', '-z'], capture_output=True, timeout=30)",
            '    except Exception:',
            "        return ''",
            '    if out.returncode != 0:',
            "        return ''",
            "    paths = sorted(p.decode('utf-8', 'surrogateescape') for p in out.stdout.split(b'\\0') if p)",
            '    digest = hashlib.sha256()',
            '    for rel in paths:',
            "        if rel in ('reports/evidence.jsonl', 'spec-seed.yaml', 'tasks.yaml', 'traceability.yaml') or rel.startswith('.harness/'):",
            '            continue',
            "        digest.update(rel.encode('utf-8', 'surrogateescape')); digest.update(b'\\0')",
            '        try:',
            '            if os.path.islink(rel):',
            "                digest.update(b'link:'); digest.update(os.readlink(rel).encode('utf-8', 'surrogateescape'))",
            '            elif os.path.isfile(rel):',
            "                if os.access(rel, os.X_OK): digest.update(b'x')",
            "                with open(rel, 'rb') as fh:",
            "                    for chunk in iter(lambda: fh.read(65536), b''): digest.update(chunk)",
            '            else:',
            "                digest.update(b'missing')",
            '        except OSError:',
            "            digest.update(b'unreadable')",
            "        digest.update(b'\\0')",
            "    return 'sha256:' + digest.hexdigest()",
            "try:",
            "    _head = subprocess.run(['git', 'rev-parse', 'HEAD'], capture_output=True, text=True)",
            "except Exception:",
            "    _head = None",
    "head = _head.stdout.strip() if _head is not None and _head.returncode == 0 else ''",
            "rec = {'ts': datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),",
            "       'srs': ids('HARNESS_EVIDENCE_SRS'), 'sc': ids('HARNESS_EVIDENCE_SC'),",
            "       'tests': ids('HARNESS_EVIDENCE_TESTS'), 'command': './verify.sh',",
            "       'exit_code': code, 'head': head, 'tree_fingerprint': fingerprint(),",
            "       'actor': 'verify.sh', 'result': 'pass' if code == 0 else 'fail'}",
            "os.makedirs('reports', exist_ok=True)",
            "with open('reports/evidence.jsonl', 'a', encoding='utf-8') as fh:",
            "    fh.write(json.dumps(rec, ensure_ascii=False) + '\\n')",
            'PYEOF',
            '}',
            "trap '_code=$?; _record_last_verify $_code; _record_evidence $_code; exit $_code' EXIT",
            ""]
    body += notes + ([""] if notes else [])
    vacuous = [(name, cmd) for name, cmd in steps if _vacuous_cmd(cmd)]
    if not steps or vacuous:
        # 공허한 구성은 경고로 통과시키지 않는다. verify.sh 자체가
        # 실패(exit 1)하게 만들어 게이트로 쓸 수 없음을 강제한다.
        if not steps:
            warnings.append("verify.sh에 실행할 검사가 없습니다 (stack.lint_cmd/test_cmd 비어 있고 프리셋 검사 없음). "
                            "공허한 게이트라 verify.sh가 실패하도록 생성합니다. seed에 실제 명령을 채우세요.")
            body += ["# ERROR: 실행할 검사가 없습니다. stack.lint_cmd/test_cmd를 seed에 채우고 재렌더하세요.",
                     'echo "[verify] FAIL: 검사 없음 — 공허한 게이트를 거부합니다"',
                     "exit 1", ""]
        for name, cmd in vacuous:
            warnings.append(f"verify.sh {name} 명령이 공허합니다 ({cmd}) — "
                            "항상 통과하는 명령은 게이트가 될 수 없어 "
                            "verify.sh가 실패하도록 생성합니다. 실제 검사 "
                            "명령으로 바꾸세요.")
            # 거부 메시지에 cmd를 그대로 넣으면 $(...) 명령 치환이
            # 실행된다. shlex.quote로 감싸고 주석도 한 줄로 접는다.
            body += [f"# ERROR: {name} 명령이 공허합니다: "
                     f"{_shell_comment_text(cmd)}",
                     "echo " + shlex.quote(
                         f"[verify] FAIL: {name} 공허한 명령 거부 "
                         f"({_shell_comment_text(cmd)})"),
                     "exit 1", ""]
    vacuous_names = {name for name, _ in vacuous}
    if any(name not in vacuous_names and _is_test_step(name, cmd)
           for name, cmd in steps):
        # 테스트 단계는 출력을 받아 0건 통과를 가려낸다. 패턴은
        # render_harness의 _ZERO/_POSITIVE_TEST_PATTERNS와 같은 문자열이다.
        body += [
            "# 테스트 0건 통과 검사: 실제 실행 증거가 있으면 0건으로 보지 않는다",
            "_zero_test_check() {",
            "  if grep -aiEq '" + "|".join(_POSITIVE_TEST_PATTERNS)
            + "' \"$1\" 2>/dev/null; then return 1; fi",
            "  grep -aiEq '" + "|".join(_ZERO_TEST_PATTERNS)
            + "' \"$1\" 2>/dev/null",
            "}",
            "",
        ]
    for name, cmd in steps:
        if name in vacuous_names:
            # 거부된 명령은 실행 줄로도 넣지 않는다 (개행·명령 치환
            # 주입 경로 차단). 위에서 이미 exit 1로 실패한다.
            continue
        body += [f'echo "[verify] {name}"']
        if _is_test_step(name, cmd):
            # 출력을 tee로 흘리며 파일에도 남겨 종료 코드와 0건 여부를
            # 함께 판정한다. 임시 파일을 못 만들면 0건 검사만 생략하고
            # 기존 방식(종료 코드 판정)으로 폴백한다.
            body += [
                '_verify_out=$(mktemp "${TMPDIR:-/tmp}/harness-verify.XXXXXX"'
                ' 2>/dev/null) || _verify_out=""',
                'if [ -n "$_verify_out" ]; then',
                "(",
                cmd,
                ') 2>&1 | tee "$_verify_out"',
                "_verify_code=${PIPESTATUS[0]}",
                "else",
                f"{cmd} || {{ echo \"[verify] FAIL: {name}\"; exit 1; }}",
                "_verify_code=0",
                "fi",
                'if [ "$_verify_code" != "0" ]; then '
                f'echo "[verify] FAIL: {name}"; '
                'rm -f "$_verify_out"; exit 1; fi',
                'if [ -n "$_verify_out" ] && _zero_test_check "$_verify_out";'
                " then",
                f'  echo "[verify] FAIL: {name} 테스트 0건 통과 — 실제 '
                '테스트가 실행되지 않았습니다. 테스트 경로·필터·태스크 '
                '설정을 확인하세요"',
                '  rm -f "$_verify_out"; exit 1',
                "fi",
                'rm -f "$_verify_out"',
                "",
            ]
        else:
            body += [f"{cmd} || {{ echo \"[verify] FAIL: {name}\"; exit 1; }}",
                     ""]
    body += ['echo "[verify] OK"', ""]
    return "\n".join(body)


def render_traceability(seed):
    return (
        "# 요구사항 추적 원장 — frontmatter가 원본, 이 파일은 생성/검증 대상\n"
        "# REQ ID → 설계 문서 → 코드 경로 → 테스트 경로\n"
        "# 행은 자동 등록되지 않는다. 새 항목마다 아래 예시 형식으로 직접 추가한다\n"
        "# (빠뜨리면 doctor/req_check가 불일치를 경고한다).\n"
        "requirements: []\n"
        "# 예시:\n# - id: SRS-001\n#   title: \"\"\n"
        "#   design: docs/adr/0001-example.md\n#   code: [src/example/]\n#   tests: [tests/example/]\n"
    )


def render_rule(title, bullets, paths=None):
    fm = "---\n"
    if paths:
        fm += "paths:\n" + "".join(f'  - "{_fm_text(p)}"\n' for p in paths)
    fm += "---\n\n"
    return fm + f"# {title}\n\n" + "".join(f"- {b}\n" for b in bullets)


def _fm_text(value):
    """frontmatter 한 줄 값으로 안전하게: 개행·제어문자를 공백으로 접는다.

    role/purpose에 개행과 'tools: Bash'를 넣어 권한 필드를 위조하는
    frontmatter 주입을 막는다.
    """
    return " ".join(str(value or "").split())


def render_agent(agent, seed, warnings):
    role = _fm_text(agent.get("role", ""))
    model = agent_model(agent, seed, warnings)
    return (f"---\nname: {agent['name']}\n"
            f"description: Use when {role} 작업이 필요할 때. {role}을(를) 독립적으로 수행하고 근거와 함께 보고한다.\n"
            f"model: {model}\n---\n\n"
            f"# {agent['name']}\n\n역할: {role or 'TODO'}\n"
            f"모델: {model_description(agent, seed, model)}\n\n"
            "## 작업 방식\n"
            "1. 관련 파일과 계약/문서를 먼저 읽고 근거를 인용한다.\n"
            "2. 발견 사항은 심각도 순으로, 파일#심볼 단위로 보고한다.\n"
            "3. 확신 없는 판단은 '미확인'으로 표시하고 확인 방법을 제시한다.\n"
            "4. 수정은 하지 않는다. 제안만 하고 승인을 기다린다.\n")


LENS_GUIDE = {
    "correctness": "요구사항·엣지 케이스·오류 처리의 정확성",
    "security": "인증/인가, 시크릿 노출, 입력 검증, 의존성 취약점",
    "performance": "핫 패스 복잡도, N+1, 불필요한 I/O",
    "reliability": "실패 모드, 재시도/타임아웃, 부분 실패 시 일관성",
    "maintainability": "경계·명명·복잡도, 다음 변경의 비용",
    "testability": "테스트 커버리지와 단언의 강도 (약화 여부 포함)",
    "accessibility": "접근성 기준 충족 여부",
    "contract": "API/이벤트 계약 호환성과 소비자 영향",
}


def render_reviewer(seed, warnings=None):
    lenses = seed.get("verification", {}).get("review_lenses") or []
    if lenses:
        lens_lines = "\n".join(
            f"- {lens}: {LENS_GUIDE.get(lens, '이 관점에서 변경을 점검한다')}" for lens in lenses)
        lens_section = f"\n## 리뷰 렌즈 (seed verification.review_lenses)\n{lens_lines}\n"
    else:
        lens_section = "\n## 리뷰 렌즈\n- correctness: 요구사항 충족과 회귀 위험 (기본 렌즈)\n"
    if tdd_mode(seed) == "recommended":
        tdd_section = ("\n## TDD 점검 (권고)\n"
                       "- 테스트가 구현보다 먼저 작성됐는지, 실패 확인 기록이 있는지 확인한다.\n"
                       "- 증거가 없으면 경고로 보고하되, 판정 자체는 다른 기준을 따른다.\n")
    elif tdd_mode(seed) == "required":
        tdd_section = ("\n## TDD 점검 (필수)\n"
                       "- 테스트 선행 증거(테스트 파일 변경이 구현과 함께/먼저 있고 "
                       "실패→통과 기록이 있음)를 확인한다.\n"
                       "- 증거가 없으면 FAIL로 판정한다. 사후 기계 검증의 한계상 "
                       "커밋 순서와 기록을 근거로 판단하고, 근거가 없으면 미확인으로 "
                       "표시하지 말고 FAIL 사유로 적는다.\n")
    else:
        tdd_section = ""
    if verify_enabled(seed):
        verify_line = "2. ./verify.sh를 직접 실행해 통과 여부를 재확인한다. 구현자의 주장만 믿지 않는다."
    else:
        test_cmd = seed.get("stack", {}).get("test_cmd", "테스트 명령")
        verify_line = (f"2. verify.sh가 없는 프로젝트다. `{test_cmd}`를 직접 실행해 통과 여부를 "
                       "재확인한다. 구현자의 주장만 믿지 않는다.")
    _impl = normalize_implementation(seed)
    if _impl["cross_review_confirmed"] and _impl["cross_review"] == "codex":
        cross_section = (
            "\n## 교차 리뷰 (Codex, 읽기 전용)\n"
            "- " + CROSS_REVIEW_PROCEDURE + "\n"
            "- reviewer 판정과 교차 리뷰 지적이 갈리면 근거를 대조해 "
            "보고하고, 임의로 한쪽을 버리지 않는다.\n\n")
    elif not _impl["cross_review_confirmed"]:
        cross_section = (
            "\n## 교차 리뷰 (미확정)\n"
            "- " + CROSS_REVIEW_ASK_NOTICE + "\n\n")
    else:
        cross_section = ""
    reviewer_agent = {"name": "reviewer", "verification": True}
    model = agent_model(reviewer_agent, seed, warnings or [])
    return f"""---
name: reviewer
description: Use when 구현 결과를 완료로 선언하기 전, 독립 검증 판정이 필요할 때. verify 통과 주장, 요구사항 충족, 회귀 위험을 근거와 함께 판정한다.
model: {model}
---

# reviewer

역할: 검증 리뷰어 (구현자와 분리된 독립 확인)
모델: {model_description(reviewer_agent, seed, model)}

## 작업 방식
1. 요구사항(REQ/작업 원장)과 변경 파일 목록을 먼저 읽는다.
{verify_line}
3. 요구사항별 충족 여부를 파일#심볼 단위 근거와 함께 판정한다.
4. 아래 리뷰 렌즈별로 회귀 위험, 테스트 약화, 범위 밖 변경을 심각도 순으로 보고한다.
5. 수정은 하지 않는다. 판정(통과/보완 필요)과 근거만 보고한다.
{lens_section}{tdd_section}
## 리워드 해킹 점검 (필수)
- 아래 명령의 `$SKILL_DIR`가 정의돼 있지 않으면 설치 경로 후보(`.claude/skills/harness-interview`, `.agents/skills/harness-interview`, `.opencode/skills/harness-interview`, `$HOME/.claude/skills/harness-interview`, `$HOME/.agents/skills/harness-interview`) 중 `scripts/reward_hack_check.py`가 있는 곳을 찾아 `SKILL_DIR`로 정한다. 찾지 못하면 미확인으로 분리한다.
- 구현 세션의 주장·기록을 믿지 않는다. 수용 기준 원문과 변경 diff를 직접 대조하는 독립 검증으로 판정한다.
- `python3 "$SKILL_DIR/scripts/reward_hack_check.py" --project-dir . --base <작업 시작 SHA 또는 PR base>`를 실행해 테스트 삭제·skip·assert 약화와 통과 기준 파일(verify.sh·seed·policy·훅) 변경(P1), 수용 기준 예시 값 하드코딩·예외 삼키기·TODO/stub 경고(P2)를 확인한다. 작업 시작 SHA는 구현 착수 전에 기록해 둔 값을 쓰고, base를 모르면 기본 실행 결과만으로 통과로 판정하지 말고 미확인으로 분리한다(기본 실행은 분기점을 못 찾으면 최근 커밋 개별 검사로 폴백하며 경고를 낸다). P1이 있으면 FAIL로 판정한다. 사람이 승인한 테스트 변경만 `--allow-test-change`로 낮출 수 있으며 승인 기록이 있어야 한다.
- 기계 검사가 못 잡는 부분(교묘한 테스트 무력화, 수용 기준 오해, 하드코딩이 아닌 척하는 분기)은 diff를 직접 읽어 확인한다. 확인 못 한 항목은 미확인으로 분리한다.
- `python3 "$SKILL_DIR/scripts/impact_check.py" --project-dir .`를 실행해 변경 파일이 REQ code_paths 기준으로 어떤 REQ·의존 REQ·RFP 요구사항·연결 테스트에 닿는지 영향 목록을 확인한다. 목록에 오른 REQ의 수용 기준과 연결 테스트가 깨지지 않았는지 직접 검증한다. 영향 목록은 자동 수정을 하지 않으며, code_paths가 비었거나 공유 라이브러리 등 간접 의존이면 잡히지 않으므로 목록이 비었다고 영향이 없다고 판정하지 않는다.

{cross_section}## 완료 기준
- 검증 명령 실행 결과가 첨부돼 있다.
- 요구사항별 판정과 미확인 항목이 분리돼 있다.
- 판정은 PASS/FAIL로 명시한다.
"""


def render_skill(name, purpose):
    return (f"---\nname: {name}\n"
            f"description: Use when {_fm_text(purpose)}가 필요할 때. {_fm_text(purpose)} 절차와 완료 기준을 제공한다.\n"
            f"---\n\n"
            f"# {name}\n\n목적: {purpose}\n\n"
            "## 절차\n"
            "1. 입력(대상 파일/요구사항)과 완료 기준을 먼저 확정한다.\n"
            "2. 근거를 수집한다. 코드가 답할 수 있는 것은 묻지 않는다.\n"
            "3. 결과를 체크리스트 형태로 보고하고, 미확인 항목을 분리한다.\n"
            "4. 후속 조치가 필요하면 승인 게이트를 거친다.\n\n"
            "## 완료 기준\n"
            "- 모든 항목에 근거(파일/명령 출력)가 붙어 있다.\n"
            "- 미확인 항목이 숨겨지지 않고 명시돼 있다.\n")


def render_adr_readme(seed):
    return ("# ADR (Architecture Decision Records)\n\n"
            "설계 결정은 번호순 파일로 남긴다: `0001-제목.md`\n\n"
            "형식: 맥락 / 결정 / 근거 / 기각한 대안 / 결과\n")


def render_create_pr(seed):
    """scripts/create_pr.py 생성: 템플릿에 seed pr 결정을 내장한다."""
    pr = normalize_pr(seed)
    template_path = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                 "create_pr_template.py")
    with open(template_path, encoding="utf-8", newline="\n") as f:
        template = f.read()
    return (template
            .replace("__PLATFORM_PROVIDER__",
                     normalize_platform(seed)["provider"])
            .replace("__PR_AUTOMATION__", pr["automation"])
            .replace("__PR_CONFIG_JSON__",
                     json.dumps(pr, ensure_ascii=False, sort_keys=True)))


def plan(seed, warnings, mcp_entries=None):
    """생성 파일 계획 {상대경로: 내용}. targets에 따라 호스트별 생성물을 가른다.

    공통: verify.sh/CI/traceability/ADR/pm·pr 스크립트/인터뷰 상태, 그리고
    공통 훅 스크립트(.claude/hooks/protect_paths.py·stop_verify.sh — 다른
    호스트만인 프로젝트에도 이 위치에 생긴다). Claude 전용: CLAUDE.md/
    settings/rules/agents/.claude/skills/PreCompact/managed settings.
    Codex 전용: .codex/config.toml/.codex/hooks.json/.agents/skills.
    OpenCode 전용: opencode.json/.opencode/skills·agents·plugins.
    AGENTS.md는 Codex/OpenCode 중 하나라도 있으면 생성한다.
    """
    claude = has_claude(seed)
    codex = has_codex(seed)
    opencode = has_opencode(seed)
    if mcp_entries is None:
        mcp_entries = resolve_mcp_entries(
            seed.get("mcp", {}).get("allowlist") or [],
            mcp_registry_of(seed))
    skill_specs = [dict(s) for s in seed.get("skills") or [] if isinstance(s, dict)]
    for name in preset_names(seed):
        have = {s["name"] for s in skill_specs}
        for skill_name, purpose in PRESETS[name]["skills"]:
            if skill_name not in have:
                skill_specs.append({"name": skill_name, "purpose": purpose})
    files = {}
    if claude:
        files["CLAUDE.md"] = render_claude_md(seed, skill_specs)
        files[".claude/settings.json"] = settings_json(seed)
        files[".claude/hooks/precompact_handoff.py"] = render_precompact()
    if codex or opencode:
        files["AGENTS.md"] = render_agents_md(seed, skill_specs)
    if codex:
        files[".codex/config.toml"] = render_codex_config(seed, mcp_entries, warnings)
        files[".codex/hooks.json"] = render_codex_hooks(seed)
    if opencode:
        files["opencode.json"] = render_opencode_config(
            seed, mcp_entries, warnings)
        files[".opencode/plugins/harness.js"] = render_opencode_plugin(seed)
    # Windows autocrlf 클론에서도 셸 스크립트 LF 보장
    files[".gitattributes"] = (
        "# harness-interview 생성 — 생성물 줄바꿈 고정 (CRLF 클론에서"
        " 해시 드리프트 방지)\n"
        "*.sh text eol=lf\n"
        "verify.sh text eol=lf\n"
        "harness-seed.yaml text eol=lf\n"
        "CLAUDE.md text eol=lf\n"
        "AGENTS.md text eol=lf\n"
        ".mcp.json text eol=lf\n"
        ".claude/** text eol=lf\n"
        ".codex/** text eol=lf\n"
        ".agents/** text eol=lf\n"
        "opencode.json text eol=lf\n"
        ".opencode/** text eol=lf\n"
        ".harness/** text eol=lf\n")
    # 공통 훅 스크립트 (양쪽 호스트가 같은 파일을 쓴다)
    files[".claude/hooks/protect_paths.py"] = render_protect_paths(seed)
    if verify_enabled(seed):
        files[".claude/hooks/stop_verify.sh"] = render_stop_verify(seed)
        files["verify.sh"] = render_verify(seed, warnings)
        files["reports/.gitkeep"] = ""
    if ci_gate_enabled(seed):
        if normalize_platform(seed)["provider"] == "gitlab":
            files[".gitlab-ci.yml"] = render_gitlab_ci(seed, warnings)
        elif normalize_platform(seed)["provider"] == "github":
            files[".github/workflows/harness-verify.yml"] = render_ci_workflow(seed, warnings)
    if managed_enabled(seed):
        if claude:
            files[".harness/managed-settings.json"] = settings_json(seed)
            files[".harness/managed-settings.README.md"] = render_managed_readme(seed)
        else:
            warnings.append("team.managed_settings가 켜져 있지만 targets에 claude-code가 없어 "
                            "managed settings(Claude Code 전용 배포본)를 생성하지 않습니다.")
    if claude:
        files[".claude/rules/guardrails.md"] = render_rule(
            "가드레일 규칙", build_guardrails(seed))
        for name in preset_names(seed):
            fname, title, bullets = PRESETS[name]["rules"]
            files[f".claude/rules/{fname}"] = render_rule(title, bullets, PRESET_PATHS.get(name))
        for agent in seed.get("agents") or []:
            if isinstance(agent, dict) and agent.get("name"):
                files[f".claude/agents/{agent['name']}.md"] = render_agent(agent, seed, warnings)
        if reviewer_enabled(seed) and ".claude/agents/reviewer.md" not in files:
            files[".claude/agents/reviewer.md"] = render_reviewer(seed, warnings)
    if opencode:
        for agent in seed.get("agents") or []:
            if isinstance(agent, dict) and agent.get("name"):
                files[f".opencode/agents/{agent['name']}.md"] = \
                    render_opencode_agent(agent, seed, warnings)
        if reviewer_enabled(seed) and \
                ".opencode/agents/reviewer.md" not in files:
            files[".opencode/agents/reviewer.md"] = \
                render_opencode_reviewer(seed, warnings)
    if seed.get("traceability", {}).get("enabled"):
        files[seed["traceability"].get("ledger", "traceability.yaml")] = render_traceability(seed)
        adr = seed["traceability"].get("adr_dir", "docs/adr")
        files[f"{adr}/README.md"] = render_adr_readme(seed)
    for skill in skill_specs:
        content = render_skill(skill["name"], skill.get("purpose", ""))
        if claude:
            files[f".claude/skills/{skill['name']}/SKILL.md"] = content
        if codex:
            files[f".agents/skills/{skill['name']}/SKILL.md"] = content
        if opencode:
            files[f".opencode/skills/{skill['name']}/SKILL.md"] = content
    # MSA 서비스별 override 렌더
    topo = seed.get("topology", {})
    if topo.get("kind") == "multi-repo-msa" and topo.get("inherit_common", True):
        for svc in topo.get("services") or []:
            if not isinstance(svc, dict) or not svc.get("name"):
                continue
            base = svc.get("path", f"services/{svc['name']}")
            if claude:
                files[f"{base}/CLAUDE.md"] = (
                    f"# {svc['name']}\n\n"
                    f"- 소유: {svc.get('owner', 'TODO')}\n"
                    "- 상위 공통 정책(harness-seed.yaml, 루트 CLAUDE.md, .claude/rules/)을 상속한다.\n"
                    "- 이 파일에는 서비스 전용 override만 적는다.\n"
                    f"- 계약 변경 시 {topo.get('contract_dir') or 'contracts'}/ 승인 게이트를 따른다: "
                    "파괴적 변경은 제공자+영향받는 소비자 전원, 호환 변경은 제공자+소비자 1.\n")
                files[f"{base}/.claude/settings.json"] = json.dumps(
                    {"permissions": {"deny": []}}, ensure_ascii=False, indent=2) + "\n"
            if codex or opencode:
                files[f"{base}/AGENTS.md"] = (
                    f"# {svc['name']}\n\n"
                    f"- 소유: {svc.get('owner', 'TODO')}\n"
                    "- 상위 공통 정책(harness-seed.yaml, 루트 AGENTS.md)을 상속한다.\n"
                    "- 이 파일에는 서비스 전용 override만 적는다.\n"
                    f"- 계약 변경 시 {topo.get('contract_dir') or 'contracts'}/ 승인 게이트를 따른다: "
                    "파괴적 변경은 제공자+영향받는 소비자 전원, 호환 변경은 제공자+소비자 1.\n")
    clarity = (seed.get("interview") or {}).get("clarity", {})
    state = ["# 인터뷰 상태 — 재개/재인터뷰 시 이 파일과 harness-seed.yaml을 읽는다",
             f"mode: {normalize_interview_mode(seed)}",
             f"preset: {normalize_interview_preset(seed)}",
             f"stage: {normalize_stage(seed)}",
             f"ux_depth: {normalize_ux_depth(seed)}",
             f"ux_design_skill: {normalize_ux_design_skill(seed)['mode']}",
             "ux_design_skill_name: "
             f"{normalize_ux_design_skill(seed)['name']}",
             "frontend_design_skill: "
             f"{normalize_frontend_design_skill(seed)['mode']}",
             "frontend_design_skill_name: "
             f"{normalize_frontend_design_skill(seed)['name']}",
             f"code_map_tool: {normalize_code_map_tool(seed)['mode']}",
             "code_map_tool_name: "
             f"{normalize_code_map_tool(seed)['name']}",
             f"product_kind: {normalize_product_kind(seed)['kind']}",
             "product_kind_detail: "
             f"{normalize_product_kind(seed)['detail']}",
             f"targets: [{', '.join(targets_of(seed))}]",
             f"platform_provider: {normalize_platform(seed)['provider']}",
             f"ambiguity: {(seed.get('interview') or {}).get('ambiguity', 'null')}",
             "clarity:"]
    if isinstance(clarity, dict):
        state += [f"  {k}: {v}" for k, v in clarity.items()]
    oq = (seed.get("interview") or {}).get("open_questions", [])
    if oq:
        state.append("open_questions:")
        for q in oq:
            if isinstance(q, dict):
                state.append(f"  - dimension: {q.get('dimension')}")
                state.append(f"    question: {q.get('question')}")
            else:
                state.append(f"  - {q}")
    else:
        state.append("open_questions: []")
    files[".harness/interview-state.yaml"] = "\n".join(state) + "\n"
    if normalize_pr(seed)["automation"] != "none":
        files["scripts/create_pr.py"] = render_create_pr(seed)
    pm = normalize_pm(seed)
    pm["provider"] = normalize_platform(seed)["provider"]
    if pm["mode"] != "none":
        files["scripts/pm_report.py"] = render_pm_script(
            "pm_report_template.py", pm)
        if pm["nag_on_start"] != "off":
            files["scripts/nag_on_start.py"] = render_pm_script(
                "nag_on_start_template.py", pm)
    if pm["mode"] == "full":
        files["scripts/sync_issues.py"] = render_pm_script(
            "sync_issues_template.py", pm)
    imp_path = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                            "improvements.py")
    if os.path.exists(imp_path):
        files["scripts/improvements.py"] = Path(imp_path).read_text(
            encoding="utf-8")
    if any(n in ("private-aks", "vm-onprem") for n in preset_names(seed)):
        checker = os.path.join(os.path.dirname(os.path.abspath(__file__)), "check_k8s_policy.py")
        if os.path.exists(checker):
            files["scripts/check_k8s_policy.py"] = Path(checker).read_text(encoding="utf-8")
        # check_k8s_policy.py가 import하는 _pyversion.py도 함께 복사한다.
        # 빠지면 렌더된 프로젝트에서 verify.sh k8s 단계가
        # ModuleNotFoundError로 항상 실패한다.
        pyversion = os.path.join(os.path.dirname(os.path.abspath(__file__)), "_pyversion.py")
        if os.path.exists(pyversion):
            files["scripts/_pyversion.py"] = Path(pyversion).read_text(encoding="utf-8")
    return files

# ---------------------------------------------------------------- 경로 포함 검사

def check_rel_path(rel, label, project_dir):
    """출력 상대경로가 프로젝트 안인지 검사. 문제면 한국어 오류 문자열, 아니면 None."""
    if not isinstance(rel, str) or not rel.strip():
        return f"경로 오류: {label}이(가) 비어 있습니다."
    if "\x00" in rel:
        return f"경로 오류: {label}에 NUL 문자가 있습니다: {rel!r}"
    if os.path.isabs(rel) or re.match(r"^[A-Za-z]:[\\/]", rel) or rel.startswith("~"):
        return (f"경로 탈출 거부: {label}={rel!r} — 절대경로/홈 경로는 쓸 수 없습니다. "
                "프로젝트 안 상대경로로 적으세요.")
    norm = os.path.normpath(rel)
    if norm in (".", "..") or norm.startswith(".." + os.sep):
        return (f"경로 탈출 거부: {label}={rel!r} — 프로젝트 밖을 가리킵니다. "
                "프로젝트 안 상대경로로 적으세요.")
    # 심볼릭 링크를 통한 탈출: 실경로(realpath) 프로젝트 포함 검사
    return check_write_path(project_dir, norm, label)


def check_output_paths(seed, files, project_dir):
    """seed 유래 모든 출력 경로 검사 (생성 파일 + contract_dir 등 참조 경로)."""
    errors = []
    candidates = [(rel, "생성 파일 경로") for rel in files]
    candidates += [(rel + ".new", ".new 제안 경로") for rel in files]
    # 병합·기록·백업 쓰기 경로도 같은 실경로 검사를 받는다
    candidates += [(".gitignore", ".gitignore 병합 경로"),
                   (".harness/policy.json", "policy.json 경로"),
                   (".harness/manifest.yaml", "manifest.yaml 경로"),
                   (".harness/rejected.yaml", "rejected.yaml 경로"),
                   (".harness-backup", "백업 디렉터리 경로")]
    if has_claude(seed) and (seed.get("mcp") or {}).get("allowlist"):
        candidates.append((".mcp.json", ".mcp.json 병합 경로"))
    topo = seed.get("topology", {})
    if topo.get("contract_dir"):
        candidates.append((topo["contract_dir"], "topology.contract_dir"))
    for svc in topo.get("services") or []:
        if isinstance(svc, dict) and svc.get("path"):
            candidates.append((svc["path"], f"topology.services[{svc.get('name')}].path"))
    pm = normalize_pm(seed)
    if pm["mode"] != "none":
        candidates.append((pm["report_path"], "pm.report_path"))
    trace = seed.get("traceability", {})
    if trace.get("ledger"):
        candidates.append((trace["ledger"], "traceability.ledger"))
    if trace.get("adr_dir"):
        candidates.append((trace["adr_dir"], "traceability.adr_dir"))
    for rel, label in candidates:
        problem = check_rel_path(rel, label, project_dir)
        if problem and problem not in errors:
            errors.append(problem)
    # 이름 형식은 validate_seed_structure가 검사하지만, 프리셋 내부 이름까지 포함해 재확인
    for rel in files:
        match = re.match(r"^\.(?:claude/(?:agents/([^/]+)\.md|skills/([^/]+)/SKILL\.md)"
                         r"|agents/skills/([^/]+)/SKILL\.md"
                         r"|opencode/(?:agents/([^/]+)\.md|skills/([^/]+)/SKILL\.md))$", rel)
        if match:
            name = next(g for g in match.groups() if g)
            if not NAME_RE.match(name):
                errors.append(f"이름 형식 오류: {name!r} (^[a-z0-9][a-z0-9-]*$ 필요)")
    return errors


def ensure_write_inside(project_dir, dest, label):
    """쓰기 직전 실경로 검사. 프로젝트 밖이면 ValueError(한국어)."""
    problem = check_write_path(project_dir, dest, label)
    if problem:
        raise ValueError(problem)


# ---------------------------------------------------------------- .new 거부 기록

def rejected_path(project_dir):
    return os.path.join(project_dir, ".harness", "rejected.yaml")


def load_rejected(project_dir):
    """{상대경로: sha256} 반환. 파일 없으면 빈 dict, 깨졌으면 경고 후 빈 dict."""
    path = rejected_path(project_dir)
    if not os.path.exists(path):
        return {}
    try:
        data = load_yaml_file(path)
    except Exception as e:
        print(f"WARN: .harness/rejected.yaml 파싱 실패 — 거부 기록 없이 진행합니다. 파일을 확인하세요. ({e})")
        return {}
    out = {}
    entries = (data or {}).get("rejected") if isinstance(data, dict) else None
    for entry in entries or []:
        if isinstance(entry, dict) and entry.get("path") and entry.get("sha256"):
            out[str(entry["path"])] = str(entry["sha256"])
    return out


def save_rejected(project_dir, rejected):
    ensure_write_inside(project_dir, ".harness/rejected.yaml", "rejected.yaml 경로")
    path = rejected_path(project_dir)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    lines = ["# harness-interview .new 거부 기록 — 거부된 동일 제안은 재렌더 때 재생성하지 않는다.",
             "# 제안 내용이 바뀌면 다시 제안된다. 거부를 취소하려면 해당 항목을 지우세요.",
             "rejected:"]
    for rel in sorted(rejected):
        lines.append(f"  - path: {rel}")
        lines.append(f"    sha256: {rejected[rel]}")
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")


def sha256_text(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def sha256_file(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


# ---------------------------------------------------------------- 백업

class Backups:
    """이번 실행의 백업 디렉터리 하나를 공유하고, 최근 BACKUP_KEEP개만 유지한다."""

    def __init__(self, project_dir):
        self.project_dir = project_dir
        self.dir = None

    def backup(self, rel, source_path):
        if self.dir is None:
            stamp = time.strftime("%Y%m%d-%H%M%S")
            self.dir = os.path.join(self.project_dir, ".harness-backup", stamp)
        dest = os.path.join(self.dir, rel)
        ensure_write_inside(self.project_dir, dest, "백업 경로")
        os.makedirs(os.path.dirname(dest) or ".", exist_ok=True)
        shutil.copy2(source_path, dest)
        print(f"{'BACKUP':14s} {os.path.relpath(dest, self.project_dir)}")
        self.prune()

    def prune(self):
        # 백업 루트가 밖 symlink면 삭제(prune)도 하지 않는다
        if check_write_path(self.project_dir, ".harness-backup", "백업 경로"):
            return
        root = os.path.join(self.project_dir, ".harness-backup")
        if not os.path.isdir(root):
            return
        dirs = sorted(
            (d for d in os.listdir(root)
             if os.path.isdir(os.path.join(root, d))
             and re.match(r"^\d{8}-\d{6}(-\d+)?$", d)),
            reverse=True)
        for old in dirs[BACKUP_KEEP:]:
            shutil.rmtree(os.path.join(root, old), ignore_errors=True)
            print(f"{'PRUNE':14s} .harness-backup/{old} (최근 {BACKUP_KEEP}개만 유지)")


# ---------------------------------------------------------------- settings 병합

def _is_harness_hook_group(group):
    if not isinstance(group, dict):
        return False
    for hook in group.get("hooks") or []:
        if isinstance(hook, dict) and any(m in str(hook.get("command", ""))
                                          for m in HARNESS_HOOK_MARKERS):
            return True
    return False


def merge_settings(existing, generated, root_settings=True):
    """(병합 후보, 스칼라 충돌 목록) 반환.

    기존 allow/model/미지 키 보존, deny/ask/hooks union. 네트워크 항목
    (WebFetch/WebSearch와 Bash 전송 명령 규칙)은 생성 정책이 소유하므로
    기존 버킷에서 걷어내고 현재 정책 버킷에만 넣는다. 하네스 훅 그룹도
    현재 배선으로 교체한다
    (verify_script=false면 Stop 훅이 빠진다). sandbox/defaultMode 등
    스칼라 충돌은 후보에 생성값을 넣고 충돌 목록으로 알린다 — 호출자가
    .new 제안으로 돌린다.
    """
    merged = copy.deepcopy(existing)
    conflicts = []
    gen_perm = generated.get("permissions", {})
    perm = merged.get("permissions")
    if not isinstance(perm, dict):
        if perm is not None:
            conflicts.append("permissions가 맵이 아님")
        perm = {}
        merged["permissions"] = perm
    for bucket in ("allow", "ask", "deny"):
        current = perm.get(bucket)
        if current is not None and not isinstance(current, list):
            conflicts.append(f"permissions.{bucket}이(가) 목록이 아님")
            current = []
        current = list(current or [])
        if root_settings:
            current = [e for e in current
                       if e not in NETWORK_PERMISSION_ENTRIES]
        for entry in gen_perm.get(bucket) or []:
            if entry not in current:
                current.append(entry)
        if current or bucket in gen_perm:
            perm[bucket] = current
        elif bucket in perm:
            del perm[bucket]
    for key in ("defaultMode", "disableBypassPermissionsMode"):
        if key in gen_perm:
            if key in perm and perm[key] != gen_perm[key]:
                conflicts.append(f"permissions.{key}: 기존 {perm[key]!r} vs 생성 {gen_perm[key]!r}")
            perm[key] = gen_perm[key]
    if "sandbox" in generated:
        sandbox = merged.get("sandbox")
        if not isinstance(sandbox, dict):
            if sandbox is not None:
                conflicts.append("sandbox가 맵이 아님")
            sandbox = {}
            merged["sandbox"] = sandbox
        for key, value in generated["sandbox"].items():
            if key == "filesystem" and isinstance(value, dict):
                # filesystem 목록(denyRead 등)은 union 병합한다.
                # 기존 사용자 항목을 보존하고 생성 항목을 더한다.
                fs = sandbox.get("filesystem")
                if not isinstance(fs, dict):
                    if fs is not None:
                        conflicts.append("sandbox.filesystem이 맵이 아님")
                    fs = {}
                    sandbox["filesystem"] = fs
                for fs_key, fs_value in value.items():
                    if isinstance(fs_value, list):
                        current = fs.get(fs_key)
                        if current is not None and not isinstance(
                                current, list):
                            conflicts.append(
                                f"sandbox.filesystem.{fs_key}이(가) "
                                "목록이 아님")
                            current = []
                        merged_list = list(current or [])
                        for entry in fs_value:
                            if entry not in merged_list:
                                merged_list.append(entry)
                        fs[fs_key] = merged_list
                    else:
                        if fs_key in fs and fs[fs_key] != fs_value:
                            conflicts.append(
                                f"sandbox.filesystem.{fs_key}: 기존 "
                                f"{fs[fs_key]!r} vs 생성 {fs_value!r}")
                        fs[fs_key] = fs_value
                continue
            if key in sandbox and sandbox[key] != value:
                conflicts.append(f"sandbox.{key}: 기존 {sandbox[key]!r} vs 생성 {value!r}")
            sandbox[key] = value
    if "hooks" in generated or root_settings:
        merged_hooks = _merge_hook_groups(
            merged.get("hooks"), generated.get("hooks", {}), conflicts,
            replace_harness=root_settings)
        if merged_hooks:
            merged["hooks"] = merged_hooks
        else:
            merged.pop("hooks", None)
    return merged, conflicts


def _merge_hook_groups(existing_hooks, generated_hooks, conflicts,
                       replace_harness=True):
    """훅 그룹 deep merge: 사용자 훅 보존, 하네스 훅은 현재 배선으로 교체.

    Claude settings.json과 Codex .codex/hooks.json이 같은 규칙을 쓴다.
    구조가 깨진 경우(hooks가 맵이 아니거나 이벤트가 목록이 아님)는
    conflicts에 기록하고 호출자가 .new 제안으로 돌린다.
    """
    hooks = copy.deepcopy(existing_hooks) if isinstance(existing_hooks, dict) else {}
    if existing_hooks is not None and not isinstance(existing_hooks, dict):
        conflicts.append("hooks가 맵이 아님")
    for event in list(hooks):
        groups = hooks[event]
        if not isinstance(groups, list):
            conflicts.append(f"hooks.{event}이(가) 목록이 아님")
            continue
        if replace_harness:
            groups = [g for g in groups if not _is_harness_hook_group(g)]
        if groups:
            hooks[event] = groups
        else:
            del hooks[event]
    for event, groups in (generated_hooks or {}).items():
        current = hooks.setdefault(event, [])
        for group in groups:
            if group not in current:
                current.append(copy.deepcopy(group))
    return hooks


def merge_codex_hooks(existing, generated):
    """(병합 후보, 구조 충돌 목록) 반환. 사용자 훅은 보존한다."""
    conflicts = []
    if not isinstance(existing, dict):
        return None, ["최상위가 객체가 아님"]
    merged = copy.deepcopy(existing)
    merged["hooks"] = _merge_hook_groups(
        existing.get("hooks"), generated.get("hooks", {}), conflicts,
        replace_harness=True)
    return merged, conflicts


# ---------------------------------------------------------------- .gitignore / .mcp.json 병합

def merge_gitignore(project_dir, dry_run):
    ensure_write_inside(project_dir, ".gitignore", ".gitignore 병합 경로")
    dest = os.path.join(project_dir, ".gitignore")
    existing = ""
    if os.path.exists(dest):
        existing = Path(dest).read_text(encoding="utf-8", errors="ignore")
    present = {line.strip() for line in existing.splitlines()}
    missing = [e for e in GITIGNORE_ENTRIES if e not in present]
    if not missing:
        print(f"{'KEEP (동일)':14s} .gitignore")
        return
    action = "MERGE" if existing else "NEW"
    print(f"{action:14s} .gitignore (추가: {', '.join(missing)})")
    if dry_run:
        return
    addition = ""
    if existing and not existing.endswith("\n"):
        addition += "\n"
    if "# harness-interview" not in existing:
        addition += "\n# harness-interview\n" if existing else "# harness-interview\n"
    addition += "\n".join(missing) + "\n"
    with open(dest, "a", encoding="utf-8", newline="\n") as f:
        f.write(addition)


# 정확한 버전만 핀으로 센다. 범위(^1·~1.2·>=1·1.x)·이동 태그
# (latest·next·beta)·부분 버전(1·1.2)은 실행 시점에 다른 코드가
# 내려받아질 수 있어 핀이 아니다.
_EXACT_NPM_VERSION = re.compile(
    r"^v?\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?(?:\+[0-9A-Za-z.-]+)?$")
_EXACT_PY_VERSION = re.compile(
    r"^(?:\d+!)?\d+(?:\.\d+)*"
    r"(?:[-.]?(?:a|b|c|rc|alpha|beta|pre|preview|post|dev)\d*)?"
    r"(?:\+[0-9A-Za-z.]+)?$", re.IGNORECASE)
_FULL_SHA = r"[0-9a-fA-F]{40}"


def _npm_spec_pinned(spec):
    """npm 패키지 스펙이 정확한 버전/커밋으로 고정됐는지."""
    spec = str(spec or "").strip()
    if not spec:
        return False
    if spec.startswith(("./", "../", "/", "file:", "link:", "workspace:")):
        return True  # 로컬 경로는 내려받는 코드가 없다
    if "://" in spec or spec.startswith(
            ("git+", "github:", "gitlab:", "bitbucket:")):
        # git/타르볼 URL은 커밋 SHA 조각이 있을 때만 고정으로 본다
        return bool(re.search(r"[@#]" + _FULL_SHA + r"(?:#|$)", spec))
    if "@npm:" in spec:  # 별칭 name@npm:other@1.2.3
        spec = spec.split("@npm:", 1)[1]
    name_part = spec[1:] if spec.startswith("@") else spec
    if "@" not in name_part:
        return False
    return bool(_EXACT_NPM_VERSION.match(name_part.rsplit("@", 1)[1]))


def _py_spec_pinned(spec):
    """PyPI 패키지 스펙(uvx/pipx)이 정확한 버전으로 고정됐는지."""
    spec = str(spec or "").strip()
    if not spec:
        return False
    if "#sha256=" in spec:
        return True  # 해시로 고정된 직접 URL
    if spec.startswith(("./", "../", "/", "file:")):
        return True
    if "://" in spec or spec.startswith(("git+", "hg+", "svn+", "bzr+")):
        return bool(re.search(r"[@#]" + _FULL_SHA + r"(?:#|$)", spec))
    # name[extras]==1.2.3 (===도 정확한 문자열 일치라 핀)
    m = re.match(r"^[A-Za-z0-9_.-]+(?:\[[^\]]*\])?\s*(?:===|==)\s*"
                 r"([^;\s]+)(?:;.*)?$", spec)
    if m:
        return bool(_EXACT_PY_VERSION.match(m.group(1)))
    # uvx의 name@1.2.3 축약 (@latest·@1은 정확한 버전이 아니라 탈락)
    m = re.match(r"^[A-Za-z0-9_.-]+(?:\[[^\]]*\])?@([^;\s]+)$", spec)
    if m:
        return bool(_EXACT_PY_VERSION.match(m.group(1)))
    return False


def _docker_image_pinned(image):
    """docker 이미지가 다이제스트나 정확한 버전 태그로 고정됐는지."""
    image = str(image or "").strip()
    if "@sha256:" in image:
        return bool(re.fullmatch(r".*@sha256:[0-9a-fA-F]{64}", image))
    if "@" in image:
        return False
    last = image.rsplit("/", 1)[-1]  # 레지스트리 포트(:5000)는 태그 아님
    if ":" not in last:
        return False  # 태그 없음 = latest 암묵
    tag = last.rsplit(":", 1)[1]
    return bool(re.fullmatch(
        r"v?\d+(?:\.\d+){2,}(?:[-_][0-9A-Za-z.-]+)?", tag))


def _scan_mcp_args(args, value_flags):
    """args를 (위치 인자, {플래그: [값]})로 나눈다.

    --flag=value·--flag value·짧은 플래그 묶음(-it, -eTOKEN=x)을 처리한다.
    모르는 플래그는 값 없는 것으로 본다 — 그 값이 위치 인자로 새면 대개
    무핀 판정이라 WARN 쪽으로 기운다 (FAIL이 아니라 기록 수준이라 안전).
    """
    if isinstance(args, str):
        args = [args]
    args = [a for a in (args or []) if isinstance(a, str)]
    positionals, flag_values = [], {}
    i, rest = 0, False
    while i < len(args):
        arg = args[i]
        if rest:
            positionals.append(arg)
        elif arg == "--":
            rest = True
        elif arg.startswith("-") and arg != "-":
            name, eq, value = arg.partition("=")
            if eq:
                flag_values.setdefault(name, []).append(value)
            elif name in value_flags and i + 1 < len(args):
                flag_values.setdefault(name, []).append(args[i + 1])
                i += 1
            elif re.fullmatch(r"-[A-Za-z]+", arg) and len(arg) > 2:
                # 짧은 플래그 묶음: 값 플래그 뒤에 붙은 나머지가 값,
                # 맨 끝이면 다음 인자가 값이다.
                for idx, ch in enumerate(arg[1:], start=1):
                    if "-" + ch in value_flags:
                        if idx < len(arg) - 1:
                            flag_values.setdefault(
                                "-" + ch, []).append(arg[idx + 1:])
                        elif i + 1 < len(args):
                            flag_values.setdefault(
                                "-" + ch, []).append(args[i + 1])
                            i += 1
                        break
                else:
                    flag_values.setdefault(arg, [])
            else:
                flag_values.setdefault(name, [])
        else:
            positionals.append(arg)
        i += 1
    return positionals, flag_values


_DOCKER_VALUE_FLAGS = {
    "-e", "--env", "--env-file", "-v", "--volume", "--mount", "--name",
    "--network", "--network-alias", "-p", "--publish", "--expose",
    "--platform", "--pull", "-w", "--workdir", "-u", "--user",
    "--entrypoint", "--add-host", "--dns", "--dns-option", "--dns-search",
    "-l", "--label", "--label-file", "--memory", "--memory-swap",
    "--cpus", "--cpu-shares", "--restart", "--hostname", "--ip",
    "--ip6", "--mac-address", "--device", "--cap-add", "--cap-drop",
    "--security-opt", "--link", "--log-driver", "--log-opt",
    "--storage-opt", "--sysctl", "--tmpfs", "--ulimit", "--userns",
    "--cgroupns", "--runtime", "--isolation", "--cidfile",
    "--detach-keys", "--group-add", "--health-cmd", "--health-interval",
    "--health-retries", "--health-start-period", "--health-timeout",
    "--stop-signal", "--stop-timeout", "--volume-driver", "--volumes-from",
    "--annotation", "--device-cgroup-rule", "--gpus", "--shm-size",
    "--pids-limit", "--blkio-weight", "--cpu-period", "--cpu-quota",
    "--cpuset-cpus", "--cpuset-mems", "--kernel-memory", "--oom-score-adj",
}


def _mcp_pinned(config):
    """MCP 서버 실행이 정확한 버전으로 고정됐는지.

    검사 대상: npx/bunx/pnpx·yarn/pnpm dlx·bun x(npm 스펙),
    uvx·uv tool run·pipx run(PyPI 스펙), docker/podman run(이미지),
    원격 URL 서버(버전 고정 불가라 항상 무핀). 로컬 실행 명령
    (node server.js 등)은 내려받는 코드가 없어 True(핀 개념 없음).
    무핀이어도 FAIL이 아니라 WARN+policy 기록 수준이다.
    """
    if not isinstance(config, dict):
        return True
    command = config.get("command")
    if not command:
        return not (config.get("url") or config.get("serverUrl"))
    base = str(command).replace("\\", "/").rsplit("/", 1)[-1].lower()
    for suffix in (".exe", ".cmd", ".bat", ".ps1"):
        if base.endswith(suffix):
            base = base[:-len(suffix)]
            break
    args = config.get("args") or []
    if isinstance(args, str):
        args = [args]
    elif not isinstance(args, (list, tuple)):
        args = []

    def npm_specs(rest):
        pos, flags = _scan_mcp_args(
            rest, {"-p", "--package", "--registry", "--cache", "--prefix",
                   "--node-options", "-c", "--call", "--shell",
                   "--script-shell"})
        specs = flags.get("-p", []) + flags.get("--package", [])
        if specs:
            return all(_npm_spec_pinned(s) for s in specs)
        return bool(pos) and _npm_spec_pinned(pos[0])

    if base in ("npx", "bunx", "pnpx"):
        return npm_specs(args)
    if base in ("yarn", "pnpm", "bun"):
        if args and args[0] in ("dlx", "x"):
            return npm_specs(args[1:])
        return True
    if base == "uvx" or (base == "uv" and list(args[:2]) == ["tool", "run"]):
        rest = args if base == "uvx" else args[2:]
        pos, flags = _scan_mcp_args(rest, {
            "--from", "--with", "--with-requirements", "--with-editable",
            "--python", "-p", "--python-platform", "--python-preference",
            "--index", "--index-url", "--extra-index-url",
            "--default-index", "--find-links", "--constraint",
            "--overrides", "--exclude-newer", "--refresh-package",
            "--package", "--index-strategy", "--keyring-provider",
            "--resolution", "--prerelease", "--config-file", "--cache-dir"})
        specs = flags.get("--from", []) + flags.get("--with", [])
        if not flags.get("--from"):
            if not pos:
                return False
            specs = specs + [pos[0]]
        return all(_py_spec_pinned(s) for s in specs)
    if base == "pipx":
        if not args or args[0] != "run":
            return True
        pos, flags = _scan_mcp_args(
            args[1:], {"--spec", "--python", "--index-url", "--pip-args"})
        specs = flags.get("--spec", [])
        if specs:
            return all(_py_spec_pinned(s) for s in specs)
        return bool(pos) and _py_spec_pinned(pos[0])
    if base in ("docker", "podman"):
        if not args or args[0] not in ("run", "create"):
            return True
        pos, _flags = _scan_mcp_args(args[1:], _DOCKER_VALUE_FLAGS)
        return bool(pos) and _docker_image_pinned(pos[0])
    if base == "deno":
        for arg in args:
            if isinstance(arg, str) and arg.startswith(("npm:", "jsr:")):
                return _npm_spec_pinned(arg.split(":", 1)[1])
            if isinstance(arg, str) and arg.startswith(
                    ("http://", "https://")):
                return False
        return True
    return True


def mcp_info_for(final_configs, registry=None):
    """policy용 MCP 정보 (핀 여부·registry) + 무핀 경고."""
    info = {"servers": [], "conflicts": [], "unpinned": [],
            "registry": registry}
    for name, final in final_configs.items():
        pinned = _mcp_pinned(final)
        info["servers"].append({"name": name, "pinned": pinned})
        if not pinned:
            info["unpinned"].append(name)
            print(f"WARN: MCP {name}에 버전 핀이 없습니다 — 실행 시점에 최신 코드가 "
                  "내려받아지거나 원격 배포가 바뀔 수 있는 공급망 위험입니다. "
                  "정확한 버전(npm @x.y.z, PyPI ==x.y.z)이나 이미지 다이제스트로 "
                  "고정하고, 원격 URL은 신뢰 경계를 확인하세요. 사내 미러가 있으면 "
                  "mcp.registry까지 고정하세요 (policy.json에 기록됨).")
    return info


def config_hash(value):
    """보존 설정 해시 (canonical JSON SHA-256). doctor 대조용."""
    return hashlib.sha256(json.dumps(
        value, ensure_ascii=False, sort_keys=True,
        separators=(",", ":")).encode("utf-8")).hexdigest()


def merge_mcp(project_dir, allowlist, dry_run, entries=None, registry=None):
    """기존 .mcp.json 보존 + allowlist additive 추가. policy용 정보 dict 반환.

    Claude Code 타깃일 때만 호출한다. Codex 전용 프로젝트는 .mcp.json을
    만들지 않고 .codex/config.toml의 [mcp_servers]로만 변환한다.
    """
    info = {"servers": [], "conflicts": [], "unpinned": [],
            "registry": registry, "preserved": [],
            "preserved_hashes": {}}
    if not allowlist:
        # allowlist가 비어도 기존 서버는 보존 기록 대상이다
        dest = os.path.join(project_dir, ".mcp.json")
        servers = {}
        if os.path.exists(dest):
            try:
                existing = json.loads(Path(dest).read_text(encoding="utf-8"))  # noqa
                found = existing.get("mcpServers") or {}
                if isinstance(found, dict):
                    servers = found
            except Exception:
                pass
        if servers:
            info["preserved"] = sorted(servers)
            info["preserved_hashes"] = {
                n: config_hash(servers[n]) for n in info["preserved"]}
            # 보존 서버도 핀 검사해 WARN+unpinned 기록 대상에 넣는다
            pinned_info = mcp_info_for(
                {n: servers[n] for n in info["preserved"]}, registry)
            info["servers"] = pinned_info["servers"]
            info["unpinned"] = pinned_info["unpinned"]
        return info
    if entries is None:
        entries = resolve_mcp_entries(allowlist, registry)
    ensure_write_inside(project_dir, ".mcp.json", ".mcp.json 병합 경로")
    dest = os.path.join(project_dir, ".mcp.json")
    existing = {}
    if os.path.exists(dest):
        try:
            existing = json.loads(Path(dest).read_text(encoding="utf-8"))  # noqa
            if not isinstance(existing, dict):
                raise ValueError("최상위가 객체가 아님")
        except Exception:
            print("WARN: 기존 .mcp.json 파싱 실패 — 건드리지 않습니다")
            return info
    servers = existing.setdefault("mcpServers", {})
    if not isinstance(servers, dict):
        print("WARN: 기존 .mcp.json의 mcpServers가 객체가 아닙니다 — 건드리지 않습니다")
        return info
    # allowlist 밖 기존 서버는 보존하되 policy에 기록한다. 렌더 이후
    # 몰래 추가된 서버는 기록이 없어 doctor가 FAIL로 잡는다.
    info["preserved"] = sorted(n for n in servers if n not in entries)
    info["preserved_hashes"] = {
        n: config_hash(servers[n]) for n in info["preserved"]}
    if info["preserved"]:
        print("WARN: seed mcp.allowlist에 없는 기존 MCP 서버를 보존합니다: "
              + ", ".join(info["preserved"])
              + " — 의도한 서버면 seed allowlist에 적어 두세요 "
              "(policy.json preserved에 기록됩니다).")
    added = []
    finals = {}
    for name, desired in entries.items():
        if name in servers:
            if servers[name] != desired:
                print(f"WARN: .mcp.json에 {name}이(가) 이미 다른 설정으로 있습니다 — 기존 설정을 유지합니다. "
                      f"기존: {json.dumps(servers[name], ensure_ascii=False)} / "
                      f"생성 후보: {json.dumps(desired, ensure_ascii=False)}")
                info["conflicts"].append(name)
            finals[name] = servers[name]
        else:
            servers[name] = copy.deepcopy(desired)
            added.append(name)
            finals[name] = desired
    # allowlist 서버만이 아니라 보존된 기존 서버도 핀 검사 대상이다
    checked = dict(finals)
    for name in info["preserved"]:
        checked[name] = servers[name]
    pinned_info = mcp_info_for(checked, registry)
    info["servers"] = pinned_info["servers"]
    info["unpinned"] = pinned_info["unpinned"]
    print(f"{'MERGE' if os.path.exists(dest) else 'NEW':14s} .mcp.json (추가: {added or '없음'})")
    if not dry_run and added:
        with open(dest, "w", encoding="utf-8", newline="\n") as f:
            json.dump(existing, f, ensure_ascii=False, indent=2)
            f.write("\n")
    return info

# ---------------------------------------------------------------- 파일 적용

def propose_new(rel, content, project_dir, dry_run, diff, rejected, backups):
    """충돌 파일의 .new 제안 처리. 상태 문자열 반환: pending/rejected/keep-new."""
    ensure_write_inside(project_dir, rel + ".new", ".new 제안 경로")
    digest = sha256_text(content)
    dest = os.path.join(project_dir, rel)
    new_dest = dest + ".new"
    if rejected.get(rel) == digest:
        print(f"{'REJECTED':14s} {rel} (거부된 동일 제안 — 재생성 안 함)")
        if os.path.exists(new_dest) and sha256_file(new_dest) == digest and not dry_run:
            os.remove(new_dest)
        return "rejected"
    if os.path.exists(new_dest) and Path(new_dest).read_text(encoding="utf-8", errors="ignore") == content:
        print(f"{'KEEP .new':14s} {rel}.new (미적용 제안 유지)")
        return "pending"
    print(f"{'PROPOSE .new':14s} {rel}")
    if diff and os.path.exists(dest):
        old = Path(dest).read_text(encoding="utf-8", errors="ignore").splitlines(keepends=True)
        print("".join(difflib.unified_diff(old, content.splitlines(keepends=True),
                                           fromfile=rel, tofile=rel + ".new")), end="")
    if not dry_run:
        if os.path.exists(dest):
            backups.backup(rel, dest)
        if os.path.exists(new_dest):
            # 수동 편집된 .new를 덮어쓰기 전에 백업한다
            backups.backup(rel + ".new", new_dest)
        os.makedirs(os.path.dirname(new_dest) or ".", exist_ok=True)
        with open(new_dest, "w", encoding="utf-8", newline="\n") as f:
            f.write(content)
    return "pending"


def load_manifest_hashes(project_dir):
    """이전 렌더 manifest의 파일 해시 (수정 안 된 생성물 판별용)."""
    path = os.path.join(project_dir, ".harness", "manifest.yaml")
    hashes, current = {}, None
    if not os.path.exists(path):
        return hashes
    for raw in Path(path).read_text(encoding="utf-8", errors="ignore").splitlines(True):
        line = raw.strip()
        if line.startswith("- path:"):
            current = line.split(":", 1)[1].strip()
        elif line.startswith("sha256:") and current:
            hashes[current] = line.split(":", 1)[1].strip()
            current = None
    return hashes


# seed 결정이 내장된 생성 스크립트: 결정 변경 시 직접 갱신 + 실행 권한 부여.
GENERATED_SCRIPTS = ("scripts/create_pr.py", "scripts/pm_report.py",
                     "scripts/sync_issues.py", "scripts/nag_on_start.py",
                     "scripts/improvements.py")


def apply_files(files, project_dir, dry_run, diff, rejected, backups,
                prev_hashes=None):
    """(pending 목록, 적용된 rel 목록) 반환."""
    pending, applied = [], []
    for rel, content in files.items():
        ensure_write_inside(project_dir, rel, "생성 파일 경로")
        dest = os.path.join(project_dir, rel)
        is_settings = rel.endswith("settings.json") and ".harness/" not in rel
        if is_settings and os.path.exists(dest):
            try:
                existing = json.loads(Path(dest).read_text(encoding="utf-8"))  # noqa
                if not isinstance(existing, dict):
                    raise ValueError("최상위가 객체가 아님")
            except Exception:
                print(f"WARN: 기존 {rel} 파싱 실패 — 덮어쓰지 않고 .new로 제안합니다")
                if propose_new(rel, content, project_dir, dry_run, diff, rejected, backups) == "pending":
                    pending.append(rel)
                continue
            generated = json.loads(content)
            merged, conflicts = merge_settings(
                existing, generated, root_settings=(rel == ".claude/settings.json"))
            merged_text = json.dumps(merged, ensure_ascii=False, indent=2) + "\n"
            if conflicts:
                print(f"WARN: {rel} 스칼라 충돌 — 병합 후보를 .new로 제안합니다: "
                      + "; ".join(conflicts))
                if propose_new(rel, merged_text, project_dir, dry_run, diff,
                               rejected, backups) == "pending":
                    pending.append(rel)
                continue
            if merged == existing:
                print(f"{'KEEP (병합 완료)':14s} {rel}")
                applied.append(rel)
                continue
            if rel in rejected:
                # 거부 기록이 있으면 병합 결과를 직접 쓰지 않고 .new로 제안한다
                if propose_new(rel, merged_text, project_dir, dry_run, diff,
                               rejected, backups) == "pending":
                    pending.append(rel)
                continue
            print(f"{'MERGE':14s} {rel} (기존 allow/model/미지 키 보존, deny/ask/hooks union)")
            if not dry_run:
                backups.backup(rel, dest)
                with open(dest, "w", encoding="utf-8", newline="\n") as f:
                    f.write(merged_text)
            applied.append(rel)
            continue
        if rel == ".codex/hooks.json" and os.path.exists(dest):
            # Codex 훅: deep merge로 사용자 훅 보존, 하네스 훅만 교체.
            # 파싱 실패/구조 충돌이면 덮어쓰지 않고 .new로 제안한다.
            try:
                existing = json.loads(Path(dest).read_text(encoding="utf-8"))  # noqa
                if not isinstance(existing, dict):
                    raise ValueError("최상위가 객체가 아님")
            except Exception:
                print(f"WARN: 기존 {rel} 파싱 실패 — 덮어쓰지 않고 .new로 제안합니다")
                if propose_new(rel, content, project_dir, dry_run, diff, rejected, backups) == "pending":
                    pending.append(rel)
                continue
            merged, conflicts = merge_codex_hooks(existing, json.loads(content))
            merged_text = json.dumps(merged, ensure_ascii=False, indent=2) + "\n"
            if conflicts:
                print(f"WARN: {rel} 구조 충돌 — 병합 후보를 .new로 제안합니다: "
                      + "; ".join(conflicts))
                if propose_new(rel, merged_text, project_dir, dry_run, diff,
                               rejected, backups) == "pending":
                    pending.append(rel)
                continue
            if merged == existing:
                print(f"{'KEEP (병합 완료)':14s} {rel}")
                applied.append(rel)
                continue
            if rel in rejected:
                if propose_new(rel, merged_text, project_dir, dry_run, diff,
                               rejected, backups) == "pending":
                    pending.append(rel)
                continue
            print(f"{'MERGE':14s} {rel} (사용자 훅 보존, 하네스 훅 배선 갱신)")
            if not dry_run:
                backups.backup(rel, dest)
                with open(dest, "w", encoding="utf-8", newline="\n") as f:
                    f.write(merged_text)
            applied.append(rel)
            continue
        if os.path.exists(dest):
            current = Path(dest).read_text(encoding="utf-8", errors="ignore")
            if rel in rejected and current != content:
                # 거부 기록이 있는 파일은 어떤 직접 갱신 경로로도 덮어쓰지 않는다.
                # 제안이 같으면 거부 유지, 달라졌으면 .new로 다시 제안한다.
                # (구버전 manifest에 사용자 파일 해시가 기록된 경우도 여기서 막힌다.)
                if propose_new(rel, content, project_dir, dry_run, diff, rejected, backups) == "pending":
                    pending.append(rel)
                continue
            if rel in GENERATED_SCRIPTS and current != content \
                    and f"harness-interview가 프로젝트 {rel}로 생성" in current:
                # 생성 스크립트는 결정 변경 시 정책과 일치하게 직접 갱신한다
                # (사용자가 쓴 파일이면 마커가 없어 아래 .new 제안으로 간다).
                print(f"{'UPDATE':14s} {rel} (생성 스크립트 결정/설정 갱신)")
                if not dry_run:
                    backups.backup(rel, dest)
                    with open(dest, "w", encoding="utf-8", newline="\n") as f:
                        f.write(content)
                    os.chmod(dest, 0o755)
                applied.append(rel)
                continue
            if (prev_hashes or {}).get(rel) == sha256_file(dest) \
                    and current != content:
                # 이전 렌더 생성물 그대로인 파일은 결정 변경 시 직접 갱신한다.
                # 사용자가 수정한 파일은 해시가 달라 아래 .new 제안으로 간다.
                print(f"{'UPDATE':14s} {rel} (이전 생성물 — 결정 변경 반영)")
                if not dry_run:
                    backups.backup(rel, dest)
                    with open(dest, "w", encoding="utf-8", newline="\n") as f:
                        f.write(content)
                    if rel.endswith(".sh") or rel in GENERATED_SCRIPTS:
                        os.chmod(dest, 0o755)
                applied.append(rel)
                continue
            if current == content:
                print(f"{'KEEP (동일)':14s} {rel}")
                applied.append(rel)
                if (rel.endswith(".sh") or rel in GENERATED_SCRIPTS) \
                        and not dry_run and not os.access(dest, os.X_OK):
                    os.chmod(dest, 0o755)
                continue
            if propose_new(rel, content, project_dir, dry_run, diff, rejected, backups) == "pending":
                pending.append(rel)
            # 거부된 제안은 applied가 아니다. 사용자 파일 해시를 manifest에
            # 기록하면 다음 렌더에서 "이전 생성물"로 오인해 직접 덮어쓴다.
            continue
        # 신규 파일. 거부된 동일 내용이면 만들지 않는다.
        if rejected.get(rel) == sha256_text(content):
            print(f"{'REJECTED':14s} {rel} (거부된 동일 제안 — 생성 안 함)")
            continue
        print(f"{'NEW':14s} {rel}")
        if not dry_run:
            os.makedirs(os.path.dirname(dest) or ".", exist_ok=True)
            with open(dest, "w", encoding="utf-8", newline="\n") as f:
                f.write(content)
            if rel.endswith(".sh") or rel in GENERATED_SCRIPTS:
                os.chmod(dest, 0o755)
        applied.append(rel)
    return pending, applied


# ---------------------------------------------------------------- --reject

def do_reject(project_dir, rel_arg):
    rel = rel_arg[:-4] if rel_arg.endswith(".new") else rel_arg
    problem = check_rel_path(rel, "--reject 경로", project_dir)
    if problem:
        print(f"ERROR: {problem}")
        return 1
    for target, label in ((rel + ".new", ".new 제안 경로"),
                          (".harness/rejected.yaml", "rejected.yaml 경로"),
                          (".harness/manifest.yaml", "manifest.yaml 경로")):
        problem = check_write_path(project_dir, target, label)
        if problem:
            print(f"ERROR: {problem}")
            return 1
    new_dest = os.path.join(project_dir, rel + ".new")
    if not os.path.exists(new_dest):
        print(f"ERROR: 거부할 제안 파일이 없습니다: {rel}.new — 먼저 렌더해 .new 제안을 만드세요.")
        return 1
    digest = sha256_file(new_dest)
    rejected = load_rejected(project_dir)
    rejected[rel] = digest
    save_rejected(project_dir, rejected)
    os.remove(new_dest)
    # manifest pending에서도 제거해 doctor가 FAIL 내지 않게 한다
    manifest_path = os.path.join(project_dir, ".harness", "manifest.yaml")
    if os.path.exists(manifest_path):
        lines = Path(manifest_path).read_text(encoding="utf-8").splitlines()
        kept = [l for l in lines if l.strip() != f"- {rel}.new"]
        if kept and kept[-1].strip() == "pending:":
            kept.pop()
        with open(manifest_path, "w", encoding="utf-8", newline="\n") as f:
            f.write("\n".join(kept) + "\n")
    print(f"거부 기록 완료: {rel} (제안 sha256 {digest[:12]}…) — .new를 지웠고, "
          "동일 제안은 재렌더 때 재생성하지 않습니다. 내용이 바뀌면 다시 제안됩니다.")
    return 0


# ---------------------------------------------------------------- main

SOFT_ERROR_PREFIXES = ("결정 기록 없음", "결정 근거 누락", "위험 수용 명시 필요")


def main(argv=None):
    ap = argparse.ArgumentParser(
        description="harness-seed → 프로젝트 하네스 렌더 (모호성 게이트·결정 기록 강제)")
    ap.add_argument("seed", nargs="?", help="harness-seed.yaml 경로 (--reject만 할 때는 생략 가능)")
    ap.add_argument("--project-dir", default=".", help="생성 대상 프로젝트 디렉터리 (기본: 현재 폴더)")
    ap.add_argument("--dry-run", action="store_true", help="만들 파일 목록만 출력 (게이트 검사는 그대로 수행)")
    ap.add_argument("--diff", action="store_true", help="충돌 파일의 unified diff 출력")
    ap.add_argument("--force", action="store_true",
                    help="모호성/결정 기록/위험 수용 게이트 미달이어도 강제 진행 "
                         "(타입·이름·경로 탈출 오류는 우회 불가)")
    ap.add_argument("--accept-preserved", action="store_true",
                    help="기존 settings/settings.local allow와 allowlist 밖 "
                         "MCP 보존을 명시 승인해 policy preserved에 기록 "
                         "(사용자 승인 없이 모델이 임의로 쓰지 말 것)")
    ap.add_argument("--reject", metavar="상대경로",
                    help="해당 파일의 현재 .new 제안을 거부로 기록하고 .new를 삭제한 뒤 종료")
    args = ap.parse_args(argv)

    if args.reject:
        return do_reject(args.project_dir, args.reject)
    if not args.seed:
        print("ERROR: seed 파일 경로가 필요합니다. 예: render_harness.py harness-seed.yaml --project-dir .")
        return 2

    try:
        seed = load_seed(args.seed)
    except SeedError as e:
        print(f"ERROR: {e}")
        return 1

    structure_errors, structure_warnings = validate_seed_structure(seed)
    hard_errors = [e for e in structure_errors if not e.startswith(SOFT_ERROR_PREFIXES)]
    soft_errors = [e for e in structure_errors if e.startswith(SOFT_ERROR_PREFIXES)]
    for w in structure_warnings:
        print("WARN:", w)
    if hard_errors:
        for e in hard_errors:
            print("ERROR:", e)
        print("seed 형식 오류 — 렌더를 거부합니다. validate_seed.py로 먼저 검사하세요.")
        return 1

    interview = seed.get("interview") or {}
    ambiguity, gate_errors, gate_warnings = evaluate(
        interview.get("clarity"), HARNESS_WEIGHTS, HARNESS_DIM_MIN,
        interview.get("open_questions"))
    for w in gate_warnings:
        print("WARN:", w)
    if ambiguity is not None:
        declared = interview.get("ambiguity")
        if isinstance(declared, (int, float)) and not isinstance(declared, bool) \
                and abs(declared - ambiguity) > 0.02:
            print(f"WARN: 선언 ambiguity({declared})와 재계산값({ambiguity:.2f}) 불일치 — 재계산값이 기준입니다")
        print(f"ambiguity = {ambiguity:.2f} (gate ≤ 0.20, 재계산)")
    blocking = soft_errors + gate_errors
    if blocking:
        for e in blocking:
            print("ERROR:", e)
        if not args.force:
            print("게이트 미달 — 렌더를 거부합니다. 인터뷰/결정 기록을 보완하세요. "
                  "(명시적 강제 진행: --force)")
            return 1
        print("WARN: --force로 게이트 미달 상태에서도 강제 진행합니다. 미결 사항을 seed에 남기세요.")

    warnings = []
    mcp_registry = mcp_registry_of(seed)
    mcp_entries = resolve_mcp_entries(
        seed.get("mcp", {}).get("allowlist") or [], mcp_registry)
    npx_servers = [name for name, cfg in mcp_entries.items()
                   if isinstance(cfg, dict) and cfg.get("command") == "npx"]
    if npx_servers and not mcp_registry:
        print("WARN: mcp.registry가 없어 npx MCP 서버("
              + ", ".join(sorted(npx_servers))
              + ")는 실행 시점에 패키지를 자동 설치합니다 (무결성 미검증). "
              "사내 미러가 있으면 seed mcp.registry에 https URL을 적어 "
              "--registry로 고정하세요. 버전 핀만으로는 공급망 무결성이 "
              "보장되지 않습니다.")
    try:
        import improvements as _imp
        seed["_improvements"] = _imp.load_improvements(args.project_dir)
    except Exception:
        seed["_improvements"] = []
    for _imp_item in seed["_improvements"]:
        if (_imp_item.get("status") in ("approved", "applied")
                and is_weakening_rule(_imp_item.get("rule"))):
            print(f"WARN: {_imp_item.get('id', 'IMP')} 규칙이 보안·게이트 "
                  "완화 방향이라 생성물에 주입하지 않았습니다. "
                  ".harness/improvements.yaml을 확인하세요.")
    files = plan(seed, warnings, mcp_entries)
    for w in warnings:
        print("WARN:", w)

    path_errors = check_output_paths(seed, files, args.project_dir)
    if path_errors:
        for e in path_errors:
            print("ERROR:", e)
        print("경로 검사 실패 — 아무 파일도 만들지 않고 렌더를 거부합니다.")
        return 1

    if not verify_enabled(seed):
        for stale in ("verify.sh", ".claude/hooks/stop_verify.sh"):
            if os.path.exists(os.path.join(args.project_dir, stale)):
                print(f"WARN: seed는 verify_script=false인데 기존 {stale}가 남아 있습니다. "
                      "자동 삭제하지 않으니 필요 없으면 직접 지우세요 (doctor가 불일치로 표시합니다).")
    provider = normalize_platform(seed)["provider"]
    expected_ci = ".gitlab-ci.yml" if provider == "gitlab" else \
        ".github/workflows/harness-verify.yml"
    for stale_ci in (".github/workflows/harness-verify.yml",
                     ".gitlab-ci.yml"):
        stale_path = os.path.join(args.project_dir, stale_ci)
        if os.path.exists(stale_path) and (
                not ci_gate_enabled(seed) or stale_ci != expected_ci) and \
                "harness-interview 생성" in Path(stale_path).read_text(
                    encoding="utf-8", errors="ignore"):
            print(f"WARN: seed platform={provider} ci_gate="
                  f"{ci_gate_enabled(seed)}인데 기존 {stale_ci}가 남아 "
                  "있습니다. 자동 삭제하지 않으니 필요 없으면 직접 "
                  "지우세요 (doctor가 불일치로 표시합니다).")

    if normalize_pr(seed)["automation"] == "none":
        stale_pr = os.path.join(args.project_dir, "scripts", "create_pr.py")
        if os.path.exists(stale_pr) and \
                "harness-interview가 프로젝트 scripts/create_pr.py로 생성" in \
                Path(stale_pr).read_text(encoding="utf-8", errors="ignore"):
            print("WARN: seed는 pr.automation=none인데 기존 scripts/create_pr.py가 남아 있습니다. "
                  "자동 삭제하지 않으니 필요 없으면 직접 지우세요 (doctor가 불일치로 표시합니다).")
    pm_norm = normalize_pm(seed)
    pm_mode = pm_norm["mode"]
    # v0.9.7 자동 열기 제거: 기존 dashboard_on_start.py/훅 배선 잔존 감지.
    # 스크립트는 자동 삭제하지 않는다. 하네스 훅 배선은 settings/hooks
    # 병합에서 걷어내 자동 열기를 멈추되, 병합 충돌(.new)이면 적용 전까지
    # 남아 있을 수 있어 함께 안내한다.
    _dash_script = os.path.join(args.project_dir, "scripts",
                                "dashboard_on_start.py")
    _dash_residual = []
    if os.path.exists(_dash_script):
        _dash_residual.append("scripts/dashboard_on_start.py")
    for _rel in (".claude/settings.json", ".codex/hooks.json"):
        _path = os.path.join(args.project_dir, _rel)
        if os.path.exists(_path) and "dashboard_on_start.py" in Path(_path).read_text(encoding="utf-8", errors="ignore"):
            _dash_residual.append(_rel + " SessionStart 배선")
    if _dash_residual:
        print("WARN: 대시보드 세션 시작 자동 열기 잔존 감지: "
              + ", ".join(_dash_residual)
              + " — v0.9.7부터 자동 최신화/열기를 하지 않습니다. "
                "scripts/dashboard_on_start.py는 자동 삭제하지 않으니 "
                "직접 지우세요. 하네스 훅 배선은 이번 재렌더 병합으로 "
                "제거됩니다(병합 충돌로 .new가 생기면 적용 전까지 남으니 "
                "직접 제거하세요). doctor도 잔존을 FAIL로 표시합니다.")
    for rel, needed in (("scripts/pm_report.py", pm_mode != "none"),
                        ("scripts/sync_issues.py", pm_mode == "full"),
                        ("scripts/nag_on_start.py",
                         pm_mode != "none"
                         and pm_norm["nag_on_start"] != "off"),
                        # execution_event 훅은 기본 생성 중단 — 잔존 감지 전용
                        (".claude/hooks/execution_event.py", False)):
        stale_pm = os.path.join(args.project_dir, rel)
        stale_body = ""
        if os.path.exists(stale_pm):
            stale_body = Path(stale_pm).read_text(encoding="utf-8", errors="ignore")
        if not needed and stale_body and \
                (f"harness-interview가 프로젝트 {rel}로 생성" in stale_body
                 or f"harness-interview가 {rel}로 생성" in stale_body):
            if rel == ".claude/hooks/execution_event.py":
                print(f"WARN: 기존 {rel}가 남아 있습니다 — 이제 기본 "
                      "생성하지 않는 선택 연동 훅입니다. 자동 삭제하지 "
                      "않고 수동 배선도 보존하니, 쓰지 않으면 직접 "
                      "지우세요 (doctor는 잔존을 WARN으로만 표시합니다).")
            else:
                print(f"WARN: seed는 pm.mode={pm_mode}인데 기존 {rel}가 남아 있습니다. "
                      "자동 삭제하지 않으니 필요 없으면 직접 지우세요 (doctor가 불일치로 표시합니다).")
    # targets를 바꿔 재렌더한 경우 이전 호스트 잔존 파일은 자동 삭제하지 않는다.
    residual_checks = []
    if not has_claude(seed):
        residual_checks.append(
            ("claude-code", ("CLAUDE.md", ".claude/settings.json", ".claude/agents",
                             ".claude/rules", ".claude/skills", ".mcp.json")))
    if not has_codex(seed):
        codex_residual = [".codex/config.toml", ".codex/hooks.json",
                          ".agents/skills"]
        if not has_opencode(seed):
            codex_residual.append("AGENTS.md")
        residual_checks.append(("codex", tuple(codex_residual)))
    if not has_opencode(seed):
        residual_checks.append(
            ("opencode", ("opencode.json", ".opencode/plugins/harness.js",
                          ".opencode/skills", ".opencode/agents")))
    for host, rels in residual_checks:
        residual = [rel for rel in rels
                    if os.path.exists(os.path.join(args.project_dir, rel))]
        if residual:
            print(f"WARN: targets에 {host}가 없는데 기존 잔존 파일이 남아 있습니다: "
                  + ", ".join(residual)
                  + " — 자동 삭제하지 않으니 필요 없으면 직접 지우세요 (doctor가 WARN으로 표시합니다).")
    rejected = load_rejected(args.project_dir)
    backups = Backups(args.project_dir)
    try:
        return _apply_and_record(args, seed, files, mcp_entries, rejected,
                                 backups)
    except ValueError as e:
        print(f"ERROR: {e}")
        return 1


def _apply_and_record(args, seed, files, mcp_entries, rejected, backups):
    pending, applied = apply_files(files, args.project_dir, args.dry_run,
                                   args.diff, rejected, backups,
                                   load_manifest_hashes(args.project_dir))
    merge_gitignore(args.project_dir, args.dry_run)
    if has_claude(seed):
        mcp_info = merge_mcp(args.project_dir,
                             seed.get("mcp", {}).get("allowlist") or [],
                             args.dry_run, mcp_entries,
                             mcp_registry_of(seed))
    else:
        # Claude 없음: .mcp.json은 만들지 않는다 (Codex config.toml
        # [mcp_servers] / OpenCode opencode.json mcp로만 반영).
        mcp_info = mcp_info_for(mcp_entries, mcp_registry_of(seed))

    seed_sha = sha256_file(args.seed)
    policy = build_policy(seed, seed_sha, mcp_info)
    # 병합으로 보존된 사용자 allow를 policy에 기록한다. 렌더 이후 추가된
    # allow는 기록이 없어 doctor가 "정책에 없는 추가 allow"로 잡는다.
    def _allow_of(rel):
        path = os.path.join(args.project_dir, rel)
        if not (has_claude(seed) and os.path.exists(path)):
            return []
        try:
            current = json.loads(Path(path).read_text(encoding="utf-8"))
            return sorted(
                e for e in (current.get("permissions") or {}).get("allow")
                or [] if isinstance(e, str))
        except Exception:
            return []

    generated_allow = set(
        render_settings(seed)["permissions"].get("allow") or [])
    found_allow = [e for e in _allow_of(".claude/settings.json")
                   if e not in generated_allow]
    found_local_allow = _allow_of(".claude/settings.local.json")
    # 보존 세탁 방지: 이전 policy에 기록이 있던 항목만 자동 승계한다.
    # 렌더 이후 새로 생긴 allow/MCP는 --accept-preserved 명시 승인
    # 없이는 기록하지 않아 doctor가 계속 잡는다. 첫 렌더(이전 policy
    # 없음)는 기존 설정을 그대로 기록한다.
    prev_preserved = {}
    prev_policy_path = os.path.join(
        args.project_dir, ".harness", "policy.json")
    if os.path.exists(prev_policy_path):
        try:
            prev_preserved = (json.loads(Path(prev_policy_path).read_text(
                encoding="utf-8")).get("preserved") or {})
        except Exception:
            prev_preserved = {}
    accept = bool(getattr(args, "accept_preserved", False))
    first_render = not os.path.exists(prev_policy_path)

    def _carry(found, key):
        if accept or first_render:
            return sorted(found), []
        known = set(prev_preserved.get(key) or [])
        return (sorted(e for e in found if e in known),
                sorted(e for e in found if e not in known))

    preserved_allow, new_allow = _carry(found_allow, "settings_allow")
    preserved_local, new_local = _carry(
        found_local_allow, "settings_local_allow")
    mcp_preserved = list((mcp_info or {}).get("preserved") or [])
    mcp_hashes = dict((mcp_info or {}).get("preserved_hashes") or {})
    kept_mcp, new_mcp = _carry(mcp_preserved, "mcp_servers")
    policy["preserved"] = {
        "settings_allow": preserved_allow,
        "settings_allow_hash": config_hash(preserved_allow),
        "settings_local_allow": preserved_local,
        "settings_local_allow_hash": config_hash(preserved_local),
        "mcp_servers": kept_mcp,
        "mcp_server_hashes": {n: mcp_hashes[n] for n in kept_mcp
                              if n in mcp_hashes},
    }
    if preserved_allow:
        print("WARN: seed 정책에 없는 기존 settings allow를 보존합니다: "
              + ", ".join(preserved_allow)
              + " (policy.json preserved에 기록됩니다).")
    if preserved_local:
        print("WARN: settings.local.json allow를 보존 기록합니다: "
              + ", ".join(preserved_local)
              + " (policy.json preserved에 기록됩니다).")
    for label, new_items in (("settings allow", new_allow),
                             ("settings.local.json allow", new_local),
                             ("MCP 서버", new_mcp)):
        if new_items:
            print("WARN: 렌더 이후 새로 생긴 " + label + "는 보존 기록에 "
                  "넣지 않습니다: " + ", ".join(new_items)
                  + " — 의도한 권한이면 사용자 승인 후 "
                  "--accept-preserved로 재렌더하거나 제거하세요 "
                  "(doctor가 계속 표시합니다).")
    policy_text = json.dumps(policy, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    print(f"{'POLICY':14s} .harness/policy.json (핵심 결정 기록, doctor 대조용)")
    if not args.dry_run:
        ensure_write_inside(args.project_dir, ".harness/policy.json",
                            "policy.json 경로")
        ensure_write_inside(args.project_dir, ".harness/manifest.yaml",
                            "manifest.yaml 경로")
        policy_dir = os.path.join(args.project_dir, ".harness")
        os.makedirs(policy_dir, exist_ok=True)
        with open(os.path.join(policy_dir, "policy.json"), "w", encoding="utf-8", newline="\n") as f:
            f.write(policy_text)

        manifest = ["# harness-interview 생성 매니페스트 — doctor 드리프트 검사용",
                    "# 이 파일은 무덮어쓰기 규칙의 예외로 렌더마다 직접 갱신된다 (해시 기록이 목적).",
                    f"skill_version: {SKILL_VERSION}",
                    f"seed_sha256: {seed_sha}",
                    "files:"]
        for rel in sorted(applied):
            dest = os.path.join(args.project_dir, rel)
            if os.path.exists(dest):
                manifest.append(f"  - path: {rel}")
                manifest.append(f"    sha256: {sha256_file(dest)}")
        manifest.append("  - path: .harness/policy.json")
        manifest.append(f"    sha256: {sha256_file(os.path.join(policy_dir, 'policy.json'))}")
        manifest.append("# .mcp.json/.gitignore는 additive 병합, .harness/rejected.yaml은 거부 기록이라 드리프트 검사에서 제외")
        if pending:
            manifest.append("pending:")
            manifest += [f"  - {rel}.new" for rel in pending]
        with open(os.path.join(policy_dir, "manifest.yaml"), "w", encoding="utf-8", newline="\n") as f:
            f.write("\n".join(manifest) + "\n")
        print(f"{'MANIFEST':14s} .harness/manifest.yaml (적용 {len(applied)}개 해시, 미적용 제안 {len(pending)}개)")
    if pending:
        print("미적용 .new 제안이 있습니다: " + ", ".join(f"{rel}.new" for rel in pending)
              + " — 적용하려면 원본을 교체하고, 거부하려면 --reject <상대경로>를 쓰세요.")
    print("dry-run 완료 — 적용하려면 --dry-run 없이 다시 실행하세요." if args.dry_run else "생성 완료.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
