#!/usr/bin/env python3
"""세션 시작 잔소리 — harness-interview가 프로젝트 scripts/nag_on_start.py로 생성한다.

Claude Code(.claude/settings.json)와 Codex(.codex/hooks.json) 양쪽
SessionStart 훅으로 배선된다 (pm.mode basic/full + pm.nag_on_start가
off가 아닐 때만 생성·배선). 대시보드 브라우저는 세션 시작 시 자동으로
열리지 않으며, 로컬 서버 자동 실행은 별도 SessionStart 훅
(pm_report.py --ensure-server, pm.dashboard_server=auto일 때)이 맡는다.
- summary(선권고·구버전 seed 기본): 건수와 가장 오래된 항목, 다음 행동 한 줄.
- detail: 항목 목록까지 출력한다.
- off: 생성·배선하지 않는다.
기한 초과, 장기 차단(3일 이상), 담당 미정, 기한 임박(overdue_warn_days
이내)만 사실대로 상기시킨다. 해당 항목이 없거나 원장(tasks.yaml/
spec-seed.yaml)이 없으면 아무것도 출력하지 않는다. 어떤 실패도 세션
시작을 막지 않도록 항상 exit 0이다. 텍스트 출력만이라 동의 게이트가
필요 없다. 끄려면 seed pm.nag_on_start를 off로 바꾸고
재렌더한다. 대시보드는 화면, 잔소리는 텍스트 요약으로 역할을 나눈다.
"""
import argparse
import datetime
import importlib.util
import json
import os
import sys
MIN_PYTHON = (3, 8)  # 실제 하한 (패키지 공통)
if sys.version_info[:2] < MIN_PYTHON:
    raise SystemExit(0)  # 세션 시작을 막지 않는다
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

PM_MODE = "__PM_MODE__"
try:
    PM_CONFIG = json.loads(r"""__PM_CONFIG_JSON__""")
except Exception:  # 템플릿 원본을 직접 실행한 경우
    PM_CONFIG = {}

LONG_BLOCKED_DAYS = 3


def _project_root():
    env_root = os.environ.get("CLAUDE_PROJECT_DIR")
    if env_root and os.path.isdir(env_root):
        return os.path.abspath(env_root)
    # scripts/의 부모가 프로젝트 루트다 (훅은 프로젝트 루트 기준으로 배선됨)
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _load_pm_report():
    """같은 폴더의 pm_report.py를 불러 원장 로딩/병합 로직을 재사용한다."""
    script = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                          "pm_report.py")
    if not os.path.exists(script):
        return None
    spec = importlib.util.spec_from_file_location("pm_report_generated", script)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _collect(module, root, today, warn_days):
    """(초과, 장기차단, 담당미정, 임박) 목록. 원장 없으면 None."""
    spec_path = os.path.join(root, "spec-seed.yaml")
    tasks_path = os.path.join(root, "tasks.yaml")
    if not (os.path.exists(spec_path) or os.path.exists(tasks_path)):
        return None
    spec, _ = module.load_yaml_file(spec_path)
    tasks, _ = module.load_yaml_file(tasks_path)
    items = module.merge_items(module.req_items(spec, "requirements"),
                               module.req_items(tasks, "tasks"))
    overdue, long_blocked, unassigned, due_soon = [], [], [], []
    for item in items:
        if item["status"] == "done":
            continue
        due = module.parse_date(item.get("due"))
        if due is not None and due < today:
            overdue.append((due, item))
        elif due is not None and due <= today + datetime.timedelta(
                days=warn_days):
            due_soon.append((due, item))
        if item["status"] == "blocked":
            days = module.blocked_days(item, today)
            if days is not None and days >= LONG_BLOCKED_DAYS:
                long_blocked.append((days, item))
        owner = item.get("owner")
        if not owner or str(owner).strip() in ("", "(미정)"):
            unassigned.append(item)
    overdue.sort(key=lambda pair: (pair[0], pair[1]["id"]))
    due_soon.sort(key=lambda pair: (pair[0], pair[1]["id"]))
    long_blocked.sort(key=lambda pair: (-pair[0], pair[1]["id"]))
    unassigned.sort(key=lambda item: item["id"])
    return overdue, long_blocked, unassigned, due_soon


def _label(item):
    title = str(item.get("title") or "").strip()
    return f"{item['id']} {title}".strip()


