#!/usr/bin/env python3
"""모호성 게이트 + seed 구조 검증 공유 로직.

validate_seed/render_harness/render_specs/doctor가 같은 판정을 쓴다.

규칙:
- ambiguity는 선언값이 아니라 clarity×weight로 재계산한다.
- 게이트 차원(permission/verification, 스펙은 problem/scope)의 최소 clarity는
  open_questions로도 우회할 수 없다.
- ambiguity 초과는, 약한 차원(clarity < 0.80)이 전부 open_questions에
  차원명으로 명시된 경우에만 강제 진행 예외로 인정한다.
  open_questions 항목 형식: "cost: 예산 상한 미정" 또는 {dimension: cost, question: ...}
- interview.decisions가 비어 있으면 거부한다. 특히 permission/verification
  차원은 근거(rationale)가 있는 결정 기록이 각각 필수다.
- sandbox를 끄거나 deny(deny_paths/deny_commands 중 하나라도)가 비어 있으면
  구조화 risk_acceptance({target, accepted: true, reason}) 없이는 거부한다.
  구버전 문자열 리스트는 부정문 오통과 위험 때문에 마이그레이션 안내와 함께
  거부한다 (하위 호환 없음 — v1.2.0 정책).
- approver가 비어 있으면 게이트 차원 결정 승인자로 거부하고, approved_at은
  날짜 형식과 미래 날짜를 검증한다. interviewer 누락만 경고다.
- 승인 외부 증거(interview.approval_evidence {type, ref}): seed 안 기록만으로는
  승인 증거가 부족하므로 git-commit/pr/codeowners 같은 외부 증거 참조를
  연결한다. pr.automation=auto-merge, pm.mode=full, 또는 고위험
  (project.risk high/regulated/sensitive-data)이면 없으면 거부,
  그 외에는 없으면 경고(doctor WARN)다. 구버전 seed도 같은 정책이다.
- risk 차등 게이트: 고위험이면 감리 관점 perspective_reviews 기록도
  강제 대상이다(req_check/render_specs가 spec-seed에서 검사).
  interviewer와 approver가 같으면 직무 분리 경고다 (차단 아님).
- 대시보드 브라우저 자동 열기/자동 최신화는 v0.9.7에서 제거됐다.
  구버전 seed/policy의 pm.dashboard_on_start·
  pm.dashboard_on_start_consent는 읽되 무시하고 정리하라고 경고한다
  (오류 아님). 대신 pm.dashboard_server(auto 기본/off)가 켜진
  basic/full에서는 SessionStart 훅이 로컬 서버(127.0.0.1)만 자동
  실행해 주소를 출력하고 브라우저는 열지 않는다.
- 세션 시작 잔소리(pm.nag_on_start off/summary/detail, 선권고 summary):
  구버전 seed에 없으면 summary가 기본이다 — 텍스트 출력만이라 동의
  게이트가 필요 없다.
- MCP 공급망(mcp.registry): 사내 미러 https URL만 허용한다. 지정하면
  npx MCP 설정에 --registry로 반영되고, 미지정이면 렌더가 npx 자동
  설치·무결성 미검증을 경고한다.
- YAML 입력은 _yaml_guard 상한(크기 1MiB/깊이 64/항목 100,000/문자열
  100,000자, 앵커 폭주 포함)을 거친다.
- decisions rationale은 10자 미만이면 거부한다.
- 타입 검증: deny_paths에 문자열을 주는 등의 형식 오류는 거부한다.
"""
import copy
import datetime
import os
import re
import subprocess
import os
import sys
import os as _os
sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
from _pyversion import ensure_python_version  # noqa: E402
ensure_python_version()
import urllib.parse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _yaml_guard import load_yaml_file  # noqa: E402
# 완화 규칙 패턴 단일 원본은 improvements.WEAKENING이다 (생성물 단독
# 동작 때문에 그쪽에 둔다). 여기서는 같은 객체를 재노출만 한다.
from improvements import WEAKENING as WEAKENING_PATTERNS  # noqa: E402
from improvements import is_weakening as is_weakening_rule  # noqa: E402

HARNESS_WEIGHTS = {
    "goal": 0.14, "topology": 0.14, "stack": 0.08, "autonomy": 0.10,
    "permission": 0.14, "verification": 0.14, "traceability": 0.08,
    "team": 0.06, "cost": 0.06, "mcp_memory": 0.06,
}
HARNESS_DIM_MIN = {"permission": 0.80, "verification": 0.80}

SPEC_WEIGHTS = {
    "problem": 0.16, "users": 0.12, "scope": 0.16, "functional": 0.16,
    "nonfunctional": 0.12, "architecture": 0.10, "infrastructure": 0.10,
    "acceptance": 0.08,
}
SPEC_DIM_MIN = {"problem": 0.80, "scope": 0.80}

GATE = 0.20
WEAK = 0.80

# agent/skill 이름 형식: 소문자·숫자·하이픈, 첫 글자는 영숫자.
# 경로 구분자·점·대문자가 섞이면 출력 경로 탈출/충돌 위험이라 거부한다.
NAME_RE = re.compile(r"^[a-z0-9][a-z0-9-]*$")

KNOWN_PRESETS = {"private-aks", "spring", "python", "vm-onprem", "blank-pm"}

# 대상 호스트(targets): 인터뷰에서 claude-code / codex / opencode 중
# 조합을 선택하고 seed에는 목록으로 기록한다 (both = [claude-code, codex]).
# 구버전 seed에 targets가 없으면 claude-code만으로 간주한다 (하위 호환).
TARGET_HOSTS = ("claude-code", "codex", "opencode")
DEFAULT_TARGETS = ["claude-code"]


TDD_MODES = ("off", "recommended", "required")


def normalize_tdd(seed_or_verification):
    """verification.tdd 정규화. 없으면 구버전 seed로 보고 off (하위 호환)."""
    value = seed_or_verification
    if isinstance(value, dict) and isinstance(value.get("verification"), dict):
        value = value["verification"]
    if isinstance(value, dict):
        value = value.get("tdd")
    if value is False:  # YAML이 따옴표 없는 off를 False로 파싱한 경우
        value = "off"
    return value if value in TDD_MODES else "off"


def tdd_confirmed(seed_or_verification):
    """TDD 모드가 확정됐는지 (v0.9.8).

    선택 시점은 하네스 구성이 아니라 스펙 확정 후 첫 구현 착수 전이다.
    구성 시에는 기본값 recommended + tdd_confirmed: false로 두고, 구현
    착수 전에 물어 seed에 확정한다. 구버전 seed에 verification.tdd가
    있고 tdd_confirmed가 없으면 이미 정한 값으로 보고 다시 묻지 않는다.
    tdd 자체가 없으면 아직 정하지 않은 것으로 본다.
    """
    value = seed_or_verification
    if isinstance(value, dict) and isinstance(value.get("verification"), dict):
        value = value["verification"]
    if not isinstance(value, dict):
        return False
    flag = value.get("tdd_confirmed")
    if isinstance(flag, bool):
        return flag
    return value.get("tdd") is not None


IMPLEMENTATION_MODES = ("interactive", "ralph")
CROSS_REVIEW_MODES = ("codex", "off")
ORCHESTRATION_MODES = ("sequential", "external", "off")


def _implementation_section(seed_or_implementation):
    value = seed_or_implementation
    if isinstance(value, dict) and isinstance(
            value.get("implementation"), dict):
        value = value["implementation"]
    return value if isinstance(value, dict) else {}


def implementation_confirmed(seed_or_implementation):
    """구현 방식이 확정됐는지 (v0.9.8 추가).

    선택 시점은 하네스 구성이 아니라 스펙 확정 게이트 통과 시점이다
    (TDD 모드 선택과 같은 자리). 구성 시에는 기본값 interactive +
    mode_confirmed: false로 두고, 게이트에서 물어 seed에 확정한다.
    기존 seed에 implementation.mode가 있고 mode_confirmed가 없으면 이미
    정한 값으로 보고 다시 묻지 않는다. mode 자체가 없으면 아직 정하지
    않은 것으로 본다.
    """
    value = _implementation_section(seed_or_implementation)
    flag = value.get("mode_confirmed")
    if isinstance(flag, bool):
        return flag
    return value.get("mode") in IMPLEMENTATION_MODES


def _cross_review_value(value):
    # 따옴표 없는 off는 YAML이 False로 읽으므로 off로 인정한다
    raw = value.get("cross_review")
    return "off" if raw is False else raw


def cross_review_confirmed(seed_or_implementation):
    """교차 리뷰 사용 여부가 확정됐는지 (v0.10.0 추가).

    선택 시점은 스펙 확정 게이트의 구현 방식 선택과 같은 자리다.
    구성 시에는 기본값 codex(선권고: codex 있으면 사용) +
    cross_review_confirmed: false로 두고, 게이트에서 물어 확정한다.
    seed에 cross_review 값이 있고 확정 플래그가 없으면 이미 정한
    값으로 보고 다시 묻지 않는다. 값이 없으면 미확정이다.
    """
    value = _implementation_section(seed_or_implementation)
    flag = value.get("cross_review_confirmed")
    if isinstance(flag, bool):
        return flag
    return _cross_review_value(value) in CROSS_REVIEW_MODES


def orchestration_confirmed(seed_or_implementation):
    """오케스트레이션 방식이 확정됐는지 (v0.10.0 추가).

    선택 시점은 스펙 확정 게이트의 구현 방식 선택과 같은 자리다.
    구성 시에는 기본값 sequential(선권고: 순차 랄프) +
    orchestration_confirmed: false로 두고, 게이트에서 물어 확정한다.
    seed에 orchestration 값이 있고 확정 플래그가 없으면 이미 정한
    값으로 보고 다시 묻지 않는다. 값이 없으면 미확정이다.
    """
    value = _implementation_section(seed_or_implementation)
    flag = value.get("orchestration_confirmed")
    if isinstance(flag, bool):
        return flag
    raw = value.get("orchestration")
    return ("off" if raw is False else raw) in ORCHESTRATION_MODES


def normalize_implementation(seed_or_implementation):
    """implementation 정규화 (렌더/policy/doctor 공용).

    mode가 없거나 알 수 없는 값이면 기본값 interactive(선권고).
    ralph_report_interval은 랄프 --report-every 값이다
    (0=종료·중단 시에만, 1=매 반복, N=N회 반복마다).
    """
    value = _implementation_section(seed_or_implementation)
    mode = value.get("mode")
    interval = value.get("ralph_report_interval")
    if isinstance(interval, bool) or not isinstance(interval, int) \
            or interval < 0:
        interval = 0
    cross = _cross_review_value(value)
    def _cap(key):
        cap = value.get(key)
        return cap if isinstance(cap, int) and not isinstance(cap, bool) \
            and cap >= 1 else None
    orch = value.get("orchestration")
    orch = "off" if orch is False else orch
    return {
        "mode": mode if mode in IMPLEMENTATION_MODES else "interactive",
        "mode_confirmed": implementation_confirmed(value),
        "ralph_report_interval": interval,
        "cross_review": cross if cross in CROSS_REVIEW_MODES else "codex",
        "cross_review_confirmed": cross_review_confirmed(value),
        "orchestration": orch if orch in ORCHESTRATION_MODES
        else "sequential",
        "orchestration_confirmed": orchestration_confirmed(value),
        "ralph_max_iterations": _cap("ralph_max_iterations"),
        "ralph_max_attempts": _cap("ralph_max_attempts"),
    }


def normalize_targets(seed):
    """seed targets를 유효한 호스트 목록으로 정규화 (렌더/policy/doctor 공용).

    targets가 없으면 구버전 seed로 보고 ["claude-code"]를 반환한다.
    형식 오류(빈 배열/알 수 없는 값/중복)는 validate_seed_structure가
    거부하므로, 여기서는 방어적으로 유효 항목만 순서 유지·중복 제거해
    돌려준다 (doctor가 깨진 seed를 읽어도 죽지 않게).
    """
    targets = seed.get("targets") if isinstance(seed, dict) else None
    if targets is None:
        return list(DEFAULT_TARGETS)
    if not isinstance(targets, list):
        return list(DEFAULT_TARGETS)
    out = []
    for item in targets:
        if item in TARGET_HOSTS and item not in out:
            out.append(item)
    return out or list(DEFAULT_TARGETS)

PLATFORM_PROVIDERS = ("github", "gitlab", "none")


def normalize_platform(seed):
    """연계 플랫폼 정규화. 없으면 구형 seed 호환으로 github.

    인터뷰에서 platform.provider를 github|gitlab|none 중 고른다.
    github=PR·이슈·Actions(gh), gitlab=MR·이슈·.gitlab-ci.yml(glab),
    none=연계 없음(PR/MR·이슈 자동화와 CI 게이트 사용 불가).
    문자열 축약형 platform: gitlab도 읽는다.
    """
    raw = seed.get("platform") if isinstance(seed, dict) else None
    if isinstance(raw, str):
        provider = raw
    elif isinstance(raw, dict):
        provider = raw.get("provider")
    else:
        provider = None
    provider = str(provider or "github").strip().lower()
    if provider not in PLATFORM_PROVIDERS:
        provider = "github"
    return {"provider": provider}


