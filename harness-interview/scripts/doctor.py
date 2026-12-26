#!/usr/bin/env python3
"""Phase 5 Doctor: 생성된 하네스를 한 번에 점검한다.

검사: seed 게이트 재검증(clarity 재계산·게이트 차원 최소·decisions 근거·
구조화 risk_acceptance·승인자/승인일), manifest 존재/드리프트/항목 누락/
미적용 .new(현재 기대 본문과 해시가 맞는 거부 기록만 제외),
manifest에 없는 .new·추가 실행 파일 탐지, 보호 훅·verify.sh·create_pr.py·
nag_on_start.py 본문의 정책/템플릿 기대값 의미 대조(manifest 해시를
함께 고쳐도 본문이 다르면 FAIL; 의도적 수정은 .new 거부 기록으로 해소),
seed_sha256 대조(해시 비교는 CRLF/LF 줄바꿈 차이만 정규화해
Windows CRLF 체크아웃 거짓 FAIL을 막고, 실제 내용 변경은 FAIL 유지),
policy.json↔seed↔생성물 불일치(network/sandbox/verify/ci/managed/reviewer/PR 자동화/
요구사항 PM 모드·생성 스크립트·승인 기록/에이전트 모델 등), 훅 배선,
verify.sh 실행 권한, 메타데이터 예산, 컨텍스트 린트(지침 파일
줄 수 상한·깨진 내부 링크, WARN). PM 기한 초과는 WARN(FAIL 아님),
구조 불일치(생성물 누락/모드 불일치/full 승인 기록 없음)는 FAIL이다.
하위 폴더에서 실행하면 harness-seed.yaml 또는 .harness/manifest.yaml을
상향 탐색해 프로젝트 루트를 찾는다.
verify_script=false인 프로젝트는 verify.sh/Stop 훅이 없어도 정상으로 인정한다.

대상 호스트(seed/policy targets)별로 검사한다: claude-code면 CLAUDE.md/
.claude/settings.json/에이전트, codex면 AGENTS.md/.codex/config.toml
(TOML 파싱+매핑 대조)/.codex/hooks.json(파싱+훅 배선), opencode면
AGENTS.md/opencode.json(파싱+permission/mcp 대조)/
.opencode/plugins/harness.js(보호 훅·세션 배선 마커)를 본다. 선택하지
않은 호스트 잔존 파일이 있으면 WARN이다 (자동 삭제 대상 아님).
codex/opencode만인 프로젝트에 CLAUDE.md가 없어도, claude만인 프로젝트에
AGENTS.md가 없어도 FAIL이 아니다. 구버전 seed/policy에 targets가 없으면 claude-code만으로
간주한다. Codex 훅 git 루트 검사는 프로젝트 자체가 git 루트(.git 디렉터리/
worktree·submodule .git 파일)면 상위 레포가 있어도 FAIL로 보지 않는다.

변조 탐지 한계: seed+policy+manifest를 함께 일관되게 변조하면 doctor는
탐지할 수 없다 (기준 자체가 바뀌기 때문). 무결성이 중요하면 seed/policy를
버전 관리·서명·CI 같은 외부 기준으로 고정해야 한다. approval_evidence도
기록의 존재·형식만 검사한다 — 외부 증거가 실제로 존재하는지는 사람이
대조해야 한다.
대시보드 브라우저 자동 열기는 v0.9.7에서 제거됐다. 구버전 seed/policy의
pm.dashboard_on_start·dashboard_on_start_consent는 무시하고 WARN으로
정리를 안내하며, 기존 scripts/dashboard_on_start.py 생성본과
SessionStart 배선 잔존은 FAIL로 표시한다 (자동 삭제하지 않음).
pm.dashboard_server(auto 기본/off)가 켜진 basic/full에서는
SessionStart 로컬 서버 자동 실행 배선(--ensure-server)을 대조한다.
YAML 입력(seed/spec-seed/tasks/traceability/거부 기록)은 _yaml_guard 상한
(크기 1MiB/깊이 64/항목 100,000/문자열 100,000자, 앵커 폭주 포함)을 거친다.
"""
import argparse
import datetime
import glob as _glob
import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import os as _os
sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
from _pyversion import MIN_PYTHON, ensure_utf8_output, python_version_problem  # noqa: E402
from pathlib import Path
ensure_utf8_output()  # cp949 콘솔에서 em dash 등 출력 크래시 방지

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
try:
    from _yaml_guard import load_yaml_file
except Exception:  # _yaml_guard 없이 doctor만 복사된 경우 최소 폴백(상한 없음)
    try:
        import yaml as _yaml_mod
    except ImportError:
        import _yaml_lite as _yaml_mod

    def load_yaml_file(path):
        with open(path, encoding="utf-8") as f:
            return _yaml_mod.safe_load(f.read())

try:
    from render_harness import (KNOWN_MCP, SKILL_VERSION, build_policy,
                                codex_policy, opencode_policy,
                                plan as render_plan)
except Exception:  # 렌더러 없이 doctor만 복사된 경우
    SKILL_VERSION = None
    build_policy = None
    codex_policy = None
    opencode_policy = None
    render_plan = None
    KNOWN_MCP = {}

try:
    from _gate import (HARNESS_DIM_MIN, HARNESS_WEIGHTS, agent_model_for,
                       apply_mcp_registry, evaluate, mcp_registry_of,
                       normalize_model_policy, normalize_platform, normalize_pm,
                       normalize_status, normalize_targets, parse_due_date,
                       approval_evidence_offline, risk_accepted,
                       validate_approval, validate_approval_evidence,
                       validate_seed_structure)
except Exception:  # _gate 없이 doctor만 복사된 경우 최소 폴백
    def normalize_targets(seed):
        targets = seed.get("targets") if isinstance(seed, dict) else None
        if isinstance(targets, list):
            out = [t for t in targets if t in ("claude-code", "codex", "opencode")]
            if out:
                return list(dict.fromkeys(out))
        return ["claude-code"]
    def normalize_platform(seed):
        platform = seed.get("platform") if isinstance(seed, dict) else None
        provider = platform.get("provider") if isinstance(platform, dict) \
            else platform
        provider = str(provider or "github").lower()
        return {"provider": provider if provider in
                ("github", "gitlab", "none") else "github"}

    def normalize_pm(seed_or_pm):
        pm = seed_or_pm.get("pm") if isinstance(seed_or_pm, dict) else None
        pm = pm if isinstance(pm, dict) else {}
        return {"mode": pm.get("mode") or "none",
                "report_path": pm.get("report_path") or "docs/pm-report.md",
                "overdue_warn_days": pm.get("overdue_warn_days", 3),
                "nag_on_start": pm.get("nag_on_start")
                if pm.get("nag_on_start") in ("off", "summary", "detail")
                else "summary",
                "dashboard_server": pm.get("dashboard_server")
                if pm.get("dashboard_server") in ("auto", "off")
                else "auto"}

    def normalize_model_policy(seed_or_cost):
        cost = seed_or_cost.get("cost") if isinstance(seed_or_cost, dict) else None
        cost = cost if isinstance(cost, dict) else {}
        return {"model_policy": cost.get("model_policy") or "inherit",
                "effective_model_policy": "inherit",
                "verification_model_tier": cost.get("verification_model_tier") or "inherit",
                "effective_verification_model_tier": "inherit",
                "model_upgrade_approval": cost.get("model_upgrade_approval"),
                "model_upgrade_approval_problems": [],
                "tiered_approved": False,
                "verification_upgrade_approved": False}

    def agent_model_for(agent, seed, warnings=None):
        return "inherit"

    def normalize_status(value):
        return "todo" if value in (None, "", "pending") else str(value)

    def parse_due_date(value):
        try:
            return datetime.date.fromisoformat(str(value)[:10])
        except Exception:
            return None

    def validate_approval(approval):
        if not isinstance(approval, dict) or not approval.get("approver") \
                or not approval.get("approved_at"):
            return ["approval 기록 없음"]
        return []

    HARNESS_WEIGHTS = HARNESS_DIM_MIN = None
    evaluate = validate_seed_structure = None

    def mcp_registry_of(seed):
        mcp = seed.get("mcp") if isinstance(seed, dict) else None
        registry = mcp.get("registry") if isinstance(mcp, dict) else None
        return registry if isinstance(registry, str) and \
            registry.startswith("https://") else None

    def apply_mcp_registry(entries, registry):
        return entries

    def validate_approval_evidence(evidence, label="approval_evidence"):
        return [] if isinstance(evidence, dict) and evidence.get("ref") \
            else [f"{label} 없음"]

    def approval_evidence_offline(evidence, project_dir="."):
        return [], ["approval_evidence 오프라인 확인 불가 (_gate 없음)"]

    def risk_accepted(interview, *targets):
        acceptance = (interview or {}).get("risk_acceptance")
        return isinstance(acceptance, list) and any(
            isinstance(a, dict) and a.get("target") in targets
            and a.get("accepted") is True for a in acceptance)

NETWORK_TOOLS = ("WebFetch", "WebSearch")


def _config_hash(value):
    return hashlib.sha256(json.dumps(
        value, ensure_ascii=False, sort_keys=True,
        separators=(",", ":")).encode("utf-8")).hexdigest()


_BROAD_ALLOW_RE = re.compile(
    r"^(\*|mcp__\*.*|[A-Za-z][\w-]*\(\*{1,2}\)"
    r"|Bash\([^)]*:\*\)|WebFetch\(domain:\*\)"
    r"|(?:Edit|Write|Read)\(\*\*.*\)"
    r"|Bash|Edit|Write|WebFetch|WebSearch)$")


def broad_allow_entries(entries):
    """광역 allow 항목 (보존 기록이 있어도 상시 WARN 대상)."""
    return [e for e in entries or []
            if isinstance(e, str) and _BROAD_ALLOW_RE.match(e.strip())]


def _as_dict(value):
    return value if isinstance(value, dict) else {}


def _load_json_object(path, label, problems, oks):
    """JSON 객체 파일 로드. 문법·루트 타입 오류는 진단으로 남기고 None."""
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except Exception as e:
        problems.append(f"{label} 파싱 실패: {e}")
        return None
    if not isinstance(data, dict):
        problems.append(
            f"{label} 형식 오류: 최상위가 객체가 아닙니다 "
            f"({type(data).__name__}) — 재렌더하거나 파일을 고치세요")
        return None
    oks.append(f"{label} 파싱 OK")
    return data


def hook_syntax_problems(project_dir, hook_files):
    """생성 훅 파이썬 파일 구문 검사 (실행하지 않고 compile만)."""
    problems = []
    for rel in hook_files:
        if not rel.endswith(".py"):
            continue
        path = os.path.join(project_dir, rel)
        if not os.path.exists(path):
            continue
        try:
            with open(path, encoding="utf-8") as f:
                compile(f.read(), rel, "exec")
        except SyntaxError as e:
            problems.append(
                f"{rel} 구문 오류 (SyntaxError: {e.msg}, {e.lineno}행) "
                "— 훅이 실행되지 않습니다. 재렌더하세요")
        except (OSError, UnicodeDecodeError) as e:
            problems.append(f"{rel} 읽기 실패: {e} — 재렌더하세요")
    return problems


def find_root(start):
    """start에서 상향 탐색해 harness-seed.yaml/.harness/manifest.yaml이 있는 폴더 반환."""
    current = os.path.abspath(start)
    while True:
        if os.path.exists(os.path.join(current, "harness-seed.yaml")) or \
                os.path.exists(os.path.join(current, ".harness", "manifest.yaml")):
            return current
        parent = os.path.dirname(current)
        if parent == current:
            return os.path.abspath(start)
        current = parent