def _next_action(overdue, long_blocked, unassigned, due_soon, today):
    if overdue:
        due, item = overdue[0]
        return (f"다음 행동: {_label(item)} — 기한 {due.isoformat()}"
                f"({(today - due).days}일 초과)부터 처리하거나 기한을 다시 정하세요.")
    if long_blocked:
        days, item = long_blocked[0]
        return (f"다음 행동: {_label(item)} — {days}일째 차단 중입니다. "
                "차단 사유를 해소하거나 담당을 바꾸세요.")
    if unassigned:
        return (f"다음 행동: {_label(unassigned[0])} — 담당자를 정하세요.")
    due, item = due_soon[0]
    return (f"다음 행동: {_label(item)} — 기한 {due.isoformat()}이 "
            "가까워졌습니다. 오늘 착수 여부를 정하세요.")


def _render(mode, groups, today):
    overdue, long_blocked, unassigned, due_soon = groups
    if not (overdue or long_blocked or unassigned or due_soon):
        return ""
    next_action = _next_action(overdue, long_blocked, unassigned,
                               due_soon, today)
    if mode == "detail":
        lines = ["잔소리: 세션 시작 점검"]
        for due, item in overdue:
            lines.append(f"- 기한 초과: {_label(item)} "
                         f"(기한 {due.isoformat()}, {(today - due).days}일 초과)")
        for days, item in long_blocked:
            lines.append(f"- 장기 차단: {_label(item)} ({days}일째)")
        for item in unassigned:
            lines.append(f"- 담당 미정: {_label(item)}")
        for due, item in due_soon:
            lines.append(f"- 기한 임박: {_label(item)} (기한 {due.isoformat()})")
        lines.append(next_action)
        return "\n".join(lines)
    parts = []
    if overdue:
        due, item = overdue[0]
        parts.append(f"기한 초과 {len(overdue)}건"
                     f"(가장 오래된 {_label(item)}, {(today - due).days}일 초과)")
    if long_blocked:
        days, item = long_blocked[0]
        parts.append(f"장기 차단 {len(long_blocked)}건"
                     f"(가장 오래된 {_label(item)}, {days}일째)")
    if unassigned:
        parts.append(f"담당 미정 {len(unassigned)}건")
    if due_soon:
        parts.append(f"기한 임박 {len(due_soon)}건")
    return "잔소리: " + ", ".join(parts) + ".\n" + next_action


def _code_map_pointer(root):
    """코드 지도가 있을 때만 포인터 한 줄 (조언용·원본 확인 명시)."""
    map_path = os.path.join(root, ".harness", "code-map.json")
    if os.path.islink(map_path) or not os.path.isfile(map_path):
        return ""
    generated = ""
    try:
        if os.path.getsize(map_path) <= 16 * 1024 * 1024:
            with open(map_path, encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                generated = str(data.get("generated_at") or "")[:10]
    except Exception:
        generated = ""
    when = f" (생성 {generated})" if generated else ""
    return (f"코드 지도: .harness/code-map.json{when} — 조언용이며 "
            "수정 전 원본 확인, 낡음은 code_map.py check로 확인하세요.")


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="세션 시작 시 기한 초과·장기 차단·담당 미정·기한 임박을 "
                    "짧게 상기시킵니다. 항목이 없으면 아무것도 출력하지 않고, "
                    "항상 exit 0입니다.")
    parser.add_argument("--project-dir", help="프로젝트 루트 (기본: 자동 탐지)")
    parser.add_argument("--today", help="기준일 YYYY-MM-DD (기본: 오늘)")
    args = parser.parse_args(argv)
    try:
        mode = PM_CONFIG.get("nag_on_start", "summary")
        if PM_MODE not in ("basic", "full") or mode not in ("summary", "detail"):
            return 0
        today = datetime.date.today()
        if args.today:
            today = datetime.date.fromisoformat(args.today)
        root = os.path.abspath(args.project_dir) if args.project_dir \
            else _project_root()
        module = _load_pm_report()
        if module is None:
            return 0
        warn_days = PM_CONFIG.get("overdue_warn_days", 3)
        if isinstance(warn_days, bool) or not isinstance(warn_days, int) \
                or warn_days < 0:
            warn_days = 3
        pointer = _code_map_pointer(root)
        groups = _collect(module, root, today, warn_days)
        if groups is None:
            if pointer:
                print(pointer)
            return 0  # 원장이 아직 없으면 잔소리는 건너뜀
        text = _render(mode, groups, today)
        if text:
            print(text)
        if pointer:
            print(pointer)
    except Exception:
        pass  # 세션 시작을 막지 않는다
    return 0


if __name__ == "__main__":
    sys.exit(main())