def platform_problems(seed):
    """platform 값·연계 충돌 문제 목록."""
    if not isinstance(seed, dict):
        return []
    raw = seed.get("platform")
    if raw is None:
        return []
    if isinstance(raw, str):
        provider = raw.strip().lower()
    elif isinstance(raw, dict):
        provider = str(raw.get("provider") or "").strip().lower()
        if not provider:
            return ["값 오류: platform.provider가 비어 있습니다 "
                    "(가능: github/gitlab/none — 인터뷰에서 고르세요)"]
    else:
        return [f"타입 오류: platform은 맵이어야 합니다 (현재: {raw!r}, "
                "예: platform: {provider: gitlab})"]
    if provider not in PLATFORM_PROVIDERS:
        return [f"값 오류: platform.provider={provider!r} "
                "(가능: github/gitlab/none)"]
    if provider != "none":
        return []
    problems = []
    pr = seed.get("pr") if isinstance(seed.get("pr"), dict) else {}
    if (pr.get("automation") or "none") != "none":
        problems.append(
            "platform.provider=none인데 pr.automation이 켜져 있습니다 "
            "— PR/MR 자동화는 github/gitlab 연계가 필요합니다")
    pm = seed.get("pm") if isinstance(seed.get("pm"), dict) else {}
    if (pm.get("mode") or "none") == "full":
        problems.append(
            "platform.provider=none인데 pm.mode=full입니다 "
            "— 이슈 동기화는 github/gitlab 연계가 필요합니다")
    ver = seed.get("verification") \
        if isinstance(seed.get("verification"), dict) else {}
    if ver.get("ci_gate"):
        problems.append(
            "platform.provider=none인데 verification.ci_gate가 "
            "켜져 있습니다 — CI 게이트는 github/gitlab 연계가 "
            "필요합니다")
    return problems


PR_AUTOMATION_LEVELS = ("none", "draft", "ready", "auto-merge")
PR_MERGE_METHODS = ("squash", "merge", "rebase")
_BRANCH_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/-]*$")
_REVIEWER_RE = re.compile(
    r"^@?[A-Za-z0-9][A-Za-z0-9-]*(/[A-Za-z0-9][A-Za-z0-9._-]*)?$")


def normalize_pr(seed):
    """seed pr 섹션을 기본값 포함 dict로 정규화 (렌더/policy/doctor 공용)."""
    pr = seed.get("pr") if isinstance(seed, dict) else None
    pr = pr if isinstance(pr, dict) else {}
    return {
        "automation": pr.get("automation") or "none",
        "base_branch": pr.get("base_branch") or "main",
        "branch_prefix": pr.get("branch_prefix") or "feature/",
        "labels": list(pr.get("labels") or []),
        "reviewers": list(pr.get("reviewers") or []),
        "merge_method": pr.get("merge_method") or "squash",
    }


DEPLOYMENT_TARGETS = ("none", "staging", "staging+production")
DEPLOYMENT_TOOLS = ("manual", "github-actions-environment",
                    "gitlab-environments", "external")

def normalize_deployment(seed):
    """seed deployment(CD 기록) 정규화. 없으면 target none."""
    dep = seed.get("deployment") if isinstance(seed, dict) else None
    dep = dep if isinstance(dep, dict) else {}
    return {"target": dep.get("target") or "none",
            "tool": dep.get("tool") or "manual",
            "tool_name": dep.get("tool_name") or "",
            "rollback": dep.get("rollback") or "",
            "measure": dep.get("measure") or ""}

def deployment_problems(seed):
    """CD 기록·운영 승인 게이트 문제 목록. 배포 도구는 만들지 않는다."""
    dep = normalize_deployment(seed)
    problems = []
    if dep["target"] not in DEPLOYMENT_TARGETS:
        problems.append(f"deployment.target={dep['target']!r} "
                        f"(가능: {list(DEPLOYMENT_TARGETS)})")
        return problems
    if dep["target"] == "none":
        return problems
    if dep["tool"] not in DEPLOYMENT_TOOLS:
        problems.append(f"deployment.tool={dep['tool']!r} "
                        f"(가능: {list(DEPLOYMENT_TOOLS)})")
    if dep["tool"] == "external" and not str(dep["tool_name"]).strip():
        problems.append("deployment.tool_name이 없습니다 (외부 배포 도구 이름 기록)")
    if not str(dep["rollback"]).strip():
        problems.append("deployment.rollback이 없습니다 (롤백 방법 한 줄 필수)")
    if not str(dep["measure"]).strip():
        problems.append("deployment.measure가 없습니다 "
                        "(배포 후 성공 지표 측정 담당·시점 기록)")
    if dep["target"] == "staging+production":
        interview = seed.get("interview") if isinstance(
            seed.get("interview"), dict) else {}
        if not risk_accepted(interview, "production-deploy"):
            problems.append(
                "운영(production) 배포 게이트: interview.risk_acceptance에 "
                "target=production-deploy, accepted=true인 구조화 위험 수용이 없습니다")
        approver = interview.get("approver", seed.get("approver"))
        if not (isinstance(approver, str) and approver.strip()):
            problems.append("운영(production) 배포 게이트: 승인자(approver)가 없습니다")
        if not interview.get("approval_evidence"):
            problems.append(
                "운영(production) 배포 게이트: approval_evidence(승인 증거)가 없습니다")
    return problems

PM_MODES = ("none", "basic", "full")
# v0.9.7에서 제거된 대시보드 자동 열기의 구버전 필드. seed/policy에 남아
# 있으면 읽되 무시하고 경고 후 정리하게 한다 (normalize_pm 결과·policy에
# 다시 기록하지 않는다).
PM_LEGACY_DASHBOARD_FIELDS = ("dashboard_on_start",
                              "dashboard_on_start_consent")
PM_NAG_ON_START = ("off", "summary", "detail")
PM_DASHBOARD_SERVER = ("auto", "off")
# 로컬 서버 자동 실행이 기본이다 (127.0.0.1 전용, 브라우저 자동 열기
# 없음, 이미 떠 있으면 중복 실행 없음). 끄려면 off를 명시한다.
PM_DEFAULT_DASHBOARD_SERVER = "auto"
# 잔소리는 텍스트 출력만이라 구버전 seed에도 summary를 기본으로 켠다
# (동의 게이트 불필요). 끄려면 off를 명시한다.
PM_DEFAULT_NAG_ON_START = "summary"
PM_DEFAULT_REPORT_PATH = "docs/pm-report.md"
PM_DEFAULT_OVERDUE_WARN_DAYS = 3

REQ_STATUSES = ("todo", "in-progress", "in-review", "done", "blocked")
# 구버전 작업 원장 상태값은 읽을 때 새 값으로 매핑한다 (pending→todo).
LEGACY_STATUS_MAP = {"pending": "todo", "done": "done", "blocked": "blocked"}
# 완료율 우선순위 가중치. 모르는 우선순위는 1로 센다 (거부하지 않음, 하위 호환).
PRIORITY_WEIGHTS = {"must": 3, "should": 2, "could": 1, "wont": 0, "won't": 0,
                    "high": 3, "medium": 2, "low": 1}

_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def normalize_status(value, default="todo"):
    """상태값을 정규화한다. 레거시 pending은 todo로, 없으면 default."""
    if value is None or (isinstance(value, str) and not value.strip()):
        return default
    text = str(value).strip()
    return LEGACY_STATUS_MAP.get(text, text)


def parse_due_date(value):
    """due 값을 datetime.date로. 형식이 틀리면 None.

    YAML 파서가 따옴표 없는 날짜를 date 객체로 줄 수도 있어 둘 다 받는다.
    """
    if isinstance(value, datetime.datetime):
        return value.date()
    if isinstance(value, datetime.date):
        return value
    if isinstance(value, str) and _DATE_RE.match(value.strip()):
        try:
            return datetime.date.fromisoformat(value.strip())
        except ValueError:
            return None
    return None


def due_date_text(value):
    parsed = parse_due_date(value)
    return parsed.isoformat() if parsed else (str(value) if value is not None else None)


def normalize_pm(seed_or_pm):
    """seed 또는 pm 섹션을 기본값 포함 dict로 정규화 (렌더/policy/doctor 공용).

    seed 전체를 주면 그 안의 pm 섹션을, pm 섹션 자체를 주면 그대로 쓴다.
    """
    pm = seed_or_pm
    if isinstance(pm, dict) and isinstance(pm.get("pm"), dict):
        pm = pm["pm"]
    if not isinstance(pm, dict):
        pm = {}
    warn_days = pm.get("overdue_warn_days")
    if isinstance(warn_days, bool) or not isinstance(warn_days, int) or warn_days < 0:
        warn_days = PM_DEFAULT_OVERDUE_WARN_DAYS
    report_path = pm.get("report_path")
    if not isinstance(report_path, str) or not report_path.strip():
        report_path = PM_DEFAULT_REPORT_PATH
    # 구버전 dashboard_on_start/dashboard_on_start_consent는 무시한다
    # (v0.9.7 자동 열기 제거 — 경고는 validate_pm_section이 낸다).
    nag = pm.get("nag_on_start")
    if nag is False:  # YAML이 따옴표 없는 off를 False로 파싱한 경우
        nag = "off"
    if nag not in PM_NAG_ON_START:
        nag = PM_DEFAULT_NAG_ON_START
    dashboard_server = pm.get("dashboard_server")
    if dashboard_server is False:  # YAML 따옴표 없는 off
        dashboard_server = "off"
    if dashboard_server not in PM_DASHBOARD_SERVER:
        dashboard_server = PM_DEFAULT_DASHBOARD_SERVER
    out = {
        "mode": pm.get("mode") or "none",
        "report_path": report_path,
        "overdue_warn_days": warn_days,
        "nag_on_start": nag,
        "dashboard_server": dashboard_server,
    }
    if pm.get("provider") in PLATFORM_PROVIDERS:
        out["provider"] = pm["provider"]
    return out


# 서브에이전트 모델 정책: 기본은 사용자가 현재 쓰는 모델 상속이다.
# tiered 구분이나 reviewer 등 검증 역할 상향은 현재 모델보다 상위
# 모델을 쓸 수 있으므로 seed의 명시 승인 기록이 있을 때만 적용한다.
# 승인이 없거나 불완전하면 요청값을 지우지 않고 상속으로 되돌린다.
MODEL_POLICIES = ("inherit", "tiered", "single")
VERIFICATION_MODEL_TIERS = ("inherit", "standard", "deep")
MODEL_TIERS = {"fast": "haiku", "standard": "sonnet", "deep": "opus"}
MODEL_UPGRADE_SCOPES = ("tiered", "verification", "all")


def _cost_section(seed_or_cost):
    value = seed_or_cost
    if isinstance(value, dict) and isinstance(value.get("cost"), dict):
        value = value["cost"]
    return value if isinstance(value, dict) else {}


def model_upgrade_approval_problems(cost):
    """상향 승인 기록의 형식 문제 목록. 기록 자체가 없으면 빈 목록.

    승인 기록이 있는데 형식이 깨졌으면 승인으로 인정하지 않는다.
    실제 승인 여부·승인자 신원은 seed 밖에서 사람이 대조해야 한다.
    """
    approval = _cost_section(cost).get("model_upgrade_approval")
    if approval is None:
        return []
    label = "cost.model_upgrade_approval"
    if not isinstance(approval, dict):
        return [f"타입 오류: {label}은(는) 맵이어야 합니다 "
                f"(현재: {type(approval).__name__})"]
    problems = []
    if not isinstance(approval.get("approved"), bool):
        problems.append(
            f"타입 오류: {label}.approved는 불리언이어야 합니다 "
            f"(현재: {approval.get('approved')!r})")
    if approval.get("scope") not in MODEL_UPGRADE_SCOPES:
        problems.append(
            f"값 오류: {label}.scope={approval.get('scope')!r} "
            f"(가능: {list(MODEL_UPGRADE_SCOPES)})")
    approver = approval.get("approver")
    if not isinstance(approver, str) or not approver.strip():
        problems.append(
            f"필수 항목 누락/타입 오류: {label}.approver "
            "(비어 있지 않은 문자열)")
    approved_at = approval.get("approved_at")
    parsed = parse_approved_at(approved_at)
    if parsed is None:
        problems.append(
            f"형식 오류: {label}.approved_at={approved_at!r} "
            "(YYYY-MM-DD 또는 ISO 일시)")
    elif parsed > datetime.date.today():
        problems.append(
            f"값 오류: {label}.approved_at={approved_at!r}은(는) "
            "미래 날짜입니다")
    reason = approval.get("reason")
    if not isinstance(reason, str) or len(reason.strip()) < 10:
        problems.append(
            f"필수 항목 누락/길이 오류: {label}.reason은(는) "
            "10자 이상 문자열이어야 합니다")
    return problems


def _model_upgrade_approved(cost, scope):
    approval = _cost_section(cost).get("model_upgrade_approval")
    return (isinstance(approval, dict)
            and approval.get("approved") is True
            and approval.get("scope") in (scope, "all")
            and not model_upgrade_approval_problems(cost))