def sha256_file(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _sha256_line_ending_variants(data):
    """원본·LF 정규화·CRLF 정규화 해시 집합.

    Windows CRLF 체크아웃(autocrlf 등)으로 줄바꿈만 바뀐 텍스트가
    seed/policy/manifest 해시와 어긋나 거짓 FAIL이 되지 않게 한다.
    저장 해시가 LF 기준이든 CRLF 기준이든(렌더 시점 seed가 CRLF인
    경우) 양방향으로 맞춘다. 내용이 실제로 다르면 세 변형 모두
    어긋나므로 여전히 FAIL이다. 바이너리(NUL 포함·UTF-8 아님)는
    정규화하지 않고 원본 해시만 본다.
    """
    variants = {hashlib.sha256(data).hexdigest()}
    if b"\x00" in data:
        return variants
    try:
        data.decode("utf-8")
    except UnicodeDecodeError:
        return variants
    lf = data.replace(b"\r\n", b"\n")
    variants.add(hashlib.sha256(lf).hexdigest())
    variants.add(hashlib.sha256(lf.replace(b"\n", b"\r\n")).hexdigest())
    return variants


def sha256_file_matches(path, digest):
    """파일 해시가 digest와 줄바꿈(CRLF/LF) 차이 범위에서 일치하는지."""
    if not digest:
        return False
    return digest in _sha256_line_ending_variants(Path(path).read_bytes())


def sha256_text_matches(text, digest):
    """기대 본문 해시가 digest와 줄바꿈(CRLF/LF) 차이 범위에서 일치하는지."""
    if not digest:
        return False
    return digest in _sha256_line_ending_variants(text.encode("utf-8"))


def parse_manifest(path):
    info = {"skill_version": None, "seed_sha256": None, "files": {}, "pending": []}
    current = None
    in_pending = False
    for raw in Path(path).read_text(encoding="utf-8").splitlines(True):
        line = raw.strip()
        if line.startswith("skill_version:"):
            info["skill_version"] = line.split(":", 1)[1].strip()
        elif line.startswith("seed_sha256:"):
            info["seed_sha256"] = line.split(":", 1)[1].strip()
        elif line.startswith("pending:"):
            in_pending = True
            current = None
        elif line.startswith("- path:"):
            current = line.split(":", 1)[1].strip()
            in_pending = False
        elif line.startswith("sha256:") and current:
            info["files"][current] = line.split(":", 1)[1].strip()
        elif in_pending and line.startswith("- "):
            info["pending"].append(line[2:].strip())
    return info


def load_rejected(project_dir):
    path = os.path.join(project_dir, ".harness", "rejected.yaml")
    if not os.path.exists(path):
        return {}
    try:
        data = load_yaml_file(path)
    except Exception:
        return {}
    out = {}
    for entry in (data or {}).get("rejected") or [] if isinstance(data, dict) else []:
        if isinstance(entry, dict) and entry.get("path") and entry.get("sha256"):
            out[str(entry["path"])] = str(entry["sha256"])
    return out


COMMON_START_MARKER = "<!-- harness:common:start"
COMMON_END_MARKER = "<!-- harness:common:end -->"


def common_body(text):
    """CLAUDE.md/AGENTS.md 공통 본문 구간 추출 (마커 없으면 None)."""
    start = text.find(COMMON_START_MARKER)
    end = text.find(COMMON_END_MARKER)
    if start < 0 or end < 0 or end <= start:
        return None
    start = text.find("\n", start)
    if start < 0:
        return None
    return text[start + 1:end].strip("\n")


def parse_codex_config(path):
    """config.toml 파싱. tomllib가 없으면 핵심 키만 정규식으로 뽑는다."""
    with open(path, "rb") as f:
        raw = f.read()
    try:
        import tomllib
    except ImportError:
        tomllib = None
    if tomllib is not None:
        return tomllib.loads(raw.decode("utf-8"))
    text = raw.decode("utf-8", "ignore")
    data = {}
    for key in ("approval_policy", "sandbox_mode"):
        m = re.search(rf'^{key}\s*=\s*"([^"]*)"', text, re.M)
        if m:
            data[key] = m.group(1)
    m = re.search(r"\[sandbox_workspace_write\][^\[]*network_access\s*=\s*(true|false)",
                  text, re.S)
    if m:
        data["sandbox_workspace_write"] = {"network_access": m.group(1) == "true"}
    m = re.search(r"\[sandbox_workspace_write\][^\[]*writable_roots\s*=\s*\[([^\]]*)\]",
                  text, re.S)
    if m:
        data.setdefault("sandbox_workspace_write", {})["writable_roots"] = \
            re.findall(r'"([^"]*)"', m.group(1))
    servers = {}
    for m in re.finditer(r"\[mcp_servers\.([^\]]+)\]([^\[]*)", text):
        name = m.group(1).strip().strip('"')
        body = m.group(2)
        cmd = re.search(r'command\s*=\s*"([^"]*)"', body)
        args = re.search(r"args\s*=\s*\[([^\]]*)\]", body, re.S)
        servers[name] = {
            "command": cmd.group(1) if cmd else None,
            "args": re.findall(r'"([^"]*)"', args.group(1)) if args else [],
        }
    if servers:
        data["mcp_servers"] = servers
    return data


def expected_mcp_entries(seed):
    """seed mcp.allowlist → {이름: 설정} (경고 출력 없이, doctor 대조용)."""
    entries = {}
    allowlist = ((seed or {}).get("mcp") or {}).get("allowlist") or []
    for entry in allowlist:
        if isinstance(entry, dict) and entry.get("name"):
            entries[entry["name"]] = {k: v for k, v in entry.items() if k != "name"}
        elif isinstance(entry, str) and entry in KNOWN_MCP:
            entries[entry] = dict(KNOWN_MCP[entry])
    # mcp.registry가 있으면 npx args에 --registry가 반영된 상태가 기대값이다
    return apply_mcp_registry(entries, mcp_registry_of(seed or {}))


def sandbox_platform_note(system=None):
    """sandbox 설정(enabled)과 플랫폼 실제 강제(active)는 다르다.

    doctor는 설정 일관성만 검사할 수 있다. Windows에서는 Claude Code
    샌드박스가 비활성일 수 있어 설정이 켜져 있어도 실제 강제가 안 될
    수 있음을 안내한다. 그 외 플랫폼은 None.
    """
    if (system or platform.system()) != "Windows":
        return None
    return ("Windows에서는 sandbox 설정(enabled)이 켜져 있어도 실제 "
            "강제(active)가 미활성일 수 있습니다 — 세션 경고로 확인하고, "
            "강제가 필요하면 WSL 등 샌드박스 지원 환경이나 settings deny를 "
            "함께 쓰세요")


def _hook_command_name(command):
    """훅 명령의 첫 토큰(실행 파일)을 뽑는다."""
    if not isinstance(command, str) or not command.strip():
        return ""
    match = re.match(r'\s*(?:"([^"]+)"|\'([^\']+)\'|(\S+))', command)
    if not match:
        return ""
    return next(group for group in match.groups() if group)


def _hook_command_base(command):
    first = _hook_command_name(command)
    return first.replace("\\", "/").rstrip("/").rsplit("/", 1)[-1].lower()


def _probe_hook_command(argv, runner):
    return runner(
        argv, capture_output=True, text=True, encoding="utf-8",
        errors="replace", timeout=5)


def hook_command_problems(commands, which=None, runner=None, system=None):
    """훅 명령의 python3/python과 bash가 실제로 실행되는지 점검한다.

    생성 파일은 팀이 공유하는 산출물이라 렌더 머신의 절대 경로를 박지
    않는다. 대신 doctor가 PATH에서 찾은 후보를 직접 실행해 깨진 shim
    (pyenv 미설정, Microsoft Store 스텁 등)과 오래된 Python, Windows의
    WSL bash 런처를 경고한다. Claude Code와 Codex 훅 모두 같은 명령
    형태를 쓰므로 _hook_commands로 모은 전체를 검사한다.
    """
    which = which or shutil.which
    runner = runner or subprocess.run
    system = system or platform.system()
    problems = []
    seen = set()
    python_bases = ("python3", "python", "python3.exe", "python.exe")
    bash_bases = ("bash", "bash.exe")
    for command in commands or []:
        first = _hook_command_name(command)
        base = _hook_command_base(command)
        if base not in python_bases + bash_bases or base in seen:
            continue
        seen.add(base)
        resolved = which(first)
        if not resolved:
            if base in bash_bases:
                problems.append(
                    f"훅 명령의 {first}를 PATH에서 찾을 수 없습니다 — "
                    "Stop 훅이 실행되지 않습니다. Windows에서는 PATH에 "
                    "Git Bash의 bash가 필요합니다")
            else:
                problems.append(
                    f"훅 명령의 {first}를 PATH에서 찾을 수 없습니다 — "
                    "python3 별칭이 없으면 훅이 실행되지 않습니다. "
                    "Python 설치/별칭을 확인하세요")
            continue
        if base in bash_bases and system == "Windows":
            normalized = str(resolved).replace("\\", "/").lower()
            if ("/windows/system32/bash.exe" in normalized
                    or "/windowsapps/bash.exe" in normalized):
                problems.append(
                    f"훅 명령의 {first}가 WSL bash 런처({resolved})로 "
                    "해석됩니다 — Windows 경로의 Stop 훅을 실행하지 못할 수 "
                    "있습니다. PATH에 Git Bash의 bash를 먼저 두세요")
                continue
        try:
            result = _probe_hook_command([resolved, "--version"], runner)
        except Exception as exc:
            problems.append(
                f"훅 명령의 {first} 실행 확인에 실패했습니다 "
                f"({resolved} --version: {exc}) — 깨진 shim이거나 "
                "실행할 수 없는 파일일 수 있습니다")
            continue
        output = "\n".join(
            str(getattr(result, field, "") or "")
            for field in ("stdout", "stderr"))
        if getattr(result, "returncode", 1) != 0:
            detail = output.strip().splitlines()[0] if output.strip() else ""
            suffix = f": {detail}" if detail else ""
            problems.append(
                f"훅 명령의 {first} 실행에 실패했습니다 "
                f"({resolved} --version, exit "
                f"{getattr(result, 'returncode', '?')}{suffix}) — "
                "깨진 shim이면 실제 Python/Git Bash로 별칭과 PATH를 "
                "고치세요")
            continue
        if base in python_bases:
            match = re.search(r"Python\s+(\d+)\.(\d+)(?:\.(\d+))?",
                              output)
            if not match:
                problems.append(
                    f"훅 명령의 {first} 실행 결과를 Python 버전으로 "
                    f"확인할 수 없습니다 ({resolved} --version) — "
                    "깨진 shim일 수 있습니다")
                continue
            version = tuple(int(match.group(i) or 0) for i in (1, 2, 3))
            if version[:2] < MIN_PYTHON:
                problems.append(
                    f"훅 명령의 {first} 실행 버전이 "
                    f"{version[0]}.{version[1]}.{version[2]}로 "
                    f"Python {MIN_PYTHON[0]}.{MIN_PYTHON[1]} 이상 "
                    "요구에 미달합니다 — 실제 Python 3.8+로 별칭을 "
                    "고치세요")
        elif "bash" not in output.lower():
            problems.append(
                f"훅 명령의 {first} 실행 결과를 bash 버전으로 확인할 "
                f"수 없습니다 ({resolved} --version) — 깨진 shim이면 "
                "PATH에 Git Bash의 bash를 두세요")
    return problems


def _hook_commands(settings, codex_hooks):
    """settings/hooks.json에서 훅 command 문자열을 모은다."""
    commands = []

    def walk(node):
        if isinstance(node, dict):
            for key, value in node.items():
                if key == "command" and isinstance(value, str):
                    commands.append(value)
                else:
                    walk(value)
        elif isinstance(node, list):
            for item in node:
                walk(item)

    walk((settings or {}).get("hooks"))
    walk(codex_hooks)
    return commands

# 컨텍스트 린트 예산: 지침 파일은 매뉴얼이 아니라 지도여야 한다.
# 생성물 실측(CLAUDE/AGENTS 약 120줄, rules 20줄 안팎)이 자기 린트를
# 통과하도록 여유를 둔 상한이며, 초과·깨진 링크는 WARN이다 (FAIL 아님).
CONTEXT_LINE_BUDGETS = (
    ("CLAUDE.md", 300), ("AGENTS.md", 300),
    (".claude/rules/*.md", 200),
    (".claude/skills/*/SKILL.md", 200),
    (".agents/skills/*/SKILL.md", 200),
)
_MD_LINK_RE = re.compile(r"\[[^\]]*\]\(\s*<?([^)\s>]+)>?"
                         r"(?:\s+\"[^\"]*\")?\s*\)")


def context_lint_problems(project_dir):
    """지침 파일 줄 수 상한 초과·깨진 내부 링크 목록 (경고용)."""
    import urllib.parse
    problems = []
    for pattern, budget in CONTEXT_LINE_BUDGETS:
        for path in sorted(_glob.glob(os.path.join(project_dir, pattern))):
            rel = os.path.relpath(path, project_dir).replace(os.sep, "/")
            try:
                with open(path, encoding="utf-8", errors="ignore") as fh:
                    text = fh.read()
            except OSError:
                continue
            line_count = len(text.splitlines())
            if line_count > budget:
                problems.append(
                    f"컨텍스트 린트: {rel} {line_count}줄이 상한 "
                    f"{budget}줄을 넘습니다 — 지침은 지도 수준으로 줄이고 "
                    "상세는 docs/로 옮겨 링크하세요")
            for target in _MD_LINK_RE.findall(text):
                target = target.strip()
                if not target or target.startswith(("#", "//")) or \
                        re.match(r"^[A-Za-z][A-Za-z0-9+.-]*:", target):
                    continue  # 앵커·외부 URL·메일 링크는 검사 대상 아님
                link_path = urllib.parse.unquote(
                    target.split("#", 1)[0].split("?", 1)[0])
                if not link_path:
                    continue
                dest = os.path.normpath(os.path.join(
                    os.path.dirname(path), link_path))
                if not os.path.exists(dest):
                    problems.append(
                        f"컨텍스트 린트: {rel}의 내부 링크가 깨졌습니다: "
                        f"{target} — 대상 파일을 만들거나 링크를 고치세요")
    return problems


def codex_hook_git_mismatch(project_dir, which=None, runner=None):
    """Codex 훅의 git 최상위 기준 경로가 프로젝트와 어긋나면 그 루트 반환.

    훅 명령은 `git rev-parse --show-toplevel` 기준으로 경로를 잡는다.
    프로젝트 자체가 git 루트(.git 디렉터리, 또는 worktree/submodule의
    .git 파일)면 상위에 다른 레포가 있어도 최상위는 프로젝트 자신이므로
    어긋남이 아니다 (중첩 레포 거짓 FAIL 방지). 프로젝트가 루트가
    아닌데 상위 레포 안에 있으면 그 상위 루트를 반환한다.
    git이 있으면 rev-parse 결과를 우선하고, 없거나 실패하면(빈 .git 등)
    .git 존재를 상향 탐색하는 파일시스템 폴백으로 판정한다.
    """
    project_dir = os.path.abspath(project_dir)
    if os.path.exists(os.path.join(project_dir, ".git")):
        return None  # 자체가 루트 — 상위 .git은 무관하다
    which = which or shutil.which
    runner = runner or subprocess.run
    git = which("git")
    if git:
        env = {k: v for k, v in os.environ.items()
               if k not in ("GIT_DIR", "GIT_WORK_TREE")}
        try:
            result = runner(
                [git, "rev-parse", "--show-toplevel"], cwd=project_dir,
                capture_output=True, text=True, encoding="utf-8",
                errors="replace", timeout=5, env=env)
        except Exception:
            result = None
        if result is not None and getattr(result, "returncode", 1) == 0:
            toplevel = (getattr(result, "stdout", "") or "").strip()
            if toplevel:
                same = os.path.normcase(os.path.realpath(toplevel)) == \
                    os.path.normcase(os.path.realpath(project_dir))
                return None if same else toplevel
    ancestor = os.path.dirname(project_dir)
    while True:
        if os.path.exists(os.path.join(ancestor, ".git")):
            return ancestor
        parent = os.path.dirname(ancestor)
        if parent == ancestor:
            return None
        ancestor = parent


def code_map_problems(project_dir):
    """코드 지도(.harness/code-map.json)가 있을 때만 낡음·손상을 WARN.

    기본 꺼짐 선택 기능이라 없으면 침묵한다. 지도는 조언 전용이라
    어떤 경우에도 FAIL로 만들지 않는다.
    """
    map_path = os.path.join(project_dir, ".harness", "code-map.json")
    if not (os.path.isfile(map_path) or os.path.islink(map_path)):
        return []
    try:
        import code_map as _code_map
    except Exception:
        try:
            with open(map_path, encoding="utf-8") as f:
                json.load(f)
            return []
        except Exception as exc:
            return [f"코드 지도를 읽을 수 없습니다: {exc} "
                    "(조언 전용 — 재생성하거나 지우세요)"]
    data, error = _code_map.load_map(project_dir)
    if data is None:
        return [f"{error} (조언 전용 — 재생성하거나 지우세요)"]
    fresh, reason = _code_map.freshness(project_dir, data)
    if not fresh:
        return [f"{reason} (조언 전용 — code_map.py generate로 재생성)"]
    return []


def main(project_dir=".", today=None):
    root = find_root(project_dir)
    if os.path.abspath(project_dir) != root:
        print(f"프로젝트 루트 발견: {root} (하위 폴더에서 상향 탐색)")
    project_dir = root
    problems, oks, warns = [], [], []
    _py_problem = python_version_problem()
    if _py_problem:
        problems.append(f"Python 버전 미달: {_py_problem}")
    else:
        oks.append(f"Python 버전 충족 ({sys.version_info[0]}.{sys.version_info[1]}."
                   f"{sys.version_info[2]} >= {MIN_PYTHON[0]}.{MIN_PYTHON[1]})")

    def check(cond, ok_msg, bad_msg):
        (oks if cond else problems).append(ok_msg if cond else bad_msg)

    # --- seed ---
    seed_path = os.path.join(project_dir, "harness-seed.yaml")
    seed = None
    check(os.path.exists(seed_path), "harness-seed.yaml 있음", "harness-seed.yaml 없음")
    if os.path.exists(seed_path):
        try:
            seed = load_yaml_file(seed_path)
            if not isinstance(seed, dict):
                problems.append("harness-seed.yaml 파싱 실패: 최상위가 맵이 아님")
                seed = None
        except Exception as e:
            problems.append(f"harness-seed.yaml 파싱 실패: {e}")

    # --- seed 게이트 재검증 (렌더 시점 판정을 믿지 않는다) ---
    expected_plan = None
    if seed is not None and validate_seed_structure is not None:
        gate_errors, gate_warnings = validate_seed_structure(seed)
        interview = seed.get("interview") if isinstance(
            seed.get("interview"), dict) else {}
        ambiguity, eval_errors, eval_warnings = evaluate(
            interview.get("clarity"), HARNESS_WEIGHTS, HARNESS_DIM_MIN,
            interview.get("open_questions"))
        gate_errors += eval_errors
        gate_warnings += eval_warnings
        if gate_errors:
            for err in gate_errors:
                problems.append(f"seed 게이트 재검증 실패: {err}")
        else:
            oks.append(f"seed 게이트 재검증 통과 (ambiguity={ambiguity:.2f} 재계산, "
                       "게이트 차원 최소·decisions 근거·승인 기록 확인)")
        for warn in gate_warnings:
            warns.append(f"seed 게이트 재검증 경고: {warn}")
        if render_plan is not None:
            try:
                expected_plan = render_plan(seed, [])
            except Exception as e:
                problems.append(f"생성 기대값 계산 실패 (seed 형식 확인): {e}")

    # --- manifest (부재는 FAIL) ---
    manifest_path = os.path.join(project_dir, ".harness", "manifest.yaml")
    manifest = None
    if os.path.exists(manifest_path):
        manifest = parse_manifest(manifest_path)
        oks.append("manifest.yaml 있음")
    else:
        problems.append(".harness/manifest.yaml 없음 — render_harness.py로 생성했는지 확인하세요 "
                        "(manifest 없이는 드리프트를 검사할 수 없습니다)")

    if manifest is not None:
        if os.path.exists(seed_path):
            check(sha256_file_matches(seed_path, manifest["seed_sha256"]),
                  "seed_sha256 일치 (manifest ↔ harness-seed.yaml)",
                  "seed_sha256 불일치: seed가 렌더 이후 바뀌었습니다 — 재렌더하세요")
        drift = []
        for rel, digest in manifest["files"].items():
            if rel == ".claude/hooks/execution_event.py":
                # 기본 생성 중단된 선택 연동 훅: 구버전 manifest에 있어도
                # 삭제·수정을 드리프트 FAIL로 보지 않는다 (잔존은 WARN).
                continue
            dest = os.path.join(project_dir, rel)
            if not os.path.exists(dest):
                drift.append(f"{rel} (삭제됨)")
            elif not sha256_file_matches(dest, digest):
                drift.append(f"{rel} (수정됨)")
        check(not drift, f"manifest 드리프트 없음 ({len(manifest['files'])}개 파일 일치)",
              "manifest 드리프트: " + "; ".join(drift))
        rejected = load_rejected(project_dir)
        pending = []
        for item in manifest["pending"]:
            rel = item[:-4] if item.endswith(".new") else item
            new_path = os.path.join(project_dir, item)
            if rejected.get(rel) and os.path.exists(new_path) \
                    and sha256_file_matches(new_path, rejected[rel]):
                continue  # 거부된 제안은 FAIL이 아니다
            pending.append(item)
        check(not pending, "미적용 .new 제안 없음 (거부 기록 제외)",
              "미적용 .new 제안 있음 (적용 또는 --reject 후 재렌더 필요): " + ", ".join(pending))
        if expected_plan is not None:
            # manifest 항목 삭제/누락 탐지: 기대 파일 목록은 seed/policy에서 도출
            rejected_map = load_rejected(project_dir)
            pending_rels = {item[:-4] if item.endswith(".new") else item
                            for item in manifest["pending"]}
            expected_files = set(expected_plan) | {".harness/policy.json"}
            missing_entries = []
            for rel in sorted(expected_files - set(manifest["files"])):
                if rel in pending_rels:
                    continue  # 미적용 .new로 이미 FAIL
                if rel in expected_plan and sha256_text_matches(
                        expected_plan[rel], rejected_map.get(rel)):
                    # 거부 기록이 있는 파일은 manifest에 해시를 기록하지 않는다
                    # (사용자 파일 해시를 기록하면 다음 렌더가 직접 덮어쓴다).
                    # 단, 거부 해시가 현재 기대 본문과 일치할 때만 면제한다.
                    # stale 거부 기록(옛 해시)만으로 항목 삭제를 정당화할
                    # 수 없다.
                    continue
                missing_entries.append(rel)
            check(not missing_entries,
                  f"manifest 항목 완전성 OK (기대 {len(expected_files)}개)",
                  "manifest 항목 누락: " + ", ".join(missing_entries)
                  + " — 항목을 지워 드리프트 검사를 피할 수 없습니다. 재렌더하세요")
            # 의미 대조: 핵심 생성물 본문이 정책/템플릿 기대값과 같은지
            semantic = []
            for rel in (".claude/hooks/protect_paths.py", "verify.sh",
                        "scripts/create_pr.py",
                        "scripts/nag_on_start.py"):
                if rel not in expected_plan:
                    continue
                dest = os.path.join(project_dir, rel)
                if not os.path.exists(dest):
                    semantic.append(f"{rel} (없음)")
                    continue
                actual = Path(dest).read_text(encoding="utf-8", errors="ignore")
                expected_text = expected_plan[rel]
                if rel == "scripts/nag_on_start.py":
                    # PM_CONFIG는 spec-seed pm 오버라이드로 달라질 수 있어
                    # 설정 JSON만 정규화하고 본문·모드는 그대로 대조한다.
                    def _norm_cfg(text):
                        return re.sub(r'PM_CONFIG = json\.loads\(r""".*?"""\)',
                                      "PM_CONFIG = {}", text, flags=re.S)
                    same = _norm_cfg(actual) == _norm_cfg(expected_text)
                else:
                    same = actual == expected_text
                if not same:
                    if sha256_text_matches(expected_text,
                                           rejected_map.get(rel)):
                        continue  # .new 거부로 해소된 의도적 수정
                    semantic.append(rel)
            check(not semantic,
                  "핵심 생성물 의미 대조 OK (보호 훅/verify/create_pr/nag)",
                  "핵심 생성물 의미 대조 실패: " + ", ".join(semantic)
                  + " — 본문이 seed 정책/템플릿 기대값과 다릅니다 (manifest 해시를 "
                  "함께 고쳐도 탐지됩니다). 의도한 수정이면 재렌더 후 .new 제안을 "
                  "--reject로 거부 기록하거나, seed에 반영해 재렌더하세요")
            # manifest에 없는 .new와, 기대 목록에 없는 추가 실행 파일
            # (스크립트/훅/워크플로/에이전트) 탐지. 생성물 영역에 몰래
            # 얹은 실행 파일이 드리프트 검사를 피하지 못하게 한다.
            known = set(manifest["files"]) | set(manifest["pending"]) \
                | expected_files | {
                    # render_specs가 생성하는 스크립트 (하네스 plan 밖)와
                    # 기본 생성 중단된 선택 연동 훅 잔존 (WARN 전용)
                    "scripts/pm_report.py", "scripts/sync_issues.py",
                    "scripts/nag_on_start.py",
                    ".claude/hooks/execution_event.py"}
            unlisted_new = []
            added_exec = []
            # 다른 호스트 잔존 파일은 기존 정책대로 WARN이라 그 .new도
            # 여기서 FAIL로 올리지 않는다.
            seed_targets = seed.get("targets") if isinstance(
                seed, dict) else None
            residual_prefixes = []
            if isinstance(seed_targets, list):
                if "codex" not in seed_targets:
                    residual_prefixes += [".codex/", ".agents/"]
                    if "opencode" not in seed_targets:
                        residual_prefixes.append("AGENTS.md")
                if "opencode" not in seed_targets:
                    residual_prefixes += [".opencode/", "opencode.json"]
                if "claude-code" not in seed_targets:
                    residual_prefixes += [".claude/", "CLAUDE.md",
                                          ".mcp.json"]
            exec_dirs = ("scripts", ".claude/hooks", ".claude/agents",
                         ".opencode/plugins", ".opencode/agents",
                         ".github/workflows")
            for base, dirs, files in os.walk(project_dir):
                dirs[:] = [d for d in dirs if d not in (
                    ".git", "node_modules", "__pycache__",
                    ".harness-backup")]
                for name in files:
                    rel = os.path.relpath(
                        os.path.join(base, name),
                        project_dir).replace(os.sep, "/")
                    if rel.endswith(".new") and rel not in known \
                            and not any(rel[:-4].startswith(p)
                                        for p in residual_prefixes):
                        unlisted_new.append(rel)
                    elif any(rel.startswith(d + "/")
                             for d in exec_dirs) \
                            and rel not in known \
                            and not rel.endswith(".new"):
                        added_exec.append(rel)
            check(not unlisted_new,
                  "manifest에 없는 .new 없음",
                  "manifest에 없는 .new 있음: "
                  + ", ".join(sorted(unlisted_new))
                  + " — 재렌더해 제안을 기록하거나 직접 지우세요")
            check(not added_exec,
                  "추가 실행 파일 없음 (스크립트/훅/워크플로/에이전트)",
                  "기대 목록에 없는 추가 실행 파일: "
                  + ", ".join(sorted(added_exec))
                  + " — 하네스 생성 영역에 얹은 파일입니다. 의도한 "
                    "파일이면 seed에 반영해 재렌더하거나 영역 밖으로 "
                    "옮기세요")

    # --- policy.json ---
    policy_path = os.path.join(project_dir, ".harness", "policy.json")
    policy = None
    if os.path.exists(policy_path):
        policy = _load_json_object(policy_path, "policy.json",
                                   problems, oks)
    else:
        problems.append(".harness/policy.json 없음 — 재렌더해 정책 기록을 만드세요")

    if policy is not None and manifest is not None:
        check(policy.get("skill_version") == manifest["skill_version"],
              f"skill_version 일치 ({policy.get('skill_version')})",
              f"skill_version 불일치: policy={policy.get('skill_version')} "
              f"manifest={manifest['skill_version']} — 재렌더하세요")
        if SKILL_VERSION and manifest["skill_version"] != SKILL_VERSION:
            warns.append(f"생성 버전({manifest['skill_version']})이 현재 도구 버전({SKILL_VERSION})과 "
                         "다릅니다. 재렌더를 권장합니다.")
    if policy is not None and seed is not None and build_policy is not None:
        expected = build_policy(seed, policy.get("seed_sha256"), policy.get("mcp"))
        differing = [k for k in expected
                     if k not in ("mcp", "seed_sha256") and expected[k] != policy.get(k)]
        # 구버전 policy에는 targets/codex가 없다. claude-code만인 구성과
        # 같으면 불일치로 보지 않는다 (재렌더하면 기록이 채워진다).
        if "targets" not in policy and expected.get("targets") == ["claude-code"]:
            differing = [k for k in differing if k != "targets"]
        if "codex" not in policy and expected.get("codex") is None:
            differing = [k for k in differing if k != "codex"]
        if "opencode" not in policy and expected.get("opencode") is None:
            differing = [k for k in differing if k != "opencode"]
        if "ux_depth" not in policy and expected.get("ux_depth") == "unset":
            differing = [k for k in differing if k != "ux_depth"]
        for _k, _default in (("ux_design_skill", "unset"),
                             ("ux_design_skill_name", ""),
                             ("frontend_design_skill", "unset"),
                             ("frontend_design_skill_name", ""),
                             ("code_map_tool", "unset"),
                             ("code_map_tool_name", ""),
                             ("product_kind", "unset"),
                             ("product_kind_detail", "")):
            if _k not in policy and expected.get(_k) == _default:
                differing = [k for k in differing if k != _k]
        if "approval_evidence" not in policy and \
                expected.get("approval_evidence") is None:
            differing = [k for k in differing if k != "approval_evidence"]
        policy_pm = policy.get("pm")
        if isinstance(policy_pm, dict):
            # 구버전 policy의 dashboard_on_start(_consent)는 v0.9.7에서
            # 제거된 자동 열기 기록이라 무시하고 WARN으로 정리를 안내한다
            # (불일치 FAIL 아님 — 재렌더하면 기록이 사라진다).
            legacy_pm = [k for k in ("dashboard_on_start",
                                     "dashboard_on_start_consent")
                         if k in policy_pm]
            if legacy_pm:
                warns.append(
                    "구버전 policy 필드 무시: .harness/policy.json의 pm."
                    + ", pm.".join(legacy_pm)
                    + "는 v0.9.7에서 대시보드 자동 열기가 제거돼 무시합니다. "
                      "재렌더하면 정리됩니다.")
            policy_pm_cmp = {k: v for k, v in policy_pm.items()
                             if k not in legacy_pm}
            # 구버전 policy에는 nag_on_start가 없을 수 있다. 기대값이
            # 기본(summary)과 같으면 불일치로 보지 않는다.
            exp_pm = dict(expected.get("pm") or {})
            if "nag_on_start" not in policy_pm_cmp \
                    and exp_pm.get("nag_on_start") == "summary":
                exp_pm.pop("nag_on_start", None)
            # 구버전 policy에는 dashboard_server가 없을 수 있다.
            # 기대값이 기본(auto)과 같으면 불일치로 보지 않는다
            # (훅 배선 자체는 아래에서 따로 대조한다).
            if "dashboard_server" not in policy_pm_cmp \
                    and exp_pm.get("dashboard_server") == "auto":
                exp_pm.pop("dashboard_server", None)
            if exp_pm == policy_pm_cmp:
                differing = [k for k in differing if k != "pm"]
        policy_ver = policy.get("verification")
        if isinstance(policy_ver, dict):
            # 구버전 policy에는 tdd(값이 off일 때)/tdd_confirmed(v0.9.8
            # 이전)가 없을 수 있다. 기대값과 같으면 불일치가 아니다.
            # doctor는 seed 값 일관성만 보고 확정 여부를 강제하지 않는다.
            exp_ver = dict(expected.get("verification") or {})
            if "tdd" not in policy_ver and exp_ver.get("tdd") == "off":
                exp_ver.pop("tdd", None)
            if "tdd_confirmed" not in policy_ver:
                exp_ver.pop("tdd_confirmed", None)
            if exp_ver == policy_ver:
                differing = [k for k in differing if k != "verification"]
        # 구버전 policy에는 implementation(v0.9.8 추가)이 없을 수 있다.
        # doctor는 seed 값 일관성만 보고 확정 여부를 강제하지 않는다.
        if "implementation" not in policy:
            differing = [k for k in differing if k != "implementation"]
        elif isinstance(policy.get("implementation"), dict):
            # 구버전 policy에는 cross_review/cross_review_confirmed
            # (v0.10.0 교차 리뷰 추가)가 없을 수 있다. 기대값이
            # 기본(codex/미확정)이면 불일치로 보지 않는다.
            policy_impl = policy["implementation"]
            exp_impl = dict(expected.get("implementation") or {})
            if "cross_review" not in policy_impl \
                    and exp_impl.get("cross_review") == "codex":
                exp_impl.pop("cross_review", None)
            if "cross_review_confirmed" not in policy_impl:
                exp_impl.pop("cross_review_confirmed", None)
            # 구버전 policy에는 orchestration(v0.10.0 오케스트레이션
            # 추가)이 없을 수 있다. 기대값이 기본(sequential/미확정)
            # 이면 불일치로 보지 않는다.
            if "orchestration" not in policy_impl \
                    and exp_impl.get("orchestration") == "sequential":
                exp_impl.pop("orchestration", None)
            if "orchestration_confirmed" not in policy_impl:
                exp_impl.pop("orchestration_confirmed", None)
            if exp_impl == policy_impl:
                differing = [k for k in differing if k != "implementation"]
        check(not differing,
              "policy.json ↔ seed 결정 일치",
              "policy.json과 seed 불일치: " + ", ".join(differing) + " — 재렌더하세요")
        if os.path.exists(seed_path):
            check(sha256_file_matches(seed_path,
                                      policy.get("seed_sha256")),
                  "policy seed_sha256 일치",
                  "policy seed_sha256 불일치: seed가 렌더 이후 바뀌었습니다 — 재렌더하세요")

    perm_policy = _as_dict((policy or {}).get("permission"))
    ver_policy = _as_dict((policy or {}).get("verification"))
    verify_script = ver_policy.get("verify_script", True)

    # --- 대상 호스트 (targets) ---
    policy_targets = (policy or {}).get("targets")
    if isinstance(policy_targets, list) and policy_targets and \
            all(t in ("claude-code", "codex", "opencode")
                for t in policy_targets):
        targets = list(dict.fromkeys(policy_targets))
    else:
        targets = normalize_targets(seed or {})
    claude_target = "claude-code" in targets
    codex_target = "codex" in targets
    opencode_target = "opencode" in targets
    oks.append(f"대상 호스트(targets): {', '.join(targets)}")

    # --- settings.json ↔ policy (Claude Code 타깃일 때만) ---
    settings_path = os.path.join(project_dir, ".claude", "settings.json")
    settings = None
    if claude_target:
        if os.path.exists(settings_path):
            settings = _load_json_object(settings_path, "settings.json",
                                         problems, oks)
            if settings is not None:
                for key in ("permissions", "hooks", "sandbox"):
                    if key in settings and not isinstance(
                            settings[key], dict):
                        problems.append(
                            f"settings.json 형식 오류: {key}가 객체가 "
                            f"아닙니다 ({type(settings[key]).__name__}) "
                            "— 재렌더하거나 파일을 고치세요")
                        settings[key] = {}
        else:
            problems.append(".claude/settings.json 없음")

    if settings is not None:
        permissions = _as_dict(settings.get("permissions"))
        deny = permissions.get("deny", []) or []
        if perm_policy.get("deny_paths"):
            check(any(d.startswith("Edit(") for d in deny),
                  "deny에 Edit 차단 포함", "deny에 Edit 차단 없음 (Read만 막는 구버전일 수 있음)")
            missing_deny = [p for p in perm_policy["deny_paths"]
                            if f"Edit({p})" not in deny]
            check(not missing_deny,
                  "policy deny_paths가 settings deny에 반영됨",
                  "settings deny에 없는 policy deny_paths: " + ", ".join(missing_deny))
            # .env.local·하위 .env까지 패턴 deny가 있어야 훅 미로드
            # 시에도 최종 방어선이 비지 않는다.
            env_patterns = ("Read(**/.env)", "Read(**/.env.*)",
                            "Edit(**/.env.*)", "Write(**/.env.*)")
            missing_env = [p for p in env_patterns if p not in deny]
            check(not missing_env,
                  "settings deny에 .env 패턴(**/.env·**/.env.*) 반영됨",
                  "settings deny에 없는 .env 패턴: "
                  + ", ".join(missing_env) + " — 재렌더하세요")
        else:
            oks.append("deny_paths 비어 있음 (risk_acceptance 전제 — Edit deny 검사 생략)")
        check("CLAUDE_PROJECT_DIR" in json.dumps(settings),
              "훅 경로가 CLAUDE_PROJECT_DIR 기준", "훅 경로가 상대 경로 (하위 폴더 실행 시 깨질 수 있음)")
        if policy is not None:
            network = perm_policy.get("network", "ask")
            bucket = {"allow": "allow", "ask": "ask", "deny": "deny"}.get(network, "ask")
            in_bucket = all(t in (permissions.get(bucket) or []) for t in NETWORK_TOOLS)
            elsewhere = [t for b in ("allow", "ask", "deny") if b != bucket
                         for t in NETWORK_TOOLS if t in (permissions.get(b) or [])]
            check(in_bucket and not elsewhere,
                  f"네트워크 정책 반영 (network={network} → permissions.{bucket})",
                  f"네트워크 정책 불일치: policy network={network}인데 settings 버킷이 다릅니다 "
                  f"(기대 {bucket}, 다른 버킷 잔존: {elsewhere or '없음'}) — 재렌더하세요")
            # 정책에 없는 추가 allow: 생성 allow(네트워크 도구)와 렌더 시점에
            # 보존 기록된 사용자 allow(policy preserved)만 허용한다.
            generated_allow = set(NETWORK_TOOLS) if network == "allow" else set()
            preserved_allow = set(
                (_as_dict(policy.get("preserved")).get("settings_allow")
                 or []))
            extra_allow = [e for e in (permissions.get("allow") or [])
                           if e not in generated_allow
                           and e not in preserved_allow]
            check(not extra_allow,
                  "정책에 없는 추가 allow 없음",
                  "정책에 없는 추가 allow: " + ", ".join(map(str, extra_allow))
                  + " — 렌더 이후 추가된 권한입니다. 의도한 것이면 사용자 "
                  "승인 후 --accept-preserved로 재렌더해 보존 기록을 "
                  "남기거나, 제거하세요")
            broad = broad_allow_entries(permissions.get("allow") or [])
            if broad:
                warns.append(
                    "광역 allow 권한이 있습니다: " + ", ".join(broad)
                    + " — 보존 기록이 있어도 위험하므로 범위를 좁히거나 "
                    "제거하세요 (상시 경고)")
            # settings.local.json도 같은 기준으로 검사한다. 로컬 파일이라
            # 커밋되지 않아도 실제 권한은 여기서 열린다.
            local_path = os.path.join(
                project_dir, ".claude", "settings.local.json")
            if os.path.exists(local_path):
                local = _load_json_object(
                    local_path, "settings.local.json", problems, oks)
                if local is not None:
                    local_allow = (_as_dict(local.get("permissions"))
                                   .get("allow") or [])
                    preserved_local = set(
                        (_as_dict(policy.get("preserved")).get(
                            "settings_local_allow") or []))
                    extra_local = [e for e in local_allow
                                   if e not in preserved_local]
                    check(not extra_local,
                          "settings.local.json 추가 allow 없음",
                          "settings.local.json에 보존 기록 없는 allow: "
                          + ", ".join(map(str, extra_local))
                          + " — 의도한 것이면 사용자 승인 후 "
                          "--accept-preserved로 재렌더하거나 제거하세요")
                    broad_local = broad_allow_entries(local_allow)
                    if broad_local:
                        warns.append(
                            "settings.local.json 광역 allow 권한이 "
                            "있습니다: " + ", ".join(broad_local)
                            + " — 보존 기록이 있어도 위험하므로 범위를 "
                            "좁히거나 제거하세요 (상시 경고)")
            sandbox = _as_dict(settings.get("sandbox"))
            check(sandbox.get("enabled") == perm_policy.get("sandbox", True),
                  f"sandbox 설정 반영 (enabled={sandbox.get('enabled')}; "
                  "실제 강제 여부는 플랫폼/세션이 결정)",
                  f"sandbox 불일치: policy={perm_policy.get('sandbox')} settings={sandbox.get('enabled')}")
            _sandbox_note = sandbox_platform_note()
            if _sandbox_note and sandbox.get("enabled"):
                warns.append(_sandbox_note)
            # 최종 방어 설정 반영 검증: sandbox filesystem denyRead에
            # policy deny_paths가 들어 있어야 한다. 설정이 있어도
            # 실제 강제(active)는 플랫폼/세션이 결정한다.
            if sandbox.get("enabled") and perm_policy.get("deny_paths"):
                fs = _as_dict(sandbox.get("filesystem"))
                deny_read = fs.get("denyRead") or []
                missing_read = [p for p in perm_policy["deny_paths"]
                                if p not in deny_read]
                check(not missing_read,
                      "sandbox filesystem denyRead에 deny_paths 반영됨 "
                      "(설정 반영까지 확인, 실제 강제는 세션에서 확인)",
                      "sandbox filesystem denyRead에 없는 deny_paths: "
                      + ", ".join(map(str, missing_read))
                      + " — 최종 방어 설정이 비어 있습니다. 재렌더하세요")
            level = _as_dict(policy.get("autonomy")).get("level")
            expected_mode = "default" if level == "ask" else "acceptEdits"
            check(permissions.get("defaultMode") == expected_mode,
                  f"자율성 defaultMode 반영 ({expected_mode})",
                  f"defaultMode 불일치: autonomy={level} 기대 {expected_mode}, "
                  f"settings={permissions.get('defaultMode')!r}")
            if _as_dict(policy.get("autonomy")).get("bypass_permissions", "forbidden") == "forbidden":
                check(permissions.get("disableBypassPermissionsMode") == "disable",
                      "bypass permissions 비활성화 반영",
                      "bypass 금지 결정인데 disableBypassPermissionsMode가 없습니다 — 재렌더하세요")
            hooks = _as_dict(settings.get("hooks"))
            pre = json.dumps(hooks.get("PreToolUse", []))
            check(all(t in pre for t in ("Read", "Edit", "Write", "NotebookEdit",
                                         "MultiEdit", "Grep", "Glob", "Bash")),
                  "PreToolUse matcher에 Read/Edit/Write/NotebookEdit/MultiEdit/Grep/Glob/Bash 포함",
                  "PreToolUse matcher 누락 (MultiEdit/Grep/Glob가 빠지면 보호 경로 읽기가 샙니다) — 재렌더하세요")
            stop_wired = "stop_verify" in json.dumps(hooks.get("Stop", []))
            if verify_script:
                check(stop_wired, "Stop 훅 verify 배선됨",
                      "verify_script=true인데 Stop 훅이 배선되지 않았습니다 — 재렌더하세요")
            else:
                check(not stop_wired, "verify_script=false — Stop 훅 미배선 (정상)",
                      "verify_script=false인데 Stop 훅이 배선돼 있습니다 — 재렌더하거나 훅을 제거하세요")

    # --- 훅/verify 파일 (공통 훅 스크립트 위치는 .claude/hooks/) ---
    hook_files = [".claude/hooks/protect_paths.py"]
    if claude_target:
        hook_files.append(".claude/hooks/precompact_handoff.py")
    if verify_script:
        hook_files += [".claude/hooks/stop_verify.sh", "verify.sh"]
    for rel in hook_files:
        path = os.path.join(project_dir, rel)
        check(os.path.exists(path), f"{rel} 있음", f"{rel} 없음")
        if os.path.exists(path) and rel.endswith(".sh"):
            check(os.access(path, os.X_OK), f"{rel} 실행 권한 OK",
                  f"{rel} 실행 권한 없음 (chmod +x 필요)")
    syntax_problems = hook_syntax_problems(project_dir, hook_files)
    problems.extend(syntax_problems)
    if not syntax_problems:
        oks.append("훅 파이썬 구문 OK (compile 검사)")
    if policy is not None and not verify_script:
        oks.append("verify_script=false — verify.sh/Stop 훅 없음이 정상으로 인정됨")

    # --- Codex 생성물 (codex 타깃일 때만) ---
    codex_hooks = None
    if codex_target:
        agents_path = os.path.join(project_dir, "AGENTS.md")
        if os.path.exists(agents_path):
            agents_body = Path(agents_path).read_text(encoding="utf-8", errors="ignore")
            oks.append("AGENTS.md 있음")
            if policy is not None:
                missing = []
                if policy.get("risk") and str(policy["risk"]) not in agents_body:
                    missing.append(f"리스크({policy['risk']})")
                if perm_policy.get("network") and perm_policy["network"] not in agents_body:
                    missing.append(f"네트워크({perm_policy['network']})")
                for lang in _as_dict(policy.get("stack")).get("languages") or []:
                    if lang not in agents_body:
                        missing.append(f"언어({lang})")
                check(not missing, "AGENTS.md에 핵심 정책 반영됨",
                      "AGENTS.md에 없는 정책: " + ", ".join(missing) + " — 재렌더하세요")
            if claude_target:
                claude_md_path = os.path.join(project_dir, "CLAUDE.md")
                if os.path.exists(claude_md_path):
                    claude_body = Path(claude_md_path).read_text(encoding="utf-8", errors="ignore")
                    agents_common = common_body(agents_body)
                    claude_common = common_body(claude_body)
                    check(agents_common is not None
                          and agents_common == claude_common,
                          "CLAUDE.md/AGENTS.md 공통 본문 일치",
                          "CLAUDE.md와 AGENTS.md의 공통 본문이 어긋납니다 — "
                          "한쪽만 직접 고치지 말고 seed를 바꿔 재렌더하세요")
        else:
            problems.append("AGENTS.md 없음 — codex 타깃인데 Codex 지침 파일이 없습니다. 재렌더하세요")

        expected_codex = (policy or {}).get("codex")
        if not isinstance(expected_codex, dict) and seed is not None \
                and codex_policy is not None:
            expected_codex = codex_policy(seed)
        config_path = os.path.join(project_dir, ".codex", "config.toml")
        if os.path.exists(config_path):
            try:
                config = parse_codex_config(config_path)
                oks.append(".codex/config.toml TOML 파싱 OK")
            except Exception as e:
                config = None
                problems.append(f".codex/config.toml TOML 파싱 실패: {e}")
            if config is not None and isinstance(expected_codex, dict):
                mismatches = []
                if config.get("approval_policy") != expected_codex.get("approval_policy"):
                    mismatches.append(
                        f"approval_policy={config.get('approval_policy')!r} "
                        f"(기대 {expected_codex.get('approval_policy')!r})")
                if config.get("sandbox_mode") != expected_codex.get("sandbox_mode"):
                    mismatches.append(
                        f"sandbox_mode={config.get('sandbox_mode')!r} "
                        f"(기대 {expected_codex.get('sandbox_mode')!r})")
                network_access = _as_dict(config.get("sandbox_workspace_write")).get(
                    "network_access")
                if network_access != expected_codex.get("network_access"):
                    mismatches.append(
                        f"network_access={network_access!r} "
                        f"(기대 {expected_codex.get('network_access')!r})")
                check(not mismatches,
                      "config.toml 매핑 일치 (approval_policy/sandbox_mode/network_access)",
                      "config.toml 매핑 불일치: " + "; ".join(mismatches)
                      + " — seed 결정과 다릅니다. .new 제안을 적용하거나 재렌더하세요")
                servers = _as_dict(config.get("mcp_servers"))
                mcp_problems = []
                for name, desired in expected_mcp_entries(seed).items():
                    if not isinstance(desired, dict) or not desired.get("command"):
                        continue  # url 방식은 변환 대상 아님 (config.toml 주석 참고)
                    actual = servers.get(name)
                    if not isinstance(actual, dict):
                        mcp_problems.append(f"{name} 없음")
                    elif actual.get("command") != desired.get("command") \
                            or list(actual.get("args") or []) != list(desired.get("args") or []):
                        mcp_problems.append(f"{name} command/args 불일치")
                if expected_mcp_entries(seed):
                    check(not mcp_problems,
                          "config.toml [mcp_servers] ↔ seed allowlist 일치",
                          "config.toml MCP 불일치: " + "; ".join(mcp_problems)
                          + " — 재렌더하거나 .new 제안을 적용하세요")
                extra_servers = [n for n in servers
                                 if n not in expected_mcp_entries(seed)]
                check(not extra_servers,
                      "config.toml에 allowlist 밖 추가 MCP 서버 없음",
                      "config.toml에 seed allowlist에 없는 추가 MCP 서버: "
                      + ", ".join(sorted(extra_servers))
                      + " — seed mcp.allowlist에 적거나 제거하세요")
                writable = _as_dict(config.get("sandbox_workspace_write")).get(
                    "writable_roots") or []
                check(not writable,
                      "config.toml writable_roots 추가 없음",
                      "config.toml sandbox_workspace_write.writable_roots에 "
                      "정책에 없는 추가 쓰기 경로: " + ", ".join(map(str, writable))
                      + " — 제거하거나 seed 결정으로 반영하세요")
        else:
            problems.append(".codex/config.toml 없음 — 재렌더하세요")

        hooks_path = os.path.join(project_dir, ".codex", "hooks.json")
        if os.path.exists(hooks_path):
            try:
                with open(hooks_path, encoding="utf-8") as _f:
                    parsed = json.load(_f)
                if not isinstance(parsed, dict) or not isinstance(parsed.get("hooks"), dict):
                    raise ValueError("hooks 객체가 없음")
                codex_hooks = parsed["hooks"]
                oks.append(".codex/hooks.json 파싱 OK")
            except Exception as e:
                problems.append(f".codex/hooks.json 파싱 실패: {e}")
        else:
            problems.append(".codex/hooks.json 없음 — 재렌더하세요")
        if codex_hooks is not None:
            pre = json.dumps(codex_hooks.get("PreToolUse", []))
            check("Bash" in pre and "apply_patch" in pre
                  and "protect_paths.py" in pre,
                  "Codex PreToolUse 보호 훅 배선됨 (Bash|apply_patch)",
                  "Codex PreToolUse 보호 훅 배선 누락 (Bash|apply_patch 매처 + "
                  "protect_paths.py 필요) — 재렌더하세요")
            stop_wired = "stop_verify" in json.dumps(codex_hooks.get("Stop", []))
            if verify_script:
                check(stop_wired, "Codex Stop 훅 verify 배선됨",
                      "verify_script=true인데 Codex Stop 훅이 배선되지 않았습니다 — 재렌더하세요")
            else:
                check(not stop_wired, "verify_script=false — Codex Stop 훅 미배선 (정상)",
                      "verify_script=false인데 Codex Stop 훅이 배선돼 있습니다 — 재렌더하거나 훅을 제거하세요")
            oks.append("안내: Codex 훅은 프로젝트 신뢰와 /hooks 훅 신뢰 승인이 있어야 동작합니다 "
                         "(승인 여부는 doctor가 확인할 수 없습니다).")
            # 하네스가 레포 하위 폴더에 있으면 훅 명령의 git toplevel
            # 기준 경로가 어긋나 훅이 조용히 동작하지 않는다. 단
            # 프로젝트 자체가 git 루트(중첩 레포/worktree/submodule)면
            # 상위 .git이 있어도 어긋남이 아니다.
            hooks_text = json.dumps(codex_hooks)
            if "rev-parse --show-toplevel" in hooks_text:
                git_root = codex_hook_git_mismatch(project_dir)
                if git_root:
                    problems.append(
                        "Codex 훅 경로 어긋남: 하네스가 레포 하위 폴더"
                        f"({project_dir})에 있어 훅 명령의 git 최상위 기준 "
                        f"경로({git_root})와 맞지 않습니다 — 훅이 조용히 "
                        "동작하지 않을 수 있습니다. 하네스를 레포 루트로 "
                        "옮기거나 hooks.json 경로를 하위 폴더 기준으로 "
                        "고치세요")

    # --- OpenCode 생성물 (opencode 타깃일 때만) ---
    opencode_plugin_text = ""
    if opencode_target:
        agents_path = os.path.join(project_dir, "AGENTS.md")
        if os.path.exists(agents_path):
            agents_body = Path(agents_path).read_text(
                encoding="utf-8", errors="ignore")
            check("호스트 설정 — OpenCode" in agents_body,
                  "AGENTS.md에 OpenCode 호스트 절 있음",
                  "AGENTS.md에 OpenCode 호스트 절이 없습니다 — 재렌더하세요")
        else:
            problems.append("AGENTS.md 없음 — opencode 타깃인데 OpenCode "
                            "지침 파일이 없습니다. 재렌더하세요")
        expected_opencode = (policy or {}).get("opencode")
        if not isinstance(expected_opencode, dict) and seed is not None \
                and opencode_policy is not None:
            expected_opencode = opencode_policy(seed)
        config_path = os.path.join(project_dir, "opencode.json")
        if os.path.exists(config_path):
            try:
                with open(config_path, encoding="utf-8") as _f:
                    config = json.load(_f)
                if not isinstance(config, dict):
                    raise ValueError("최상위가 객체가 아님")
                oks.append("opencode.json 파싱 OK")
            except Exception as e:
                config = None
                problems.append(f"opencode.json 파싱 실패: {e}")
            if config is not None and isinstance(expected_opencode, dict):
                check(config.get("permission")
                      == expected_opencode.get("permission"),
                      "opencode.json permission 매핑 일치",
                      "opencode.json permission 불일치 — seed 결정과 "
                      "다릅니다. .new 제안을 적용하거나 재렌더하세요")
                servers = _as_dict(config.get("mcp"))
                mcp_problems = []
                for name, desired in expected_mcp_entries(seed).items():
                    if not isinstance(desired, dict):
                        continue
                    actual = servers.get(name)
                    if not isinstance(actual, dict):
                        mcp_problems.append(f"{name} 없음")
                    elif desired.get("command"):
                        want = [desired["command"]] + list(
                            desired.get("args") or [])
                        if actual.get("type") != "local" \
                                or list(actual.get("command") or []) != want:
                            mcp_problems.append(f"{name} command 불일치")
                    elif desired.get("url"):
                        if actual.get("type") != "remote" \
                                or actual.get("url") != desired["url"]:
                            mcp_problems.append(f"{name} url 불일치")
                if expected_mcp_entries(seed):
                    check(not mcp_problems,
                          "opencode.json mcp ↔ seed allowlist 일치",
                          "opencode.json MCP 불일치: "
                          + "; ".join(mcp_problems)
                          + " — 재렌더하거나 .new 제안을 적용하세요")
                extra_servers = [n for n in servers
                                 if n not in expected_mcp_entries(seed)]
                check(not extra_servers,
                      "opencode.json에 allowlist 밖 추가 MCP 서버 없음",
                      "opencode.json에 seed allowlist에 없는 추가 MCP "
                      "서버: " + ", ".join(sorted(extra_servers))
                      + " — seed mcp.allowlist에 적거나 제거하세요")
        else:
            problems.append("opencode.json 없음 — 재렌더하세요")
        plugin_path = os.path.join(project_dir, ".opencode", "plugins",
                                   "harness.js")
        if os.path.exists(plugin_path):
            opencode_plugin_text = Path(plugin_path).read_text(
                encoding="utf-8", errors="ignore")
            check("protect_paths.py" in opencode_plugin_text
                  and "tool.execute.before" in opencode_plugin_text
                  and "session.created" in opencode_plugin_text,
                  "OpenCode 플러그인 보호 훅·세션 배선 마커 있음",
                  "OpenCode 플러그인(.opencode/plugins/harness.js)에 "
                  "보호 훅/session.created 배선이 없습니다 — 재렌더하세요")
            oks.append("안내: OpenCode 플러그인 V1/V2 로드 여부는 "
                       "doctor가 확인할 수 없습니다 (실세션에서 .env 읽기 "
                       "차단으로 확인하세요).")
        else:
            problems.append(".opencode/plugins/harness.js 없음 — "
                            "재렌더하세요")
        for skill_name in (policy or {}).get("skills") or []:
            rel = f".opencode/skills/{skill_name}/SKILL.md"
            check(os.path.exists(os.path.join(project_dir, rel)),
                  f"{rel} 있음", f"{rel} 없음 — 재렌더하세요")

    # --- 다른 호스트 잔존 파일 (자동 삭제 안 함 → WARN) ---
    residual_checks = []
    if not claude_target:
        residual_checks.append(
            ("claude-code", ("CLAUDE.md", ".claude/settings.json", ".claude/agents",
                             ".claude/rules", ".claude/skills", ".mcp.json")))
    if not codex_target:
        codex_residual = [".codex/config.toml", ".codex/hooks.json",
                          ".agents/skills"]
        if not opencode_target:
            codex_residual.append("AGENTS.md")
        residual_checks.append(("codex", tuple(codex_residual)))
    if not opencode_target:
        residual_checks.append(
            ("opencode", ("opencode.json", ".opencode/plugins/harness.js",
                          ".opencode/skills", ".opencode/agents")))
    for host, rels in residual_checks:
        residual = [rel for rel in rels
                    if os.path.exists(os.path.join(project_dir, rel))]
        if residual:
            warns.append(f"targets에 {host}가 없는데 잔존 파일이 있습니다: "
                         + ", ".join(residual)
                         + " — 자동 삭제하지 않으니 필요 없으면 직접 지우세요.")
        else:
            oks.append(f"targets에 {host} 없음 — {host} 잔존 파일 없음 (정상)")

    # --- CI 게이트 / managed / reviewer ↔ policy ---
    if policy is not None:
        provider = normalize_platform(
            {"platform": policy.get("platform") or
             (seed or {}).get("platform")})["provider"]
        expected_ci = ".gitlab-ci.yml" if provider == "gitlab" else \
            ".github/workflows/harness-verify.yml"
        ci_path = os.path.join(project_dir, expected_ci)
        if ver_policy.get("ci_gate"):
            check(os.path.exists(ci_path),
                  f"ci_gate=true — {expected_ci} 있음 (platform={provider})",
                  f"ci_gate=true인데 {expected_ci}가 없습니다 — 재렌더하세요")
        else:
            oks.append("ci_gate=false — CI 없음 (정상)")
        for stale_ci in (".github/workflows/harness-verify.yml",
                         ".gitlab-ci.yml"):
            stale_path = os.path.join(project_dir, stale_ci)
            if os.path.exists(stale_path) and (
                    not ver_policy.get("ci_gate")
                    or stale_ci != expected_ci) and \
                    "harness-interview 생성" in Path(stale_path).read_text(
                        encoding="utf-8", errors="ignore"):
                problems.append(
                    f"platform={provider} ci_gate="
                    f"{bool(ver_policy.get('ci_gate'))}인데 생성된 "
                    f"{stale_ci}가 남아 있습니다 — 삭제하거나 seed를 "
                    "되돌리세요")

        if claude_target:  # managed settings는 Claude Code 전용
            managed = _as_dict(policy.get("team")).get("managed_settings")
            managed_json = os.path.join(project_dir, ".harness", "managed-settings.json")
            managed_readme = os.path.join(project_dir, ".harness", "managed-settings.README.md")
            if managed:
                check(os.path.exists(managed_json) and os.path.exists(managed_readme),
                      "managed settings 배포본+안내 있음",
                      "managed 결정인데 .harness/managed-settings.json 또는 README가 없습니다 — 재렌더하세요")
            elif os.path.exists(managed_json):
                problems.append("managed=false인데 .harness/managed-settings.json이 남아 있습니다 — "
                                "삭제하거나 seed를 되돌리세요")
            else:
                oks.append("managed=false — managed settings 없음 (정상)")

        if claude_target:
            reviewer_path = os.path.join(project_dir, ".claude", "agents", "reviewer.md")
            if ver_policy.get("reviewer", True):
                if os.path.exists(reviewer_path):
                    body = Path(reviewer_path).read_text(encoding="utf-8", errors="ignore")
                    missing_lenses = [lens for lens in ver_policy.get("review_lenses") or []
                                      if lens not in body]
                    check(not missing_lenses,
                          "reviewer 에이전트 + 리뷰 렌즈 반영",
                          "reviewer 본문에 없는 리뷰 렌즈: " + ", ".join(missing_lenses))
                else:
                    problems.append("reviewer=true인데 .claude/agents/reviewer.md 없음 — 재렌더하세요")
            elif os.path.exists(reviewer_path) and "검증 리뷰어 (구현자와 분리" in \
                    Path(reviewer_path).read_text(encoding="utf-8", errors="ignore"):
                problems.append("reviewer=false인데 생성된 reviewer 에이전트가 남아 있습니다 — "
                                "삭제하거나 seed를 되돌리세요")
            else:
                oks.append("reviewer=false — reviewer 에이전트 없음 (정상)")

            # 에이전트 모델 frontmatter ↔ policy. inherit는 현재 모델
            # 상속으로 정상이며, reviewer도 같은 기준으로 검사한다.
            model_problems = []
            cost_policy = _as_dict(policy.get("cost"))
            model_agents = list(policy.get("agents") or [])
            if ver_policy.get("reviewer", True):
                expected_reviewer = cost_policy.get("reviewer_model")
                if expected_reviewer is None and seed is not None:
                    expected_reviewer = agent_model_for(
                        {"name": "reviewer", "verification": True}, seed)
                model_agents.append(
                    {"name": "reviewer", "model": expected_reviewer})
            for agent in model_agents:
                path = os.path.join(project_dir, ".claude", "agents", f"{agent['name']}.md")
                if not os.path.exists(path):
                    model_problems.append(f"{agent['name']} 파일 없음")
                    continue
                model_line = None
                for line in Path(path).read_text(encoding="utf-8", errors="ignore").splitlines(True):
                    if line.startswith("model:"):
                        model_line = line.split(":", 1)[1].strip()
                        break
                if model_line != agent.get("model"):
                    model_problems.append(
                        f"{agent['name']} model={model_line!r} (policy: {agent.get('model')!r})")
            if model_agents:
                check(not model_problems, "에이전트 model frontmatter ↔ policy 일치",
                      "에이전트 모델 불일치: " + "; ".join(model_problems))
            if seed is not None:
                model_policy = normalize_model_policy(seed)
                if (model_policy["model_policy"] == "tiered"
                        and not model_policy["tiered_approved"]):
                    warns.append(
                        "모델 티어 구분(tiered) 요청에 명시 승인 기록이 "
                        "없어 현재 모델 상속(inherit)으로 적용됩니다. "
                        "상위 모델을 쓰려면 인터뷰에서 승인받고 "
                        "cost.model_upgrade_approval에 기록하세요.")
                if (model_policy["verification_model_tier"] != "inherit"
                        and not model_policy["verification_upgrade_approved"]):
                    warns.append(
                        "검증 역할 모델 상향 요청에 명시 승인 기록이 "
                        "없어 reviewer도 현재 모델을 상속합니다. 현재 "
                        "모델이 낮은 모델이면 검증 품질이 떨어질 수 "
                        "있으니 상향하려면 승인 기록을 남기세요.")

            # CLAUDE.md 정책 반영 (리스크/네트워크/스택/비용/메모리)
            claude_path = os.path.join(project_dir, "CLAUDE.md")
            if os.path.exists(claude_path):
                body = Path(claude_path).read_text(encoding="utf-8", errors="ignore")
                missing = []
                if policy.get("risk") and str(policy["risk"]) not in body:
                    missing.append(f"리스크({policy['risk']})")
                if perm_policy.get("network") and perm_policy["network"] not in body:
                    missing.append(f"네트워크({perm_policy['network']})")
                for lang in _as_dict(policy.get("stack")).get("languages") or []:
                    if lang not in body:
                        missing.append(f"언어({lang})")
                max_turns = _as_dict(policy.get("cost")).get("max_turns")
                if max_turns is not None and str(max_turns) not in body:
                    missing.append(f"max_turns({max_turns})")
                max_lines = _as_dict(policy.get("memory")).get("max_lines")
                if _as_dict(policy.get("memory")).get("enabled") and max_lines is not None \
                        and str(max_lines) not in body:
                    missing.append(f"메모리 상한({max_lines})")
                check(not missing, "CLAUDE.md에 핵심 정책 반영됨",
                      "CLAUDE.md에 없는 정책: " + ", ".join(missing) + " — 재렌더하세요")
            else:
                problems.append("CLAUDE.md 없음")

        # --- PR 자동화 ↔ policy/seed ---
        pr_policy = policy.get("pr") or {}
        automation = pr_policy.get("automation", "none")
        pr_script = os.path.join(project_dir, "scripts", "create_pr.py")
        pr_body = ""
        if os.path.exists(pr_script):
            pr_body = Path(pr_script).read_text(encoding="utf-8", errors="ignore")
        generated_pr = "harness-interview가 프로젝트 scripts/create_pr.py로 생성" in pr_body
        if automation == "none":
            if generated_pr:
                problems.append("pr.automation=none인데 생성된 scripts/create_pr.py가 남아 있습니다 — "
                                "삭제하거나 seed를 되돌리세요")
            else:
                oks.append("pr.automation=none — PR 자동화 스크립트 없음 (정상)")
        else:
            if not os.path.exists(pr_script):
                problems.append(f"pr.automation={automation}인데 scripts/create_pr.py가 없습니다 — 재렌더하세요")
            elif not generated_pr:
                problems.append("scripts/create_pr.py가 harness-interview 생성본이 아닙니다 — "
                                "PR 단계 일치를 확인할 수 없습니다")
            else:
                m = re.search(r'PR_AUTOMATION = "([^"]+)"', pr_body)
                stage = m.group(1) if m else None
                check(stage == automation,
                      f"PR 자동화 단계 일치 (policy={automation}, create_pr.py={stage})",
                      f"PR 자동화 단계 불일치: policy={automation}, "
                      f"create_pr.py={stage!r} — 재렌더하세요")
                pmatch = re.search(
                    r'PLATFORM_PROVIDER = "([^"]+)"', pr_body)
                script_provider = pmatch.group(1) if pmatch else "github"
                check(script_provider == provider,
                      f"PR/MR 플랫폼 일치 (policy={provider}, "
                      f"create_pr.py={script_provider})",
                      f"PR/MR 플랫폼 불일치: policy={provider}, "
                      f"create_pr.py={script_provider!r} — 재렌더하세요")
                check(os.access(pr_script, os.X_OK),
                      "scripts/create_pr.py 실행 권한 OK",
                      "scripts/create_pr.py 실행 권한 없음 (chmod +x 필요)")
            if automation == "auto-merge":
                interview = (seed or {}).get("interview") or {}
                approver = interview.get("approver")
                check(risk_accepted(interview, "auto-merge")
                      and isinstance(approver, str) and bool(approver.strip()),
                      "auto-merge 구조화 위험 수용+승인자 기록 있음",
                      "pr.automation=auto-merge인데 seed에 target=auto-merge, "
                      "accepted=true인 구조화 위험 수용 또는 승인자(approver) "
                      "기록이 없습니다")

        mcp_policy = policy.get("mcp") or {}
        if mcp_policy.get("conflicts"):
            warns.append(".mcp.json 동일 이름 다른 설정 충돌이 기록돼 있습니다: "
                         + ", ".join(mcp_policy["conflicts"]) + " (기존 설정 유지 중)")
        if mcp_policy.get("unpinned"):
            warns.append("버전 핀 없는 MCP 서버: " + ", ".join(mcp_policy["unpinned"])
                         + " — 실행 시점 최신 코드가 내려받아지거나 원격 배포가 "
                           "바뀔 수 있습니다. 정확한 버전·이미지 다이제스트 핀 "
                           "권장 (원격 URL은 신뢰 경계 확인)")
        npx_names = [name for name, cfg in expected_mcp_entries(seed).items()
                     if isinstance(cfg, dict) and cfg.get("command") == "npx"]
        if npx_names and not mcp_registry_of(seed or {}):
            warns.append("mcp.registry가 없어 npx MCP 서버("
                         + ", ".join(sorted(npx_names))
                         + ")는 실행 시점 자동 설치됩니다 (무결성 미검증). "
                         "사내 미러 https URL을 seed mcp.registry에 적고 "
                         "재렌더하세요")

    # --- 요구사항 PM ↔ policy/seed/생성물 ---
    pm_policy = (policy or {}).get("pm")
    pm = normalize_pm(pm_policy) if isinstance(pm_policy, dict) \
        else normalize_pm(seed or {})
    pm_mode = pm["mode"]
    if pm_mode not in ("none", "basic", "full"):
        problems.append(f"pm.mode 값 오류: {pm_mode!r} (가능: none/basic/full)")
        pm_mode = "none"
    nag_on_start = pm.get("nag_on_start", "summary")
    if nag_on_start not in ("off", "summary", "detail"):
        problems.append(f"pm.nag_on_start 값 오류: {nag_on_start!r} "
                        "(가능: off/summary/detail)")
        nag_on_start = "off"
    dashboard_server = pm.get("dashboard_server", "auto")
    if dashboard_server not in ("auto", "off"):
        problems.append(f"pm.dashboard_server 값 오류: "
                        f"{dashboard_server!r} (가능: auto/off)")
        dashboard_server = "off"
    for rel, needed in (("scripts/pm_report.py", pm_mode != "none"),
                        ("scripts/sync_issues.py", pm_mode == "full"),
                        ("scripts/dashboard_on_start.py", False),
                        ("scripts/nag_on_start.py",
                         pm_mode != "none" and nag_on_start != "off"),
                        # execution_event 훅은 기본 생성 중단 — 잔존 WARN 전용
                        (".claude/hooks/execution_event.py", False)):
        script_path = os.path.join(project_dir, rel)
        body = ""
        if os.path.exists(script_path):
            body = Path(script_path).read_text(encoding="utf-8", errors="ignore")
        generated = (f"harness-interview가 프로젝트 {rel}로 생성" in body
                     or f"harness-interview가 {rel}로 생성" in body)
        if rel == "scripts/sync_issues.py" and generated and needed:
            provider = normalize_platform(
                {"platform": (policy or {}).get("platform") or
                 (seed or {}).get("platform")})["provider"]
            check(f'"provider": "{provider}"' in body,
                  f"이슈 동기화 플랫폼 일치 (policy={provider})",
                  f"이슈 동기화 플랫폼 불일치: policy={provider}인데 "
                  "sync_issues.py 내장 설정이 다릅니다 — 재렌더하세요")
        if rel == "scripts/dashboard_on_start.py":
            # v0.9.7 자동 열기 제거 잔존 감지 (자동 삭제 금지)
            if generated:
                problems.append(
                    "대시보드 자동 열기 잔존: 생성된 "
                    "scripts/dashboard_on_start.py가 남아 있습니다 — "
                    "v0.9.7부터 세션 시작 자동 최신화/브라우저 열기를 하지 않습니다. "
                    "자동 삭제하지 않으니 직접 지우고 SessionStart 배선도 "
                    "제거한 뒤 재렌더하세요")
            elif os.path.exists(script_path):
                warns.append(
                    "scripts/dashboard_on_start.py가 있지만 "
                    "harness-interview 생성본이 아닙니다 — v0.9.7부터 "
                    "대시보드 자동 열기는 없으니 SessionStart 배선이 "
                    "있으면 직접 제거하세요")
            else:
                oks.append("대시보드 자동 열기 스크립트 없음 (정상)")
            continue
        if rel == ".claude/hooks/execution_event.py":
            # 기본 생성하지 않는 선택 연동 훅: 없어도 정상, 남아 있으면
            # 자동 삭제·FAIL 없이 WARN만 한다 (수동 배선 프로젝트 보호).
            if os.path.exists(script_path):
                warns.append(
                    "선택 연동 훅 .claude/hooks/execution_event.py가 "
                    "남아 있습니다 — 이제 기본 생성하지 않으니, 수동 "
                    "배선해 쓰는 경우가 아니면 직접 지우세요 "
                    "(자동 삭제하지 않습니다)")
            continue
        if not needed:
            if generated:
                problems.append(f"pm.mode={pm_mode}인데 생성된 {rel}가 남아 있습니다 — "
                                "삭제하거나 seed를 되돌리세요")
            else:
                oks.append(f"pm.mode={pm_mode} — {rel} 없음 (정상)")
        elif not os.path.exists(script_path):
            problems.append(f"pm.mode={pm_mode}인데 {rel}가 없습니다 — 재렌더하세요")
        elif not generated:
            problems.append(f"{rel}가 harness-interview 생성본이 아닙니다 — "
                            "PM 모드 일치를 확인할 수 없습니다")
        else:
            m = re.search(r'PM_MODE = "([^"]+)"', body)
            embedded = m.group(1) if m else None
            check(embedded == pm_mode,
                  f"PM 모드 일치 (policy={pm_mode}, {rel}={embedded})",
                  f"PM 모드 불일치: policy={pm_mode}, {rel}={embedded!r} — 재렌더하세요")
            check(os.access(script_path, os.X_OK),
                  f"{rel} 실행 권한 OK",
                  f"{rel} 실행 권한 없음 (chmod +x 필요)")

    # SessionStart 잔소리 훅 배선 ↔ policy + 대시보드 자동 열기 배선 잔존
    session_hosts = []
    if claude_target:
        session_hosts.append(("Claude Code settings.json", json.dumps(
            _as_dict(settings.get("hooks")).get("SessionStart", [])
            if settings is not None else [])))
    if codex_target:
        session_hosts.append(("Codex .codex/hooks.json", json.dumps(
            codex_hooks.get("SessionStart", [])
            if codex_hooks is not None else [])))
    if opencode_target:
        session_hosts.append(("OpenCode 플러그인 session.created",
                              opencode_plugin_text))
    for label, marker, value in (
            ("대시보드 자동 열기", "dashboard_on_start.py", "off"),
            ("대시보드 서버", "--ensure-server", dashboard_server),
            ("잔소리", "nag_on_start.py", nag_on_start)):
        for where, session_text in session_hosts:
            session_wired = marker in session_text
            if marker == "dashboard_on_start.py":
                check(not session_wired,
                      f"SessionStart 대시보드 자동 열기 배선 없음 ({where}, 정상)",
                      f"대시보드 자동 열기 잔존: {where}에 SessionStart "
                      "대시보드 훅(dashboard_on_start.py)이 배선돼 남아 "
                      "있습니다 — v0.9.7부터 자동 최신화/브라우저 열기를 하지 "
                      "않으니 재렌더해 배선을 제거하거나 직접 지우세요 "
                      "(스크립트도 자동 삭제하지 않으니 직접 지우세요)")
            elif marker == "--ensure-server":
                if pm_mode != "none" and value == "auto":
                    check(session_wired,
                          f"SessionStart 대시보드 서버 자동 실행 배선됨 "
                          f"({where}, dashboard_server=auto)",
                          f"pm.dashboard_server=auto인데 {where}에 "
                          "SessionStart 대시보드 서버 자동 실행 훅"
                          "(--ensure-server)이 배선되지 않았습니다 — "
                          "재렌더하세요")
                else:
                    check(not session_wired,
                          f"dashboard_server={value if pm_mode != 'none' else 'none'}"
                          f" — SessionStart 대시보드 서버 훅 미배선 ({where}, 정상)",
                          f"대시보드 서버 자동 실행이 꺼져 있는데 {where}에 "
                          "SessionStart 대시보드 서버 훅(--ensure-server)이 "
                          "배선돼 있습니다 — 재렌더하거나 훅을 제거하세요")
            elif pm_mode != "none" and value != "off":
                check(session_wired,
                      f"SessionStart {label} 훅 배선됨 ({where}, {marker[:-3]}={value})",
                      f"pm.{marker[:-3]}={value}인데 {where}에 SessionStart "
                      f"{label} 훅({marker})이 배선되지 않았습니다 — 재렌더하세요")
            else:
                check(not session_wired,
                      f"{marker[:-3]}={value if pm_mode != 'none' else 'none'}"
                      f" — SessionStart {label} 훅 미배선 ({where}, 정상)",
                      f"{label}가 꺼져 있는데 {where}에 SessionStart {label} "
                      f"훅({marker})이 배선돼 있습니다 — 재렌더하거나 훅을 제거하세요")

    # PM 승인 기록 + 기한 초과 (spec-seed/tasks가 있을 때)
    spec_seed_path = os.path.join(project_dir, "spec-seed.yaml")
    spec_seed = None
    if os.path.exists(spec_seed_path):
        try:
            spec_seed = load_yaml_file(spec_seed_path)
            if not isinstance(spec_seed, dict):
                spec_seed = None
        except Exception as e:
            problems.append(f"spec-seed.yaml 파싱 실패: {e}")
    if pm_mode == "full":
        if spec_seed is None:
            problems.append("pm.mode=full인데 spec-seed.yaml이 없어 승인 기록"
                            "(approval)을 확인할 수 없습니다 — full 모드는 "
                            "spec-seed.yaml과 approval 기록이 필수입니다")
        else:
            approval_problems = validate_approval(spec_seed.get("approval"))
            # 승인 외부 증거는 spec approval.evidence 또는 harness-seed
            # interview.approval_evidence 중 한 곳에 유효하게 있어야 한다.
            spec_evidence = (spec_seed.get("approval") or {}).get(
                "evidence") if isinstance(
                spec_seed.get("approval"), dict) else None
            harness_evidence = ((seed or {}).get("interview") or {}).get(
                "approval_evidence") if isinstance(
                (seed or {}).get("interview"), dict) else None
            evidence_ok = (
                spec_evidence is not None
                and not validate_approval_evidence(
                    spec_evidence, "approval.evidence")) or (
                harness_evidence is not None
                and not validate_approval_evidence(harness_evidence))
            if not evidence_ok:
                approval_problems = approval_problems + [
                    "승인 외부 증거(approval_evidence)가 없습니다 — "
                    "spec-seed approval.evidence 또는 harness-seed "
                    "interview.approval_evidence에 {type, ref}를 기록하세요"]
            check(not approval_problems,
                  "PM full 승인 기록+외부 증거 있음 (spec-seed approval)",
                  "pm.mode=full인데 spec-seed 승인 기록이 없습니다: "
                  + "; ".join(approval_problems)
                  + " — 승인 후 approval을 기록하고 render_specs를 다시 실행하세요")
    # 승인 증거 오프라인 실존 확인 (git 커밋/CODEOWNERS 파일).
    _evidence = ((seed or {}).get("interview") or {}).get(
        "approval_evidence") if isinstance(
        (seed or {}).get("interview"), dict) else None
    if _evidence is not None and not validate_approval_evidence(_evidence):
        _ev_problems, _ev_warns = approval_evidence_offline(
            _evidence, project_dir)
        problems.extend(_ev_problems)
        warns.extend(_ev_warns)
        if not _ev_problems and not _ev_warns:
            oks.append("approval_evidence 오프라인 실존 확인 OK")
    if pm_mode != "none":
        today_date = today or datetime.date.today()
        pm_items = []
        tasks_path = os.path.join(project_dir, "tasks.yaml")
        if os.path.exists(tasks_path):
            try:
                tasks_data = load_yaml_file(tasks_path)
                if isinstance(tasks_data, dict):
                    pm_items = [t for t in tasks_data.get("tasks") or []
                                if isinstance(t, dict)]
            except Exception as e:
                warns.append(f"tasks.yaml 파싱 실패로 기한 검사를 건너뜁니다: {e}")
        if not pm_items and isinstance(spec_seed, dict):
            pm_items = [r for r in spec_seed.get("requirements") or []
                        if isinstance(r, dict)]
        overdue = []
        for item in pm_items:
            due = parse_due_date(item.get("due"))
            if due is not None and due < today_date \
                    and normalize_status(item.get("status")) != "done":
                overdue.append(f"{item.get('id')} (기한 {due.isoformat()})")
        if overdue:
            warns.append(f"PM 기한 초과 {len(overdue)}건 (기준일 {today_date.isoformat()}): "
                         + ", ".join(overdue)
                         + " — scripts/pm_report.py로 전체 현황을 확인하세요")
        elif pm_items:
            oks.append(f"PM 기한 초과 없음 (기준일 {today_date.isoformat()}, "
                       f"{len(pm_items)}건 검사)")

    # --- .mcp.json (Claude Code 타깃일 때만; 그 외는 잔존 WARN으로 표시) ---
    mcp_path = os.path.join(project_dir, ".mcp.json")
    if claude_target and not os.path.exists(mcp_path) \
            and expected_mcp_entries(seed):
        problems.append(".mcp.json 없음 — seed mcp.allowlist에 서버가 있는데 "
                        "파일이 없습니다. 재렌더하세요")
    if claude_target and os.path.exists(mcp_path):
        try:
            with open(mcp_path, encoding="utf-8") as _f:
                _mcp_data = json.load(_f)
            servers = _as_dict(_mcp_data).get("mcpServers", {})
            empty = [n for n, cfg in servers.items() if not cfg]
            check(not empty, ".mcp.json 빈 항목 없음",
                  f".mcp.json 빈 설정 항목: {empty} (command/url 필요)")
            # seed allowlist(+registry 반영)와 .mcp.json 대조. 기존 다른 설정
            # 충돌로 유지된 서버(policy mcp.conflicts)는 FAIL이 아니다.
            conflicts = set(_as_dict((policy or {}).get("mcp")).get(
                "conflicts") or [])
            mcp_json_problems = []
            for name, desired in expected_mcp_entries(seed).items():
                if name in conflicts:
                    continue
                actual = servers.get(name)
                if not isinstance(actual, dict):
                    mcp_json_problems.append(f"{name} 없음")
                elif actual != desired:
                    mcp_json_problems.append(
                        f"{name} 설정 불일치 (registry 포함)")
            if expected_mcp_entries(seed):
                check(not mcp_json_problems,
                      ".mcp.json MCP ↔ seed allowlist/registry 일치",
                      ".mcp.json MCP 불일치: "
                      + "; ".join(mcp_json_problems)
                      + " — 재렌더하거나 설정을 seed에 맞추세요")
            preserved_mcp = set(
                _as_dict((policy or {}).get("preserved")).get("mcp_servers")
                or _as_dict((policy or {}).get("mcp")).get("preserved") or [])
            extra_mcp = [n for n in servers
                         if n not in expected_mcp_entries(seed)
                         and n not in preserved_mcp]
            check(not extra_mcp,
                  ".mcp.json에 allowlist 밖 추가 MCP 서버 없음",
                  ".mcp.json에 seed allowlist에 없는 추가 MCP 서버: "
                  + ", ".join(sorted(extra_mcp))
                  + " — seed mcp.allowlist에 적거나 제거하세요 "
                  "(렌더 시점 보존 기록이 있으면 통과합니다)")
            preserved_hashes = _as_dict(
                _as_dict((policy or {}).get("preserved")).get(
                    "mcp_server_hashes"))
            for name in sorted(preserved_mcp):
                if name not in servers:
                    continue
                recorded = preserved_hashes.get(name)
                if not recorded:
                    warns.append(
                        f"보존 MCP 서버 {name}의 설정 해시 기록이 없습니다 "
                        "— 재렌더해 해시를 기록하세요 (변경 탐지 불가)")
                elif recorded != _config_hash(servers[name]):
                    problems.append(
                        f"보존 MCP 서버 {name} 설정이 렌더 시점 해시와 "
                        "다릅니다 — command/url이 바뀌었으면 seed "
                        "allowlist에 적거나 재렌더해 기록을 갱신하세요")
        except Exception as e:
            problems.append(f".mcp.json 파싱 실패: {e}")

    for rel in ("traceability.yaml", ".harness/interview-state.yaml"):
        path = os.path.join(project_dir, rel)
        if os.path.exists(path):
            try:
                load_yaml_file(path)
                oks.append(f"{rel} 파싱 OK")
            except Exception as e:
                problems.append(f"{rel} 파싱 실패: {e}")

    # 훅 명령 실행 프로브 (깨진 python3/bash shim, WSL bash 등)
    _hook_cmds = _hook_commands(settings, codex_hooks)
    _hook_problems = hook_command_problems(_hook_cmds)
    if _hook_problems:
        warns.extend(_hook_problems)
    elif any(_hook_command_base(c) in
             ("python3", "python", "python3.exe", "python.exe",
              "bash", "bash.exe") for c in _hook_cmds):
        oks.append("훅 명령 실행 가능 (python3/bash 실제 실행 확인)")

    # traceability 원장 ↔ spec-seed REQ 불일치 경고.
    # 원장은 사람이 행을 채우는 구조라 render가 REQ 행을 자동 등록하지
    # 않는다. 불일치를 경고해 거짓 안심을 막는다 (FAIL 아님).
    _trace_cfg = (seed or {}).get("traceability") or {}
    if _trace_cfg.get("enabled") and isinstance(spec_seed, dict):
        _ledger_rel = _trace_cfg.get("ledger") or "traceability.yaml"
        _ledger_path = os.path.join(project_dir, _ledger_rel)
        _spec_ids = [str(r["id"]) for r in spec_seed.get("requirements") or []
                     if isinstance(r, dict) and r.get("id")]
        if _spec_ids and os.path.exists(_ledger_path):
            try:
                _ledger = load_yaml_file(_ledger_path) or {}
                _ledger_ids = [str(r["id"]) for r in
                               _ledger.get("requirements") or []
                               if isinstance(r, dict) and r.get("id")]
                _missing = [i for i in _spec_ids if i not in _ledger_ids]
                _stale = [i for i in _ledger_ids if i not in _spec_ids]
                if _missing or _stale:
                    warns.append(
                        "traceability 원장 불일치: spec-seed REQ 중 원장에 "
                        f"없는 행 {_missing or '없음'}, 원장에만 있는 행 "
                        f"{_stale or '없음'} — 원장은 사람이 행을 채우는 "
                        "구조라 자동 등록되지 않습니다. "
                        f"{_ledger_rel}에 행을 직접 추가/정리하세요")
                else:
                    oks.append("traceability 원장 ↔ spec-seed REQ 일치")
            except Exception:
                pass  # 파싱 실패는 위에서 이미 FAIL로 보고됨

    # 메타데이터 예산: 에이전트/스킬 description 총량 (목록 예산 초과 시 잘림 위험)
    total_desc = 0
    for pat in (".claude/agents/*.md", ".claude/skills/*/SKILL.md"):
        for f in _glob.glob(os.path.join(project_dir, pat)):
            for line in Path(f).read_text(encoding="utf-8", errors="ignore").splitlines(True):
                if line.startswith("description:"):
                    total_desc += len(line.split(":", 1)[1].strip())
                    break
    check(total_desc <= 8000,
          f"메타데이터 예산 내 (description 총 {total_desc}자)",
          f"메타데이터 예산 초과 (description 총 {total_desc}자 > 8000, 목록 잘림 위험 — description 축소 필요)")

    # 코드 지도: 있을 때만 낡음·손상 WARN (기본 꺼짐, 조언 전용)
    warns.extend(code_map_problems(project_dir))

    # 컨텍스트 린트: 지침 파일 비대·깨진 내부 링크는 WARN (FAIL 아님)
    lint_problems = context_lint_problems(project_dir)
    if lint_problems:
        warns.extend(lint_problems)
    else:
        oks.append("컨텍스트 린트 통과 (지침 파일 줄 수 상한·내부 링크)")

    oks.append("변조 탐지 한계: seed+policy+manifest를 함께 일관되게 변조하면 "
               "doctor는 탐지할 수 없습니다. 무결성이 중요하면 버전 관리·서명·CI "
               "같은 외부 기준으로 고정하세요.")
    for msg in oks:
        print("OK  ", msg)
    for msg in warns:
        print("WARN", msg)
    for msg in problems:
        print("FAIL", msg)
    print(f"\n점검 완료: OK {len(oks)} / WARN {len(warns)} / FAIL {len(problems)}")
    if problems:
        print("\n조치 안내:")
        hints = [
            ("미적용 .new 제안", "각 .new 파일을 원본과 diff로 비교해 적용 여부를 정하세요. "
             "적용할 것은 원본을 교체(백업은 .harness-backup/)하고, 거부할 것은 "
             "render_harness.py --reject <상대경로>로 기록한 뒤 재렌더하세요."),
            ("의미 대조 실패", "본문이 정책 기대값과 다릅니다. 의도한 수정이면 재렌더해 .new 제안을 만들고 "
             "render_harness.py --reject <상대경로>로 거부 기록하세요. 아니면 seed에 반영해 재렌더하세요."),
            ("manifest 항목 누락", "manifest에서 항목을 지워도 기대 파일 목록(seed/policy 도출)과 대조해 탐지합니다. 재렌더하세요."),
            ("seed 게이트 재검증 실패", "seed가 게이트(clarity·결정 근거·위험 수용·승인 기록)를 통과하지 못합니다. "
             "--force로 렌더했어도 doctor는 FAIL입니다. 인터뷰/seed를 보완하세요."),
            ("manifest 드리프트", "생성 후 수동 수정/삭제된 파일입니다. 의도한 수정이면 seed에 반영해 재렌더하고, "
             "아니면 원본으로 되돌린 뒤 재렌더해 manifest를 갱신하세요."),
            ("seed_sha256 불일치", "seed가 마지막 렌더 이후 바뀌었습니다. 변경이 의도한 것이면 재렌더하세요."),
            ("policy.json과 seed 불일치", "policy.json은 렌더 시점 결정 기록입니다. 재렌더하면 seed 기준으로 갱신됩니다."),
            ("실행 권한 없음", "chmod +x 로 실행 권한을 주세요 (예: chmod +x verify.sh .claude/hooks/stop_verify.sh)."),
            ("deny에 Edit 차단 없음", "seed permission.deny_paths를 확인하고 재렌더하세요. Read만 막으면 편집으로 우회됩니다."),
            ("훅 경로가 상대 경로", "재렌더하면 ${CLAUDE_PROJECT_DIR} 기준 경로로 교체됩니다."),
            ("빈 설정 항목", ".mcp.json의 해당 서버에 command/args 또는 url을 채우거나 항목을 지우세요."),
            ("메타데이터 예산 초과", "에이전트/스킬 description을 줄이세요. 목록 예산을 넘으면 설명이 잘려 트리거가 약해집니다."),
            ("남아 있습니다", "seed 결정이 꺼졌는데 이전 생성물이 남아 있습니다. 삭제하거나 seed를 되돌린 뒤 재렌더하세요."),
            ("잔존", "v0.9.7에서 제거된 대시보드 자동 열기 잔존입니다. scripts/dashboard_on_start.py와 SessionStart 배선을 직접 지우고 재렌더하세요 (자동 삭제하지 않습니다)."),
            ("config.toml 매핑 불일치", "기존 .codex/config.toml을 덮어쓰지 않아 생긴 불일치일 수 있습니다. "
             "config.toml.new 제안을 검토해 적용하거나, seed 결정을 기존 설정에 맞추세요."),
            ("공통 본문", "CLAUDE.md/AGENTS.md는 같은 공통 본문으로 생성됩니다. 직접 고친 쪽을 seed에 반영해 재렌더하세요."),
            ("없음", "render_harness.py를 실행해 생성했는지, --project-dir가 맞는지 확인하세요."),
            ("파싱 실패", "해당 파일의 문법 오류를 고치거나, .new 제안으로 다시 렌더해 교체하세요."),
        ]
        shown = set()
        for msg in problems:
            for key, hint in hints:
                if key in msg and hint not in shown:
                    shown.add(hint)
                    print(f" - [{key}] {hint}")
                    break
    return 1 if problems else 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser(
        description="생성된 하네스 점검 (manifest/policy/seed 대조, 훅 배선, 드리프트). "
                    "하위 폴더에서 실행하면 프로젝트 루트를 상향 탐색합니다.")
    ap.add_argument("project_dir", nargs="?", default=".",
                    help="프로젝트 디렉터리 (기본: 현재 폴더에서 상향 탐색)")
    ap.add_argument("--today", help="PM 기한 초과 검사 기준일 YYYY-MM-DD (기본: 오늘)")
    args = ap.parse_args()
    today = None
    if args.today:
        today = parse_due_date(args.today)
        if today is None:
            print(f"오류: --today 형식 오류: {args.today!r} (YYYY-MM-DD)",
                  file=sys.stderr)
            sys.exit(2)
    sys.exit(main(args.project_dir, today=today))
