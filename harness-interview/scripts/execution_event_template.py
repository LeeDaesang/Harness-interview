#!/usr/bin/env python3
"""서브에이전트 실행 이벤트 훅 (선택 연동, 기본 배선 없음).

harness-interview가 .claude/hooks/execution_event.py로 생성한다
(pm.mode basic/full일 때). Claude Code와 Codex 모두 공식 훅
SubagentStart/SubagentStop을 제공하지만, 이 훅은 기본으로
배선하지 않는다. 일반 세션 서브에이전트를 대시보드 에이전트 탭에
표시하려면 사용자가 직접 .claude/settings.json 또는
.codex/hooks.json에 SubagentStart/SubagentStop으로 이 스크립트를
배선해야 한다 (가이드의 선택 연동 절 참조). 실제 세션 표시는
미검증이다.

기록하는 것: 시각, 해시한 세션/에이전트 식별자, agent_type,
시작/종료 이벤트와 상태뿐이다. 프롬프트 본문, 마지막 응답
본문(last_assistant_message), 트랜스크립트 경로
(agent_transcript_path), 원본 session_id/agent_id는 기록하지
않는다. agent_type이 비어 있는 내부 헬퍼는 기록하지 않는다.
어떤 실패도 세션을 막지 않도록 항상 exit 0에 {}를 출력한다.
원장은 reports/execution-events.jsonl이며, 프로젝트 밖을
가리키는 symlink면 기록하지 않는다.
"""
import datetime
import hashlib
import json
import os
import re
import sys

MIN_PYTHON = (3, 8)  # 실제 하한 (패키지 공통)
if sys.version_info[:2] < MIN_PYTHON:
    print("{}")
    raise SystemExit(0)
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

PM_MODE = "__PM_MODE__"
MAX_BYTES = 2 * 1024 * 1024
KEEP_LINES = 2000


def _project_root(payload):
    env_root = os.environ.get("CLAUDE_PROJECT_DIR")
    if env_root and os.path.isdir(env_root):
        return os.path.abspath(env_root)
    cwd = payload.get("cwd")
    if isinstance(cwd, str) and os.path.isdir(cwd):
        return os.path.abspath(cwd)
    # .claude/hooks/의 두 단계 위가 프로젝트 루트다
    return os.path.dirname(os.path.dirname(os.path.dirname(
        os.path.abspath(__file__))))


def _hash_id(value):
    if not value:
        return ""
    return hashlib.sha256(str(value).encode("utf-8")).hexdigest()[:12]


def _text(value, limit=80):
    return re.sub(r"[\x00-\x1f\x7f]+", " ",
                  str(value or "")).strip()[:limit]


def _inside(root, dest):
    real_root = os.path.realpath(root)
    ancestor = dest
    while not os.path.lexists(ancestor):
        parent = os.path.dirname(ancestor)
        if parent == ancestor:
            break
        ancestor = parent
    suffix = os.path.relpath(dest, ancestor)
    real_dest = os.path.realpath(ancestor) if suffix == "." else \
        os.path.normpath(os.path.join(os.path.realpath(ancestor), suffix))
    return real_dest == real_root or \
        real_dest.startswith(real_root + os.sep)


def main():
    if any(arg in ("-h", "--help") for arg in sys.argv[1:]):
        print("사용법: SubagentStart/SubagentStop 훅 stdin JSON을 읽어 "
              "reports/execution-events.jsonl에 시작/종료만 기록합니다. "
              "기본 배선은 없으며 선택 연동입니다.")
        return 0
    try:
        raw = sys.stdin.buffer.read() if hasattr(sys.stdin, "buffer") \
            else sys.stdin.read().encode("utf-8", "replace")
        try:
            payload = json.loads(raw.decode("utf-8") or "{}")
        except UnicodeDecodeError:
            payload = json.loads(raw.decode("cp949") or "{}")
    except Exception:
        payload = {}
    if not isinstance(payload, dict):
        payload = {}
    try:
        event_name = payload.get("hook_event_name")
        agent_type = _text(payload.get("agent_type"))
        if event_name in ("SubagentStart", "SubagentStop") and agent_type:
            started = event_name == "SubagentStart"
            session_hash = _hash_id(payload.get("session_id"))
            agent_hash = _hash_id(payload.get("agent_id"))
            record = {
                "ts": datetime.datetime.now().astimezone()
                .isoformat(timespec="seconds"),
                "run_id": "session-" + (session_hash or "unknown"),
                "agent_key": agent_hash or agent_type,
                "agent_role": "subagent",
                "agent_label": agent_type,
                "event": "subagent_started" if started
                         else "subagent_finished",
                "status": "running" if started else "done",
                "message": "서브에이전트 시작" if started
                           else "서브에이전트 종료",
            }
            root = _project_root(payload)
            dest = os.path.join(root, "reports",
                                "execution-events.jsonl")
            if _inside(root, dest):
                os.makedirs(os.path.dirname(dest), exist_ok=True)
                with open(dest, "a", encoding="utf-8",
                          newline="\n") as f:
                    f.write(json.dumps(record, ensure_ascii=False)
                            + "\n")
                if os.path.getsize(dest) > MAX_BYTES:
                    with open(dest, encoding="utf-8",
                              errors="ignore") as f:
                        kept = [ln for ln in f if ln.strip()]
                    with open(dest, "w", encoding="utf-8",
                              newline="\n") as f:
                        f.writelines(kept[-KEEP_LINES:])
    except Exception:
        pass  # 기록 실패가 세션을 막지 않는다
    print("{}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