def normalize_model_policy(seed_or_cost):
    """모델 정책 정규화 (렌더/policy/doctor 공용).

    - 미지정·inherit·구버전 single: 현재 사용자가 쓰는 모델 상속.
      single의 옛 sonnet 고정은 제거했다.
    - tiered: 명시 승인(scope tiered/all)이 있을 때만 티어 구분.
    - verification_model_tier standard/deep: 명시 승인(scope
      verification/all)이 있을 때만 검증 역할 상향.
    - 승인 없으면 요청은 기록에 남기되 실제 적용은 inherit다.
    """
    cost = _cost_section(seed_or_cost)
    requested = cost.get("model_policy") or "inherit"
    if requested not in MODEL_POLICIES:
        requested = "inherit"
    verification_tier = cost.get("verification_model_tier") or "inherit"
    if verification_tier not in VERIFICATION_MODEL_TIERS:
        verification_tier = "inherit"
    approval = cost.get("model_upgrade_approval")
    approval_record = None
    if isinstance(approval, dict):
        approval_record = {
            "approved": approval.get("approved") is True,
            "scope": approval.get("scope"),
            "approver": approval.get("approver"),
            "approved_at": (str(approval.get("approved_at"))
                            if approval.get("approved_at") is not None
                            else None),
            "reason": approval.get("reason"),
        }
    tiered_approved = (requested == "tiered"
                       and _model_upgrade_approved(cost, "tiered"))
    verification_approved = (
        verification_tier != "inherit"
        and _model_upgrade_approved(cost, "verification"))
    return {
        "model_policy": requested,
        "effective_model_policy": "tiered" if tiered_approved else "inherit",
        "verification_model_tier": verification_tier,
        "effective_verification_model_tier": (
            verification_tier if verification_approved else "inherit"),
        "model_upgrade_approval": approval_record,
        "model_upgrade_approval_problems":
            model_upgrade_approval_problems(cost),
        "tiered_approved": tiered_approved,
        "verification_upgrade_approved": verification_approved,
    }


_INTERVIEW_MODE_ALIASES = {
    "easy": "easy", "쉬운": "easy", "쉬운 모드": "easy", "쉬움": "easy",
    "expert": "expert", "전문가": "expert", "전문가 모드": "expert",
}


def normalize_interview_mode(seed):
    """인터뷰 수준 모드 정규화. 미지정·알 수 없는 값은 쉬운 모드(easy).

    기록값은 easy|expert, 한글 표기(쉬운/전문가)는 읽을 때만 인정한다.
    모드는 질문 언어·묶음 방식만 바꾸고 판정 기준은 바꾸지 않는다.
    """
    interview = seed.get("interview") if isinstance(seed, dict) else None
    mode = interview.get("mode") if isinstance(interview, dict) else None
    if isinstance(mode, str):
        return _INTERVIEW_MODE_ALIASES.get(mode.strip().lower(), "easy")
    return "easy"


_INTERVIEW_PRESET_ALIASES = {
    "none": "none", "없음": "none", "off": "none",
    "beginner": "beginner", "초보자": "beginner",
    "초보자 프리셋": "beginner",
}
# 초보자 프리셋 안전 상한. 게이트 기준을 낮추는 값이 아니라
# 자율성·자동화·비용의 상한이다.
BEGINNER_MAX_TURNS = 30
BEGINNER_RALPH_MAX_ITERATIONS = 5
BEGINNER_RALPH_MAX_ATTEMPTS = 2


_STAGE_ALIASES = {
    "interview": "interview", "인터뷰": "interview",
    "spec": "spec", "스펙": "spec", "스펙 확정": "spec",
    "implementation": "implementation", "구현": "implementation",
    "verification": "verification", "검증": "verification",
    "done": "done", "완료": "done",
}


def normalize_stage(seed):
    """현재 진행 단계 정규화. 미지정·알 수 없는 값은 interview.

    기록값은 interview(인터뷰)|spec(스펙 확정)|implementation(구현)|
    verification(검증)|done(완료). 한글 표기는 읽을 때만 인정한다.
    seed interview.stage와 state stage에 함께 기록해 대시보드 상단에
    표시한다. 단계 기록이 없는 기존 프로젝트는 대시보드가 추정하지
    않고 '기록 없음'으로 표시한다 (이 함수는 렌더 시 기본값용).
    """
    interview = seed.get("interview") if isinstance(seed, dict) else None
    stage = interview.get("stage") if isinstance(interview, dict) else None
    if isinstance(stage, str):
        return _STAGE_ALIASES.get(stage.strip().lower(), "interview")
    return "interview"


_UX_DEPTH_ALIASES = {
    "simple": "simple", "간단": "simple", "간단 ux": "simple",
    "detailed": "detailed", "상세": "detailed", "상세 ux": "detailed",
    "not_applicable": "not_applicable", "해당 없음": "not_applicable",
    "해당없음": "not_applicable", "none": "not_applicable",
    "unset": "unset", "미정": "unset",
}


def normalize_ux_depth(seed):
    """UX 인터뷰 깊이 정규화. 미지정은 unset(아직 안 고름).

    기록값은 simple(간단 UX)|detailed(상세 UX)|not_applicable(화면
    없는 형태). 한글 표기는 읽을 때만 인정한다. 간단을 골라도 최소
    질문(화면 흐름·빈 화면/오류/로딩·기기 대응)은 반드시 거친다.
    초보자 프리셋에서는 깊이를 묻지 않고 간단 UX로 접는다 — 미지정은
    simple로 본다 (화면 없는 형태는 not_applicable을 명시한다).
    """
    interview = seed.get("interview") if isinstance(seed, dict) else None
    depth = interview.get("ux_depth") if isinstance(interview, dict) else None
    value = (_UX_DEPTH_ALIASES.get(depth.strip().lower(), "unset")
             if isinstance(depth, str) else "unset")
    if value == "unset" and normalize_interview_preset(seed) == "beginner":
        return "simple"
    return value


_UX_DESIGN_SKILL_ALIASES = {
    "auto": "auto", "참고": "auto", "설치돼 있으면 참고": "auto",
    "none": "none", "내장": "none", "내장 질문": "none",
    "사용 안 함": "none", "사용안함": "none",
    "unset": "unset", "미정": "unset",
}
# 외부 UX 설계 스킬 이름은 설치된 스킬 식별자만 허용한다.
# 경로·URL·셸 문자가 든 값은 참고 대상이 아니라 주입 경로가 될 수 있다.
UX_DESIGN_SKILL_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")


def _normalize_skill_ref(seed, key):
    interview = seed.get("interview") if isinstance(seed, dict) else None
    if not isinstance(interview, dict):
        return {"mode": "unset", "name": ""}
    mode = interview.get(key)
    mode = (_UX_DESIGN_SKILL_ALIASES.get(mode.strip().lower(), "unset")
            if isinstance(mode, str) else "unset")
    if mode == "unset" and normalize_interview_preset(seed) == "beginner":
        # 초보자 프리셋에서는 디자인 스킬 참고를 묻지 않고 auto로 접는다.
        mode = "auto"
    name = interview.get(key + "_name")
    name = name.strip() if isinstance(name, str) else ""
    if mode != "auto":
        name = ""
    return {"mode": mode, "name": name}


def normalize_ux_design_skill(seed):
    """UX 설계 스킬 참고 선택 정규화. {"mode", "name"} 반환.

    mode: unset(아직 안 고름)|auto(선권고 — 설치된 외부 UX 설계
    스킬이 있으면 참고하고, 없으면 내장 질문으로 폴백)|none(내장
    질문만). name은 실제로 참고한 스킬 이름이며, auto인데 비어
    있으면 스킬이 없어 폴백한 상태다. 스킬 자체는 동봉·복사하지
    않으므로 이름 기록만 남긴다.
    """
    return _normalize_skill_ref(seed, "ux_design_skill")


def normalize_frontend_design_skill(seed):
    """화면 구성 스킬 참고 선택 정규화. {"mode", "name"} 반환.

    인터뷰가 아니라 구현 단계 연결이다: 화면을 만들 때 설치된 외부
    화면 구성 스킬(예: frontend-design)이 있으면 참고하고, 없으면
    내장 규칙으로 폴백해 구현이 막히지 않는다. 동봉·복사하지 않고
    이름 기록만 남긴다.
    """
    return _normalize_skill_ref(seed, "frontend_design_skill")


def _skill_ref_problems(interview, key, label):
    problems = []
    if not isinstance(interview, dict):
        return problems
    mode = interview.get(key)
    if mode is not None and not (
            isinstance(mode, str)
            and mode.strip().lower() in _UX_DESIGN_SKILL_ALIASES):
        problems.append(
            f"값 오류: interview.{key}={mode!r} "
            f"(가능: auto(설치돼 있으면 {label} 참고, 없으면 폴백, "
            "선권고)/none(참고 안 함))")
    name = interview.get(key + "_name")
    if name is not None and not isinstance(name, str):
        problems.append(
            f"타입 오류: interview.{key}_name={name!r} "
            f"(참고한 {label} 이름 문자열)")
    elif isinstance(name, str) and name.strip():
        if not UX_DESIGN_SKILL_NAME_RE.match(name.strip()):
            problems.append(
                f"값 오류: interview.{key}_name={name!r} "
                "(설치된 스킬 이름만 허용 — 경로·URL 금지)")
        elif _normalize_skill_ref(
                {"interview": interview}, key)["mode"] != "auto":
            problems.append(
                f"값 오류: interview.{key}_name은 "
                f"{key}: auto일 때만 기록합니다 "
                "(참고 안 하면 이름을 비우세요)")
    return problems


CODE_MAP_TOOL_ALIASES = {
    "unset": "unset", "미정": "unset",
    "none": "none", "꺼짐": "none", "사용 안 함": "none",
    "사용안함": "none",
    "builtin": "builtin", "내장": "builtin", "내장 코드 지도": "builtin",
    "spannercg": "spannercg", "spanner-cg": "spannercg",
    "spannercg 조언": "spannercg",
}


def normalize_code_map_tool(seed):
    """코드 지도 도구 선택 정규화. {"mode", "name"} 반환.

    mode: unset(아직 안 고름 — 기본 꺼짐)|none(꺼짐 확정)|
    builtin(내장 code_map.py 수동 생성)|spannercg(설치된 외부
    SpannerCG를 조언 전용으로 참고, 없으면 내장 코드 지도 폴백).
    SpannerCG는 동봉·자동 설치하지 않는다. 선택하면 다운로드·설치
    안내를 제시해 사용자가 직접 설치하고, 설치 확인 후에만 참고한다.
    name은 실제로 참고한 이름이며 spannercg일 때만 "spannercg"를
    기록한다. 비어 있으면 미설치·미참고라 폴백 상태다.
    """
    interview = seed.get("interview") if isinstance(seed, dict) else None
    if not isinstance(interview, dict):
        return {"mode": "unset", "name": ""}
    mode = interview.get("code_map_tool")
    mode = (CODE_MAP_TOOL_ALIASES.get(mode.strip().lower(), "unset")
            if isinstance(mode, str) else "unset")
    name = interview.get("code_map_tool_name")
    name = name.strip().lower() if isinstance(name, str) else ""
    if mode != "spannercg" or name != "spannercg":
        name = ""
    return {"mode": mode, "name": name}


def code_map_tool_problems(interview):
    """코드 지도 도구 선택(interview.code_map_tool(_name)) 형식 문제."""
    problems = []
    if not isinstance(interview, dict):
        return problems
    mode = interview.get("code_map_tool")
    if mode is not None and not (
            isinstance(mode, str)
            and mode.strip().lower() in CODE_MAP_TOOL_ALIASES):
        problems.append(
            f"값 오류: interview.code_map_tool={mode!r} "
            "(가능: none(기본 꺼짐)/builtin(내장 코드 지도 수동 "
            "생성)/spannercg(설치된 외부 SpannerCG 조언 전용 참고, "
            "없으면 내장 폴백))")
    name = interview.get("code_map_tool_name")
    if name is not None and not isinstance(name, str):
        problems.append(
            f"타입 오류: interview.code_map_tool_name={name!r} "
            "(실제로 참고한 도구 이름 문자열)")
    elif isinstance(name, str) and name.strip():
        if normalize_code_map_tool(
                {"interview": interview})["mode"] != "spannercg":
            problems.append(
                "값 오류: interview.code_map_tool_name은 "
                "code_map_tool: spannercg일 때만 기록합니다 "
                "(참고 안 하면 이름을 비우세요)")
        elif name.strip().lower() != "spannercg":
            problems.append(
                f"값 오류: interview.code_map_tool_name={name!r} "
                "(실제로 참고한 이름 spannercg만 허용 — 경로·URL·"
                "다른 도구 이름 금지)")
    return problems


def ux_design_skill_problems(interview):
    """두 디자인 스킬 참고 선택(UX 설계·화면 구성) 형식 문제 목록."""
    return (_skill_ref_problems(interview, "ux_design_skill",
                                "UX 설계 스킬")
            + _skill_ref_problems(interview, "frontend_design_skill",
                                  "화면 구성 스킬"))


PRODUCT_KIND_ALIASES = {
    "game": "game", "게임": "game",
    "data-management": "data-management", "정보 관리": "data-management",
    "정보관리": "data-management", "데이터 관리": "data-management",
    "commerce": "commerce", "쇼핑/결제": "commerce",
    "쇼핑·결제": "commerce", "쇼핑": "commerce", "결제": "commerce",
    "content": "content", "콘텐츠/미디어": "content",
    "콘텐츠·미디어": "content", "콘텐츠": "content",
    "미디어": "content",
    "work-tool": "work-tool", "업무 도구": "work-tool",
    "업무도구": "work-tool",
    "community": "community", "커뮤니티": "community",
    "커뮤니티/소셜": "community", "소셜": "community",
    "education": "education", "교육": "education",
    "custom": "custom", "직접 입력": "custom", "직접입력": "custom",
    "기타": "custom",
    "unset": "unset", "미정": "unset",
}
PRODUCT_KIND_LABELS = {
    "game": "게임", "data-management": "정보 관리",
    "commerce": "쇼핑/결제", "content": "콘텐츠/미디어",
    "work-tool": "업무 도구", "community": "커뮤니티/소셜",
    "education": "교육", "custom": "직접 입력", "unset": "미정",
}


def normalize_product_kind(seed):
    """제품 종류 정규화. {"kind", "detail"} 반환.

    형태(웹/앱 등) 다음 단계에서 고르는 종류다: game(게임)|
    data-management(정보 관리)|commerce(쇼핑/결제)|content(콘텐츠/
    미디어)|work-tool(업무 도구)|community(커뮤니티/소셜)|
    education(교육)|custom(직접 입력). detail은 종류별 세부(게임
    장르, 관리 대상 데이터 등)이며 custom이면 직접 입력한 종류를
    적는다. 종류에 따라 UX 인터뷰 질문과 파생 후보가 달라진다.
    """
    interview = seed.get("interview") if isinstance(seed, dict) else None
    if not isinstance(interview, dict):
        return {"kind": "unset", "detail": ""}
    kind = interview.get("product_kind")
    kind = (PRODUCT_KIND_ALIASES.get(kind.strip().lower(), "unset")
            if isinstance(kind, str) else "unset")
    detail = interview.get("product_kind_detail")
    detail = detail.strip() if isinstance(detail, str) else ""
    return {"kind": kind, "detail": detail}


def product_kind_problems(interview):
    """interview.product_kind(_detail) 형식 문제 목록."""
    problems = []
    if not isinstance(interview, dict):
        return problems
    kind = interview.get("product_kind")
    if kind is not None and not (
            isinstance(kind, str)
            and kind.strip().lower() in PRODUCT_KIND_ALIASES):
        problems.append(
            f"값 오류: interview.product_kind={kind!r} "
            "(가능: game(게임)/data-management(정보 관리)/"
            "commerce(쇼핑/결제)/content(콘텐츠/미디어)/"
            "work-tool(업무 도구)/community(커뮤니티/소셜)/"
            "education(교육)/custom(직접 입력))")
    detail = interview.get("product_kind_detail")
    if detail is not None and not isinstance(detail, str):
        problems.append(
            f"타입 오류: interview.product_kind_detail={detail!r} "
            "(종류별 세부 문자열)")
    elif isinstance(detail, str) and (
            len(detail.strip()) > 100 or "\n" in detail):
        problems.append(
            "값 오류: interview.product_kind_detail은 한 줄 100자 "
            "이하로 적으세요 (종류별 세부)")
    normalized = normalize_product_kind({"interview": interview})
    if normalized["kind"] == "custom" and not normalized["detail"]:
        problems.append(
            "값 오류: interview.product_kind가 custom(직접 입력)이면 "
            "product_kind_detail에 종류를 직접 적으세요")
    return problems


def normalize_interview_preset(seed):
    """초보자 프리셋 정규화. 미지정·알 수 없는 값은 none.

    기록값은 none|beginner, 한글 표기(초보자)는 읽을 때만 인정한다.
    프리셋은 쉬운 모드+안전 기본값+질문 축소이며, 판정 기준·권한
    승인·위험 수용 기록은 그대로다.
    """
    interview = seed.get("interview") if isinstance(seed, dict) else None
    preset = interview.get("preset") if isinstance(interview, dict) else None
    if isinstance(preset, str):
        return _INTERVIEW_PRESET_ALIASES.get(preset.strip().lower(), "none")
    return "none"


def beginner_preset_problems(seed):
    """초보자 프리셋인데 안전 기본값·비용 상한을 벗어난 항목 목록."""
    if normalize_interview_preset(seed) != "beginner":
        return []
    def section(name):
        value = seed.get(name) if isinstance(seed, dict) else None
        return value if isinstance(value, dict) else {}
    autonomy = section("autonomy")
    permission = section("permission")
    implementation = section("implementation")
    cost = section("cost")
    pr = section("pr")
    pm = section("pm")
    problems = []

    def check(condition, message):
        if not condition:
            problems.append("초보자 프리셋 위반: " + message)

    check(normalize_interview_mode(seed) == "easy",
          "interview.mode는 easy(쉬운 모드)여야 합니다")
    check(autonomy.get("level") in ("ask", "gated"),
          "autonomy.level은 ask 또는 gated여야 합니다 (auto 금지)")
    check(autonomy.get("bypass_permissions") in (None, "forbidden"),
          "autonomy.bypass_permissions는 forbidden이어야 합니다")
    check(permission.get("sandbox") is True,
          "permission.sandbox는 true여야 합니다")
    check(permission.get("sandbox_auto_allow") in (None, False),
          "permission.sandbox_auto_allow는 false여야 합니다")
    check(permission.get("network") in ("ask", "deny"),
          "permission.network는 ask 또는 deny여야 합니다 (allow 금지)")
    check(bool(permission.get("deny_paths")),
          "permission.deny_paths가 비어 있으면 안 됩니다")
    check(bool(permission.get("deny_commands")),
          "permission.deny_commands가 비어 있으면 안 됩니다")
    check((pr.get("automation") or "none") in ("none", "draft"),
          "pr.automation은 none 또는 draft여야 합니다 "
          "(ready/auto-merge 금지)")
    check((pm.get("mode") or "none") in ("none", "basic"),
          "pm.mode는 none 또는 basic이어야 합니다 (full 금지)")
    check((cost.get("model_policy") or "inherit") in ("inherit", "single"),
          "cost.model_policy는 inherit여야 합니다 (tiered 금지)")
    check((cost.get("verification_model_tier") or "inherit") == "inherit",
          "cost.verification_model_tier는 inherit여야 합니다")
    max_turns = cost.get("max_turns")
    check(isinstance(max_turns, (int, float))
          and not isinstance(max_turns, bool)
          and 1 <= max_turns <= BEGINNER_MAX_TURNS,
          f"cost.max_turns는 1~{BEGINNER_MAX_TURNS} 사이로 명시해야 합니다")
    check(cost.get("require_cost_confirmation") is True,
          "cost.require_cost_confirmation은 true여야 합니다 "
          "(비용 상한 실행 전 확인 강제)")
    for key, limit in (
            ("ralph_max_iterations", BEGINNER_RALPH_MAX_ITERATIONS),
            ("ralph_max_attempts", BEGINNER_RALPH_MAX_ATTEMPTS)):
        value = implementation.get(key)
        check(isinstance(value, int) and not isinstance(value, bool)
              and 1 <= value <= limit,
              f"implementation.{key}는 1~{limit} 사이로 명시해야 합니다")
    orch = implementation.get("orchestration")
    orch = "off" if orch is False else orch
    check(orch in (None, "sequential", "off"),
          "implementation.orchestration은 sequential 또는 off여야 합니다 "
          "(external 금지)")
    # 디자인 선택 접기: 형태·종류는 기획 질문이라 유지하고, 종류 세부·
    # UX 깊이·디자인 스킬 선택은 기본값으로 고정해 묻지 않는다.
    check(normalize_ux_depth(seed) in ("simple", "not_applicable"),
          "interview.ux_depth는 간단 UX(simple)로 고정합니다 "
          "(상세 UX는 프리셋을 풀고 고르세요. 화면 없는 형태는 "
          "not_applicable)")
    check(normalize_ux_design_skill(seed)["mode"] == "auto",
          "interview.ux_design_skill은 auto(설치돼 있으면 참고, "
          "없으면 폴백)로 고정합니다")
    check(normalize_frontend_design_skill(seed)["mode"] == "auto",
          "interview.frontend_design_skill은 auto(설치돼 있으면 참고, "
          "없으면 폴백)로 고정합니다")
    check(normalize_code_map_tool(seed)["mode"] in ("unset", "none"),
          "interview.code_map_tool은 프리셋에서 묻지 않으므로 꺼짐"
          "(none)으로 고정합니다 (SpannerCG·내장 코드 지도는 프리셋을 "
          "풀고 고르세요)")
    kind = normalize_product_kind(seed)
    check(kind["kind"] == "custom" or not kind["detail"],
          "interview.product_kind_detail은 프리셋에서 묻지 않으므로 "
          "비우세요 (직접 입력(custom) 종류명만 예외)")
    return problems


def agent_is_verification(agent):
    """내장 reviewer와 verification: true로 표시한 역할만 검증 역할."""
    return isinstance(agent, dict) and (
        agent.get("name") == "reviewer"
        or agent.get("verification") is True)


def agent_model_for(agent, seed, warnings=None):
    """에이전트 frontmatter model 값. 승인 없는 상향은 inherit."""
    agent = agent if isinstance(agent, dict) else {}
    policy = normalize_model_policy(seed)
    name = agent.get("name") or "reviewer"
    if (agent_is_verification(agent)
            and policy["verification_model_tier"] != "inherit"):
        if policy["verification_upgrade_approved"]:
            return MODEL_TIERS[policy["verification_model_tier"]]
        if warnings is not None:
            warnings.append(
                f"검증 역할 {name} 모델 상향"
                f"({policy['verification_model_tier']})은 명시 승인 기록"
                "(cost.model_upgrade_approval scope=verification/all)이 "
                "없거나 불완전해 현재 모델 상속(inherit)으로 되돌립니다. "
                "상위 모델을 쓰려면 인터뷰에서 승인받고 seed에 기록하세요.")
        if policy["effective_model_policy"] != "tiered":
            return "inherit"
        # tiered 자체는 승인됐으므로 아래 티어 매핑까지만 허용한다.
    if policy["effective_model_policy"] == "tiered":
        tier = agent.get("model_tier", "standard")
        if tier not in MODEL_TIERS:
            if warnings is not None:
                warnings.append(
                    f"에이전트 {name}: 알 수 없는 model_tier={tier!r} — "
                    f"현재 모델 상속(inherit)으로 대체합니다 "
                    f"(가능: {sorted(MODEL_TIERS)})")
            return "inherit"
        return MODEL_TIERS[tier]
    if policy["model_policy"] == "tiered" and warnings is not None:
        warnings.append(
            "모델 티어 구분(tiered)은 현재 모델보다 상위 모델을 쓸 수 "
            "있어 명시 승인 기록(cost.model_upgrade_approval "
            "scope=tiered/all)이 필요합니다. 승인 없으면 현재 모델 "
            "상속(inherit)으로 되돌립니다.")
    return "inherit"

def validate_pm_section(pm, label="pm"):
    """pm 섹션 열거·타입 검증. (errors, warnings) 반환."""
    errors, warnings = [], []
    if pm is None:
        return errors, warnings
    if not isinstance(pm, dict):
        return [f"타입 오류: {label}은(는) 맵이어야 합니다 (현재: {type(pm).__name__})"], warnings
    mode = pm.get("mode", "none")
    if mode not in PM_MODES:
        errors.append(f"값 오류: {label}.mode={mode!r} (가능: {list(PM_MODES)})")
    report_path = pm.get("report_path")
    if report_path is not None:
        if not isinstance(report_path, str) or not report_path.strip():
            errors.append(f"타입 오류: {label}.report_path는 비어 있지 않은 문자열이어야 합니다 "
                          f"(현재: {report_path!r})")
        elif os.path.isabs(report_path) or report_path.startswith("~") \
                or ".." in report_path.replace("\\", "/").split("/"):
            errors.append(f"경로 오류: {label}.report_path={report_path!r} — "
                          "프로젝트 안 상대경로여야 합니다 (절대경로/.. 금지)")
    legacy = [f for f in PM_LEGACY_DASHBOARD_FIELDS if f in pm]
    if legacy:
        warnings.append(
            f"구버전 필드 무시: {label}의 "
            + ", ".join(legacy)
            + "는 v0.9.7에서 대시보드 세션 시작 자동실행이 제거돼 더 이상 "
              "쓰이지 않습니다. 값과 무관하게 무시하니 seed에서 지워 "
              "정리하세요. 로컬 서버 자동 실행은 pm.dashboard_server"
              "(auto/off)로 정합니다.")
    nag = pm.get("nag_on_start")
    if nag is False:
        nag = "off"
    if nag is not None and nag not in PM_NAG_ON_START:
        errors.append(f"값 오류: {label}.nag_on_start={nag!r} "
                      f"(가능: {list(PM_NAG_ON_START)} — off=끔, "
                      "summary=한 줄 요약(선권고), detail=항목 목록까지)")
    dashboard_server = pm.get("dashboard_server")
    if dashboard_server is False:
        dashboard_server = "off"
    if dashboard_server is not None \
            and dashboard_server not in PM_DASHBOARD_SERVER:
        errors.append(
            f"값 오류: {label}.dashboard_server={dashboard_server!r} "
            f"(가능: {list(PM_DASHBOARD_SERVER)} — auto=세션 시작 시 "
            "로컬 서버 자동 실행(기본, 브라우저는 열지 않음), "
            "off=자동 실행 안 함)")
    warn_days = pm.get("overdue_warn_days")
    if warn_days is not None and (isinstance(warn_days, bool)
                                  or not isinstance(warn_days, int)
                                  or not 0 <= warn_days <= 365):
        errors.append(f"타입/값 오류: {label}.overdue_warn_days는 0~365 사이 정수여야 합니다 "
                      f"(현재: {warn_days!r})")
    return errors, warnings


def validate_requirements_pm(reqs, pm_mode):
    """spec-seed requirements의 PM 필드 검증. (errors, warnings) 반환.

    정책: 날짜 형식·상태 열거·타입 오류는 거부(errors). basic/full 모드에서
    must 우선순위 REQ의 owner/due/milestone 누락은 경고(warnings)로만 알리고
    렌더는 진행한다 — 누락 목록은 pm_report가 계속 보여준다.
    """
    errors, warnings = [], []
    seen_ids = set()
    for idx, req in enumerate(reqs or [], 1):
        if not isinstance(req, dict):
            continue  # id/title 검증은 호출자가 한다
        rid = req.get("id") or f"requirements[{idx}]"
        if req.get("id") in seen_ids:
            errors.append(f"중복 REQ id: {req.get('id')!r} — 요구사항 id는 유일해야 합니다")
        seen_ids.add(req.get("id"))
        for field in ("priority", "owner", "milestone"):
            value = req.get(field)
            if value is not None and (not isinstance(value, str) or not value.strip()):
                errors.append(f"타입 오류: {rid}.{field}은(는) 비어 있지 않은 문자열이어야 합니다 "
                              f"(현재: {value!r})")
        # v0.10.0: acceptance는 구조화 AC 목록이 기본형이고 구형 문자열도
        # 정규화 호환한다. 세부 형식·ID 연결 검사는 req_check가 맡는다.
        acceptance = req.get("acceptance")
        if acceptance is not None:
            ok = (isinstance(acceptance, str) and acceptance.strip()) or (
                isinstance(acceptance, dict) and acceptance) or (
                isinstance(acceptance, list) and acceptance and all(
                    (isinstance(x, str) and x.strip())
                    or (isinstance(x, dict) and x) for x in acceptance))
            if not ok:
                errors.append(
                    f"타입 오류: {rid}.acceptance은(는) 구조화 AC 목록"
                    f"({{id, format, ...}}) 또는 구형 문자열이어야 합니다 "
                    f"(현재: {acceptance!r})")
        bdd = req.get("bdd")
        if bdd is not None and not isinstance(bdd, (dict, str)):
            errors.append(f"타입 오류: {rid}.bdd는 {{decision, rationale}} "
                          f"맵이어야 합니다 (현재: {bdd!r})")
        due = req.get("due")
        if due is not None and parse_due_date(due) is None:
            errors.append(f"형식 오류: {rid}.due={due!r} — YYYY-MM-DD 형식의 실제 날짜여야 합니다")
        status = req.get("status")
        if status is not None and normalize_status(status) not in REQ_STATUSES:
            errors.append(f"값 오류: {rid}.status={status!r} "
                          f"(가능: {list(REQ_STATUSES)}, 레거시 pending은 todo로 매핑)")
        derived = req.get("derived_from")
        if derived is not None:
            ok = (isinstance(derived, str) and derived.strip()) or (
                isinstance(derived, list) and derived and all(
                    isinstance(x, str) and x.strip() for x in derived))
            if not ok:
                errors.append(
                    f"형식 오류: {rid}.derived_from은(는) 비어 있지 않은 "
                    f"문자열 또는 문자열 목록이어야 합니다 (현재: {derived!r})")
        estimate = req.get("estimate")
        if estimate is not None:
            ok = (isinstance(estimate, (int, float)) and not isinstance(estimate, bool)
                  and estimate > 0) or (isinstance(estimate, str) and estimate.strip())
            if not ok:
                errors.append(f"타입/값 오류: {rid}.estimate는 양수 또는 비어 있지 않은 "
                              f"문자열이어야 합니다 (현재: {estimate!r})")
        if pm_mode in ("basic", "full") and req.get("priority") == "must":
            missing = [f for f in ("owner", "due", "milestone") if not req.get(f)]
            if missing:
                warnings.append(
                    f"PM 필드 누락: {rid} (priority=must)에 {', '.join(missing)}이(가) 없습니다. "
                    f"pm.mode={pm_mode}에서는 담당·기한·마일스톤 지정을 권장합니다 "
                    "(경고만 하고 렌더는 진행 — pm_report의 미정 목록에 표시됩니다).")
    return errors, warnings


VALID_PERSPECTIVES = {"기획", "개발자", "인프라", "품질", "보안", "설계자",
                      "디자인", "감리", "데이터", "운영",
                      "planning", "developer", "infrastructure",
                      "quality", "security", "architect",
                      "design", "audit", "data", "operations"}


def validate_rejected_suggestions(rejected):
    """spec-seed rejected_suggestions 형식 검증. errors 목록 반환.

    거절한 확장 제안 기록({title, perspective, reason})이 있어야 같은
    제안을 반복하지 않는다. 없으면(None) 하위 호환으로 통과한다.
    """
    errors = []
    if rejected is None:
        return errors
    if not isinstance(rejected, list):
        return ["형식 오류: rejected_suggestions는 "
                "{title, perspective, reason} 목록이어야 합니다"]
    for idx, item in enumerate(rejected):
        ok = isinstance(item, dict) \
            and isinstance(item.get("title"), str) and item["title"].strip() \
            and isinstance(item.get("reason"), str) and item["reason"].strip() \
            and (item.get("perspective") is None
                 or str(item["perspective"]) in VALID_PERSPECTIVES)
        if not ok:
            errors.append(
                f"형식 오류: rejected_suggestions[{idx}]는 "
                "{title, perspective(기획/개발자/설계자/인프라/품질/보안/"
                "디자인/감리/데이터/운영), "
                f"reason}}이어야 합니다 (현재: {item!r})")
    return errors


def validate_perspective_reviews(reviews, known_req_ids=None):
    """spec-seed perspective_reviews 최소형 검증. errors 목록 반환.

    {perspective, status(reviewed|not_applicable), reason, requirements}
    만 허용한다. reviewer 등 그 외 필드는 거부한다 — AI가 관점을
    연기한 기록이 실제 담당자 승인으로 읽히면 안 된다. 실제 승인은
    approver/approval_evidence 체계가 맡는다. 없으면(None) 통과한다.
    """
    import _spec_schema as schema
    errors = []
    if reviews is None:
        return errors
    if not isinstance(reviews, list):
        return ["형식 오류: perspective_reviews는 {perspective, status, "
                "reason, requirements} 목록이어야 합니다"]
    seen = set()
    for idx, item in enumerate(
            schema.normalize_perspective_reviews(reviews)):
        label = f"perspective_reviews[{idx}]"
        if item["perspective"] is None or \
                item["status"] not in schema.REVIEW_STATUSES:
            errors.append(
                f"형식 오류: {label}의 perspective/status가 올바르지 "
                f"않습니다 (perspective={item.get('perspective_raw')!r}, "
                f"status={item['status']!r}). perspective는 기획/개발자/"
                "설계자/인프라/품질/보안/디자인/감리/데이터/운영, "
                "status는 reviewed|not_applicable로 적으세요")
            continue
        if item["extra_keys"]:
            errors.append(
                f"형식 오류: {label}에 허용되지 않는 필드가 있습니다: "
                f"{', '.join(item['extra_keys'])}. perspective_reviews는 "
                "최소형 {perspective, status, reason, requirements}만 "
                "허용합니다 (reviewer 금지 — AI 검토 기록을 실제 승인으로 "
                "오인하게 합니다)")
        if item["perspective"] in seen:
            errors.append(
                f"중복 오류: {label} 관점 "
                f"{schema.PERSPECTIVE_LABELS[item['perspective']]}"
                f"({item['perspective']}) 기록이 중복됩니다")
        seen.add(item["perspective"])
        if item["status"] == "not_applicable" and (
                not item["reason"]
                or item["reason"].lower() in schema._NONE_ONLY_REASONS):
            errors.append(
                f"이유 누락: {label} "
                f"{schema.PERSPECTIVE_LABELS[item['perspective']]} 관점이 "
                "not_applicable인데 이유(reason)가 없거나 '해당 없음' "
                "단독입니다. 검토하지 않은 것과 해당 없는 것을 구분할 "
                "이유를 적으세요")
        if known_req_ids is not None:
            dangling = [r for r in item["requirements"]
                        if r not in known_req_ids]
            if dangling:
                errors.append(
                    f"참조 오류: {label} requirements가 존재하지 않는 "
                    f"REQ를 참조합니다: {', '.join(dangling)}")
    return errors


def validate_decisions(decisions):
    """spec-seed decisions 결정 로그 검증. errors 목록 반환.

    충돌이 있었거나 되돌리기 비싼 결정만 {id: DEC-001, topic, options,
    decision, rationale, decided_by, dissent}로 남긴다. 모든 결정에
    로그를 강제하지 않는다. 없으면(None) 통과한다.
    """
    import _spec_schema as schema
    errors = []
    if decisions is None:
        return errors
    if not isinstance(decisions, list):
        return ["형식 오류: decisions는 {id, topic, options, decision, "
                "rationale, decided_by, dissent} 목록이어야 합니다"]
    seen = set()
    for idx, item in enumerate(schema.normalize_decisions(decisions)):
        label = f"decisions[{idx}]"
        if not item.get("id") or not re.match(
                r"^DEC-[A-Za-z0-9][\w-]*$", item["id"]):
            errors.append(
                f"형식 오류: {label} id가 DEC- 접두 형식이 아닙니다: "
                f"{item.get('id')!r}")
            continue
        if item["id"] in seen:
            errors.append(f"중복 오류: 결정 ID {item['id']}가 중복됩니다")
        seen.add(item["id"])
        missing = [f for f in ("topic", "decision", "rationale",
                               "decided_by") if not item.get(f)]
        if missing:
            errors.append(
                f"형식 오류: {label} {item['id']}에 "
                f"{', '.join(missing)}가 없습니다. 충돌 결정은 선택지·"
                "결정·근거·결정권자를 함께 남겨야 나중에 재구성됩니다")
        for d in item["dissent"]:
            if d["perspective_raw"] is not None and \
                    d["perspective"] is None:
                errors.append(
                    f"형식 오류: {label} {item['id']} dissent의 "
                    f"perspective가 올바르지 않습니다: "
                    f"{d['perspective_raw']!r}")
            if not d["note"]:
                errors.append(
                    f"형식 오류: {label} {item['id']} dissent에 반대 "
                    "의견(note)이 없습니다")
    return errors


def check_write_path(project_dir, dest, label="쓰기 경로"):
    """쓰기 대상 실경로가 프로젝트 안인지 검사. 문제면 한국어 오류, 아니면 None.

    dest는 절대경로 또는 project_dir 기준 상대경로. 존재하는 가장 가까운
    조상(최종 파일 자체 포함)의 realpath로 판단하므로, 프로젝트 밖을
    가리키는 symlink는 거부하고 프로젝트 내부 symlink는 허용한다.
    """
    if not isinstance(dest, str) or not dest.strip() or "\x00" in dest:
        return f"경로 오류: {label}이(가) 비어 있거나 잘못됐습니다: {dest!r}"
    root = os.path.abspath(project_dir)
    joined = dest if os.path.isabs(dest) else os.path.join(root, dest)
    joined = os.path.normpath(joined)
    ancestor = joined
    while not os.path.lexists(ancestor):
        parent = os.path.dirname(ancestor)
        if parent == ancestor:
            break
        ancestor = parent
    real_root = os.path.realpath(root)
    real_ancestor = os.path.realpath(ancestor)
    # 조상 아래 남은 구간을 실경로에 붙여 최종 실경로를 추정한다.
    suffix = os.path.relpath(joined, ancestor)
    real_dest = real_ancestor if suffix == "." else os.path.normpath(
        os.path.join(real_ancestor, suffix))
    if real_dest != real_root and not real_dest.startswith(real_root + os.sep):
        return (f"경로 탈출 거부: {label}={dest!r} — 심볼릭 링크 또는 경로가 "
                f"프로젝트 밖({real_dest})을 가리킵니다. 프로젝트 안 경로로 "
                "지정하거나 symlink를 제거하세요.")
    return None


def parse_approved_at(value):
    """approved_at(날짜/ISO 일시)을 date로. 형식이 틀리면 None."""
    parsed = parse_due_date(value)
    if parsed is not None:
        return parsed
    if isinstance(value, str):
        text = value.strip()
        m = re.match(r"^(\d{4}-\d{2}-\d{2})[T ](\d{2}):(\d{2})"
                     r"(?::(\d{2}))?(?:\.\d+)?(?:Z|[+-]\d{2}:?\d{2})?$", text)
        if m:
            try:
                datetime.time(int(m.group(2)), int(m.group(3)),
                              int(m.group(4) or 0))
                return datetime.date.fromisoformat(m.group(1))
            except ValueError:
                return None
    return None


RISK_TARGETS = ("auto-merge", "sandbox-off", "deny-empty",
                "deny-paths-empty", "deny-commands-empty",
                "network-allow", "bypass-permissions")
RISK_MIGRATION = ("구조화 형식으로 바꾸세요. 예: risk_acceptance: "
                  "[{target: auto-merge, accepted: true, "
                  "reason: \"수용 사유를 10자 이상\"}] "
                  f"(target 가능: {list(RISK_TARGETS)})")


def validate_risk_acceptance(interview):
    """(errors, accepted_targets) 반환. 구조화 항목만 인정한다.

    문자열 substring/부정문 통과를 막기 위해 구버전 문자열·맵 형식은
    마이그레이션 안내와 함께 거부한다. accepted: false 항목은 기록으로
    허용하되 수용으로 세지 않는다.
    """
    errors, accepted = [], set()
    acceptance = (interview or {}).get("risk_acceptance")
    if acceptance is None:
        return errors, accepted
    if not isinstance(acceptance, list):
        return [f"risk_acceptance 형식 오류: 목록이어야 합니다 "
                f"(현재: {type(acceptance).__name__}). {RISK_MIGRATION}"], accepted
    seen = set()
    for i, item in enumerate(acceptance):
        if not isinstance(item, dict):
            errors.append(
                f"risk_acceptance 형식 오류: [{i}]는 {{target, accepted, reason}} "
                f"맵이어야 합니다 (현재: {item!r}). 구버전 문자열 항목은 "
                f"인정하지 않습니다. {RISK_MIGRATION}")
            continue
        target = item.get("target")
        if target not in RISK_TARGETS:
            errors.append(f"risk_acceptance 형식 오류: [{i}].target={target!r} "
                          f"(가능: {list(RISK_TARGETS)})")
            continue
        if target in seen:
            errors.append(f"risk_acceptance 중복: target={target} 항목이 두 번 있습니다")
        seen.add(target)
        flag = item.get("accepted")
        if not isinstance(flag, bool):
            errors.append(f"risk_acceptance 형식 오류: [{i}].accepted는 "
                          f"true/false여야 합니다 (현재: {flag!r})")
            continue
        reason = item.get("reason")
        if flag:
            if not isinstance(reason, str) or len(reason.strip()) < 10:
                errors.append(f"risk_acceptance 형식 오류: [{i}] ({target}) "
                              "reason(수용 사유)이 10자 이상이어야 합니다")
                continue
            accepted.add(target)
    return errors, accepted


def risk_accepted(interview, *targets):
    """구조화 risk_acceptance에 해당 target 수용이 있는지."""
    _, accepted = validate_risk_acceptance(interview)
    return any(t in accepted for t in targets)


APPROVAL_EVIDENCE_TYPES = ("git-commit", "pr", "codeowners")
_EVIDENCE_REF_RE = re.compile(r"^[^\s\x00-\x1f\x7f]{1,500}$")


def validate_approval_evidence(evidence, label="interview.approval_evidence"):
    """승인 외부 증거 형식 검증. 문제 문자열 목록 반환 (빈 목록이면 유효).

    evidence는 {type: git-commit|pr|codeowners, ref: "..."} 맵이다.
    ref는 비어 있지 않고 공백이 없어야 하며, URL이면 https만 허용한다.
    이 검사는 참조의 형식만 본다 — 참조 대상이 실제로 존재하는지,
    승인자가 실제로 승인했는지는 코드로 확인할 수 없으므로 사람이
    외부 시스템(git/PR/CODEOWNERS)에서 대조해야 한다.
    """
    if not isinstance(evidence, dict):
        return [f"{label} 형식 오류: {{type, ref}} 맵이어야 합니다 "
                f"(현재: {evidence!r}). 예: approval_evidence: "
                "{type: pr, ref: \"https://github.com/org/repo/pull/123\"} "
                f"(type 가능: {list(APPROVAL_EVIDENCE_TYPES)})"]
    problems = []
    ev_type = evidence.get("type")
    if ev_type not in APPROVAL_EVIDENCE_TYPES:
        problems.append(f"{label}.type 값 오류: {ev_type!r} "
                        f"(가능: {list(APPROVAL_EVIDENCE_TYPES)})")
    ref = evidence.get("ref")
    if not isinstance(ref, str) or not _EVIDENCE_REF_RE.match(ref.strip()) \
            or ref != ref.strip():
        problems.append(f"{label}.ref 형식 오류: {ref!r} — 비어 있지 않고 "
                        "공백이 없는 참조여야 합니다 (커밋 SHA, PR URL/#번호, "
                        "CODEOWNERS 경로 등)")
    elif "://" in ref and not ref.startswith("https://"):
        problems.append(f"{label}.ref 형식 오류: {ref!r} — URL이면 "
                        "https만 허용합니다")
    return problems


def approval_evidence_offline(evidence, project_dir="."):
    """오프라인으로 가능한 승인 증거 실존 확인. (problems, warnings) 반환.

    git-commit은 로컬 저장소에 커밋이 실존하는지, codeowners는 참조
    파일이 실존하는지 본다. pr은 네트워크가 필요해 확인 불가로 고지한다.
    승인자가 실제로 승인했는지는 여전히 사람이 대조해야 한다.
    """
    problems, warnings = [], []
    if validate_approval_evidence(evidence):
        return problems, warnings  # 형식 오류는 기존 검사가 맡는다
    ev_type, ref = evidence.get("type"), evidence.get("ref", "")
    if ev_type == "git-commit":
        if not re.fullmatch(r"[0-9a-fA-F]{7,40}", ref):
            problems.append(
                f"approval_evidence git-commit ref가 커밋 SHA 형식이 "
                f"아닙니다: {ref!r}")
            return problems, warnings
        try:
            r = subprocess.run(
                ["git", "-C", project_dir, "cat-file", "-e",
                 ref + "^{commit}"],
                capture_output=True, text=True, encoding="utf-8",
                timeout=10)
            inside = subprocess.run(
                ["git", "-C", project_dir, "rev-parse",
                 "--is-inside-work-tree"],
                capture_output=True, text=True, encoding="utf-8",
                timeout=10)
        except Exception as e:
            warnings.append(
                f"approval_evidence 커밋 실존을 확인하지 못했습니다 ({e})")
            return problems, warnings
        if inside.returncode != 0:
            warnings.append(
                "approval_evidence git-commit 실존 확인 불가: "
                "git 저장소가 아닙니다 (사람이 대조하세요)")
        elif r.returncode != 0:
            problems.append(
                f"approval_evidence 커밋이 로컬 저장소에 없습니다: {ref} "
                "— 실존하는 승인 커밋으로 고치세요")
    elif ev_type == "codeowners":
        rel = ref.split("#", 1)[0]
        if "://" not in rel and not os.path.exists(
                os.path.join(project_dir, rel)):
            problems.append(
                f"approval_evidence CODEOWNERS 파일이 없습니다: {ref}")
    elif ev_type == "pr":
        warnings.append(
            "approval_evidence PR 실존·승인 여부는 오프라인으로 확인할 "
            "수 없습니다 (사람이 대조하세요)")
    return problems, warnings


def validate_approval(approval, today=None):
    """spec-seed approval 기록 검증. 문제 문자열 목록 반환 (빈 목록이면 유효)."""
    problems = []
    if not isinstance(approval, dict):
        return ["approval 섹션이 없습니다"]
    approver = approval.get("approver")
    if not isinstance(approver, str) or not approver.strip():
        problems.append("approval.approver(승인자)가 없습니다")
    approved_at = approval.get("approved_at")
    if approved_at is None or (isinstance(approved_at, str) and not approved_at.strip()):
        problems.append("approval.approved_at(승인 시각)이 없습니다")
    else:
        parsed = parse_approved_at(approved_at)
        if parsed is None:
            problems.append(f"approval.approved_at 형식 오류: {approved_at!r} "
                            "(YYYY-MM-DD 또는 ISO 8601 일시)")
        elif parsed > (today or datetime.date.today()):
            problems.append(f"approval.approved_at이 미래 날짜입니다: {approved_at!r} "
                            "— 승인일은 오늘 이후일 수 없습니다")
    scope = approval.get("scope")
    if scope is not None and not isinstance(scope, str) and not _is_str_list(scope):
        problems.append("approval.scope는 문자열 또는 문자열 목록이어야 합니다")
    evidence = approval.get("evidence")
    if evidence is not None:
        problems += validate_approval_evidence(evidence, "approval.evidence")
    return problems


class SeedError(Exception):
    """seed 파일 자체를 읽을 수 없을 때의 한국어 오류 (traceback 대신 표시)."""


def load_seed(path):
    """seed YAML을 읽어 dict로 반환. 없거나 비었거나 깨졌으면 SeedError."""
    if not path:
        raise SeedError("seed 파일 경로가 지정되지 않았습니다. harness-seed.yaml 경로를 인자로 주세요.")
    if not os.path.exists(path):
        raise SeedError(f"seed 파일을 찾을 수 없습니다: {path} — 경로를 확인하세요.")
    try:
        if os.path.getsize(path) == 0:
            raise SeedError(f"seed 파일이 비어 있습니다: {path} — 인터뷰 결과로 채운 뒤 다시 실행하세요.")
        seed = load_yaml_file(path)
    except SeedError:
        raise
    except OSError as e:
        raise SeedError(f"seed 파일을 읽을 수 없습니다: {path} ({e.strerror or e})")
    except Exception as e:
        raise SeedError(f"seed YAML 파싱 실패: {path} — 문법과 입력 상한을 확인하세요. ({e})")
    if seed is None:
        raise SeedError(f"seed 파일이 비어 있습니다: {path} — 인터뷰 결과로 채운 뒤 다시 실행하세요.")
    if not isinstance(seed, dict):
        raise SeedError(f"seed 최상위는 맵(키: 값)이어야 합니다: {path} (현재: {type(seed).__name__})")
    return seed


def open_question_dims(open_questions, weights):
    """open_questions에서 차원명이 명시된 항목의 차원 집합을 뽑는다."""
    dims = set()
    for item in open_questions or []:
        if isinstance(item, dict):
            dim = item.get("dimension")
            if dim in weights:
                dims.add(dim)
        elif isinstance(item, str):
            head = item.split(":", 1)[0].strip().strip("[]()")
            if head in weights:
                dims.add(head)
    return dims


def evaluate(clarity, weights, dim_min, open_questions=None):
    """(ambiguity, errors, warnings) 반환. clarity 누락/범위 오류도 errors에 담는다."""
    errors, warnings = [], []
    if clarity is not None and not isinstance(clarity, dict):
        return None, [f"clarity는 맵이어야 합니다 (현재: {type(clarity).__name__})"], warnings
    clarity = clarity or {}
    for dim in weights:
        if dim not in clarity:
            errors.append(f"clarity 누락: {dim}")
        elif isinstance(clarity[dim], bool) or not isinstance(clarity[dim], (int, float)) \
                or not 0.0 <= clarity[dim] <= 1.0:
            errors.append(f"clarity 범위 오류: {dim}={clarity[dim]!r}")
    if errors:
        return None, errors, warnings

    ambiguity = 1.0 - sum(clarity[d] * w for d, w in weights.items())

    # 게이트 차원 최소 점수: open_questions로 우회 불가
    for dim, minimum in dim_min.items():
        if clarity[dim] < minimum:
            errors.append(
                f"차원 최소 점수 실패: {dim} clarity={clarity[dim]} < {minimum} "
                "(게이트 차원은 open_questions로도 우회할 수 없습니다)")

    if ambiguity > GATE:
        weak = {d for d in weights if clarity[d] < WEAK}
        named = open_question_dims(open_questions, weights)
        unnamed = sorted(weak - named)
        if unnamed:
            errors.append(
                f"모호성 게이트 실패: ambiguity={ambiguity:.2f} > {GATE} — 인터뷰를 계속하세요. "
                f"강제 진행하려면 약한 차원을 open_questions에 '차원명: 내용' 형식으로 "
                f"전부 명시해야 합니다 (미명시: {', '.join(unnamed)})")
        elif weak:
            warnings.append(
                f"ambiguity={ambiguity:.2f} > {GATE}이지만 약한 차원"
                f"({', '.join(sorted(weak))})이 open_questions에 명시돼 강제 진행을 허용합니다")
    return ambiguity, errors, warnings


def _is_str_list(value):
    return isinstance(value, list) and all(isinstance(v, str) for v in value)


def _section(seed, name, errors):
    value = seed.get(name)
    if value is None:
        return {}
    if not isinstance(value, dict):
        errors.append(f"타입 오류: {name}은(는) 맵이어야 합니다 (현재: {type(value).__name__})")
        return {}
    return value


def validate_mcp_registry(registry):
    """mcp.registry(사내 미러 URL) 형식 검증. 문제 목록 반환.

    https만 허용하고 자격증명(user:pass@)·쿼리·프래그먼트·공백을
    거부한다 (seed/policy에 비밀이나 토큰이 기록되는 것을 막는다).
    """
    if registry is None:
        return []
    if not isinstance(registry, str) or not registry.strip() \
            or registry != registry.strip() \
            or any(c.isspace() for c in registry):
        return [f"형식 오류: mcp.registry={registry!r} — 공백 없는 https "
                "URL이어야 합니다 (예: https://npm-mirror.example.com/)"]
    parsed = urllib.parse.urlparse(registry)
    if parsed.scheme != "https" or not parsed.hostname:
        return [f"형식 오류: mcp.registry={registry!r} — https URL이어야 "
                "합니다 (사내 미러 주소, 예: https://npm-mirror.example.com/)"]
    if parsed.username or parsed.password:
        return [f"형식 오류: mcp.registry={registry!r} — URL에 자격증명을 "
                "넣을 수 없습니다 (seed/policy에 기록됩니다)"]
    if parsed.query or parsed.fragment:
        return [f"형식 오류: mcp.registry={registry!r} — 쿼리/프래그먼트는 "
                "쓸 수 없습니다 (토큰이 seed에 기록되는 것을 막습니다)"]
    return []


def mcp_registry_of(seed):
    """seed mcp.registry (유효한 https URL일 때만, 아니면 None)."""
    mcp = seed.get("mcp") if isinstance(seed, dict) else None
    registry = mcp.get("registry") if isinstance(mcp, dict) else None
    if registry and not validate_mcp_registry(registry):
        return registry
    return None


def apply_mcp_registry(entries, registry):
    """MCP 설정 dict들에 registry를 반영한 사본 반환.

    npx 명령에만 --registry=<url> 인자를 맨 앞에 넣는다 (npm이
    지원하는 방식이며 Claude .mcp.json과 Codex config.toml 양쪽에
    같은 args로 들어간다). 이미 --registry 인자가 있는 서버는
    서버별 명시를 존중해 건드리지 않는다. npx가 아닌 서버(url/
    로컬 명령)는 반영 대상이 아니다.
    """
    out = {}
    for name, config in (entries or {}).items():
        config = copy.deepcopy(config)
        if registry and isinstance(config, dict) \
                and config.get("command") == "npx":
            args = list(config.get("args") or [])
            if not any(isinstance(a, str) and
                       (a == "--registry" or a.startswith("--registry="))
                       for a in args):
                config["args"] = [f"--registry={registry}"] + args
        out[name] = config
    return out


def validate_seed_structure(seed):
    """seed 타입/열거/결정 기록 검증. (errors, warnings) 반환.

    errors가 있으면 렌더/검증을 거부해야 한다. warnings는 표시만 한다
    (approver/approved_at/interviewer 누락 등).
    """
    errors, warnings = [], []
    if not isinstance(seed, dict):
        return [f"seed 최상위는 맵이어야 합니다 (현재: {type(seed).__name__})"], warnings

    # version
    version = seed.get("version")
    if version is None:
        errors.append("필수 항목 누락: version (현재 지원: 1)")
    elif isinstance(version, bool) or not isinstance(version, int) or version != 1:
        errors.append(f"값 오류: version={version!r} (지원하는 값: 1)")

    for key in ("project", "topology", "autonomy", "permission", "verification"):
        if key not in seed:
            errors.append(f"필수 섹션 누락: {key}")

    project = _section(seed, "project", errors)
    topology = _section(seed, "topology", errors)
    stack = _section(seed, "stack", errors)
    autonomy = _section(seed, "autonomy", errors)
    permission = _section(seed, "permission", errors)
    verification = _section(seed, "verification", errors)
    traceability = _section(seed, "traceability", errors)
    team = _section(seed, "team", errors)
    cost = _section(seed, "cost", errors)
    mcp = _section(seed, "mcp", errors)
    memory = _section(seed, "memory", errors)
    interview = _section(seed, "interview", errors)
    pr = _section(seed, "pr", errors)
    pm = _section(seed, "pm", errors)
    implementation = _section(seed, "implementation", errors)

    # presets
    presets = seed.get("presets")
    if presets is None and seed.get("preset") is not None:
        presets = [seed["preset"]]
    if presets is not None:
        if not _is_str_list(presets):
            errors.append("타입 오류: presets는 문자열 목록이어야 합니다 (예: presets: [spring])")
        else:
            for name in presets:
                if name not in KNOWN_PRESETS:
                    errors.append(f"값 오류: presets={name!r} (가능: {sorted(KNOWN_PRESETS)})")

    # targets (대상 호스트): 없으면 구버전 seed → claude-code만으로 간주.
    # 있으면 비어 있지 않은 목록이어야 하고, 알 수 없는 값·중복은 거부한다.
    targets = seed.get("targets")
    if targets is not None:
        if isinstance(targets, str):
            errors.append(
                f"타입 오류: targets는 목록이어야 합니다. 문자열 하나가 아니라 "
                f"[{targets!r}]처럼 목록으로 적으세요. both는 "
                "[claude-code, codex]로 기록합니다.")
        elif not isinstance(targets, list):
            errors.append(f"타입 오류: targets는 목록이어야 합니다 (현재: {targets!r}, "
                          "예: targets: [claude-code, codex])")
        elif not targets:
            errors.append("값 오류: targets가 비어 있습니다 — claude-code/codex/opencode 중 "
                          "최소 하나를 적으세요 (both = [claude-code, codex]).")
        else:
            for item in targets:
                if item not in TARGET_HOSTS:
                    errors.append(f"값 오류: targets={item!r} (가능: {list(TARGET_HOSTS)}, "
                                  "both는 [claude-code, codex]로 기록)")
            seen_targets = set()
            for item in targets:
                if item in seen_targets:
                    errors.append(f"중복 값: targets에 {item!r}가 두 번 있습니다 — "
                                  "각 호스트는 한 번만 적으세요.")
                seen_targets.add(item)

    # 열거값
    enums = [
        ("project.type", project.get("type"), {"new", "existing"}),
        ("project.risk", project.get("risk"), {"normal", "high", "regulated", "sensitive-data"}),
        ("topology.kind", topology.get("kind"), {"single", "monorepo", "multi-repo-msa"}),
        ("autonomy.level", autonomy.get("level"), {"ask", "gated", "auto"}),
        ("autonomy.bypass_permissions", autonomy.get("bypass_permissions"),
         {"forbidden", "disposable-only"}),
        ("permission.network", permission.get("network"), {"allow", "ask", "deny"}),
        # 따옴표 없는 off는 YAML이 False로 읽으므로 off로 인정한다
        ("verification.tdd",
         "off" if verification.get("tdd") is False else verification.get("tdd"),
         set(TDD_MODES)),
        ("implementation.mode", implementation.get("mode"),
         set(IMPLEMENTATION_MODES)),
        # 따옴표 없는 off는 YAML이 False로 읽으므로 off로 인정한다
        ("implementation.cross_review",
         "off" if implementation.get("cross_review") is False
         else implementation.get("cross_review"),
         set(CROSS_REVIEW_MODES)),
        ("implementation.orchestration",
         "off" if implementation.get("orchestration") is False
         else implementation.get("orchestration"),
         set(ORCHESTRATION_MODES)),
        ("team.sharing", team.get("sharing"), {"personal", "project", "managed"}),
        ("cost.model_policy", cost.get("model_policy"), set(MODEL_POLICIES)),
        ("cost.verification_model_tier", cost.get("verification_model_tier"),
         set(VERIFICATION_MODEL_TIERS)),
    ]
    required_enums = {"topology.kind", "autonomy.level"}
    for label, value, allowed in enums:
        if value is None:
            if label in required_enums:
                errors.append(f"필수 항목 누락: {label} (가능: {sorted(allowed)})")
            continue
        if value not in allowed:
            errors.append(f"값 오류: {label}={value!r} (가능: {sorted(allowed)})")

    interview_mode = interview.get("mode")
    if interview_mode is not None and not (
            isinstance(interview_mode, str)
            and interview_mode.strip().lower() in _INTERVIEW_MODE_ALIASES):
        errors.append(
            f"값 오류: interview.mode={interview_mode!r} "
            "(가능: easy(쉬운 모드, 기본 권고)/expert(전문가 모드))")

    interview_preset = interview.get("preset")
    if interview_preset is not None and not (
            isinstance(interview_preset, str)
            and interview_preset.strip().lower()
            in _INTERVIEW_PRESET_ALIASES):
        errors.append(
            f"값 오류: interview.preset={interview_preset!r} "
            "(가능: none/beginner(초보자 프리셋))")
    interview_stage = interview.get("stage")
    if interview_stage is not None and not (
            isinstance(interview_stage, str)
            and interview_stage.strip().lower() in _STAGE_ALIASES):
        errors.append(
            f"값 오류: interview.stage={interview_stage!r} "
            "(가능: interview(인터뷰)/spec(스펙 확정)/"
            "implementation(구현)/verification(검증)/done(완료))")
    ux_depth = interview.get("ux_depth")
    if ux_depth is not None and not (
            isinstance(ux_depth, str)
            and ux_depth.strip().lower() in _UX_DEPTH_ALIASES):
        errors.append(
            f"값 오류: interview.ux_depth={ux_depth!r} "
            "(가능: simple(간단 UX, 선권고)/detailed(상세 UX)/"
            "not_applicable(화면 없는 형태))")
    errors += ux_design_skill_problems(interview)
    errors += code_map_tool_problems(interview)
    errors += product_kind_problems(interview)
    errors += beginner_preset_problems(seed)
    errors += platform_problems(seed)

    # 승인 기록이 불완전하면 렌더를 막지 않고 상향만 무효화해
    # 현재 모델 상속으로 되돌린다 (경고로 명시).
    warnings += model_upgrade_approval_problems(cost)

    if not isinstance(project.get("name"), str) or not project.get("name"):
        errors.append("필수 항목 누락/타입 오류: project.name (문자열)")

    # 불리언 타입
    bools = [
        ("permission.sandbox", permission.get("sandbox")),
        ("permission.sandbox_auto_allow", permission.get("sandbox_auto_allow")),
        ("verification.verify_script", verification.get("verify_script")),
        ("verification.ci_gate", verification.get("ci_gate")),
        ("verification.reviewer", verification.get("reviewer")),
        ("verification.tdd_confirmed", verification.get("tdd_confirmed")),
        ("implementation.mode_confirmed",
         implementation.get("mode_confirmed")),
        ("implementation.cross_review_confirmed",
         implementation.get("cross_review_confirmed")),
        ("implementation.orchestration_confirmed",
         implementation.get("orchestration_confirmed")),
        ("traceability.enabled", traceability.get("enabled")),
        ("traceability.req_id_required", traceability.get("req_id_required")),
        ("team.managed_settings", team.get("managed_settings")),
        ("cost.require_cost_confirmation",
         cost.get("require_cost_confirmation")),
        ("memory.enabled", memory.get("enabled")),
        ("topology.inherit_common", topology.get("inherit_common")),
    ]
    for label, value in bools:
        if value is not None and not isinstance(value, bool):
            errors.append(f"타입 오류: {label}은(는) true/false여야 합니다 (현재: {value!r})")

    # 문자열 목록 타입 (문자열 하나를 주면 글자 단위로 쪼개지는 사고 방지)
    str_lists = [
        ("permission.deny_paths", permission.get("deny_paths")),
        ("permission.deny_commands", permission.get("deny_commands")),
        ("verification.review_lenses", verification.get("review_lenses")),
        ("stack.languages", stack.get("languages")),
        ("stack.frameworks", stack.get("frameworks")),
    ]
    for label, value in str_lists:
        if value is None:
            continue
        if isinstance(value, str):
            errors.append(f"타입 오류: {label}은(는) 목록이어야 합니다. "
                          f"문자열 하나가 아니라 [{value!r}]처럼 목록으로 적으세요.")
        elif not _is_str_list(value):
            errors.append(f"타입 오류: {label}은(는) 문자열 목록이어야 합니다 (현재: {value!r})")

    # 숫자 타입
    numbers = [
        ("cost.max_turns", cost.get("max_turns")),
        ("memory.max_lines", memory.get("max_lines")),
        ("team.size", team.get("size")),
        ("verification.stop_hook_timeout_sec", verification.get("stop_hook_timeout_sec")),
    ]
    for label, value in numbers:
        if value is None:
            continue
        if isinstance(value, bool) or not isinstance(value, (int, float)) or value <= 0:
            errors.append(f"타입/값 오류: {label}은(는) 양수여야 합니다 (현재: {value!r})")

    # 랄프 보고 주기: --report-every 값이라 0(종료·중단 시에만)도 유효
    interval = implementation.get("ralph_report_interval")
    if interval is not None and (isinstance(interval, bool)
                                 or not isinstance(interval, int)
                                 or interval < 0):
        errors.append(
            "타입/값 오류: implementation.ralph_report_interval은(는) "
            f"0 이상 정수여야 합니다 (현재: {interval!r})")

    for key in ("ralph_max_iterations", "ralph_max_attempts"):
        cap = implementation.get(key)
        if cap is not None and (isinstance(cap, bool)
                                or not isinstance(cap, int) or cap < 1):
            errors.append(
                f"타입/값 오류: implementation.{key}은(는) "
                f"1 이상 정수여야 합니다 (현재: {cap!r})")

    # 문자열 스칼라
    for label, value in [
            ("stack.build_cmd", stack.get("build_cmd")),
            ("stack.test_cmd", stack.get("test_cmd")),
            ("stack.lint_cmd", stack.get("lint_cmd")),
            ("cost.context_policy", cost.get("context_policy")),
            ("traceability.ledger", traceability.get("ledger")),
            ("traceability.adr_dir", traceability.get("adr_dir")),
            ("topology.contract_dir", topology.get("contract_dir"))]:
        if value is not None and not isinstance(value, str):
            errors.append(f"타입 오류: {label}은(는) 문자열이어야 합니다 (현재: {value!r})")

    # services 형식
    services = topology.get("services")
    if services is not None:
        if not isinstance(services, list):
            errors.append("타입 오류: topology.services는 목록이어야 합니다 "
                          "(예: [{name: order, owner: team-a, path: services/order}])")
        else:
            for i, svc in enumerate(services):
                if not isinstance(svc, dict):
                    errors.append(f"타입 오류: topology.services[{i}]는 맵이어야 합니다 (현재: {svc!r})")
                    continue
                if not isinstance(svc.get("name"), str) or not svc.get("name"):
                    errors.append(f"필수 항목 누락: topology.services[{i}].name")
                for field in ("owner", "path"):
                    if svc.get(field) is not None and not isinstance(svc.get(field), str):
                        errors.append(f"타입 오류: topology.services[{i}].{field}은(는) 문자열이어야 합니다")

    # agents/skills 형식 + 이름 규칙
    for label, items, text_field in (("agents", seed.get("agents"), "role"),
                                     ("skills", seed.get("skills"), "purpose")):
        if items is None:
            continue
        if not isinstance(items, list):
            errors.append(f"타입 오류: {label}는 목록이어야 합니다")
            continue
        seen = set()
        for i, item in enumerate(items):
            if not isinstance(item, dict):
                errors.append(f"타입 오류: {label}[{i}]는 맵이어야 합니다 (현재: {item!r})")
                continue
            name = item.get("name")
            if not isinstance(name, str) or not name:
                errors.append(f"필수 항목 누락: {label}[{i}].name")
            elif not NAME_RE.match(name):
                errors.append(
                    f"이름 형식 오류: {label}[{i}].name={name!r} — 소문자·숫자·하이픈만, "
                    "첫 글자는 영숫자여야 합니다 (^[a-z0-9][a-z0-9-]*$). 경로 구분자·점·대문자는 쓸 수 없습니다.")
            elif name in seen:
                errors.append(f"중복 이름: {label}에 {name!r}가 두 번 있습니다")
            seen.add(name)
            if item.get(text_field) is not None and not isinstance(item.get(text_field), str):
                errors.append(f"타입 오류: {label}[{i}].{text_field}은(는) 문자열이어야 합니다")
            if label == "agents" and item.get("model_tier") is not None \
                    and not isinstance(item.get("model_tier"), str):
                errors.append(f"타입 오류: agents[{i}].model_tier는 문자열이어야 합니다")
            if label == "agents" and item.get("verification") is not None \
                    and not isinstance(item.get("verification"), bool):
                errors.append(f"타입 오류: agents[{i}].verification은 불리언이어야 합니다")

    # mcp.allowlist 형식
    allowlist = mcp.get("allowlist")
    if allowlist is not None:
        if not isinstance(allowlist, list):
            errors.append("타입 오류: mcp.allowlist는 목록이어야 합니다")
        else:
            for i, entry in enumerate(allowlist):
                if isinstance(entry, str):
                    continue
                if isinstance(entry, dict) and isinstance(entry.get("name"), str) and entry.get("name"):
                    if not (entry.get("command") or entry.get("url")):
                        errors.append(f"형식 오류: mcp.allowlist[{i}] ({entry.get('name')})에 "
                                      "command/args 또는 url이 필요합니다 (빈 설정 금지)")
                    continue
                errors.append(f"타입 오류: mcp.allowlist[{i}]는 서버 이름 문자열 또는 "
                              f"{{name, command, args}}/{{name, url}} 맵이어야 합니다 (현재: {entry!r})")

    errors += validate_mcp_registry(mcp.get("registry"))

    # --- PR 자동화 (pr) ---
    pr_automation = pr.get("automation", "none")
    if pr_automation not in PR_AUTOMATION_LEVELS:
        errors.append(f"값 오류: pr.automation={pr_automation!r} "
                      f"(가능: {list(PR_AUTOMATION_LEVELS)})")
        pr_automation = "none"
    merge_method = pr.get("merge_method", "squash")
    if merge_method not in PR_MERGE_METHODS:
        errors.append(f"값 오류: pr.merge_method={merge_method!r} "
                      f"(가능: {list(PR_MERGE_METHODS)})")
    for label, value in (("pr.base_branch", pr.get("base_branch")),
                         ("pr.branch_prefix", pr.get("branch_prefix"))):
        if value is None:
            continue
        if not isinstance(value, str) or not _BRANCH_RE.match(value) \
                or ".." in value or value.endswith(".lock"):
            errors.append(f"형식 오류: {label}={value!r} — 브랜치 이름 형식이어야 합니다 "
                          "(영숫자·점·하이픈·언더스코어·슬래시, 공백/.. 금지)")
    for label, value in (("pr.labels", pr.get("labels")),
                         ("pr.reviewers", pr.get("reviewers"))):
        if value is None:
            continue
        if isinstance(value, str):
            errors.append(f"타입 오류: {label}은(는) 목록이어야 합니다. "
                          f"문자열 하나가 아니라 [{value!r}]처럼 목록으로 적으세요.")
        elif not _is_str_list(value) or any(not v.strip() for v in value):
            errors.append(f"타입 오류: {label}은(는) 비어 있지 않은 문자열 목록이어야 합니다 "
                          f"(현재: {value!r})")
    for reviewer in pr.get("reviewers") or []:
        if isinstance(reviewer, str) and not _REVIEWER_RE.match(reviewer.strip()):
            errors.append(f"형식 오류: pr.reviewers 항목 {reviewer!r} — 플랫폼 사용자명 "
                          "또는 org/team 형식이어야 합니다 (GitLab은 사용자명)")
    if pr_automation in ("ready", "auto-merge") and not verification.get("ci_gate"):
        warnings.append("pr.automation이 ready/auto-merge인데 verification.ci_gate가 "
                        "꺼져 있습니다. CI 체크가 없으면 체크 대기가 바로 끝나거나 "
                        "실패할 수 있습니다.")
    if pr_automation == "auto-merge":
        # 3단계는 사람 승인 없이 머지되므로 위험 수용+승인자를 하드 게이트로 강제한다.
        if not risk_accepted(interview, "auto-merge"):
            errors.append(
                "PR 자동 머지 게이트: pr.automation=auto-merge인데 "
                "interview.risk_acceptance에 target=auto-merge, accepted=true인 "
                "구조화 위험 수용 항목이 없습니다. " + RISK_MIGRATION)
        approver = interview.get("approver", seed.get("approver"))
        if not (isinstance(approver, str) and approver.strip()):
            errors.append(
                "PR 자동 머지 게이트: pr.automation=auto-merge인데 "
                "interview.approver(승인자)가 없습니다. 자동 머지는 승인자 기록 없이는 "
                "렌더할 수 없습니다.")

    errors += deployment_problems(seed)

    # --- 요구사항 PM (pm) ---
    pm_errors, pm_warnings = validate_pm_section(
        seed.get("pm") if isinstance(seed.get("pm"), dict) else None)
    errors += pm_errors
    warnings += pm_warnings

    # --- 결정 기록 게이트 ---
    decisions = interview.get("decisions")
    if decisions is not None and not isinstance(decisions, list):
        errors.append("타입 오류: interview.decisions는 목록이어야 합니다")
        decisions = []
    decisions = decisions or []
    if not decisions:
        errors.append(
            "결정 기록 없음: interview.decisions가 비어 있습니다. 최소 permission/verification "
            "차원의 결정과 근거(rationale)를 기록해야 렌더할 수 있습니다.")
    else:
        for i, entry in enumerate(decisions):
            if not isinstance(entry, dict):
                errors.append(f"타입 오류: interview.decisions[{i}]는 맵이어야 합니다 "
                              "(dimension/decision/rationale)")
                continue
            rationale = entry.get("rationale")
            if rationale is not None and (not isinstance(rationale, str)
                                          or len(rationale.strip()) < 10):
                errors.append(
                    f"결정 근거 누락: interview.decisions[{i}]"
                    f"({entry.get('dimension')}) rationale(근거)이 10자 미만입니다 "
                    f"({rationale!r}). 왜 이 결정을 했는지 10자 이상 적으세요.")
        for dim in ("permission", "verification"):
            matched = [d for d in decisions
                       if isinstance(d, dict) and d.get("dimension") == dim]
            if not matched:
                errors.append(f"결정 근거 누락: interview.decisions에 {dim} 차원 결정이 없습니다. "
                              "권한·검증 결정은 근거 없이 렌더할 수 없습니다.")
            elif not any(isinstance(d.get("rationale"), str)
                         and len(d["rationale"].strip()) >= 10
                         for d in matched):
                errors.append(f"결정 근거 누락: {dim} 결정에 rationale(근거)이 비어 있습니다.")

    # --- 위험 수용 게이트 (구조화 항목만 인정) ---
    risk_format_errors, accepted_targets = validate_risk_acceptance(interview)
    errors += risk_format_errors
    risk_requirements = []  # (설명, 인정 target들)
    if permission.get("sandbox") is False:
        risk_requirements.append(
            ("permission.sandbox=false (샌드박스 끔)", ("sandbox-off",)))
    if not permission.get("deny_paths"):
        risk_requirements.append(
            ("permission.deny_paths 비어 있음",
             ("deny-empty", "deny-paths-empty")))
    if not permission.get("deny_commands"):
        risk_requirements.append(
            ("permission.deny_commands 비어 있음",
             ("deny-empty", "deny-commands-empty")))
    # 위험 조합: 승인 없음(auto+bypass 허용) + 네트워크 허용은 각각은
    # 허용 범위여도 조합하면 Codex가 승인 없이 외부 전송까지 가능해진다.
    if (autonomy.get("level") == "auto"
            and autonomy.get("bypass_permissions") == "disposable-only"
            and permission.get("network") == "allow"):
        risk_requirements.append(
            ("위험 조합 autonomy=auto + bypass=disposable-only + "
             "network=allow (승인 없음+네트워크 허용)",
             ("network-allow",)))
        risk_requirements.append(
            ("위험 조합 autonomy=auto + bypass=disposable-only + "
             "network=allow (승인 없음+네트워크 허용)",
             ("bypass-permissions",)))
    missing_risk = [desc for desc, targets in risk_requirements
                    if not any(t in accepted_targets for t in targets)]
    if missing_risk:
        errors.append(
            "위험 수용 명시 필요: " + ", ".join(missing_risk) +
            " — interview.risk_acceptance에 해당 target의 구조화 수용 항목이 "
            "있어야 렌더할 수 있습니다. " + RISK_MIGRATION)

    # --- 승인 메타데이터: approver/approved_at은 게이트 차원 결정의 승인 기록이라 거부 ---
    approver = interview.get("approver", seed.get("approver"))
    if not (isinstance(approver, str) and approver.strip()):
        errors.append("승인자 누락: interview.approver(승인자)가 비어 있습니다. "
                      "permission/verification 게이트 차원 결정은 승인자 기록 "
                      "없이는 렌더할 수 없습니다.")
    approved_at = interview.get("approved_at", seed.get("approved_at"))
    if approved_at is None or (isinstance(approved_at, str)
                               and not approved_at.strip()):
        errors.append("승인일 누락: interview.approved_at(승인일)이 비어 있습니다. "
                      "YYYY-MM-DD 형식으로 기록하세요.")
    else:
        parsed_approved = parse_approved_at(approved_at)
        if parsed_approved is None:
            errors.append(f"승인일 형식 오류: interview.approved_at={approved_at!r} "
                          "(YYYY-MM-DD 또는 ISO 8601 일시여야 합니다)")
        elif parsed_approved > datetime.date.today():
            errors.append(f"승인일 오류: interview.approved_at={approved_at!r}은(는) "
                          "미래 날짜입니다. 승인일은 오늘 이후일 수 없습니다.")
    interviewer = interview.get("interviewer", seed.get("interviewer"))
    if interviewer is None or (isinstance(interviewer, str)
                               and not interviewer.strip()):
        warnings.append("승인 메타데이터 누락: interview.interviewer이(가) 없습니다. "
                        "누가 인터뷰했는지 기록하는 것을 권장합니다.")
    risk_level = project.get("risk")
    high_risk = risk_level in ("high", "regulated", "sensitive-data")
    if high_risk and isinstance(interviewer, str) \
            and isinstance(approver, str) and interviewer.strip() \
            and interviewer.strip().casefold() == approver.strip().casefold():
        warnings.append(
            f"직무 분리 경고: project.risk={risk_level} 고위험인데 "
            "interviewer와 approver가 같습니다. 자기 승인이 되지 않게 "
            "승인자를 분리하세요 (경고라 차단은 아닙니다).")

    # --- 승인 외부 증거 게이트 ---
    # seed 안 approver/approved_at 기록만으로는 승인 증거가 부족하다.
    # 외부 시스템에 남는 증거(커밋/PR/CODEOWNERS) 참조를 연결하게 한다.
    evidence = interview.get("approval_evidence")
    pm_mode = pm.get("mode") or "none"
    if evidence is None:
        if pr_automation == "auto-merge" or pm_mode == "full" or high_risk:
            reasons = []
            if pr_automation == "auto-merge":
                reasons.append("pr.automation=auto-merge")
            if pm_mode == "full":
                reasons.append("pm.mode=full")
            if high_risk:
                reasons.append(f"project.risk={risk_level} (고위험)")
            errors.append(
                "승인 외부 증거 게이트: " + ", ".join(reasons) +
                "인데 interview.approval_evidence가 없습니다. seed 안 "
                "승인 기록만으로는 부족합니다 — 외부 증거 참조를 "
                "기록하세요. 예: approval_evidence: {type: pr, ref: "
                "\"https://github.com/org/repo/pull/123\"} "
                f"(type 가능: {list(APPROVAL_EVIDENCE_TYPES)}). "
                "구버전 seed도 같은 정책입니다.")
        else:
            warnings.append(
                "승인 외부 증거 없음: interview.approval_evidence가 없습니다. "
                "seed 안 승인 기록만으로는 증거가 부족하므로 외부 증거"
                "(git-commit/pr/codeowners) 참조 연결을 권장합니다. "
                "pr.automation=auto-merge, pm.mode=full, 고위험"
                "(project.risk high/regulated/sensitive-data)에서는 "
                "필수입니다.")
    else:
        errors += validate_approval_evidence(evidence)

    return errors, warnings


def render_pm_script(template_name, pm):
    """PM 생성 스크립트(pm_report/sync_issues) 템플릿에 pm 결정을 내장한다."""
    import json as _json
    template_path = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                 template_name)
    with open(template_path, encoding="utf-8") as f:
        template = f.read()
    normalized = normalize_pm(pm)
    return (template
            .replace("__PM_MODE__", normalized["mode"])
            .replace("__PM_CONFIG_JSON__",
                     _json.dumps(normalized, ensure_ascii=False, sort_keys=True)))


if __name__ == "__main__":
    print("usage: _gate.py — 직접 실행하는 도구가 아닙니다 (공유 모듈).")
    print("모호성 게이트(evaluate)와 seed 구조 검증(validate_seed_structure)을 제공합니다.")
    print("사용처: validate_seed.py, render_harness.py, render_specs.py, doctor.py")
    sys.exit(0)
