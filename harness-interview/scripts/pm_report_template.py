#!/usr/bin/env python3
"""요구사항 PM 진행현황 보고 — harness-interview가 프로젝트 scripts/pm_report.py로 생성한다.

생성 시 PM_MODE/PM_CONFIG 자리에 seed의 pm 결정이 내장된다.
pm.mode basic/full 프로젝트 전용이다 (none이면 생성되지 않는다).

읽는 파일 (프로젝트 루트 기준, 없으면 건너뜀):
  tasks.yaml        작업 원장 (상태의 원본)
  spec-seed.yaml    요구사항 원본 (담당·기한·마일스톤·우선순위 보완)
  traceability.yaml REQ→코드/테스트 연결 (연결 건수만 집계)
  .harness/spec-snapshot.yaml  render_specs가 남긴 직전 스냅샷 (--changes 비교 기준)
  .harness/last-verify.json    verify.sh 마지막 실행 기록 (검증 탭 신선도)
  reports/execution-events.jsonl 실행 이벤트 원장 (에이전트 탭 오피스/타임라인, 검증 탭 게이트·리워드 해킹 기록)
  .harness/interview-state.yaml  현재 진행 단계(stage 기록만, 없으면 기록 없음)

모든 쓰기 경로(--write/--output/--html)는 실경로 기준 프로젝트 안이어야
하며, 밖을 가리키는 symlink면 거부한다.
파일 기반 보고다. 대시보드는 두 가지로 본다. 정적 파일
(--html, 기본 docs/pm-dashboard.html)은 생성 시점 스냅샷이며
실시간이 아니다. 서버 접속(--serve)은 별도 대시보드가 아니라
같은 대시보드(개요/요구사항/진척율/검증/변경이력/에이전트/그래프
탭)를 로컬 서버 프로세스 하나로 127.0.0.1에만 띄운다. 주소만
출력하고 브라우저를 자동으로 열지 않으며, 에이전트 탭과
개요의 에이전트 상태 요약이 /api/execution-events를 polling해
갱신된다. 기록이 없는 탭(검증/변경이력/에이전트/그래프)은
버튼·패널을 만들지 않으며, 기록이 생긴 뒤 다시 생성하면
(서버 모드는 새로고침하면) 다시 나타난다. 개요/요구사항/
진척율은 항상 표시한다. pm.dashboard_server=auto(기본)면 SessionStart 훅이
--ensure-server로 서버를 자동 실행해 주소를 출력하고, 이미 떠
있으면 중복 실행하지 않는다 (off면 자동 실행 없음, 수동 --serve는
가능). --server-status/--stop-server로 확인·종료한다. 수동
--serve 종료는 서버를 띄운 터미널에서 Ctrl+C다.
세션 시작 자동 생성/브라우저 열기는 없다. 대시보드에서는 모든 탭의 REQ 행과
그래프 노드를 선택하면 같은 상세 패널에 원장 필드(있는 것만)가 열린다. 상태값은
todo|in-progress|in-review|done|blocked이며 구버전 pending은 todo로
매핑해 읽는다.
"""
import argparse
import datetime
import hashlib
import http.server
import html as _html
import json
import os
import re
import signal
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
MIN_PYTHON = (3, 8)  # shlex.join 등 실제 하한
if sys.version_info[:2] < MIN_PYTHON:
    print(f"오류: Python 3.8 이상이 필요합니다 "
          f"(현재 Python {sys.version_info[0]}.{sys.version_info[1]}). "
          "Python을 업그레이드한 뒤 다시 실행하세요.", file=sys.stderr)
    raise SystemExit(2)

PM_MODE = "__PM_MODE__"
try:
    PM_CONFIG = json.loads(r"""__PM_CONFIG_JSON__""")
except Exception:  # 템플릿 원본을 직접 실행한 경우
    PM_CONFIG = {}

STATUSES = ("todo", "in-progress", "in-review", "done", "blocked")
LEGACY_STATUS_MAP = {"pending": "todo"}
PRIORITY_WEIGHTS = {"must": 3, "should": 2, "could": 1, "wont": 0, "won't": 0,
                    "high": 3, "medium": 2, "low": 1}
DIFF_FIELDS = ("title", "priority", "owner", "due", "milestone", "status",
               "acceptance", "policy_rules", "exceptions")
# 내용 필드는 전체를 싣지 않고 건수+해시 요약으로만 비교·표시한다
# (합격 기준이 조용히 바뀌는 것을 변경 이력에서 보이게 하되, 본문
# 전체를 diff에 복제하지 않는다).
CONTENT_DIFF_FIELDS = ("acceptance", "policy_rules", "exceptions")
# verify 신선도: 마지막 실행이 이보다 오래되면 검증 탭에 오래됨 경고.
LAST_VERIFY_STALE_DAYS = 7

# --- YAML 입력 상한 (생성 스크립트 내장 복사본) ---
# 단독 실행 파일이라 _yaml_guard를 import할 수 없어 같은 상한을 내장한다:
# 크기 1MiB, 중첩 깊이 64, 항목 수(앵커/별칭 확장 후) 100,000개,
# 문자열 100,000자. billion laughs류 앵커 폭주와 자기 참조 앵커를
# 한국어 오류로 거부한다. PyYAML이 없으면 내장 최소 파서로 읽되 같은
# 상한을 먼저 적용한다 (최소 파서는 앵커/별칭 확장을 안전하게 셀 수 없어
# 앵커/별칭/병합 키가 있으면 상한 오류로 명시 거부한다 — PyYAML 환경에서는
# 확장 개수를 세어 상한 안에서만 허용한다).
MAX_YAML_BYTES = 1024 * 1024
MAX_YAML_DEPTH = 64
MAX_YAML_ITEMS = 100000
MAX_YAML_STRING = 100000
MAX_YAML_EXPANDED_BYTES = 4 * 1024 * 1024
MAX_YAML_INDENT = MAX_YAML_DEPTH * 2


class _YamlLimitError(ValueError):
    """YAML 입력 상한 초과 (한국어 메시지, 상한값 포함)."""


def _yaml_limit_error(what, actual, limit):
    return _YamlLimitError(
        f"YAML 입력 상한 초과: {what}이(가) 상한을 넘었습니다 "
        f"(실제 {actual}, 상한 {limit}). 파일을 나누거나 내용을 줄인 뒤 "
        "다시 실행하세요. (앵커/별칭 폭주 방지 상한 포함)")


def _yaml_check_text(text):
    if isinstance(text, bytes):
        size = len(text)
        text = text.decode("utf-8", "replace")
    else:
        size = len(text.encode("utf-8"))
    if size > MAX_YAML_BYTES:
        raise _yaml_limit_error("파일 크기(바이트)", size, MAX_YAML_BYTES)
    for line in text.splitlines():
        stripped = line.lstrip(" ")
        indent = len(line) - len(stripped)
        if indent > MAX_YAML_INDENT:
            raise _yaml_limit_error("들여쓰기 깊이(공백 수)", indent,
                                    MAX_YAML_INDENT)
        dashes = 0
        rest = stripped
        while rest.startswith("- "):
            dashes += 1
            rest = rest[2:].lstrip(" ")
        if dashes > MAX_YAML_DEPTH:
            raise _yaml_limit_error("리스트 중첩 깊이", dashes,
                                    MAX_YAML_DEPTH)
    depth = 0
    in_s = in_d = False
    i = 0
    while i < len(text):
        ch = text[i]
        if in_d and ch == "\\":
            i += 2
            continue
        if ch == "'" and not in_d:
            in_s = not in_s
        elif ch == '"' and not in_s:
            in_d = not in_d
        elif not in_s and not in_d:
            if ch in "[{":
                depth += 1
                if depth > MAX_YAML_DEPTH:
                    raise _yaml_limit_error("중첩 깊이", depth,
                                            MAX_YAML_DEPTH)
            elif ch in "]}":
                depth = max(0, depth - 1)
        i += 1
    return text


def _yaml_check_value(value):
    memo = {}
    visiting = set()

    def measure(node):
        if isinstance(node, str):
            if len(node) > MAX_YAML_STRING:
                raise _yaml_limit_error("문자열 길이", len(node),
                                        MAX_YAML_STRING)
            return 1, 0, len(node.encode("utf-8"))
        if isinstance(node, int) and not isinstance(node, bool):
            digits = node.bit_length() * 30103 // 100000 + 1
            if digits > MAX_YAML_STRING:
                raise _yaml_limit_error("숫자 자릿수", digits,
                                        MAX_YAML_STRING)
            return 1, 0, digits
        if not isinstance(node, (dict, list, tuple, set)):
            return 1, 0, len(str(node))
        node_id = id(node)
        if node_id in memo:
            return memo[node_id]
        if node_id in visiting:
            raise _YamlLimitError(
                "YAML 입력 상한 초과: 자기 참조 앵커(재귀 구조)는 "
                "지원하지 않습니다. 앵커가 자기 자신을 포함하지 않게 "
                "고친 뒤 다시 실행하세요.")
        visiting.add(node_id)
        total = 1
        depth = 0
        total_bytes = 0
        if isinstance(node, dict):
            children = []
            for key, item in node.items():
                children.append(key)
                children.append(item)
        else:
            children = list(node)
        for child in children:
            count, child_depth, child_bytes = measure(child)
            total += count
            total_bytes += child_bytes
            depth = max(depth, child_depth + 1)
            if total > MAX_YAML_ITEMS:
                raise _yaml_limit_error(
                    "항목 수(앵커/별칭 확장 후)", total, MAX_YAML_ITEMS)
            if total_bytes > MAX_YAML_EXPANDED_BYTES:
                raise _yaml_limit_error(
                    "확장 바이트(앵커/별칭 확장 후)", total_bytes,
                    MAX_YAML_EXPANDED_BYTES)
            if depth > MAX_YAML_DEPTH:
                raise _yaml_limit_error("중첩 깊이", depth,
                                        MAX_YAML_DEPTH)
        visiting.discard(node_id)
        memo[node_id] = (total, depth, total_bytes)
        return total, depth, total_bytes

    measure(value)
    return value


_ANCHOR_TOKEN_RE = re.compile(
    r"(?:^|[\s:\[{\-,])(?:&|\*)[A-Za-z0-9_-]+(?:\s|$|[\]}\-,])"
    r"|<<\s*:")


def _yaml_reject_anchors_for_mini(text):
    """내장 최소 파서용: 앵커/별칭/병합 키를 명시 거부한다.

    최소 파서는 별칭을 펼치지 않아 조용히 잘못 읽는 대신, 확장 규모를
    셀 수 없다는 이유로 상한 오류를 낸다. 앵커를 풀어 쓰거나 PyYAML을
    설치하면 된다.
    """
    for line in text.splitlines():
        stripped = _mini_strip_comment(line)
        if _ANCHOR_TOKEN_RE.search(stripped):
            raise _YamlLimitError(
                "YAML 입력 상한 초과: 내장 최소 파서는 앵커/별칭/병합 키"
                "(<<)의 확장 규모를 셀 수 없어 거부합니다. 앵커를 풀어 "
                "쓰거나 PyYAML을 설치한 뒤 다시 실행하세요. "
                "(앵커/별칭 폭주 방지 상한)")
    return text


# --- 내장 최소 YAML 파서 (PyYAML 없을 때 폴백) ---
# tasks.yaml/spec-seed.yaml/traceability.yaml/스냅샷/이슈맵이 쓰는 부분집합만
# 지원한다: 중첩 맵, 블록 리스트(맵 항목 포함), 인라인 리스트/맵, 따옴표/평문
# 스칼라, 주석, 블록 스칼라(|, >). 지원하지 않는 구문은 오류로 알린다.

def _mini_strip_comment(line):
    in_s = in_d = False
    i = 0
    while i < len(line):
        ch = line[i]
        if in_d and ch == "\\":
            i += 2
            continue
        if ch == "'" and not in_d:
            in_s = not in_s
        elif ch == '"' and not in_s:
            in_d = not in_d
        elif ch == "#" and not in_s and not in_d and (i == 0 or line[i - 1] in " \t"):
            return line[:i].rstrip()
        i += 1
    return line.rstrip()


def _mini_split_top(text):
    parts, depth, in_s, in_d, cur = [], 0, False, False, ""
    i = 0
    while i < len(text):
        ch = text[i]
        if in_d and ch == "\\":
            cur += text[i:i + 2]
            i += 2
            continue
        if ch == "'" and not in_d:
            in_s = not in_s
        elif ch == '"' and not in_s:
            in_d = not in_d
        elif not in_s and not in_d:
            if ch in "[{":
                depth += 1
            elif ch in "]}":
                depth -= 1
            elif ch == "," and depth == 0:
                parts.append(cur.strip())
                cur = ""
                i += 1
                continue
        cur += ch
        i += 1
    if cur.strip() or parts:
        parts.append(cur.strip())
    return parts


def _mini_scalar(text):
    text = text.strip()
    if text in ("", "~", "null", "Null", "NULL"):
        return None
    if text.startswith("[") and text.endswith("]"):
        inner = text[1:-1].strip()
        return [_mini_scalar(p) for p in _mini_split_top(inner)] if inner else []
    if text.startswith("{") and text.endswith("}"):
        inner = text[1:-1].strip()
        out = {}
        if inner:
            for part in _mini_split_top(inner):
                key, _, value = part.partition(":")
                out[str(_mini_scalar(key))] = _mini_scalar(value)
        return out
    if len(text) >= 2 and text[0] == '"' and text[-1] == '"':
        try:
            return json.loads(text)
        except Exception:
            return text[1:-1]
    if len(text) >= 2 and text[0] == "'" and text[-1] == "'":
        return text[1:-1].replace("''", "'")
    low = text.lower()
    if low in ("true", "yes", "on"):
        return True
    if low in ("false", "no", "off"):
        return False
    try:
        return int(text)
    except ValueError:
        pass
    try:
        return float(text)
    except ValueError:
        return text


def _mini_split_key(text):
    """'key: value' 분리. 맵 항목이 아니면 None."""
    in_s = in_d = False
    depth = 0
    i = 0
    while i < len(text):
        ch = text[i]
        if in_d and ch == "\\":
            i += 2
            continue
        if ch == "'" and not in_d:
            in_s = not in_s
        elif ch == '"' and not in_s:
            in_d = not in_d
        elif not in_s and not in_d:
            if ch in "[{":
                depth += 1
            elif ch in "]}":
                depth -= 1
            elif ch == ":" and depth == 0 and (i + 1 == len(text) or text[i + 1] in " \t"):
                return text[:i].strip(), text[i + 1:].strip()
        i += 1
    return None


def _mini_yaml_load(text):
    text = _yaml_reject_anchors_for_mini(_yaml_check_text(text))
    raw_lines = text.splitlines()
    lines = []  # (indent, content, lineno)
    for lineno, raw in enumerate(raw_lines, 1):
        if "\t" in raw[:len(raw) - len(raw.lstrip())]:
            raise ValueError(f"YAML 파싱 오류 (줄 {lineno}): 탭 들여쓰기는 지원하지 않습니다")
        stripped = _mini_strip_comment(raw)
        if not stripped.strip() or stripped.strip() in ("---", "..."):
            continue
        indent = len(stripped) - len(stripped.lstrip(" "))
        lines.append([indent, stripped.strip(), lineno])
    if not lines:
        return None
    pos = [0]

    def peek():
        return lines[pos[0]] if pos[0] < len(lines) else None

    def parse_block(indent):
        first = peek()
        if first is None or first[0] < indent:
            return None
        if first[1] == "-" or first[1].startswith("- "):
            return parse_list(first[0])
        if _mini_split_key(first[1]) is not None:
            return parse_map(first[0])
        pos[0] += 1
        return _mini_scalar(first[1])

    def parse_list(indent):
        items = []
        while True:
            line = peek()
            if line is None or line[0] != indent or not (
                    line[1] == "-" or line[1].startswith("- ")):
                break
            rest = line[1][1:].strip()
            item_indent = indent + 2
            if not rest:
                pos[0] += 1
                nxt = peek()
                items.append(parse_block(nxt[0]) if nxt and nxt[0] > indent else None)
            elif _mini_split_key(rest) is not None:
                # '- key: value' — 이 줄을 맵 첫 항목으로 바꿔 이어서 파싱
                lines[pos[0]] = [item_indent, rest, line[2]]
                items.append(parse_map(item_indent))
            else:
                pos[0] += 1
                items.append(_mini_scalar(rest))
        return items

    def parse_map(indent):
        out = {}
        while True:
            line = peek()
            if line is None or line[0] != indent:
                break
            split = _mini_split_key(line[1])
            if split is None:
                break
            key, value = split
            key = str(_mini_scalar(key))
            if key in out:
                raise ValueError(f"YAML 중복 키: {key!r}가 두 번 있습니다")
            pos[0] += 1
            if value in ("|", ">", "|-", ">-", "|+", ">+"):
                block = []
                block_indent = None
                while peek() is not None and peek()[0] > indent:
                    if block_indent is None:
                        block_indent = peek()[0]
                    block.append(" " * (peek()[0] - block_indent) + peek()[1])
                    pos[0] += 1
                joiner = "\n" if value.startswith("|") else " "
                out[key] = joiner.join(block) + ("\n" if block and not value.endswith("-") else "")
            elif value:
                # 여러 줄 인라인 리스트/맵 이어붙이기
                while value.count("[") > value.count("]") or \
                        value.count("{") > value.count("}"):
                    nxt = peek()
                    if nxt is None:
                        break
                    value += " " + nxt[1]
                    pos[0] += 1
                out[key] = _mini_scalar(value)
            else:
                nxt = peek()
                if nxt is not None and nxt[0] > indent:
                    out[key] = parse_block(nxt[0])
                elif nxt is not None and nxt[0] == indent and (
                        nxt[1] == "-" or nxt[1].startswith("- ")):
                    out[key] = parse_list(indent)
                else:
                    out[key] = None
        return out

    result = parse_block(lines[0][0])
    if pos[0] < len(lines):
        raise ValueError(f"YAML 파싱 오류 (줄 {lines[pos[0]][2]}): 들여쓰기를 확인하세요")
    return result


def _yaml_load_text(text):
    """YAML 상한 검사 후 파싱. 초과 시 _YamlLimitError(한국어)."""
    if text is None:
        return None
    text = _yaml_check_text(text)
    try:
        import yaml as _yaml
    except ImportError:
        return _yaml_check_value(_mini_yaml_load(text))
    try:
        class _NoDupLoader(_yaml.SafeLoader):
            pass
        def _construct_mapping(loader, node, deep=False):
            seen = set()
            for key_node, _ in node.value:
                if key_node.tag == "tag:yaml.org,2002:value" or \
                        getattr(key_node, "value", None) == "<<":
                    continue  # 병합 키 재정의는 중복이 아니다
                key = loader.construct_object(key_node, deep=deep)
                if not isinstance(key, (dict, list)):
                    if key in seen:
                        raise _YamlLimitError(
                            f"YAML 중복 키: {key!r}가 두 번 있습니다. "
                            "하나만 남기고 다시 실행하세요.")
                    seen.add(key)
            return _yaml.SafeLoader.construct_mapping(loader, node, deep=deep)
        _NoDupLoader.add_constructor("tag:yaml.org,2002:map",
                                     _construct_mapping)
        value = _yaml.load(text, Loader=_NoDupLoader)
    except RecursionError:
        raise _yaml_limit_error("중첩 깊이", "파서 재귀 한계 초과",
                                MAX_YAML_DEPTH)
    except ValueError as e:
        if "Exceeds the limit" in str(e) or \
                "integer string conversion" in str(e):
            raise _yaml_limit_error("숫자 자릿수", "변환 한계 초과",
                                    MAX_YAML_STRING)
        raise
    return _yaml_check_value(value)


def normalize_status(value):
    if value is None or (isinstance(value, str) and not value.strip()):
        return "todo"
    text = str(value).strip()
    return LEGACY_STATUS_MAP.get(text, text)


def parse_date(value):
    if isinstance(value, datetime.datetime):
        return value.date()
    if isinstance(value, datetime.date):
        return value
    if isinstance(value, str) and re.match(r"^\d{4}-\d{2}-\d{2}$", value.strip()):
        try:
            return datetime.date.fromisoformat(value.strip())
        except ValueError:
            return None
    return None


def date_text(value):
    parsed = parse_date(value)
    return parsed.isoformat() if parsed else None


def load_yaml_file(path):
    """(데이터, 오류문자열) 반환. 파일 없으면 (None, None)."""
    if not os.path.exists(path):
        return None, None
    try:
        size = os.path.getsize(path)
        if size > MAX_YAML_BYTES:
            raise _yaml_limit_error(f"파일 크기(바이트, {path})", size,
                                    MAX_YAML_BYTES)
        with open(path, encoding="utf-8") as f:
            return _yaml_load_text(f.read()), None
    except Exception as e:
        return None, f"{path} 파싱 실패: {e}"


def req_items(data, key, warnings=None):
    """id를 문자열로 정규화한 항목만. 타입 오류는 경고 후 제외한다.

    숫자 id(123)는 "123"으로 바꿔 읽는다 — 그대로 두면 문자열
    id와 섞인 정렬·집합 연산에서 traceback이 난다. 리스트/맵
    id는 정규화할 수 없어 경고 후 제외한다.
    """
    if not isinstance(data, dict):
        return []
    items = data.get(key) or []
    if not isinstance(items, list):
        if warnings is not None:
            warnings.append(f"{key} 형식 오류: 목록이 아닙니다 — 제외했습니다")
        return []
    out = []
    for item in items:
        if not isinstance(item, dict) or not item.get("id"):
            continue
        rid = item["id"]
        if isinstance(rid, bool) or not isinstance(rid, (str, int, float)) \
                or (isinstance(rid, str) and not rid.strip()):
            if warnings is not None:
                warnings.append(
                    f"id 형식 오류: {rid!r} (문자열 id 필요) — "
                    "해당 항목을 제외했습니다")
            continue
        if not isinstance(rid, str):
            item = dict(item)
            item["id"] = str(rid)
        out.append(item)
    return out


def merge_items(spec_reqs, tasks):
    """REQ 합집합. 담당·기한 등 PM 필드는 spec-seed가, 상태는 작업 원장이 우선한다.

    spec을 고치고 tasks.yaml .new 제안을 아직 적용하지 않아도 보고의
    담당·기한은 최신 spec을 따르고, 진행 상태는 원장을 따른다.
    """
    merged, order = {}, []
    for source in (tasks, spec_reqs):
        for item in source:
            rid = str(item["id"])
            if rid not in merged:
                merged[rid] = {"id": rid}
                order.append(rid)
            for key, value in item.items():
                if key == "id":
                    continue  # 정규화된 문자열 id를 원본 타입으로 덮지 않는다
                if value is None or value == "":
                    continue
                if source is spec_reqs and key == "status" \
                        and merged[rid].get("status"):
                    continue  # 상태는 작업 원장 우선
                merged[rid][key] = value
    items = []
    for rid in order:
        item = merged[rid]
        item["status"] = normalize_status(item.get("status"))
        item["due"] = date_text(item.get("due")) or (
            str(item["due"]) if item.get("due") else None)
        for field in ("title", "owner", "milestone", "priority"):
            if item.get(field) is not None:
                item[field] = str(item[field])
        items.append(item)
    return items


def _safe_link(value):
    """링크 허용 검사. http(s) URL과 스킴 없는 상대 경로만 허용한다.

    javascript:/data: 같은 위험 스킴과 프로토콜 상대(//) 주소는 버린다.
    데이터에 없거나 버려진 링크는 대시보드에 표시하지 않는다.
    """
    if not isinstance(value, str):
        return None
    text = value.strip()
    if not text or any(ord(c) < 32 for c in text):
        return None
    if text.startswith(("https://", "http://")):
        return text
    if text.startswith("//") or re.match(r"^[A-Za-z][A-Za-z0-9+.-]*:", text):
        return None
    return text


def item_links(item):
    """REQ 링크 추출. links: {doc, pr} 또는 doc_url/pr_url 평면 필드 (선택)."""
    links = {}
    raw = item.get("links")
    if isinstance(raw, dict):
        for key in ("doc", "pr"):
            safe = _safe_link(raw.get(key))
            if safe:
                links[key] = safe
    for key, flat in (("doc", "doc_url"), ("pr", "pr_url")):
        if key not in links:
            safe = _safe_link(item.get(flat))
            if safe:
                links[key] = safe
    return links


def blocked_days(item, today):
    """차단 기간(일). blocked_since가 없거나 미래면 None (없는 대로 둔다)."""
    since = parse_date(item.get("blocked_since"))
    if since is None or today is None or since > today:
        return None
    return (today - since).days


def derived_texts(item):
    """derived_from 출처 목록. 문자열 또는 문자열 목록만 받는다."""
    raw = item.get("derived_from")
    if isinstance(raw, str):
        return [raw] if raw.strip() else []
    if isinstance(raw, (list, tuple)):
        return [str(v) for v in raw if isinstance(v, str) and v.strip()]
    return []


def source_requirement_texts(item):
    raw = item.get("source_requirements")
    if isinstance(raw, str):
        return [raw] if raw.strip() else []
    if isinstance(raw, (list, tuple)):
        return [str(v) for v in raw if isinstance(v, str) and v.strip()]
    return []


# 종류 정규화 표: _spec_schema.REQUIREMENT_KINDS의 사본이다.
# 이 파일은 프로젝트에 복사되는 단독 실행 파일이라 import할 수
# 없어 사본을 두며, 패키지 테스트가 두 표의 일치를 검사한다.
REQUIREMENT_KINDS = {
    "planning": "planning", "기획": "planning", "product": "planning",
    "development": "development", "개발": "development",
    "engineering": "development",
}


def requirement_kind(item):
    raw = item.get("requirement_kind")
    if raw is None or str(raw).strip() == "":
        raw = item.get("kind")
    if raw is None or str(raw).strip() == "":
        return "development"
    text = str(raw).strip().lower()
    return REQUIREMENT_KINDS.get(text, text)


def _text_list(value):
    if isinstance(value, str):
        return [value] if value.strip() else []
    if isinstance(value, dict):
        value = [value]
    if isinstance(value, (list, tuple)):
        out = []
        for v in value:
            if isinstance(v, dict):
                text = next((str(v[k]) for k in
                             ("text", "rule", "metric", "description",
                              "path", "name") if v.get(k)), "")
                label = str(v["id"]) if v.get("id") else ""
                joined = f"{label}: {text}" if label and text else \
                    label or text
                if joined:
                    out.append(joined)
            elif str(v).strip():
                out.append(str(v))
        return out
    return []


_SCENARIO_LABELS = {"normal": "정상", "exception": "예외",
                    "permission": "권한", "boundary": "경계",
                    "state": "상태", "alternative": "대안"}


def _acceptance_display(value):
    """구조화 AC(v0.10.0)와 구형 문자열 acceptance를 모두 표시 문구로."""
    if value in (None, "", []):
        return None
    if isinstance(value, (str, int, float)):
        return str(value)
    if isinstance(value, dict):
        value = [value]
    parts = []
    for ac in value if isinstance(value, (list, tuple)) else []:
        if not isinstance(ac, dict):
            if str(ac).strip():
                parts.append(str(ac))
            continue
        label = str(ac.get("id") or "AC-?")
        stype = ac.get("scenario_type")
        if stype:
            label += f"({_SCENARIO_LABELS.get(stype, stype)})"
        if ac.get("given") or ac.get("when") or ac.get("then"):
            body = (f"Given {ac.get('given', '')} / "
                    f"When {ac.get('when', '')} / "
                    f"Then {ac.get('then', '')}")
        else:
            checklist = ac.get("checklist") or ac.get("items") or []
            if isinstance(checklist, str):
                checklist = [checklist]
            body = "; ".join(str(c) for c in checklist)
        links = []
        for key in ("verifies", "verification"):
            refs = ac.get(key) or []
            if isinstance(refs, str):
                refs = [refs]
            if refs:
                links.append(f"{key} " + ", ".join(str(r) for r in refs))
        parts.append(label + ": " + body
                     + (f" [{'; '.join(links)}]" if links else ""))
    return "; ".join(parts) if parts else None


def _bdd_display(value):
    if value in (None, "", {}):
        return None
    if isinstance(value, str):
        return value
    if isinstance(value, dict):
        text = str(value.get("decision") or "")
        if value.get("rationale"):
            text += f" — {value['rationale']}"
        na = value.get("not_applicable_categories") or []
        na_parts = []
        for item in na if isinstance(na, list) else []:
            if isinstance(item, dict) and item.get("category"):
                cat = _SCENARIO_LABELS.get(item["category"],
                                           item["category"])
                na_parts.append(f"{cat} 해당 없음"
                                + (f" ({item['reason']})"
                                   if item.get("reason") else ""))
        if na_parts:
            text += " / 범주 제외: " + "; ".join(na_parts)
        return text or None
    return str(value)


def brief(item, today=None):
    out = {"id": item["id"], "title": item.get("title"),
           "owner": item.get("owner"), "due": item.get("due"),
           "milestone": item.get("milestone"),
           "priority": item.get("priority"), "status": item["status"],
           "blocked_since": date_text(item.get("blocked_since")),
           "blocked_days": blocked_days(item, today),
           "links": item_links(item),
           "requirement_kind": requirement_kind(item),
           "source_requirements": source_requirement_texts(item),
           "derived_from": item.get("derived_from")
           if derived_texts(item) else None,
           # 상세 패널용 원장 필드 (없으면 None/빈 목록 — 표시하지 않음)
           "acceptance": _acceptance_display(item.get("acceptance")),
           "bdd": _bdd_display(item.get("bdd")),
           "estimate": item.get("estimate"),
           "blocked_reason": str(item.get("blocked_reason")
                                 or item.get("block_reason"))
           if (item.get("blocked_reason") or item.get("block_reason"))
           else None,
           "depends_on": _text_list(item.get("depends_on")
                                    or item.get("dependencies")),
           "tests": _text_list(item.get("tests")),
           "verify": str(item["verify"])
           if item.get("verify") not in (None, "") else None,
           "tdd_evidence": str(item["tdd_evidence"])
           if item.get("tdd_evidence") not in (None, "") else None,
           "purpose": _text_list(item.get("purpose")),
           "success_metrics": _text_list(item.get("success_metrics")),
           "scope_out": _text_list(item.get("scope_out")),
           "journey": _text_list(item.get("journey")),
           "policy_rules": _text_list(item.get("policy_rules")),
           "approver": str(item["approver"])
           if item.get("approver") not in (None, "") else None,
           "exceptions": _text_list(item.get("exceptions")),
           "planning_trace": _text_list(item.get("planning_trace")),
           "code_paths": _text_list(item.get("code_paths")),
           "priority_rationale": _text_list(
               item.get("priority_rationale")),
           "assumptions": _text_list(item.get("assumptions")),
           "open_questions": _text_list(item.get("open_questions"))}
    return out


def _has_value(value):
    if isinstance(value, (list, tuple, dict)):
        return bool(value)
    if isinstance(value, bool):
        return value
    return bool(str(value).strip()) if value is not None else False


GRAPH_NODE_LIMIT = 400  # 노드 상한. 넘으면 결정적 순서로 자르고 경고한다


def build_graph(items, by_milestone, by_owner):
    """그래프 뷰 데이터: REQ·마일스톤·담당자 노드와 연결 엣지.

    엣지는 REQ-마일스톤, REQ-담당자, REQ-기획 출처 세 종류다.
    source_requirements의 기획 REQ ID와 derived_from의 실제 REQ ID를
    연결한다. derived_from은 자유 텍스트 출처이므로 실제 REQ ID와 일치하는
    항목만 REQ-REQ 엣지로 연결하고, 나머지는 노드를 만들지 않는다
    (출처 텍스트는 노드 상세에만 남긴다). 연결이 하나도 없는 REQ는
    고아(orphan)로 표시한다 — 추적이 끊겼다는 신호다.
    노드가 상한을 넘으면 마일스톤·담당자·REQ 순의 결정적 순서로
    잘라내고 truncated로 알린다 (성능 보호).
    """
    req_ids = {i["id"] for i in items}
    nodes, edges, seen_edges = [], [], set()

    def add_edge(source, target, kind):
        key = (source, target, kind)
        if source != target and key not in seen_edges:
            seen_edges.add(key)
            edges.append({"source": source, "target": target, "kind": kind})

    for name in sorted(by_milestone):
        if name == "(미정)":
            continue
        v = by_milestone[name]
        nodes.append({"id": f"milestone:{name}", "type": "milestone",
                      "label": name, "total": v["total"], "done": v["done"]})
    for name in sorted(by_owner):
        if name == "(미정)":
            continue
        v = by_owner[name]
        nodes.append({"id": f"owner:{name}", "type": "owner",
                      "label": name, "total": v["total"], "done": v["done"]})
    req_nodes = []
    for item in sorted(items, key=lambda i: (i.get("milestone") or "~",
                                             i.get("owner") or "~",
                                             i["id"])):
        node = {"id": f"req:{item['id']}", "type": "req",
                "label": item["id"], "req_id": item["id"],
                "title": item.get("title"), "status": item["status"],
                "owner": item.get("owner"), "due": item.get("due"),
                "milestone": item.get("milestone"),
                "links": item_links(item),
                "requirement_kind": requirement_kind(item),
                "source_requirements": source_requirement_texts(item),
                "derived_from": derived_texts(item), "orphan": False}
        req_nodes.append(node)
        # "(미정)" 리터럴은 노드를 만들지 않으므로 엣지도 만들지 않는다
        # (엣지만 만들면 레이아웃에서 KeyError로 크래시한다).
        if item.get("milestone") and item["milestone"] != "(미정)":
            add_edge(node["id"], f"milestone:{item['milestone']}",
                     "milestone")
        if item.get("owner") and item["owner"] != "(미정)":
            add_edge(node["id"], f"owner:{item['owner']}", "owner")
        for source_id in node["source_requirements"]:
            if source_id in req_ids:
                add_edge(node["id"], f"req:{source_id}", "derived")
        for text in node["derived_from"]:
            for rid in sorted(req_ids):
                if rid != item["id"] and re.search(
                        r"(?<![A-Za-z0-9_-])" + re.escape(rid)
                        + r"(?![A-Za-z0-9_-])", text):
                    add_edge(node["id"], f"req:{rid}", "derived")
    degree = {}
    for e in edges:
        degree[e["source"]] = degree.get(e["source"], 0) + 1
        degree[e["target"]] = degree.get(e["target"], 0) + 1
    orphan_ids = []
    for node in req_nodes:
        if degree.get(node["id"], 0) == 0:
            node["orphan"] = True
            orphan_ids.append(node["req_id"])
    nodes.extend(req_nodes)
    total_nodes = len(nodes)
    truncated = total_nodes > GRAPH_NODE_LIMIT
    if truncated:
        nodes = nodes[:GRAPH_NODE_LIMIT]
        kept = {n["id"] for n in nodes}
        edges = [e for e in edges
                 if e["source"] in kept and e["target"] in kept]
    return {"nodes": nodes, "edges": edges,
            "orphan_req_ids": sorted(orphan_ids),
            "total_nodes": total_nodes, "node_limit": GRAPH_NODE_LIMIT,
            "truncated": truncated}


def load_last_verify(root, today=None):
    """verify.sh가 남긴 .harness/last-verify.json 신선도 판정.

    기록이 없거나 깨졌으면 available=False — 오래된 통과 기록이
    최신처럼 보이지 않게 검증 탭에 '기록 없음'으로 표시한다.
    """
    path = os.path.join(root, ".harness", "last-verify.json")
    try:
        with open(path, encoding="utf-8") as fh:
            record = json.load(fh)
    except (OSError, ValueError):
        record = None
    if not isinstance(record, dict) or not record.get("finished_at"):
        return {"available": False, "stale": True,
                "stale_days": LAST_VERIFY_STALE_DAYS}
    finished = str(record["finished_at"])
    age_days = None
    try:
        finished_date = datetime.date.fromisoformat(finished[:10])
        age_days = ((today or datetime.date.today())
                    - finished_date).days
    except ValueError:
        pass
    return {"available": True, "finished_at": finished,
            "commit": record.get("commit"),
            "result": record.get("result"),
            "exit_code": record.get("exit_code"),
            "age_days": age_days,
            "stale": age_days is None
            or age_days > LAST_VERIFY_STALE_DAYS,
            "stale_days": LAST_VERIFY_STALE_DAYS}


EXECUTION_EVENTS_REL = "reports/execution-events.jsonl"
EXECUTION_EVENTS_MAX_READ_BYTES = 2 * 1024 * 1024
EXECUTION_EVENTS_LIMIT = 500
_EXECUTION_FIELDS = ("ts", "run_id", "agent_key", "agent_role",
                     "agent_label", "task_id", "req_id", "event",
                     "status", "attempt", "message")
EXECUTION_STATUS_LABELS = {
    "running": "실행 중", "passed": "통과", "failed": "실패",
    "blocked": "차단됨", "done": "완료", "skipped": "건너뜀",
    "waiting": "대기 중",
}
# 상단 에이전트 요약용 짧은 상태 표기 (작업 중/대기/완료/차단 중심)
AGENT_STATUS_LABELS = {
    "running": "작업 중", "passed": "완료", "failed": "실패",
    "blocked": "차단", "done": "완료", "skipped": "건너뜀",
    "waiting": "대기",
}
INTERVIEW_STATE_REL = ".harness/interview-state.yaml"
STAGE_LABELS = {
    "interview": "인터뷰", "spec": "스펙 확정",
    "implementation": "구현", "verification": "검증",
    "done": "완료",
}
_STAGE_ALIASES = {
    "interview": "interview", "인터뷰": "interview",
    "spec": "spec", "스펙": "spec", "스펙 확정": "spec",
    "implementation": "implementation", "구현": "implementation",
    "verification": "verification", "검증": "verification",
    "done": "done", "완료": "done",
}


def load_stage(root):
    """현재 진행 단계는 state의 stage 기록만 읽는다.

    파일이 없거나 stage가 없거나 알 수 없는 값이면 원장 상태로
    추정하지 않고 기록 없음(available=False)으로 둔다. 프로젝트
    밖을 가리키는 symlink도 읽지 않는다.
    """
    empty = {"available": False, "stage": None, "label": "기록 없음",
             "path": INTERVIEW_STATE_REL}
    path = os.path.join(root, INTERVIEW_STATE_REL)
    if _check_write_path(root, path, "인터뷰 상태 경로"):
        return empty
    data, _err = load_yaml_file(path)
    if not isinstance(data, dict):
        return empty
    raw = data.get("stage")
    stage = (_STAGE_ALIASES.get(raw.strip().lower())
             if isinstance(raw, str) else None)
    if stage is None:
        return empty
    return {"available": True, "stage": stage,
            "label": STAGE_LABELS[stage], "path": INTERVIEW_STATE_REL}


def _execution_text(value, limit=160):
    text = re.sub(r"[\x00-\x1f\x7f]+", " ", str(value or "")).strip()
    return text[:limit]


def _parse_event_ts(value):
    try:
        return datetime.datetime.fromisoformat(
            str(value).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None


def load_execution_events(root):
    """실행 이벤트 원장 읽기. 밖 symlink·깨진 줄은 조용히 제외한다.

    허용 필드만 남기고 최근 500건까지만 돌려준다. 프롬프트 본문
    같은 필드가 파일에 있어도 대시보드·API로 나가지 않는다.
    """
    path = os.path.join(root, EXECUTION_EVENTS_REL)
    empty = {"available": False, "path": EXECUTION_EVENTS_REL,
             "events": [], "agents": []}
    if _check_write_path(root, path, "실행 이벤트 원장 경로"):
        return empty
    try:
        size = os.path.getsize(path)
        with open(path, "rb") as fh:
            if size > EXECUTION_EVENTS_MAX_READ_BYTES:
                fh.seek(size - EXECUTION_EVENTS_MAX_READ_BYTES)
                fh.readline()  # 잘린 첫 줄 버림
            raw = fh.read().decode("utf-8", "ignore")
    except OSError:
        return empty
    events = []
    for line in raw.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            data = json.loads(line)
        except ValueError:
            continue
        if not isinstance(data, dict) or not data.get("event"):
            continue
        event = {}
        for field in _EXECUTION_FIELDS:
            if field not in data or data[field] in (None, ""):
                continue
            if field == "attempt":
                if isinstance(data[field], int) and not isinstance(
                        data[field], bool):
                    event[field] = data[field]
            else:
                event[field] = _execution_text(
                    data[field], 160 if field == "message" else 80)
        events.append(event)
    events = events[-EXECUTION_EVENTS_LIMIT:]
    return {"available": bool(events), "path": EXECUTION_EVENTS_REL,
            "events": events, "agents": summarize_execution(events)}


def summarize_execution(events, now=None):
    """이벤트를 에이전트(책상) 단위 요약으로 접는다."""
    agents = {}
    order = []
    for event in events:
        key = "|".join(str(event.get(f) or "") for f in
                       ("run_id", "agent_role", "agent_label",
                        "agent_key"))
        agent = agents.get(key)
        if agent is None:
            agent = {"key": key,
                     "run_id": event.get("run_id"),
                     "agent_role": event.get("agent_role"),
                     "agent_label": event.get("agent_label")
                     or event.get("agent_role") or "에이전트",
                     "agent_key": event.get("agent_key"),
                     "task_id": None, "req_id": None,
                     "status": "waiting", "last_event": None,
                     "last_message": None, "first_ts": event.get("ts"),
                     "last_ts": event.get("ts"), "attempts": 0,
                     "event_count": 0}
            agents[key] = agent
            order.append(key)
        agent["event_count"] += 1
        agent["status"] = event.get("status") or agent["status"]
        agent["last_event"] = event.get("event")
        agent["last_message"] = event.get("message")
        agent["last_ts"] = event.get("ts") or agent["last_ts"]
        if event.get("task_id"):
            agent["task_id"] = event["task_id"]
        if event.get("req_id"):
            agent["req_id"] = event["req_id"]
        if isinstance(event.get("attempt"), int):
            agent["attempts"] = max(agent["attempts"], event["attempt"])
        elif event.get("event") in ("task_started",
                                    "subagent_started"):
            agent["attempts"] += 1
    result = []
    for key in order:
        agent = agents[key]
        first = _parse_event_ts(agent.get("first_ts"))
        last = _parse_event_ts(agent.get("last_ts"))
        elapsed = None
        if first is not None:
            end = last
            if agent["status"] == "running" and now is not None:
                end = now
            if end is not None:
                try:
                    elapsed = max(0, int((end - first).total_seconds()))
                except TypeError:
                    elapsed = None
        agent["elapsed_seconds"] = elapsed
        result.append(agent)
    return result


def build_report(items, today, warn_days, trace_entries, warnings,
                 tdd_mode="off", last_verify=None, execution=None,
                 stage=None):
    by_status = {s: 0 for s in STATUSES}
    by_owner, by_milestone = {}, {}
    overdue, due_soon, blocked = [], [], []
    owner_missing, due_missing = [], []
    total_weight = done_weight = 0
    trace_by_id = {str(e["id"]): e for e in trace_entries}
    quality_items = []
    for item in items:
        status = item["status"]
        if status in by_status:
            by_status[status] += 1
        else:
            by_status[status] = by_status.get(status, 0) + 1
            warnings.append(f"{item['id']}: 알 수 없는 status={status!r} "
                            f"(가능: {list(STATUSES)}, 레거시 pending은 todo)")
        owner = item.get("owner") or "(미정)"
        milestone = item.get("milestone") or "(미정)"
        weight = PRIORITY_WEIGHTS.get(str(item.get("priority") or "").lower(), 1)
        total_weight += weight
        if status == "done":
            done_weight += weight
        due = parse_date(item.get("due"))
        for bucket, key in ((by_owner, owner), (by_milestone, milestone)):
            entry = bucket.setdefault(key, {"total": 0, "done": 0})
            entry["total"] += 1
            if status == "done":
                entry["done"] += 1
        m_entry = by_milestone[milestone]
        m_entry["weight_total"] = m_entry.get("weight_total", 0) + weight
        if status == "done":
            m_entry["weight_done"] = m_entry.get("weight_done", 0) + weight
        else:
            m_entry.setdefault("weight_done", 0)
            if due is not None and (m_entry.get("due") is None
                                    or due.isoformat() > m_entry["due"]):
                m_entry["due"] = due.isoformat()  # 열린 항목 중 가장 늦은 기한
        m_entry.setdefault("due", None)
        if item.get("due") and due is None:
            warnings.append(f"{item['id']}: due 형식 오류 {item['due']!r} (YYYY-MM-DD 필요)")
        if item.get("blocked_since") and parse_date(item.get("blocked_since")) is None:
            warnings.append(f"{item['id']}: blocked_since 형식 오류 "
                            f"{item['blocked_since']!r} (YYYY-MM-DD 필요)")
        if status != "done" and due is not None:
            if due < today:
                overdue.append(brief(item, today))
            elif due <= today + datetime.timedelta(days=warn_days):
                due_soon.append(brief(item, today))
        if status == "blocked":
            blocked.append(brief(item, today))
        if not item.get("owner"):
            owner_missing.append(brief(item, today))
        if not item.get("due"):
            due_missing.append(brief(item, today))
        trace = trace_by_id.get(item["id"], {})
        has_pr = bool(item_links(item).get("pr"))
        has_verify = _has_value(item.get("verify")) \
            or _has_value(trace.get("verify"))
        quality_items.append({
            "id": item["id"],
            "title": item.get("title"),
            "status": status,
            "acceptance": _has_value(item.get("acceptance")),
            "tests_linked": _has_value(trace.get("tests"))
                            or _has_value(item.get("tests")),
            "verify_linked": has_verify,
            "done_evidence_missing": status == "done"
            and not has_pr and not has_verify,
            "code_linked": _has_value(trace.get("code")),
            "tdd_evidence": _has_value(item.get("tdd_evidence")),
        })
    for entry in by_milestone.values():
        entry["remaining_weight"] = entry["weight_total"] - entry["weight_done"]
        due = parse_date(entry.get("due"))
        entry["days_left"] = (due - today).days if due is not None else None
    overdue.sort(key=lambda i: (i["due"], i["id"]))
    due_soon.sort(key=lambda i: (i["due"], i["id"]))
    blocked.sort(key=lambda i: (-(i["blocked_days"] or 0), i["id"]))
    # 오늘 할 일: 기한 초과·임박·차단을 합쳐 중복 없이 기한 순
    today_actions, seen = [], set()
    for group, reason in ((overdue, "기한 초과"), (blocked, "차단됨"),
                          (due_soon, "기한 임박")):
        for entry in group:
            if entry["id"] not in seen:
                seen.add(entry["id"])
                today_actions.append({**entry, "reason": reason})
    today_actions.sort(key=lambda i: (i["due"] or "9999-12-31", i["id"]))
    total = len(items)
    done = by_status.get("done", 0)
    trace_ids = {str(e["id"]) for e in trace_entries}
    linked = [e for e in trace_entries if e.get("code") or e.get("tests")]
    return {
        "total": total,
        "by_status": by_status,
        "by_owner": by_owner,
        "by_milestone": by_milestone,
        "completion": {
            "done": done, "total": total,
            "rate": round(done / total, 4) if total else 0.0,
            "weighted_done": done_weight, "weighted_total": total_weight,
            "weighted_rate": round(done_weight / total_weight, 4) if total_weight else 0.0,
        },
        "overdue": overdue,
        "due_soon": due_soon,
        "blocked": blocked,
        "today_actions": today_actions,
        "owner_missing": owner_missing,
        "due_missing": due_missing,
        "quality": {
            "tdd_mode": tdd_mode,
            "items": quality_items,
            "acceptance_missing": sum(1 for q in quality_items
                                      if not q["acceptance"]),
            "tests_unlinked": sum(1 for q in quality_items
                                  if not q["tests_linked"]),
            "tdd_evidence_missing": sum(1 for q in quality_items
                                        if not q["tdd_evidence"]),
            "done_evidence_missing": sum(
                1 for q in quality_items if q["done_evidence_missing"]),
            "last_verify": last_verify
            or {"available": False, "stale": True,
                "stale_days": LAST_VERIFY_STALE_DAYS},
        },
        "graph": build_graph(items, by_milestone, by_owner),
        "execution": execution or {"available": False,
                                    "path": EXECUTION_EVENTS_REL,
                                    "events": [], "agents": []},
        "stage": stage or {"available": False, "stage": None,
                           "label": "기록 없음",
                           "path": INTERVIEW_STATE_REL},
        "traceability": {
            "entries": len(trace_entries),
            "linked": len(linked),
            "unlinked_req_ids": sorted(
                i["id"] for i in items if i["id"] not in trace_ids),
        },
    }


def _content_summary(value):
    """내용 필드 요약: 건수+해시 (본문 전체를 diff에 싣지 않는다)."""
    if value in (None, "", [], {}):
        return None
    if isinstance(value, (list, tuple)):
        count = len(value)
    elif isinstance(value, dict):
        count = 1
    else:
        count = 1
    canonical = json.dumps(value, ensure_ascii=False, sort_keys=True,
                           default=str)
    digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:8]
    return f"{count}건 · 해시 {digest}"


def diff_requirements(old_reqs, new_reqs):
    def norm(req):
        out, present = {}, set()
        for field in DIFF_FIELDS:
            if field in req:
                present.add(field)
            value = req.get(field)
            if field in CONTENT_DIFF_FIELDS:
                value = _content_summary(value)
            elif field == "status":
                value = normalize_status(value)
            elif field == "due":
                value = date_text(value) or (str(value) if value else None)
            elif value is not None:
                value = str(value)
            out[field] = value
        return out, present

    old = {str(r["id"]): norm(r) for r in old_reqs}
    new = {str(r["id"]): norm(r) for r in new_reqs}
    changed = []
    for rid in sorted(old.keys() & new.keys()):
        old_values, old_present = old[rid]
        new_values, _ = new[rid]
        # 구 스냅샷에 없던 내용 필드는 '없음'이 아니라 '모름'이라
        # 비교에서 빼 거짓 변경으로 표시하지 않는다 (스냅샷 호환).
        fields = {f: {"from": old_values[f], "to": new_values[f]}
                  for f in DIFF_FIELDS
                  if old_values[f] != new_values[f]
                  and not (f in CONTENT_DIFF_FIELDS
                           and f not in old_present)}
        if fields:
            changed.append({"id": rid, "fields": fields})
    return {
        "added": [dict(id=rid, **new[rid][0])
                  for rid in sorted(new.keys() - old.keys())],
        "removed": [dict(id=rid, **old[rid][0])
                    for rid in sorted(old.keys() - new.keys())],
        "changed": changed,
    }


def compute_changes(root, spec_reqs):
    """스냅샷 대비 변경. 재렌더 전이면 스냅샷→현재 spec, 재렌더 후면 직전→스냅샷."""
    snap_path = os.path.join(root, ".harness", "spec-snapshot.yaml")
    prev_path = os.path.join(root, ".harness", "spec-snapshot.prev.yaml")
    snap, err = load_yaml_file(snap_path)
    if snap is None:
        return {"available": False,
                "message": "스냅샷이 없습니다 (.harness/spec-snapshot.yaml) — "
                           "render_specs.py를 한 번 실행하면 기준 스냅샷이 저장됩니다."}
    if err:
        return {"available": False, "message": err}
    snap_reqs = req_items(snap, "requirements")
    current = diff_requirements(snap_reqs, spec_reqs)
    if current["added"] or current["removed"] or current["changed"]:
        return {"available": True, "basis": "snapshot→current spec-seed "
                "(아직 재렌더되지 않은 변경)", **current}
    prev, _ = load_yaml_file(prev_path)
    if isinstance(prev, dict):
        last = diff_requirements(req_items(prev, "requirements"), snap_reqs)
        if last["added"] or last["removed"] or last["changed"]:
            return {"available": True, "basis": "previous snapshot→snapshot "
                    "(마지막 렌더에서 반영된 변경)", **last}
    return {"available": True, "basis": "snapshot→current spec-seed",
            "added": [], "removed": [], "changed": []}


def _item_line(item):
    bits = [f"{item['id']} {item.get('title') or ''}".rstrip()]
    meta = []
    if item.get("owner"):
        meta.append(f"담당 {item['owner']}")
    if item.get("due"):
        meta.append(f"기한 {item['due']}")
    if item.get("milestone"):
        meta.append(f"마일스톤 {item['milestone']}")
    if item.get("priority"):
        meta.append(f"우선순위 {item['priority']}")
    if item.get("blocked_days") is not None:
        meta.append(f"차단 {item['blocked_days']}일째")
    meta.append(f"상태 {item['status']}")
    return "- " + bits[0] + " (" + ", ".join(meta) + ")"


def render_markdown(report):
    lines = [f"# PM 진행현황 보고 — 기준일 {report['today']} (pm.mode={report['pm_mode']})",
             "",
             "> 파일 기반 보고입니다. 실시간 대시보드가 아니며, 원장(tasks.yaml/spec-seed.yaml)을 "
             "고친 뒤 다시 실행해야 최신 상태가 보입니다.",
             f"> 읽은 파일: {', '.join(report['sources']) or '(없음)'}",
             ""]
    comp = report["completion"]
    stage = report.get("stage") or {}
    lines += ["## 요약",
              f"- 현재 진행 단계: {stage.get('label') or '기록 없음'}"
              + ("" if stage.get("available") else
                 " (.harness/interview-state.yaml stage 기록 없음 — "
                 "원장 상태로 추정하지 않음)"),
              f"- 요구사항 구현 진척율: {comp['rate'] * 100:.1f}% "
              f"(완료 {comp['done']}/전체 {report['total']}건)",
              f"- 전체 {report['total']}건, 완료 {comp['done']}건",
              f"- 완료율 (건수 기준): {comp['rate'] * 100:.1f}%",
              f"- 완료율 (우선순위 가중 must=3/should=2/could=1): "
              f"{comp['weighted_rate'] * 100:.1f}% "
              f"({comp['weighted_done']}/{comp['weighted_total']})",
              "", "## 상태별 건수"]
    lines += [f"- {s}: {n}" for s, n in report["by_status"].items()]
    lines += ["", "## 담당자별 건수"]
    lines += [f"- {k}: {v['done']}/{v['total']} 완료"
              for k, v in sorted(report["by_owner"].items())] or ["- (없음)"]
    lines += ["", "## 마일스톤별 건수"]
    ms_lines = []
    for k, v in sorted(report["by_milestone"].items()):
        line = f"- {k}: {v['done']}/{v['total']} 완료"
        if v.get("remaining_weight") is not None:
            line += f", 남은 가중치 {v['remaining_weight']}"
        if v.get("days_left") is not None:
            line += f", 잔여 {v['days_left']}일" if v["days_left"] >= 0 \
                else f", {-v['days_left']}일 초과"
        ms_lines.append(line)
    lines += ms_lines or ["- (없음)"]
    sections = [
        (f"기한 초과 ({len(report['overdue'])}건)", report["overdue"]),
        (f"기한 임박 — {report['overdue_warn_days']}일 이내 "
         f"({len(report['due_soon'])}건)", report["due_soon"]),
        (f"차단됨 blocked ({len(report['blocked'])}건)", report["blocked"]),
        (f"담당 미정 ({len(report['owner_missing'])}건)", report["owner_missing"]),
        (f"기한 미정 ({len(report['due_missing'])}건)", report["due_missing"]),
    ]
    for title, items in sections:
        lines += ["", f"## {title}"]
        lines += [_item_line(i) for i in items] or ["- (없음)"]
    quality = report.get("quality") or {}
    last_verify = quality.get("last_verify") or {}
    if last_verify.get("available"):
        freshness = (f"마지막 verify 실행 {last_verify.get('finished_at')}"
                     f" · 결과 {last_verify.get('result') or '알 수 없음'}"
                     + (" · 오래됨 (다시 실행하세요)"
                        if last_verify.get("stale") else ""))
    else:
        freshness = "마지막 verify 실행 기록 없음 (.harness/last-verify.json 없음)"
    lines += ["", "## 검증 신선도", f"- {freshness}",
              f"- done 증거 없음 {quality.get('done_evidence_missing', 0)}건"
              " (links.pr·verify 기록 모두 없는 done)"]
    trace = report["traceability"]
    lines += ["", "## 추적 연결 (traceability)",
              f"- 원장 항목 {trace['entries']}건, 코드/테스트 연결 {trace['linked']}건",
              "- 연결 없는 REQ: "
              + (", ".join(trace["unlinked_req_ids"]) or "(없음)")]
    if report.get("changes") is not None:
        changes = report["changes"]
        lines += ["", "## 요구사항 변경 이력 (--changes)"]
        if not changes.get("available"):
            lines.append(f"- {changes.get('message')}")
        else:
            lines.append(f"- 비교 기준: {changes['basis']}")
            lines += [f"- 추가: {_item_line(i)[2:]}" for i in changes["added"]]
            lines += [f"- 삭제: {_item_line(i)[2:]}" for i in changes["removed"]]
            for entry in changes["changed"]:
                detail = ", ".join(
                    f"{f}: {v['from']!r} → {v['to']!r}"
                    for f, v in entry["fields"].items())
                lines.append(f"- 변경: {entry['id']} ({detail})")
            if not (changes["added"] or changes["removed"] or changes["changed"]):
                lines.append("- 변경 없음")
    execution = report.get("execution") or {}
    lines += ["", "## 에이전트 상태"]
    if execution.get("events"):
        lines.append(
            f"- 최근 이벤트 {len(execution['events'])}건, "
            f"에이전트 {len(execution.get('agents') or [])}개 "
            f"({execution.get('path')})")
        for agent in execution.get("agents") or []:
            label = AGENT_STATUS_LABELS.get(
                agent.get("status"), agent.get("status") or "대기")
            lines.append(
                f"- {agent.get('agent_label')}: {label} · "
                f"맡은 요구사항 "
                f"{agent.get('req_id') or agent.get('task_id') or '-'} · "
                f"마지막 이벤트 {agent.get('last_ts') or '-'} "
                f"(시도 {agent.get('attempts') or 0})")
    else:
        lines.append("- 에이전트 상태: 기록 없음 "
                     "(실행 이벤트 원장에 이벤트 없음 — 추정하지 않음)")
    if report["warnings"]:
        lines += ["", "## 경고"] + [f"- {w}" for w in report["warnings"]]
    return "\n".join(lines) + "\n"


STATUS_LABELS = {"todo": "할 일", "in-progress": "진행 중",
                 "in-review": "검토 중", "done": "완료", "blocked": "차단됨"}
# 상태 표시에만 쓰는 색. 그 외 강조는 --accent 하나만 쓴다.
STATUS_DOT = {"todo": "var(--muted)", "in-progress": "var(--accent)",
              "in-review": "var(--muted)", "done": "var(--ok)",
              "blocked": "var(--danger)"}

_DASHBOARD_CSS = """
:root{--bg:#ffffff;--panel:#ffffff;--surface:#fafafa;--text:#171717;
--muted:#737373;--border:#e5e5e5;--track:#e5e5e5;--accent:#5e6ad2;
--ok:#1a7f37;--warn:#b45309;--danger:#d92d20;--edge:#d4d4d4}
@media (prefers-color-scheme: dark){
:root{--bg:#0a0a0a;--panel:#0a0a0a;--surface:#171717;--text:#fafafa;
--muted:#a3a3a3;--border:#262626;--track:#262626;--edge:#404040}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--text);
font-family:-apple-system,BlinkMacSystemFont,"Segoe UI","Malgun Gothic",sans-serif;
font-size:14px;line-height:1.5;font-variant-numeric:tabular-nums}
main{max-width:1080px;margin:0 auto;padding:32px 24px 48px}
h1{margin:0;font-size:20px;font-weight:600;letter-spacing:-0.01em}
h2{margin:0 0 12px;font-size:14px;font-weight:600}
.meta{color:var(--muted);font-size:12px;margin:4px 0 24px}
.kpis{display:grid;grid-template-columns:repeat(4,1fr);gap:0;
border:1px solid var(--border);border-radius:8px;margin-bottom:24px}
.kpi{padding:16px;border-left:1px solid var(--border)}
.kpi:first-child{border-left:none}
.kpi-num{font-size:24px;font-weight:600;letter-spacing:-0.02em;
font-variant-numeric:tabular-nums}
.kpi-label{color:var(--muted);font-size:12px;margin-top:2px}
.kpi-sub{color:var(--muted);font-size:12px}
.tabs{display:flex;gap:4px;border-bottom:1px solid var(--border);margin-bottom:24px}
.tab{appearance:none;background:none;border:none;border-bottom:2px solid transparent;
padding:8px 12px;font:inherit;color:var(--muted);cursor:pointer;
display:inline-flex;align-items:center;gap:6px;margin-bottom:-1px}
.tab:hover{color:var(--text)}
.tab[aria-selected="true"]{color:var(--text);border-bottom-color:var(--accent);
font-weight:600}
.tab:focus-visible{outline:2px solid var(--accent);outline-offset:-2px;border-radius:4px}
.tab svg{flex:none}
section.panel{margin-bottom:32px}
.bar{height:6px;background:var(--track);border-radius:3px;overflow:hidden;
min-width:120px}
.bar-fill{height:100%;background:var(--accent);border-radius:3px}
.table-wrap{overflow-x:auto;border:1px solid var(--border);border-radius:8px}
table{border-collapse:collapse;width:100%;min-width:640px;
font-variant-numeric:tabular-nums}
th,td{text-align:left;padding:8px 12px;border-bottom:1px solid var(--border);
vertical-align:top}
thead th{color:var(--muted);font-weight:500;font-size:12px;background:var(--surface)}
tbody tr:last-child td{border-bottom:none}
.num{text-align:right;font-variant-numeric:tabular-nums}
th.num{text-align:right}
.truncate{max-width:320px;white-space:nowrap;overflow:hidden;
text-overflow:ellipsis}
.badge{display:inline-flex;align-items:center;gap:6px;white-space:nowrap;
border:1px solid var(--border);border-radius:6px;padding:1px 8px;font-size:12px}
.dot{width:7px;height:7px;border-radius:50%;flex:none}
.reason{font-weight:600}
.reason-danger{color:var(--danger)} .reason-warn{color:var(--warn)}
.yes{color:var(--ok)} .no{color:var(--danger)} .na{color:var(--muted)}
a{color:var(--accent);text-decoration:none}
a:hover{text-decoration:underline}
.links{white-space:nowrap} .links a{margin-right:10px}
.empty-state{border:1px dashed var(--border);border-radius:8px;
padding:24px;text-align:center;color:var(--muted)}
.filter-row{display:flex;align-items:center;gap:8px;margin-bottom:12px}
.filter-row label{color:var(--muted);font-size:12px}
select{font:inherit;color:var(--text);background:var(--panel);
border:1px solid var(--border);border-radius:6px;padding:4px 8px}
.summary-line{color:var(--muted);font-size:12px;margin:0 0 12px}
.summary-line strong{color:var(--text);font-weight:600}
.progress-overview{border:1px solid var(--border);border-radius:8px;
padding:16px;margin-bottom:24px}
.progress-overview h2{margin-bottom:8px}
.progress-line{margin:0 0 8px;font-variant-numeric:tabular-nums}
.progress-line .label{color:var(--muted);font-size:12px;margin-right:8px}
.progress-line strong{font-weight:600}
.progress-counts{color:var(--muted);font-size:12px;margin:0 0 12px;
font-variant-numeric:tabular-nums}
.agent-status-list{list-style:none;margin:0;padding:0}
.agent-status-list li{display:flex;flex-wrap:wrap;gap:4px 12px;
padding:6px 0;border-top:1px solid var(--border);font-size:12px;
font-variant-numeric:tabular-nums}
.agent-status-list li:first-child{border-top:none}
.agent-status-list .who{font-weight:600}
.agent-status-list .what{color:var(--muted);overflow-wrap:anywhere}
ul.plain{margin:0;padding-left:18px}
.skeleton{margin-bottom:24px}
.skeleton-bar{height:14px;background:var(--surface);border:1px solid var(--border);
border-radius:4px;margin-bottom:8px;animation:pulse 1.2s ease-in-out infinite}
.skeleton-bar.short{width:40%} .skeleton-bar.mid{width:70%}
@keyframes pulse{0%,100%{opacity:1}50%{opacity:.45}}
.graph-controls{display:flex;flex-wrap:wrap;align-items:center;gap:12px;
margin-bottom:12px}
.graph-controls label{color:var(--muted);font-size:12px;
display:inline-flex;align-items:center;gap:4px}
.graph-controls input[type="search"]{font:inherit;color:var(--text);
background:var(--panel);border:1px solid var(--border);border-radius:6px;
padding:4px 8px;min-width:200px}
.graph-btn{font:inherit;color:var(--text);background:var(--panel);
border:1px solid var(--border);border-radius:6px;padding:4px 10px;
cursor:pointer}
.graph-btn:hover{border-color:var(--muted)}
.graph-legend{display:flex;flex-wrap:wrap;gap:16px;color:var(--muted);
font-size:12px;margin-bottom:12px}
.legend-swatch{display:inline-block;width:18px;height:10px;
border:1px solid var(--muted);border-radius:3px;margin-right:6px;
vertical-align:-1px}
.legend-swatch.orphan{border-color:var(--danger);border-style:dashed}
.legend-line{display:inline-block;width:18px;border-top:1px solid var(--edge);
margin-right:6px;vertical-align:middle}
.legend-line.derived{border-top:1px dashed var(--accent)}
.graph-wrap{border:1px solid var(--border);border-radius:8px;
overflow:hidden;background:var(--panel)}
.graph-wrap svg{display:block;width:100%;height:auto;max-height:640px;
font-variant-numeric:tabular-nums;touch-action:none}
.graph-col-label{fill:var(--muted);font-size:12px;font-weight:600}
.graph-edge{stroke:var(--edge);stroke-width:1}
.graph-edge-derived{stroke:var(--accent);stroke-dasharray:4 3;opacity:.65}
.graph-edge.highlight{stroke:var(--accent);stroke-width:1.5;opacity:1}
.graph-edge.dim{opacity:.15}
.graph-node{cursor:grab}
.graph-node rect{fill:var(--panel);stroke:var(--border)}
.graph-node-milestone rect{stroke:var(--muted);stroke-width:1.5}
.graph-node-owner rect{fill:var(--surface)}
.graph-node.orphan rect{stroke:var(--danger);stroke-dasharray:4 3}
.graph-node.selected rect,.graph-node.search-hit rect{
stroke:var(--accent);stroke-width:1.5}
.graph-node:focus{outline:none}
.graph-node:focus rect{stroke:var(--accent);stroke-width:1.5}
.graph-node.dim{opacity:.18}
.graph-node text{fill:var(--text);font-size:12px;
font-variant-numeric:tabular-nums;pointer-events:none}
.graph-node .graph-node-sub{fill:var(--muted);font-size:11px}
.graph-node .graph-node-orphan{fill:var(--danger);font-size:11px;
font-weight:600}
.graph-detail{border:1px solid var(--border);border-radius:8px;
padding:16px;margin-top:12px}
.graph-detail h3{margin:0 0 8px;font-size:14px;font-weight:600}
.graph-detail dl{display:grid;grid-template-columns:96px 1fr;gap:4px 12px;
margin:0}
.graph-detail dt{color:var(--muted);font-size:12px}
.graph-detail dd{margin:0;overflow-wrap:anywhere}
.graph-warn{color:var(--warn);font-size:12px;margin:0 0 12px}
.req-detail-btn{appearance:none;background:none;border:none;padding:0;
font:inherit;color:var(--accent);cursor:pointer;font-weight:600;
font-variant-numeric:tabular-nums}
.req-detail-btn:hover{text-decoration:underline}
.req-detail-btn:focus-visible{outline:2px solid var(--accent);
outline-offset:2px;border-radius:4px}
tr[data-req-id]{cursor:pointer}
tr[data-req-id]:hover td{background:var(--surface)}
.req-detail{position:fixed;top:0;right:0;bottom:0;z-index:20;
width:min(420px,92vw);overflow-y:auto;background:var(--panel);
border-left:1px solid var(--border);padding:20px}
.req-detail[hidden]{display:none}
.req-detail-head{display:flex;align-items:flex-start;gap:12px;
justify-content:space-between;margin-bottom:12px}
.req-detail-head h2{margin:0;font-size:16px}
.req-detail-close{appearance:none;background:var(--panel);
border:1px solid var(--border);border-radius:6px;color:var(--text);
font:inherit;padding:4px 10px;cursor:pointer;flex:none}
.req-detail-close:hover{border-color:var(--muted)}
.req-detail-close:focus-visible{outline:2px solid var(--accent);
outline-offset:2px}
.req-detail dl{display:grid;grid-template-columns:104px 1fr;gap:6px 12px;
margin:0}
.req-detail dt{color:var(--muted);font-size:12px;padding-top:2px}
.req-detail dd{margin:0;overflow-wrap:anywhere;white-space:pre-wrap}
.req-link-btn{appearance:none;background:none;border:none;padding:0;
font:inherit;color:var(--accent);cursor:pointer;font-weight:600}
.req-link-btn:hover{text-decoration:underline}
.req-link-btn:focus-visible{outline:2px solid var(--accent);
outline-offset:2px;border-radius:4px}
.exec-note{color:var(--muted);font-size:12px;margin:0 0 12px}
.exec-office{display:grid;grid-template-columns:repeat(auto-fill,minmax(168px,1fr));
gap:12px;margin:0 0 16px}
.office-desk{appearance:none;text-align:left;background:var(--panel);
border:1px solid var(--border);border-radius:8px;padding:12px;
font:inherit;color:var(--text);cursor:pointer}
.office-desk:hover{border-color:var(--muted)}
.office-desk.selected{border-color:var(--accent)}
.office-desk:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
.office-desk svg{display:block;width:100%;height:auto;margin-bottom:8px}
.office-desk .desk-top{fill:var(--surface);stroke:var(--border)}
.office-desk .desk-leg{stroke:var(--border);stroke-width:2}
.office-desk .monitor{fill:var(--panel);stroke:var(--muted)}
.office-desk .monitor-screen{fill:var(--surface)}
/* 에이전트 캐릭터: 역할 색은 옷·머리·소품의 작은 면적에만 쓴다 */
.char-role-implementer{--role:#5e6ad2}
.char-role-reviewer{--role:#0e7490}
.char-role-cross-reviewer{--role:#7e57a8}
.char-role-verify{--role:#1a7f37}
.char-role-subagent{--role:#b45309}
.char-role-gate{--role:#b42318}
.char-role-pr{--role:#175cd3}
.char-role-orchestrator{--role:#363f72}
.char-role-unknown{--role:#737373}
.office-desk .char-face{fill:#f6e3d3;stroke:#c9a186;stroke-width:1.2}
.office-desk .char-hair{fill:var(--role)}
.office-desk .char-shirt{fill:var(--role)}
.office-desk .char-eye{fill:#262626}
.office-desk .char-eye-line{fill:none;stroke:#262626;stroke-width:1.8;
stroke-linecap:round}
.office-desk .char-mouth{fill:none;stroke:#262626;stroke-width:1.8;
stroke-linecap:round}
.office-desk .char-cheek{fill:#e8a598;opacity:.55}
.office-desk .char-arm{fill:none;stroke:var(--role);stroke-width:5;
stroke-linecap:round}
.office-desk .char-hand{fill:#f6e3d3;stroke:#c9a186}
.office-desk .char-badge{fill:#ffffff;stroke:var(--border)}
.office-desk .char-badge-text{fill:#363f72;font-size:8.5px;font-weight:700;
text-anchor:middle}
.office-desk .char-prop{fill:none;stroke:var(--role);stroke-width:2;
stroke-linecap:round;stroke-linejoin:round}
.office-desk .char-prop-fill{fill:var(--role)}
.office-desk .char-prop-paper{fill:#ffffff;stroke:var(--muted)}
.office-desk .char-bubble{fill:var(--panel);stroke:var(--border)}
.office-desk .char-bubble-text{fill:var(--text);font-size:10px;
font-weight:600;text-anchor:middle}
.office-desk .char-status-running .char-bubble{stroke:var(--accent)}
.office-desk .char-status-passed .char-bubble,
.office-desk .char-status-done .char-bubble{stroke:var(--ok)}
.office-desk .char-status-failed .char-bubble,
.office-desk .char-status-blocked .char-bubble{stroke:var(--danger)}
.office-desk .char-status-skipped .char-bubble{stroke:var(--warn)}
.office-desk .char-keyboard{fill:var(--surface);stroke:var(--muted)}
.office-desk .char-key{fill:var(--muted);opacity:.5}
.office-desk .char-code{stroke:var(--accent);stroke-width:2;
stroke-linecap:round;opacity:.65}
.office-desk .char-sign{fill:#ffffff;stroke:var(--danger);stroke-width:2}
@keyframes char-typing{0%,100%{transform:translateY(0)}
50%{transform:translateY(-2.5px)}}
@keyframes char-bob{0%,100%{transform:translateY(0)}
50%{transform:translateY(-1.6px)}}
@keyframes char-code-blink{0%,100%{opacity:.25}50%{opacity:.85}}
.office-desk .char-status-running .char-arm-typing{
animation:char-typing .45s ease-in-out infinite}
.office-desk .char-status-running .char-arm-typing-late{
animation:char-typing .45s ease-in-out -.22s infinite}
.office-desk .char-status-running .char-bob{
animation:char-bob 1.6s ease-in-out infinite}
.office-desk .char-status-running .char-code{
animation:char-code-blink 1.1s ease-in-out infinite}
@media (prefers-reduced-motion:reduce){
.office-desk .char-arm-typing,.office-desk .char-arm-typing-late,
.office-desk .char-bob,.office-desk .char-code,
.skeleton-bar{animation:none}}
.office-desk-name{font-weight:600;font-size:13px;overflow-wrap:anywhere}
.office-desk-task{color:var(--muted);font-size:12px;margin-top:2px;
overflow-wrap:anywhere;font-variant-numeric:tabular-nums}
.exec-status{display:inline-flex;align-items:center;gap:6px;font-size:12px;
margin-top:6px}
.exec-status .dot{width:8px;height:8px;border-radius:50%;background:var(--muted);
flex:none}
.exec-status.running .dot{background:var(--accent)}
.exec-status.passed .dot,.exec-status.done .dot{background:var(--ok)}
.exec-status.failed .dot,.exec-status.blocked .dot{background:var(--danger)}
.exec-status.skipped .dot{background:var(--warn)}
.exec-grid{display:grid;grid-template-columns:1fr 1fr;gap:16px}
.exec-card{border:1px solid var(--border);border-radius:8px;padding:16px}
.exec-card h3{margin:0 0 10px;font-size:14px;font-weight:600}
.exec-card dl{display:grid;grid-template-columns:96px 1fr;gap:5px 12px;margin:0}
.exec-card dt{color:var(--muted);font-size:12px}
.exec-card dd{margin:0;overflow-wrap:anywhere;
font-variant-numeric:tabular-nums}
.exec-timeline{list-style:none;margin:0;padding:0;max-height:420px;
overflow-y:auto}
.exec-timeline li{display:flex;gap:10px;padding:7px 0;
border-top:1px solid var(--border);font-size:12px}
.exec-timeline li:first-child{border-top:none}
.exec-timeline time{color:var(--muted);flex:none;
font-variant-numeric:tabular-nums}
.exec-timeline .who{font-weight:600;flex:none}
.exec-timeline .what{color:var(--muted);overflow-wrap:anywhere}
@media (max-width:720px){.exec-grid{grid-template-columns:1fr}}
@media (max-width:720px){.kpis{grid-template-columns:repeat(2,1fr)}
.kpi:nth-child(3){border-left:none}
.kpi:nth-child(n+3){border-top:1px solid var(--border)}
.tabs{overflow-x:auto}}
"""

_DASHBOARD_JS = """
(function(){
  var skeleton=document.getElementById('skeleton');
  if(skeleton){skeleton.hidden=true;}
  var tabs=Array.prototype.slice.call(document.querySelectorAll('[role="tab"]'));
  function activate(tab,focus){
    tabs.forEach(function(t){
      var selected=t===tab;
      t.setAttribute('aria-selected',selected?'true':'false');
      t.tabIndex=selected?0:-1;
      document.getElementById(t.getAttribute('aria-controls')).hidden=!selected;
    });
    if(focus){tab.focus();}
    if(history.replaceState){history.replaceState(null,'','#'+tab.id.replace('tab-',''));}
  }
  tabs.forEach(function(tab,index){
    tab.addEventListener('click',function(){activate(tab,false);});
    tab.addEventListener('keydown',function(event){
      var next=null;
      if(event.key==='ArrowRight'){next=tabs[(index+1)%tabs.length];}
      else if(event.key==='ArrowLeft'){next=tabs[(index-1+tabs.length)%tabs.length];}
      else if(event.key==='Home'){next=tabs[0];}
      else if(event.key==='End'){next=tabs[tabs.length-1];}
      if(next){event.preventDefault();activate(next,true);}
    });
  });
  var initial=document.getElementById('tab-'+location.hash.replace('#',''));
  if(initial){activate(initial,false);}
  var filter=document.getElementById('owner-filter');
  if(filter){
    filter.addEventListener('change',function(){
      var owner=filter.value,visible=0;
      document.querySelectorAll('#requirements-table tbody tr[data-owner]').forEach(function(row){
        var show=!owner||row.getAttribute('data-owner')===owner;
        row.hidden=!show;
        if(show){visible+=1;}
      });
      var empty=document.getElementById('requirements-filter-empty');
      if(empty){empty.hidden=visible>0;}
    });
  }
  // --- REQ 상세 패널: 모든 탭의 행/노드가 같은 패널을 공유한다 ---
  var reqDetail=document.getElementById('req-detail');
  var reqDetailClose=document.getElementById('req-detail-close');
  var lastOpener=null;
  function openReqDetail(reqId,opener){
    if(!reqDetail){return;}
    var found=null;
    reqDetail.querySelectorAll('[data-req-detail]').forEach(function(el){
      var match=el.getAttribute('data-req-detail')===reqId;
      el.hidden=!match;
      if(match){found=el;}
    });
    if(!found){return;}
    if(opener&&!reqDetail.contains(opener)){lastOpener=opener;}
    reqDetail.hidden=false;
    if(reqDetailClose){reqDetailClose.focus();}
  }
  function closeReqDetail(){
    if(!reqDetail||reqDetail.hidden){return;}
    reqDetail.hidden=true;
    if(lastOpener&&document.contains(lastOpener)){lastOpener.focus();}
    lastOpener=null;
  }
  if(reqDetailClose){
    reqDetailClose.addEventListener('click',closeReqDetail);
  }
  document.addEventListener('keydown',function(event){
    if(event.key==='Escape'){closeReqDetail();}
  });
  document.addEventListener('click',function(event){
    if(event.target.closest('a')){return;}  // 문서/PR 링크는 그대로 연다
    if(event.target.closest('.graph-node')){return;}  // 그래프 핸들러 담당
    var trigger=event.target.closest('[data-req-id]');
    if(trigger){
      openReqDetail(trigger.getAttribute('data-req-id'),trigger);
    }
  });
  // --- 그래프 뷰: 드래그/팬/줌/검색/타입 필터/호버 강조/선택 상세 ---
  var svg=document.getElementById('graph-svg');
  if(svg){
    var viewport=document.getElementById('graph-viewport');
    var nodes=Array.prototype.slice.call(svg.querySelectorAll('.graph-node'));
    var edges=Array.prototype.slice.call(svg.querySelectorAll('.graph-edge'));
    var byId={},neighbors={};
    nodes.forEach(function(n){
      byId[n.getAttribute('data-node-id')]=n;
      neighbors[n.getAttribute('data-node-id')]={};
    });
    edges.forEach(function(e){
      var s=e.getAttribute('data-source'),tg=e.getAttribute('data-target');
      if(neighbors[s]){neighbors[s][tg]=true;}
      if(neighbors[tg]){neighbors[tg][s]=true;}
    });
    var view={k:1,x:0,y:0};
    function applyView(){
      viewport.setAttribute('transform',
        'translate('+view.x+' '+view.y+') scale('+view.k+')');
    }
    function zoom(factor){
      view.k=Math.min(4,Math.max(0.2,view.k*factor));
      applyView();
    }
    var zoomIn=document.getElementById('graph-zoom-in');
    var zoomOut=document.getElementById('graph-zoom-out');
    var zoomReset=document.getElementById('graph-zoom-reset');
    if(zoomIn){zoomIn.addEventListener('click',function(){zoom(1.25);});}
    if(zoomOut){zoomOut.addEventListener('click',function(){zoom(0.8);});}
    if(zoomReset){zoomReset.addEventListener('click',function(){
      view={k:1,x:0,y:0};applyView();
    });}
    svg.addEventListener('wheel',function(event){
      event.preventDefault();
      zoom(event.deltaY<0?1.1:0.9);
    },{passive:false});
    function svgPoint(event){
      var pt=svg.createSVGPoint();
      pt.x=event.clientX;pt.y=event.clientY;
      return pt.matrixTransform(viewport.getScreenCTM().inverse());
    }
    function moveEdges(node){
      var id=node.getAttribute('data-node-id');
      var x=node.getAttribute('data-x'),y=node.getAttribute('data-y');
      edges.forEach(function(e){
        if(e.getAttribute('data-source')===id){
          e.setAttribute('x1',x);e.setAttribute('y1',y);
        }
        if(e.getAttribute('data-target')===id){
          e.setAttribute('x2',x);e.setAttribute('y2',y);
        }
      });
    }
    function highlight(node){
      if(!node){
        nodes.forEach(function(n){n.classList.remove('dim');});
        edges.forEach(function(e){
          e.classList.remove('dim');e.classList.remove('highlight');
        });
        return;
      }
      var id=node.getAttribute('data-node-id');
      nodes.forEach(function(n){
        var nid=n.getAttribute('data-node-id');
        n.classList.toggle('dim',nid!==id&&!neighbors[id][nid]);
      });
      edges.forEach(function(e){
        var linked=e.getAttribute('data-source')===id||
          e.getAttribute('data-target')===id;
        e.classList.toggle('highlight',linked);
        e.classList.toggle('dim',!linked);
      });
    }
    var detail=document.getElementById('graph-detail');
    function addRow(dl,term,value){
      if(!value){return;}
      var dt=document.createElement('dt');dt.textContent=term;
      var dd=document.createElement('dd');dd.textContent=value;
      dl.appendChild(dt);dl.appendChild(dd);
    }
    function select(node){
      nodes.forEach(function(n){n.classList.remove('selected');});
      node.classList.add('selected');
      if(node.getAttribute('data-node-type')==='req'){
        openReqDetail(node.getAttribute('data-req-id'),node);
        return;
      }
      if(!detail){return;}
      detail.textContent='';
      var type=node.getAttribute('data-node-type');
      var heading=document.createElement('h3');
      heading.textContent=node.getAttribute('data-label')+
        (type==='req'?'':type==='milestone'?' (마일스톤)':' (담당자)');
      detail.appendChild(heading);
      var dl=document.createElement('dl');
      addRow(dl,'완료',node.getAttribute('data-done')+' / '+
        node.getAttribute('data-total')+'건');
      detail.appendChild(dl);
    }
    var drag=null;
    nodes.forEach(function(node){
      node.addEventListener('mouseenter',function(){highlight(node);});
      node.addEventListener('mouseleave',function(){highlight(null);});
      node.addEventListener('focus',function(){highlight(node);});
      node.addEventListener('blur',function(){highlight(null);});
      node.addEventListener('click',function(){select(node);});
      node.addEventListener('keydown',function(event){
        if(event.key==='Enter'||event.key===' '){
          event.preventDefault();select(node);
        }
      });
      node.addEventListener('pointerdown',function(event){
        event.stopPropagation();
        var pt=svgPoint(event);
        drag={node:node,startX:pt.x,startY:pt.y,
          baseX:parseFloat(node.getAttribute('data-x')),
          baseY:parseFloat(node.getAttribute('data-y')),
          tx:0,ty:0,moved:false};
        var match=/translate\\(([-\\d.]+)[ ,]+([-\\d.]+)\\)/
          .exec(node.getAttribute('transform')||'');
        if(match){drag.tx=parseFloat(match[1]);drag.ty=parseFloat(match[2]);}
        node.setPointerCapture(event.pointerId);
      });
      node.addEventListener('pointermove',function(event){
        if(!drag||drag.node!==node){return;}
        var pt=svgPoint(event);
        var dx=pt.x-drag.startX,dy=pt.y-drag.startY;
        if(Math.abs(dx)+Math.abs(dy)>2){drag.moved=true;}
        node.setAttribute('transform',
          'translate('+(drag.tx+dx)+' '+(drag.ty+dy)+')');
        node.setAttribute('data-x',drag.baseX+dx);
        node.setAttribute('data-y',drag.baseY+dy);
        moveEdges(node);
      });
      node.addEventListener('pointerup',function(){drag=null;});
    });
    var pan=null;
    svg.addEventListener('pointerdown',function(event){
      pan={x:event.clientX,y:event.clientY,vx:view.x,vy:view.y};
    });
    svg.addEventListener('pointermove',function(event){
      if(!pan){return;}
      var rect=svg.getBoundingClientRect();
      var scale=svg.viewBox.baseVal.width/rect.width;
      view.x=pan.vx+(event.clientX-pan.x)*scale;
      view.y=pan.vy+(event.clientY-pan.y)*scale;
      applyView();
    });
    svg.addEventListener('pointerup',function(){pan=null;});
    svg.addEventListener('pointerleave',function(){pan=null;});
    var search=document.getElementById('graph-search');
    if(search){
      search.addEventListener('input',function(){
        var query=search.value.trim().toLowerCase();
        nodes.forEach(function(n){
          var hit=!query||
            (n.getAttribute('data-search')||'').indexOf(query)>=0;
          n.classList.toggle('search-hit',!!query&&hit);
          n.classList.toggle('dim',!!query&&!hit);
        });
        edges.forEach(function(e){e.classList.remove('dim');});
      });
    }
    document.querySelectorAll('[data-graph-filter]').forEach(function(box){
      box.addEventListener('change',function(){
        var type=box.getAttribute('data-graph-filter');
        nodes.forEach(function(n){
          if(n.getAttribute('data-node-type')===type){
            n.style.display=box.checked?'':'none';
          }
        });
        edges.forEach(function(e){
          var s=byId[e.getAttribute('data-source')];
          var tg=byId[e.getAttribute('data-target')];
          var hidden=(s&&s.style.display==='none')||
            (tg&&tg.style.display==='none');
          e.style.display=hidden?'none':'';
        });
      });
    });
  }
  // 에이전트 탭·개요 요약: 서버 모드에서만 이벤트를 polling한다.
  // 에이전트 탭이 숨겨진 경우에도 앵커(execution-root)가 남아
  // 개요 요약만 갱신되고, 오피스 영역 부재는 renderExec가 넘긴다.
  // 이벤트 문자열은 textContent로만 넣는다 (XSS 방지).
  var execRoot=document.getElementById('execution-root');
  if(execRoot){
    var execLabels={running:'실행 중',passed:'통과',failed:'실패',
      blocked:'차단됨',done:'완료',skipped:'건너뜀',waiting:'대기 중'};
    var selectedKey=null;
    var lastData=null;
    function el(tag,cls,text){
      var node=document.createElement(tag);
      if(cls){node.className=cls;}
      if(text!==undefined&&text!==null){node.textContent=String(text);}
      return node;
    }
    var charRoles={implementer:'구현',reviewer:'리뷰',
      'cross-reviewer':'교차',verify:'검증',subagent:'서브',
      gate:'게이트',pr:'PR',orchestrator:'루프',unknown:'에이전트'};
    var charBubbles={running:'작업 중',waiting:'대기 중',
      passed:'통과',done:'완료',failed:'오류',blocked:'차단됨',
      skipped:'건너뜀'};
    function charProp(role){
      // 역할 소품: 고정 마크업만 (이벤트 문자열 미포함)
      if(role==='implementer'){
        return '<g class="char-prop char-prop-implementer">'
          +'<path d="M47 36a15 15 0 0 1 30 0"/>'
          +'<rect x="43" y="34" width="7" height="12" rx="3" '
          +'class="char-prop-fill"/>'
          +'<rect x="74" y="34" width="7" height="12" rx="3" '
          +'class="char-prop-fill"/></g>';}
      if(role==='reviewer'){
        return '<g class="char-prop char-prop-reviewer">'
          +'<circle cx="56" cy="40" r="6"/><circle cx="69" cy="40" r="6"/>'
          +'<path d="M62 40h1M50 38l-4-2M75 38l4-2"/>'
          +'<rect x="86" y="52" width="14" height="18" rx="2" '
          +'class="char-prop-paper"/>'
          +'<path d="M89 58h8M89 63h8"/></g>';}
      if(role==='cross-reviewer'){
        return '<g class="char-prop char-prop-cross-reviewer">'
          +'<circle cx="56" cy="40" r="6"/><circle cx="69" cy="40" r="6"/>'
          +'<path d="M62 40h1"/>'
          +'<path d="M88 54h12M97 50l4 4-4 4M100 66H88M91 62l-4 4 4 4"/>'
          +'</g>';}
      if(role==='verify'){
        return '<g class="char-prop char-prop-verify">'
          +'<path d="M88 48l8 3v7c0 6-3.5 9.5-8 11-4.5-1.5-8-5-8-11v-7z" '
          +'class="char-prop-paper"/>'
          +'<path d="m84 58 3 3 5-6"/></g>';}
      if(role==='subagent'){
        return '<g class="char-prop char-prop-subagent">'
          +'<path d="M62 23v-8"/><circle cx="62" cy="12" r="3.5" '
          +'class="char-prop-fill"/></g>';}
      if(role==='gate'){
        return '<g class="char-prop char-prop-gate">'
          +'<path d="M92 46l5 5v8l-5 5h-8l-5-5v-8l5-5z" class="char-sign"/>'
          +'<path d="M84 55h8"/></g>';}
      if(role==='pr'){
        return '<g class="char-prop char-prop-pr">'
          +'<circle cx="86" cy="50" r="3.5" class="char-prop-paper"/>'
          +'<circle cx="86" cy="68" r="3.5" class="char-prop-paper"/>'
          +'<circle cx="98" cy="56" r="3.5" class="char-prop-paper"/>'
          +'<path d="M86 54v10M86 59c6 0 8-1 9-3"/></g>';}
      if(role==='orchestrator'){
        return '<g class="char-prop char-prop-orchestrator">'
          +'<path d="M47 36a15 15 0 0 1 30 0"/>'
          +'<rect x="43" y="34" width="7" height="11" rx="3" '
          +'class="char-prop-fill"/>'
          +'<path d="M47 45c0 6 4 9 10 9"/>'
          +'<circle cx="59" cy="54" r="2.5" class="char-prop-fill"/></g>';}
      return '<g class="char-prop char-prop-unknown">'
        +'<circle cx="92" cy="56" r="7" class="char-prop-paper"/>'
        +'<path d="M92 51v5l3 2"/></g>';
    }
    function charFace(status){
      var eyes='',mouth='';
      if(status==='passed'||status==='done'){
        eyes='<path d="M52 40q4-4 8 0M65 40q4-4 8 0" '
          +'class="char-eye-line"/>';
        mouth='<path d="M56 47q6 5 12 0" class="char-mouth"/>';
      }else if(status==='failed'||status==='blocked'){
        eyes='<path d="M52 36l7 3M73 36l-7 3" class="char-eye-line"/>'
          +'<circle cx="56" cy="42" r="1.8" class="char-eye"/>'
          +'<circle cx="69" cy="42" r="1.8" class="char-eye"/>';
        mouth=status==='failed'
          ?'<path d="M57 50q5-4 11 0" class="char-mouth"/>'
          :'<path d="M57 49h11" class="char-mouth"/>';
      }else if(status==='waiting'||status==='skipped'){
        eyes='<path d="M52 40h8M65 40h8" class="char-eye-line"/>';
        mouth='<path d="M58 48h9" class="char-mouth"/>';
      }else{
        eyes='<circle cx="56" cy="40" r="2" class="char-eye"/>'
          +'<circle cx="69" cy="40" r="2" class="char-eye"/>';
        mouth='<path d="M57 47q5 3 11 0" class="char-mouth"/>';
      }
      return '<g class="char-face-group">'+eyes+mouth
        +'<circle cx="50" cy="46" r="3" class="char-cheek"/>'
        +'<circle cx="75" cy="46" r="3" class="char-cheek"/></g>';
    }
    function charArms(status){
      if(status==='running'){
        return '<path d="M48 62l14 10" class="char-arm char-arm-typing"/>'
          +'<path d="M77 62l8 10" '
          +'class="char-arm char-arm-typing char-arm-typing-late"/>'
          +'<circle cx="63" cy="73" r="3.4" class="char-hand"/>'
          +'<circle cx="86" cy="73" r="3.4" class="char-hand"/>';
      }
      if(status==='passed'||status==='done'){
        return '<path d="M48 62l-8 10" class="char-arm"/>'
          +'<path d="M77 60l10-13" class="char-arm"/>'
          +'<circle cx="88" cy="45" r="3.4" class="char-hand"/>';
      }
      if(status==='blocked'||status==='failed'){
        return '<path d="M48 60l26 12M77 60L51 72" class="char-arm"/>';
      }
      return '<path d="M48 62l-6 12M77 62l6 12" class="char-arm"/>';
    }
    function deskSvg(agent){
      // 역할·상태는 허용 목록 값만 마크업에 넣는다.
      // 에이전트 이름 등 이벤트 문자열은 textContent 전용이다.
      var role=charRoles.hasOwnProperty(agent.agent_role)
        ?agent.agent_role:'unknown';
      var status=charBubbles.hasOwnProperty(agent.status)
        ?agent.status:'waiting';
      var holder=document.createElement('div');
      holder.innerHTML='<svg viewBox="0 0 160 108" aria-hidden="true" '
        +'class="char-role-'+role+' char-status-'+status+'">'
        +'<g class="char-bubble-group">'
        +'<rect x="6" y="4" width="52" height="20" rx="7" '
        +'class="char-bubble"/>'
        +'<path d="M44 24l6 8 2-8" class="char-bubble"/>'
        +'<text x="32" y="18" class="char-bubble-text">'
        +charBubbles[status]+'</text></g>'
        +'<rect x="108" y="32" width="42" height="30" rx="3" '
        +'class="monitor"/>'
        +'<rect x="112" y="36" width="34" height="22" '
        +'class="monitor-screen"/>'
        +'<path d="M117 43h16M117 49h22M117 55h12" class="char-code"/>'
        +'<path d="M129 62v9M118 71h22" class="desk-leg"/>'
        +'<g class="char-bob">'
        +'<path d="M44 80c1-15 8-24 18-24s17 9 18 24z" '
        +'class="char-shirt"/>'
        +'<circle cx="62" cy="40" r="16" class="char-face"/>'
        +'<path d="M46 38a16 16 0 0 1 32 0l-2-7a17 17 0 0 0-28 0z" '
        +'class="char-hair"/>'
        +charFace(status)+charArms(status)+charProp(role)
        +'<rect x="49" y="66" width="26" height="11" rx="2" '
        +'class="char-badge"/>'
        +'<text x="62" y="74.5" class="char-badge-text">'
        +charRoles[role]+'</text></g>'
        +'<rect x="38" y="74" width="58" height="7" rx="2" '
        +'class="char-keyboard"/>'
        +'<path d="M44 77.5h46" class="char-key"/>'
        +'<rect x="14" y="82" width="132" height="7" rx="2" '
        +'class="desk-top"/>'
        +'<path d="M24 89v14M136 89v14" class="desk-leg"/></svg>';
      return holder.firstChild;
    }
    function fmtElapsed(sec){
      if(sec===null||sec===undefined){return '-';}
      if(sec<60){return sec+'초';}
      if(sec<3600){return Math.floor(sec/60)+'분 '+(sec%60)+'초';}
      return Math.floor(sec/3600)+'시간 '+
        Math.floor((sec%3600)/60)+'분';
    }
    var agentLabels={running:'작업 중',passed:'완료',failed:'실패',
      blocked:'차단',done:'완료',skipped:'건너뜀',waiting:'대기'};
    function renderAgentSummary(agents){
      var tbody=document.getElementById('agent-summary-body');
      if(tbody){
        tbody.textContent='';
        if(!agents.length){
          var tr0=el('tr');
          var td0=el('td',null,
            '기록 없음 — 실행 이벤트 원장에 이벤트가 없습니다. '+
            '추정하지 않습니다.');
          td0.colSpan=4;tr0.appendChild(td0);tbody.appendChild(tr0);
        }
        agents.forEach(function(agent){
          var tr=el('tr');
          tr.appendChild(el('td',null,agent.agent_label||'에이전트'));
          tr.appendChild(el('td',null,
            agentLabels[agent.status]||agent.status||'대기'));
          tr.appendChild(el('td',null,
            agent.req_id||agent.task_id||'-'));
          tr.appendChild(el('td',null,
            String(agent.last_ts||'-').replace('T',' ').slice(0,19)));
          tbody.appendChild(tr);
        });
      }
      var list=document.getElementById('agent-status-list');
      if(!list){return;}
      list.textContent='';
      if(!agents.length){
        var li0=el('li');
        li0.appendChild(el('span','what',
          '기록 없음 — 실행 이벤트 원장에 이벤트가 없습니다. '+
          '추정하지 않습니다.'));
        list.appendChild(li0);
        return;
      }
      agents.forEach(function(agent){
        var li=el('li');
        li.appendChild(el('span','who',agent.agent_label||'에이전트'));
        li.appendChild(el('span',null,
          agentLabels[agent.status]||agent.status||'대기'));
        li.appendChild(el('span','what',
          '맡은 요구사항 '+(agent.req_id||agent.task_id||'-')+
          ' · 마지막 이벤트 '+
          String(agent.last_ts||'-').replace('T',' ').slice(0,19)));
        list.appendChild(li);
      });
    }
    function renderExec(data){
      lastData=data;
      renderAgentSummary((data&&data.agents)||[]);
      var office=document.getElementById('exec-office');
      var detail=document.getElementById('exec-detail');
      var timeline=document.getElementById('exec-timeline');
      var empty=document.getElementById('exec-empty');
      if(!office||!detail||!timeline){return;}
      var agents=(data&&data.agents)||[];
      var events=(data&&data.events)||[];
      office.textContent='';timeline.textContent='';
      if(empty){empty.hidden=agents.length>0;}
      if(!agents.some(function(a){return a.key===selectedKey;})){
        selectedKey=agents.length?agents[agents.length-1].key:null;
      }
      agents.forEach(function(agent){
        var btn=el('button','office-desk'+
          (agent.key===selectedKey?' selected':''));
        btn.type='button';
        btn.setAttribute('data-agent-key',agent.key);
        btn.setAttribute('data-role',agent.agent_role||'unknown');
        btn.setAttribute('data-status',agent.status||'waiting');
        btn.setAttribute('aria-pressed',
          agent.key===selectedKey?'true':'false');
        btn.setAttribute('aria-label',
          (agent.agent_label||'에이전트')+', 상태 '+
          (execLabels[agent.status]||agent.status||'대기 중')+
          (agent.task_id?', 작업 '+agent.task_id:''));
        btn.appendChild(deskSvg(agent));
        btn.appendChild(el('div','office-desk-name',agent.agent_label));
        btn.appendChild(el('div','office-desk-task',
          agent.task_id||agent.run_id||''));
        var st=el('span','exec-status '+(agent.status||''));
        st.appendChild(el('span','dot'));
        st.appendChild(el('span',null,
          execLabels[agent.status]||agent.status||''));
        btn.appendChild(st);
        btn.addEventListener('click',function(){
          selectedKey=agent.key;renderExec(lastData);});
        office.appendChild(btn);
      });
      var sel=null;
      agents.forEach(function(a){
        if(a.key===selectedKey){sel=a;}});
      detail.textContent='';
      if(sel){
        var rows=[['에이전트',sel.agent_label],
          ['작업',sel.task_id||'-'],
          ['연결 REQ',sel.req_id||'-'],
          ['상태',execLabels[sel.status]||sel.status||'-'],
          ['마지막 이벤트',sel.last_event||'-'],
          ['메시지',sel.last_message||'-'],
          ['시도 횟수',sel.attempts||0],
          ['경과',fmtElapsed(sel.elapsed_seconds)],
          ['마지막 시각',sel.last_ts||'-']];
        var dl=el('dl');
        rows.forEach(function(row){
          dl.appendChild(el('dt',null,row[0]));
          dl.appendChild(el('dd',null,row[1]));
        });
        detail.appendChild(dl);
      }else{
        detail.appendChild(el('p','exec-note',
          '에이전트를 선택하면 상세가 표시됩니다.'));
      }
      events.slice(-100).reverse().forEach(function(ev){
        var li=el('li');
        li.appendChild(el('time',null,
          String(ev.ts||'').replace('T',' ').slice(0,19)));
        li.appendChild(el('span','who',ev.agent_label||''));
        li.appendChild(el('span','what',
          (ev.task_id?ev.task_id+' ':'')+(ev.event||'')+
          ' · '+(execLabels[ev.status]||ev.status||'')+
          (ev.message?' · '+ev.message:'')));
        timeline.appendChild(li);
      });
    }
    var initial=document.getElementById('execution-data');
    if(initial){
      try{renderExec(JSON.parse(initial.textContent));}catch(e){}
    }
    if(execRoot.getAttribute('data-live')==='1'&&window.fetch){
      var poll=function(){
        fetch('/api/execution-events',{cache:'no-store'})
          .then(function(r){return r.json();})
          .then(renderExec)
          .catch(function(){});
      };
      poll();
      setInterval(poll,2000);
    }
  }
})();
"""

_TAB_ICONS = {
    "overview": '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" aria-hidden="true"><rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/><rect x="14" y="14" width="7" height="7" rx="1"/></svg>',
    "requirements": '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" aria-hidden="true"><path d="M8 6h13M8 12h13M8 18h13"/><path d="M3.5 6h.01M3.5 12h.01M3.5 18h.01"/></svg>',
    "progress": '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" aria-hidden="true"><path d="M4 20V10M10 20V4M16 20v-7M22 20H2"/></svg>',
    "verification": '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" aria-hidden="true"><path d="M12 3l7 3v5c0 5-3.5 8-7 10-3.5-2-7-5-7-10V6z"/><path d="m9 12 2 2 4-4"/></svg>',
    "changes": '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" aria-hidden="true"><path d="M3 12a9 9 0 1 0 3-6.7M3 4v5h5"/><path d="M12 7v5l3 3"/></svg>',
    "agents": '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" aria-hidden="true"><circle cx="9" cy="8" r="3.5"/><path d="M3 20c.6-3.2 3-5 6-5s5.4 1.8 6 5"/><circle cx="17.5" cy="9.5" r="2.5"/><path d="M16.5 15.2c2.4.3 4 1.9 4.5 4.8"/></svg>',
    "graph": '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" aria-hidden="true"><circle cx="5" cy="6" r="2.5"/><circle cx="19" cy="6" r="2.5"/><circle cx="12" cy="18" r="2.5"/><path d="M7.5 6h9M6.5 8l4 7.5M17.5 8l-4 7.5"/></svg>',
}


def _esc(value):
    return _html.escape("" if value is None else str(value), quote=True)


def _bar(pct):
    pct = max(0.0, min(100.0, pct))
    return (f'<div class="bar" role="img" aria-label="{pct:.1f}%">'
            f'<div class="bar-fill" style="width:{pct:.1f}%"></div></div>')


def _empty(message):
    return f'<div class="empty-state">{_esc(message)}</div>'


def _badge(status):
    dot = STATUS_DOT.get(status, "var(--warn)")
    label = STATUS_LABELS.get(status, status)
    return (f'<span class="badge"><span class="dot" '
            f'style="background:{dot}"></span>{_esc(label)}</span>')


def _links_html(item):
    links = item.get("links") or {}
    parts = []
    if links.get("doc"):
        parts.append(f'<a href="{_esc(links["doc"])}">문서</a>')
    if links.get("pr"):
        parts.append(f'<a href="{_esc(links["pr"])}" rel="noopener">PR</a>')
    return f'<span class="links">{"".join(parts)}</span>' if parts else ""


def _title_cell(item):
    title = item.get("title") or ""
    return (f'<div class="truncate" title="{_esc(title)}">{_esc(title)}</div>')


def _req_button(req_id):
    """REQ ID 버튼. 클릭/Enter/Space로 공유 상세 패널을 연다."""
    return (f'<button type="button" class="req-detail-btn" '
            f'data-req-id="{_esc(req_id)}" aria-haspopup="dialog" '
            f'aria-controls="req-detail">{_esc(req_id)}</button>')


def _req_table(items, table_id=None, owner_attr=False, extra=None):
    """REQ 표. extra(item)->추가 셀 HTML (오늘 할 일 사유 등)."""
    if not items:
        return _empty("표시할 요구사항이 없습니다.")
    rows = []
    for i in items:
        attr = f' data-req-id="{_esc(i["id"])}"'
        if owner_attr:
            attr += f' data-owner="{_esc(i.get("owner") or "")}"'
        cells = [f"<td>{_req_button(i['id'])}</td>",
                 f"<td>{_title_cell(i)}</td>"]
        if extra:
            cells.append(extra(i))
        cells += [f"<td>{_badge(i['status'])}</td>",
                  f"<td>{_esc(i.get('owner') or '미정')}</td>",
                  f"<td>{_esc(i.get('due') or '미정')}</td>",
                  f"<td>{_esc(i.get('milestone') or '미정')}</td>",
                  f"<td>{_links_html(i)}</td>"]
        rows.append(f"<tr{attr}>{''.join(cells)}</tr>")
    id_attr = f' id="{table_id}"' if table_id else ""
    extra_head = "<th>사유</th>" if extra else ""
    return (f'<div class="table-wrap"><table{id_attr}><thead><tr><th>ID</th>'
            f"<th>제목</th>{extra_head}<th>상태</th><th>담당</th><th>기한</th>"
            f"<th>마일스톤</th><th>링크</th></tr></thead>"
            f"<tbody>{''.join(rows)}</tbody></table></div>")


def _reason_cell(item):
    cls = "reason-danger" if item.get("reason") in ("기한 초과", "차단됨") \
        else "reason-warn"
    text = item.get("reason") or ""
    if item.get("reason") == "차단됨" and item.get("blocked_days") is not None:
        text += f" {item['blocked_days']}일째"
    return f'<td><span class="reason {cls}">{_esc(text)}</span></td>'


def _yes_no(value, na=False):
    if na:
        return '<span class="na">해당 없음</span>'
    return '<span class="yes">있음</span>' if value \
        else '<span class="no">없음</span>'


def _truncate_text(text, limit):
    text = "" if text is None else str(text)
    return text if len(text) <= limit else text[:limit - 1] + "…"


# 그래프 노드 크기 (타입별 너비, 공통 높이)
_GRAPH_NODE_W = {"milestone": 150, "req": 230, "owner": 150}
_GRAPH_NODE_H = 40
_GRAPH_ROW_STEP = 54


def _graph_layout(nodes):
    """결정적 열 배치: 마일스톤 | REQ(하위 열) | 담당자.

    같은 데이터면 항상 같은 배치가 나온다 (물리 시뮬레이션·랜덤 없음).
    REQ가 많으면 하위 열로 나눠 높이를 제한한다.
    """
    import math
    by_type = {"milestone": [], "req": [], "owner": []}
    for node in nodes:
        by_type[node["type"]].append(node)
    req_count = len(by_type["req"])
    req_cols = max(1, round(math.sqrt(req_count / 3))) if req_count else 1
    req_rows = max(1, math.ceil(req_count / req_cols)) if req_count else 1
    rows = max(len(by_type["milestone"]), len(by_type["owner"]), req_rows, 1)
    top = 36
    height = top + rows * _GRAPH_ROW_STEP + 8
    req_x0 = 16 + _GRAPH_NODE_W["milestone"] + 74
    req_step_x = _GRAPH_NODE_W["req"] + 30
    owner_x = req_x0 + req_cols * req_step_x + 44
    width = owner_x + _GRAPH_NODE_W["owner"] + 16
    pos = {}

    def place(node, x, row):
        pos[node["id"]] = (x, top + row * _GRAPH_ROW_STEP)

    for row, node in enumerate(by_type["milestone"]):
        place(node, 16, row)
    for index, node in enumerate(by_type["req"]):
        col, row = divmod(index, req_rows)
        place(node, req_x0 + col * req_step_x, row)
    for row, node in enumerate(by_type["owner"]):
        place(node, owner_x, row)
    headers = [("마일스톤", 16), ("요구사항", req_x0), ("담당자", owner_x)]
    return pos, width, height, headers


def _graph_node_svg(node, x, y):
    w = _GRAPH_NODE_W[node["type"]]
    cx, cy = x + w / 2, y + _GRAPH_NODE_H / 2
    orphan = node.get("orphan")
    cls = f"graph-node graph-node-{node['type']}" + (" orphan" if orphan else "")
    links = node.get("links") or {}
    search = " ".join(str(v) for v in (
        node["label"], node.get("title"), node.get("owner"),
        node.get("milestone")) if v).lower()
    attrs = [f'class="{cls}"', f'data-node-id="{_esc(node["id"])}"',
             f'data-node-type="{node["type"]}"',
             f'data-label="{_esc(node["label"])}"',
             f'data-search="{_esc(search)}"',
             f'data-x="{cx:.0f}" data-y="{cy:.0f}"',
             'tabindex="0"', 'role="button"']
    for key in ("title", "status", "owner", "due", "milestone"):
        if node.get(key):
            attrs.append(f'data-{key}="{_esc(node[key])}"')
    if node.get("derived_from"):
        attrs.append('data-derived="'
                     + _esc("; ".join(node["derived_from"])) + '"')
    if links.get("doc"):
        attrs.append(f'data-doc="{_esc(links["doc"])}"')
    if links.get("pr"):
        attrs.append(f'data-pr="{_esc(links["pr"])}"')
    if node["type"] == "req":
        attrs.append(f'data-req-id="{_esc(node["req_id"])}"')
    if node["type"] in ("milestone", "owner"):
        attrs.append(f'data-total="{node["total"]}" '
                     f'data-done="{node["done"]}"')
    if orphan:
        attrs.append('data-orphan="1"')
    if node["type"] == "req":
        label = _truncate_text(node["label"], 24)
        sub = _truncate_text(node.get("title") or "", 26)
        status_label = STATUS_LABELS.get(node["status"], node["status"])
        dot = STATUS_DOT.get(node["status"], "var(--warn)")
        title_text = (f"{node['label']} {node.get('title') or ''} "
                      f"({status_label})").strip()
        inner = (
            f"<title>{_esc(title_text)}</title>"
            f'<rect x="{x}" y="{y}" width="{w}" height="{_GRAPH_NODE_H}" rx="6"/>'
            f'<circle cx="{x + 14}" cy="{y + 14}" r="4" fill="{dot}"/>'
            f'<text x="{x + 24}" y="{y + 18}">{_esc(label)}</text>'
            + (f'<text class="graph-node-orphan" x="{x + w - 52}" '
               f'y="{y + 18}">추적 끊김</text>' if orphan else "")
            + f'<text class="graph-node-sub" x="{x + 24}" y="{y + 33}">'
              f"{_esc(sub)}</text>")
    else:
        kind_label = "마일스톤" if node["type"] == "milestone" else "담당자"
        label = _truncate_text(node["label"], 16)
        inner = (
            f"<title>{_esc(kind_label)} {_esc(node['label'])} "
            f"({node['done']}/{node['total']} 완료)</title>"
            f'<rect x="{x}" y="{y}" width="{w}" height="{_GRAPH_NODE_H}" rx="6"/>'
            f'<text x="{x + 12}" y="{y + 18}">{_esc(label)}</text>'
            f'<text class="graph-node-sub" x="{x + 12}" y="{y + 33}">'
            f"{kind_label} · {node['done']}/{node['total']} 완료</text>")
    aria = _esc(f"{node['label']} 노드")
    return (f'<g {" ".join(attrs)} aria-label="{aria}" '
            f'transform="translate(0 0)">{inner}</g>')


def _graph_panel(report):
    graph = report.get("graph") or {"nodes": [], "edges": [],
                                     "orphan_req_ids": [],
                                     "total_nodes": 0, "truncated": False}
    nodes, edges = graph["nodes"], graph["edges"]
    req_nodes = [n for n in nodes if n["type"] == "req"]
    if not req_nodes:
        return ('<section class="panel"><h2>관계 그래프</h2>'
                + _empty("그래프로 표시할 요구사항이 없습니다. "
                         "spec-seed.yaml이나 tasks.yaml에 요구사항을 "
                         "기록한 뒤 다시 생성하세요.")
                + "</section>")
    pos, width, height, headers = _graph_layout(nodes)
    centers = {n["id"]: (pos[n["id"]][0] + _GRAPH_NODE_W[n["type"]] / 2,
                         pos[n["id"]][1] + _GRAPH_NODE_H / 2)
               for n in nodes}
    edge_svg = []
    for e in edges:
        x1, y1 = centers[e["source"]]
        x2, y2 = centers[e["target"]]
        cls = "graph-edge" + (" graph-edge-derived"
                              if e["kind"] == "derived" else "")
        edge_svg.append(
            f'<line class="{cls}" data-source="{_esc(e["source"])}" '
            f'data-target="{_esc(e["target"])}" '
            f'data-edge-kind="{e["kind"]}" x1="{x1:.0f}" y1="{y1:.0f}" '
            f'x2="{x2:.0f}" y2="{y2:.0f}"/>')
    node_svg = [_graph_node_svg(n, *pos[n["id"]]) for n in nodes]
    header_svg = "".join(
        f'<text class="graph-col-label" x="{x}" y="20">{label}</text>'
        for label, x in headers)
    orphan_count = len(graph.get("orphan_req_ids") or [])
    warn = ""
    if graph.get("truncated"):
        warn = (f'<p class="graph-warn">노드 상한 '
                f'{graph.get("node_limit", GRAPH_NODE_LIMIT)}개를 넘어 '
                f'전체 노드 {graph["total_nodes"]}개 중 {len(nodes)}개만 '
                "표시합니다. 마일스톤·담당자·REQ 순으로 잘랐으니, "
                "전체를 보려면 요구사항을 나누거나 검색·필터로 좁히세요.</p>")
    controls = (
        '<div class="graph-controls">'
        '<label>검색 <input type="search" id="graph-search" '
        'placeholder="REQ ID·제목·담당자"></label>'
        '<label><input type="checkbox" data-graph-filter="req" checked> '
        "요구사항</label>"
        '<label><input type="checkbox" data-graph-filter="milestone" '
        "checked> 마일스톤</label>"
        '<label><input type="checkbox" data-graph-filter="owner" checked> '
        "담당자</label>"
        '<button type="button" class="graph-btn" id="graph-zoom-in">'
        "확대</button>"
        '<button type="button" class="graph-btn" id="graph-zoom-out">'
        "축소</button>"
        '<button type="button" class="graph-btn" id="graph-zoom-reset">'
        "원래대로</button></div>")
    legend = (
        '<div class="graph-legend" aria-label="범례">'
        "<span>범례</span>"
        '<span><span class="legend-swatch"></span>요구사항 (점 색=상태)</span>'
        '<span><span class="legend-swatch"></span>마일스톤·담당자</span>'
        '<span><span class="legend-line"></span>소속·담당</span>'
        '<span><span class="legend-line derived"></span>파생(derived_from)</span>'
        '<span><span class="legend-swatch orphan"></span>'
        "연결 없는 REQ (추적 끊김)</span></div>")
    return (
        '<section class="panel"><h2>관계 그래프</h2>'
        f'<p class="summary-line">노드 {len(nodes)}개'
        f' (요구사항 {len(req_nodes)} · 마일스톤 '
        f'{sum(1 for n in nodes if n["type"] == "milestone")} · 담당자 '
        f'{sum(1 for n in nodes if n["type"] == "owner")})'
        f' · 연결 {len(edges)}개 · 연결 없는 REQ {orphan_count}건</p>'
        + warn + controls + legend
        + '<div class="graph-wrap">'
        + f'<svg id="graph-svg" viewBox="0 0 {width} {height}" '
          f'role="img" aria-label="요구사항 관계 그래프">'
        + '<g id="graph-viewport">'
        + header_svg + "".join(edge_svg) + "".join(node_svg)
        + "</g></svg></div>"
        + '<noscript><p class="summary-line">JavaScript가 꺼져 있어 '
          "드래그·검색·확대/축소·노드 선택은 동작하지 않습니다. "
          "그래프 자체는 위와 같이 표시됩니다.</p></noscript>"
        + '<div class="graph-detail" id="graph-detail">'
          "<h3>노드 상세</h3>"
          '<p class="summary-line">REQ 노드를 선택하면 상세 패널이 열리고, '
          "마일스톤·담당자 노드는 여기에 표시합니다.</p></div>"
        + "</section>")


def _detail_row(rows, term, value_html):
    if value_html:
        rows.append(f"<dt>{_esc(term)}</dt><dd>{value_html}</dd>")


def _related_html(ids, known_ids):
    parts = []
    for rid in ids:
        if rid in known_ids:
            parts.append(
                f'<button type="button" class="req-link-btn" '
                f'data-req-id="{_esc(rid)}">{_esc(rid)}</button>')
        else:
            parts.append(_esc(rid))
    return ", ".join(parts)


def _req_detail_article(item, known_ids, dev_links):
    """REQ 상세 본문. 원장에 있는 필드만 표시한다 (없는 필드는 행 자체 없음)."""
    rows = []
    if item.get("title"):
        _detail_row(rows, "제목", _esc(item["title"]))
    kind = item.get("requirement_kind")
    if kind:
        _detail_row(rows, "종류",
                    "기획 (planning)" if kind == "planning"
                    else "개발 (development)" if kind == "development"
                    else _esc(kind))
    if item.get("status"):
        _detail_row(rows, "상태",
                    _esc(STATUS_LABELS.get(item["status"], item["status"])))
    for term, key in (("우선순위", "priority"), ("담당", "owner"),
                      ("기한", "due"), ("마일스톤", "milestone"),
                      ("추정", "estimate"), ("수용 기준", "acceptance")):
        if item.get(key) not in (None, ""):
            _detail_row(rows, term, _esc(item[key]))
    if item.get("bdd"):
        _detail_row(rows, "BDD 판정", _esc(item["bdd"]))
    for term, key in (("목적", "purpose"), ("성공 지표", "success_metrics"),
                      ("제외 범위", "scope_out"), ("여정", "journey"),
                      ("정책 규칙", "policy_rules"),
                      ("예외/오류 조건", "exceptions"),
                      ("기획 대응", "planning_trace"),
                      ("관련 코드", "code_paths"),
                      ("우선순위 근거", "priority_rationale"),
                      ("가정", "assumptions"),
                      ("열린 질문", "open_questions")):
        values = item.get(key) or []
        if isinstance(values, str):
            values = [values]
        if values:
            _detail_row(rows, term, _esc("; ".join(
                str(v) for v in values)))
    if item.get("approver"):
        _detail_row(rows, "승인자", _esc(item["approver"]))
    sources = item.get("source_requirements") or []
    if sources:
        _detail_row(rows, "연결된 기획 REQ",
                    _related_html(sources, known_ids))
    linked_dev = dev_links.get(item["id"]) or []
    if linked_dev:
        _detail_row(rows, "연결된 개발 REQ",
                    _related_html(linked_dev, known_ids))
    derived = derived_texts(item)
    if derived and set(derived) != set(sources):
        _detail_row(rows, "파생 출처", _esc("; ".join(derived)))
    if item.get("depends_on"):
        _detail_row(rows, "의존",
                    _related_html(item["depends_on"], known_ids))
    if item.get("blocked_reason"):
        _detail_row(rows, "차단 사유", _esc(item["blocked_reason"]))
    if item.get("blocked_since"):
        since = _esc(item["blocked_since"])
        if item.get("blocked_days") is not None:
            since += f" ({item['blocked_days']}일째)"
        _detail_row(rows, "차단 시작", since)
    links = item.get("links") or {}
    for term, key in (("문서", "doc"), ("PR", "pr")):
        if links.get(key):
            rel = ' rel="noopener"' if key == "pr" else ""
            _detail_row(rows, term,
                        f'<a href="{_esc(links[key])}"{rel}>'
                        f'{term} 열기</a> ({_esc(links[key])})')
    if item.get("tests"):
        _detail_row(rows, "테스트", _esc(", ".join(item["tests"])))
    if item.get("verify"):
        _detail_row(rows, "verify", _esc(item["verify"]))
    if item.get("tdd_evidence"):
        _detail_row(rows, "TDD 증거", _esc(item["tdd_evidence"]))
    return (f'<article data-req-detail="{_esc(item["id"])}" hidden>'
            f"<dl>{''.join(rows)}</dl></article>")


def _req_detail_panel(report):
    """모든 탭이 공유하는 REQ 상세 패널 (서버 렌더링, JS는 표시만 전환).

    본문을 미리 이스케이프해 두므로 JS가 innerHTML로 데이터를 조립하지
    않는다. 변경 이력의 삭제된 REQ도 스냅샷 필드로 상세를 만든다.
    """
    items = report.get("items") or []
    known_ids = {i["id"] for i in items}
    dev_links = {}
    for item in items:
        targets = list(item.get("source_requirements") or [])
        for text in derived_texts(item):
            for rid in sorted(known_ids):
                if rid != item["id"] and re.search(
                        r"(?<![A-Za-z0-9_-])" + re.escape(rid)
                        + r"(?![A-Za-z0-9_-])", text) \
                        and rid not in targets:
                    targets.append(rid)
        for target in targets:
            if target in known_ids and target != item["id"]:
                dev_links.setdefault(target, []).append(item["id"])
    articles = [_req_detail_article(i, known_ids, dev_links)
                for i in items]
    changes = report.get("changes") or {}
    for entry in changes.get("removed") or []:
        if entry["id"] in known_ids:
            continue
        removed = {"id": entry["id"], "title": entry.get("title"),
                   "status": entry.get("status"),
                   "priority": entry.get("priority"),
                   "owner": entry.get("owner"), "due": entry.get("due"),
                   "milestone": entry.get("milestone")}
        article = _req_detail_article(removed, known_ids, {})
        articles.append(article.replace(
            "<dl>", '<p class="summary-line">삭제된 요구사항 '
                    "(변경 이력 스냅샷 기준)</p><dl>", 1))
    return ('<aside class="req-detail" id="req-detail" role="dialog" '
            'aria-modal="false" aria-label="요구사항 상세" hidden>'
            '<div class="req-detail-head"><h2>요구사항 상세</h2>'
            '<button type="button" class="req-detail-close" '
            'id="req-detail-close">닫기</button></div>'
            + "".join(articles) + "</aside>")


def _fmt_elapsed(seconds):
    if seconds is None:
        return "-"
    if seconds < 60:
        return f"{seconds}초"
    if seconds < 3600:
        return f"{seconds // 60}분 {seconds % 60}초"
    return f"{seconds // 3600}시간 {(seconds % 3600) // 60}분"


_CHAR_ROLE_LABELS = {
    "implementer": "구현", "reviewer": "리뷰",
    "cross-reviewer": "교차", "verify": "검증", "subagent": "서브",
    "gate": "게이트", "pr": "PR", "orchestrator": "루프",
    "unknown": "에이전트",
}
_CHAR_BUBBLES = {
    "running": "작업 중", "waiting": "대기 중", "passed": "통과",
    "done": "완료", "failed": "오류", "blocked": "차단됨",
    "skipped": "건너뜀",
}
_CHAR_PROPS = {
    "implementer": (
        '<g class="char-prop char-prop-implementer">'
        '<path d="M47 36a15 15 0 0 1 30 0"/>'
        '<rect x="43" y="34" width="7" height="12" rx="3" '
        'class="char-prop-fill"/>'
        '<rect x="74" y="34" width="7" height="12" rx="3" '
        'class="char-prop-fill"/></g>'),
    "reviewer": (
        '<g class="char-prop char-prop-reviewer">'
        '<circle cx="56" cy="40" r="6"/><circle cx="69" cy="40" r="6"/>'
        '<path d="M62 40h1M50 38l-4-2M75 38l4-2"/>'
        '<rect x="86" y="52" width="14" height="18" rx="2" '
        'class="char-prop-paper"/>'
        '<path d="M89 58h8M89 63h8"/></g>'),
    "cross-reviewer": (
        '<g class="char-prop char-prop-cross-reviewer">'
        '<circle cx="56" cy="40" r="6"/><circle cx="69" cy="40" r="6"/>'
        '<path d="M62 40h1"/>'
        '<path d="M88 54h12M97 50l4 4-4 4M100 66H88M91 62l-4 4 4 4"/>'
        '</g>'),
    "verify": (
        '<g class="char-prop char-prop-verify">'
        '<path d="M88 48l8 3v7c0 6-3.5 9.5-8 11-4.5-1.5-8-5-8-11v-7z" '
        'class="char-prop-paper"/>'
        '<path d="m84 58 3 3 5-6"/></g>'),
    "subagent": (
        '<g class="char-prop char-prop-subagent">'
        '<path d="M62 23v-8"/><circle cx="62" cy="12" r="3.5" '
        'class="char-prop-fill"/></g>'),
    "gate": (
        '<g class="char-prop char-prop-gate">'
        '<path d="M92 46l5 5v8l-5 5h-8l-5-5v-8l5-5z" class="char-sign"/>'
        '<path d="M84 55h8"/></g>'),
    "pr": (
        '<g class="char-prop char-prop-pr">'
        '<circle cx="86" cy="50" r="3.5" class="char-prop-paper"/>'
        '<circle cx="86" cy="68" r="3.5" class="char-prop-paper"/>'
        '<circle cx="98" cy="56" r="3.5" class="char-prop-paper"/>'
        '<path d="M86 54v10M86 59c6 0 8-1 9-3"/></g>'),
    "orchestrator": (
        '<g class="char-prop char-prop-orchestrator">'
        '<path d="M47 36a15 15 0 0 1 30 0"/>'
        '<rect x="43" y="34" width="7" height="11" rx="3" '
        'class="char-prop-fill"/>'
        '<path d="M47 45c0 6 4 9 10 9"/>'
        '<circle cx="59" cy="54" r="2.5" class="char-prop-fill"/></g>'),
    "unknown": (
        '<g class="char-prop char-prop-unknown">'
        '<circle cx="92" cy="56" r="7" class="char-prop-paper"/>'
        '<path d="M92 51v5l3 2"/></g>'),
}


def _char_face(status):
    if status in ("passed", "done"):
        eyes = ('<path d="M52 40q4-4 8 0M65 40q4-4 8 0" '
                'class="char-eye-line"/>')
        mouth = '<path d="M56 47q6 5 12 0" class="char-mouth"/>'
    elif status in ("failed", "blocked"):
        eyes = ('<path d="M52 36l7 3M73 36l-7 3" '
                'class="char-eye-line"/>'
                '<circle cx="56" cy="42" r="1.8" class="char-eye"/>'
                '<circle cx="69" cy="42" r="1.8" class="char-eye"/>')
        mouth = ('<path d="M57 50q5-4 11 0" class="char-mouth"/>'
                 if status == "failed" else
                 '<path d="M57 49h11" class="char-mouth"/>')
    elif status in ("waiting", "skipped"):
        eyes = '<path d="M52 40h8M65 40h8" class="char-eye-line"/>'
        mouth = '<path d="M58 48h9" class="char-mouth"/>'
    else:
        eyes = ('<circle cx="56" cy="40" r="2" class="char-eye"/>'
                '<circle cx="69" cy="40" r="2" class="char-eye"/>')
        mouth = '<path d="M57 47q5 3 11 0" class="char-mouth"/>'
    return ('<g class="char-face-group">' + eyes + mouth
            + '<circle cx="50" cy="46" r="3" class="char-cheek"/>'
              '<circle cx="75" cy="46" r="3" class="char-cheek"/></g>')


def _char_arms(status):
    if status == "running":
        return ('<path d="M48 62l14 10" class="char-arm char-arm-typing"/>'
                '<path d="M77 62l8 10" '
                'class="char-arm char-arm-typing char-arm-typing-late"/>'
                '<circle cx="63" cy="73" r="3.4" class="char-hand"/>'
                '<circle cx="86" cy="73" r="3.4" class="char-hand"/>')
    if status in ("passed", "done"):
        return ('<path d="M48 62l-8 10" class="char-arm"/>'
                '<path d="M77 60l10-13" class="char-arm"/>'
                '<circle cx="88" cy="45" r="3.4" class="char-hand"/>')
    if status in ("blocked", "failed"):
        return '<path d="M48 60l26 12M77 60L51 72" class="char-arm"/>'
    return '<path d="M48 62l-6 12M77 62l6 12" class="char-arm"/>'


def _desk_svg(agent):
    """역할·상태별 에이전트 캐릭터 (인라인 SVG, 외부 자산 없음).

    역할·상태는 허용 목록 값만 마크업에 넣는다. 에이전트 이름 등
    이벤트 문자열은 이 함수에 들어오지 않는다.
    """
    role = agent.get("agent_role")
    if role not in _CHAR_ROLE_LABELS:
        role = "unknown"
    status = agent.get("status")
    if status not in _CHAR_BUBBLES:
        status = "waiting"
    return (
        '<svg viewBox="0 0 160 108" aria-hidden="true" '
        f'class="char-role-{role} char-status-{status}">'
        '<g class="char-bubble-group">'
        '<rect x="6" y="4" width="52" height="20" rx="7" '
        'class="char-bubble"/>'
        '<path d="M44 24l6 8 2-8" class="char-bubble"/>'
        f'<text x="32" y="18" class="char-bubble-text">'
        f'{_CHAR_BUBBLES[status]}</text></g>'
        '<rect x="108" y="32" width="42" height="30" rx="3" '
        'class="monitor"/>'
        '<rect x="112" y="36" width="34" height="22" '
        'class="monitor-screen"/>'
        '<path d="M117 43h16M117 49h22M117 55h12" class="char-code"/>'
        '<path d="M129 62v9M118 71h22" class="desk-leg"/>'
        '<g class="char-bob">'
        '<path d="M44 80c1-15 8-24 18-24s17 9 18 24z" '
        'class="char-shirt"/>'
        '<circle cx="62" cy="40" r="16" class="char-face"/>'
        '<path d="M46 38a16 16 0 0 1 32 0l-2-7a17 17 0 0 0-28 0z" '
        'class="char-hair"/>'
        + _char_face(status) + _char_arms(status) + _CHAR_PROPS[role]
        + '<rect x="49" y="66" width="26" height="11" rx="2" '
          'class="char-badge"/>'
          f'<text x="62" y="74.5" class="char-badge-text">'
          f'{_CHAR_ROLE_LABELS[role]}</text></g>'
          '<rect x="38" y="74" width="58" height="7" rx="2" '
          'class="char-keyboard"/>'
          '<path d="M44 77.5h46" class="char-key"/>'
          '<rect x="14" y="82" width="132" height="7" rx="2" '
          'class="desk-top"/>'
          '<path d="M24 89v14M136 89v14" class="desk-leg"/></svg>')


def _agents_panel(report, live=False):
    """에이전트 탭: 에이전트별 상태 표 + 오피스(책상) + 상세 + 타임라인.

    정적 파일에서는 생성 시점 스냅샷, 서버 모드에서는 JS가
    /api/execution-events를 polling해 같은 영역을 갱신한다.
    """
    execution = report.get("execution") or {}
    agents = execution.get("agents") or []
    events = execution.get("events") or []
    if live:
        note = ("로컬 서버 접속 중입니다. 에이전트 탭과 개요의 "
                "에이전트 상태 요약은 이벤트를 2초마다 polling해 "
                "갱신됩니다. 서버 종료는 띄운 터미널에서 Ctrl+C입니다.")
    else:
        note = ("정적 파일, 생성 시점 스냅샷입니다. "
                "실시간이 아닙니다. 실시간으로 보려면 "
                "pm_report.py --serve로 같은 대시보드를 로컬 "
                "서버로 띄워 주소로 접속하세요.")
    desks = []
    for idx, agent in enumerate(agents):
        status = agent.get("status") or "waiting"
        label = EXECUTION_STATUS_LABELS.get(status, status)
        role = agent.get("agent_role") or "unknown"
        aria = (f"{agent.get('agent_label') or '에이전트'}, 상태 {label}"
                + (f", 작업 {agent['task_id']}"
                   if agent.get("task_id") else ""))
        desks.append(
            f'<button type="button" class="office-desk" '
            f'data-agent-key="{_esc(agent.get("key"))}" '
            f'data-role="{_esc(role)}" data-status="{_esc(status)}" '
            f'aria-pressed="{"true" if idx == len(agents) - 1 else "false"}" '
            f'aria-label="{_esc(aria)}">'
            + _desk_svg(agent)
            + f'<div class="office-desk-name">'
              f'{_esc(agent.get("agent_label"))}</div>'
            + f'<div class="office-desk-task">'
              f'{_esc(agent.get("task_id") or agent.get("run_id") or "")}'
              f'</div>'
            + f'<span class="exec-status {_esc(status)}">'
              f'<span class="dot"></span>{_esc(label)}</span>'
              f'</button>')
    selected = agents[-1] if agents else None
    if selected:
        rows = [("에이전트", selected.get("agent_label")),
                ("작업", selected.get("task_id") or "-"),
                ("연결 REQ", selected.get("req_id") or "-"),
                ("상태", EXECUTION_STATUS_LABELS.get(
                    selected.get("status"), selected.get("status"))),
                ("마지막 이벤트", selected.get("last_event") or "-"),
                ("메시지", selected.get("last_message") or "-"),
                ("시도 횟수", selected.get("attempts") or 0),
                ("경과", _fmt_elapsed(selected.get("elapsed_seconds"))),
                ("마지막 시각", selected.get("last_ts") or "-")]
        detail = "<dl>" + "".join(
            f"<dt>{_esc(k)}</dt><dd>{_esc(v)}</dd>"
            for k, v in rows) + "</dl>"
    else:
        detail = ('<p class="exec-note">에이전트를 선택하면 '
                  '상세가 표시됩니다.</p>')
    timeline = []
    for event in reversed(events[-100:]):
        status = event.get("status") or ""
        what = ((f"{event['task_id']} " if event.get("task_id") else "")
                + str(event.get("event") or "")
                + " · " + EXECUTION_STATUS_LABELS.get(status, status)
                + (f" · {event['message']}"
                   if event.get("message") else ""))
        timeline.append(
            f'<li><time>{_esc(str(event.get("ts") or "")[:19].replace("T", " "))}</time>'
            f'<span class="who">{_esc(event.get("agent_label"))}</span>'
            f'<span class="what">{_esc(what)}</span></li>')
    empty_hidden = " hidden" if agents else ""
    data_json = json.dumps(execution, ensure_ascii=False).replace(
        "</", "<\\/")
    if agents:
        summary_rows = "".join(
            f"<tr><td>{_esc(a.get('agent_label'))}</td>"
            f"<td>{_esc(_agent_status_text(a)[0])}</td>"
            f"<td>{_esc(_agent_status_text(a)[1])}</td>"
            f"<td>{_esc(_agent_status_text(a)[2])}</td></tr>"
            for a in agents)
    else:
        summary_rows = ('<tr><td colspan="4">기록 없음 — 실행 이벤트 '
                        '원장에 이벤트가 없습니다. 추정하지 않습니다.'
                        "</td></tr>")
    summary = (
        '<section class="panel"><h2>에이전트별 상태</h2>'
        '<div class="table-wrap"><table id="agent-summary-table">'
        "<thead><tr><th>에이전트</th><th>상태</th>"
        "<th>맡은 요구사항</th><th>마지막 이벤트</th></tr></thead>"
        f'<tbody id="agent-summary-body">{summary_rows}</tbody>'
        "</table></div></section>")
    return (
        summary
        + '<section class="panel"><h2>에이전트 오피스</h2>'
        f'<p class="exec-note">{_esc(note)}</p>'
        f'<div id="execution-root" data-live="{"1" if live else "0"}">'
        f'<div class="empty-state" id="exec-empty"{empty_hidden}>'
        '기록 없음 — 실행 이벤트가 없습니다. 랄프 루프가 '
        'reports/execution-events.jsonl에 이벤트를 기록하면 '
        '여기에 표시됩니다.</div>'
        f'<div class="exec-office" id="exec-office">'
        f'{"".join(desks)}</div>'
        '<div class="exec-grid">'
        '<div class="exec-card"><h3>에이전트 상세</h3>'
        f'<div id="exec-detail">{detail}</div></div>'
        '<div class="exec-card"><h3>타임라인</h3>'
        f'<ol class="exec-timeline" id="exec-timeline">'
        f'{"".join(timeline)}</ol></div>'
        '</div>'
        f'<script type="application/json" id="execution-data">'
        f'{data_json}</script>'
        '</div></section>')


def _agent_status_text(agent):
    label = AGENT_STATUS_LABELS.get(
        agent.get("status"), agent.get("status") or "대기")
    req = agent.get("req_id") or agent.get("task_id") or "-"
    ts = str(agent.get("last_ts") or "-").replace("T", " ")[:19]
    return label, req, ts


def _progress_overview(report):
    """개요 탭 요약: 현재 진행 단계·구현 진척율·에이전트 상태.

    단계는 state stage 기록만, 에이전트는 실행 이벤트 원장 요약만
    읽는다. 기록이 없으면 '기록 없음'으로 두고 추정하지 않는다.
    """
    comp = report["completion"]
    rate = comp["rate"] * 100
    stage = report.get("stage") or {}
    stage_text = stage.get("label") or "기록 없음"
    counts = " · ".join(
        f"{STATUS_LABELS[s]} {report['by_status'].get(s, 0)}건"
        for s in STATUSES)
    agents = (report.get("execution") or {}).get("agents") or []
    if agents:
        rows = []
        for agent in agents:
            label, req, ts = _agent_status_text(agent)
            rows.append(
                f'<li><span class="who">'
                f'{_esc(agent.get("agent_label"))}</span>'
                f'<span>{_esc(label)}</span>'
                f'<span class="what">맡은 요구사항 {_esc(req)} · '
                f'마지막 이벤트 {_esc(ts)}</span></li>')
        agent_html = ('<ul class="agent-status-list" '
                      'id="agent-status-list">' + "".join(rows) + "</ul>")
    else:
        agent_html = ('<ul class="agent-status-list" '
                      'id="agent-status-list"><li>'
                      '<span class="what">기록 없음 — 실행 이벤트 '
                      '원장에 이벤트가 없습니다. 추정하지 않습니다.'
                      "</span></li></ul>")
    return (
        '<section class="progress-overview" '
        'aria-label="진행 현황 요약">'
        "<h2>진행 현황</h2>"
        f'<p class="progress-line"><span class="label">'
        f"현재 진행 단계</span><strong>{_esc(stage_text)}</strong></p>"
        f'<p class="progress-line"><span class="label">'
        f"요구사항 구현 진척율</span><strong>{rate:.1f}%</strong> "
        f"(완료 {comp['done']}/전체 {report['total']}건)</p>"
        f"{_bar(rate)}"
        f'<p class="progress-counts">{_esc(counts)}</p>'
        '<p class="progress-line"><span class="label">'
        "에이전트 상태</span></p>"
        + agent_html + "</section>")


def _is_verify_event(event):
    return event.get("event") == "verify_finished" \
        or event.get("agent_role") == "verify"


def _is_gate_event(event):
    name = str(event.get("event") or "")
    return name.startswith("gate_") \
        or name.startswith("preflight_") \
        or event.get("agent_role") == "gate"


def _is_reward_event(event):
    text = f"{event.get('event') or ''} {event.get('message') or ''}"
    return "리워드 해킹" in text or "reward" in text.lower()


def _dashboard_tab_visibility(report):
    """기록이 있는 탭만 표시한다 (개요/요구사항/진척율은 항상).

    - 검증: last-verify 기록이나 verify/게이트/리워드 해킹 이벤트가
      하나라도 있을 때. 전부 없으면 품질 표까지 함께 숨긴다.
    - 변경이력: 스냅샷 대비 추가/삭제/변경이 실제로 있을 때.
      스냅샷이 없거나 변경이 없으면 '없음'만 보여 주는 탭이라 숨긴다.
    - 에이전트: 실행 이벤트가 있을 때.
    - 그래프: 요구사항이 있을 때.
    기록이 생긴 뒤 다시 생성하면(서버 모드는 새로고침하면) 나타난다.
    """
    events = (report.get("execution") or {}).get("events") or []
    last_verify = (report.get("quality") or {}).get("last_verify") or {}
    changes = report.get("changes") or {}
    return {
        "verification": bool(last_verify.get("available")) or any(
            _is_verify_event(e) or _is_gate_event(e)
            or _is_reward_event(e) for e in events),
        "changes": bool(changes.get("available")) and bool(
            changes.get("added") or changes.get("removed")
            or changes.get("changed")),
        "agents": bool(events),
        "graph": bool(report.get("items") or report.get("total")),
    }


def _verification_records(report):
    """검증 탭 기록: verify·게이트·리워드 해킹 이벤트만 추린다.

    실행 이벤트 원장에 있는 기록만 표시하고, 없으면 각 절에
    '기록 없음'으로 둔다. 게이트는 실패 이벤트만 기록되므로
    기록이 없다고 통과로 읽지 않게 문구를 함께 둔다.
    """
    events = (report.get("execution") or {}).get("events") or []

    def section(title, matched, empty_text):
        if not matched:
            return (f'<section class="panel"><h2>{title}</h2>'
                    + _empty(empty_text) + "</section>")
        rows = []
        for e in reversed(matched[-20:]):
            status = e.get("status") or ""
            rows.append(
                f"<tr><td>{_esc(str(e.get('ts') or '')[:19].replace('T', ' '))}</td>"
                f"<td>{_esc(e.get('req_id') or e.get('task_id') or '-')}</td>"
                f"<td>{_esc(EXECUTION_STATUS_LABELS.get(status, status))}</td>"
                f"<td>{_esc(e.get('message') or e.get('event') or '')}</td></tr>")
        return (f'<section class="panel"><h2>{title}</h2>'
                '<div class="table-wrap"><table><thead><tr><th>시각</th>'
                "<th>요구사항</th><th>결과</th><th>내용</th></tr></thead>"
                f"<tbody>{''.join(rows)}</tbody></table></div></section>")

    return (
        section("verify 결과 기록",
                [e for e in events if _is_verify_event(e)],
                "기록 없음 — verify 실행 이벤트가 없습니다. "
                "추정하지 않습니다.")
        + section("게이트 기록",
                  [e for e in events if _is_gate_event(e)],
                  "기록 없음 — 게이트 이벤트가 없습니다. 게이트는 "
                  "실패할 때만 기록되므로 통과를 뜻하지 않습니다.")
        + section("리워드 해킹 검사 기록",
                  [e for e in events if _is_reward_event(e)],
                  "기록 없음 — 리워드 해킹 검사 이벤트가 없습니다. "
                  "추정하지 않습니다."))


def render_html(report, live=False):
    """자급자족 HTML 대시보드 (탭: 개요/요구사항/진척율/검증/변경이력/에이전트/그래프).

    정적 파일(--html)과 로컬 서버(--serve)가 같은 렌더러를 쓴다.
    live=True면 에이전트 탭과 개요 요약이 이벤트 엔드포인트를
    polling한다. 기록이 없는 검증/변경이력/에이전트/그래프 탭은
    만들지 않는다 (_dashboard_tab_visibility 참조).

    외부 참조 없이 인라인 CSS/JS만 쓴다. 무채색 위주에 강조색은
    --accent 하나, 상태 표시(정상/주의/위험)에만 상태 색을 쓴다.
    """
    comp = report["completion"]
    rate = comp["rate"] * 100
    wrate = comp["weighted_rate"] * 100
    project = report.get("project") or "프로젝트"
    items = report.get("items") or []
    quality = report.get("quality") or {"tdd_mode": "off", "items": []}
    changes = report.get("changes")

    kpis = "".join([
        f'<div class="kpi"><div class="kpi-num">{rate:.1f}%</div>'
        f'<div class="kpi-label">완료율</div>'
        f'<div class="kpi-sub">전체 {report["total"]}건 중 완료 {comp["done"]}건'
        f' · 가중 {wrate:.1f}%</div></div>',
        f'<div class="kpi"><div class="kpi-num">'
        f'{report["by_status"].get("in-progress", 0)}</div>'
        f'<div class="kpi-label">진행 중</div>'
        f'<div class="kpi-sub">검토 중 '
        f'{report["by_status"].get("in-review", 0)}건</div></div>',
        f'<div class="kpi"><div class="kpi-num">{len(report["blocked"])}</div>'
        f'<div class="kpi-label">차단됨</div>'
        f'<div class="kpi-sub">담당 미정 {len(report["owner_missing"])}건</div></div>',
        f'<div class="kpi"><div class="kpi-num">{len(report["overdue"])}</div>'
        f'<div class="kpi-label">기한 초과</div>'
        f'<div class="kpi-sub">임박 {len(report["due_soon"])}건'
        f' ({report["overdue_warn_days"]}일 이내)</div></div>',
    ])

    # --- 개요 ---
    status_rows = "".join(
        f"<tr><td>{_badge(s)}</td>"
        f'<td class="num">{report["by_status"].get(s, 0)}</td></tr>'
        for s in STATUSES)
    for s, n in report["by_status"].items():
        if s not in STATUSES:
            status_rows += (f"<tr><td>{_badge(s)} (알 수 없는 상태)</td>"
                            f'<td class="num">{n}</td></tr>')
    overview = (
        _progress_overview(report)
        + '<section class="panel"><h2>오늘 할 일</h2>'
        '<p class="summary-line">기한 초과·차단·기한 임박 순으로 먼저 '
        "처리할 항목입니다. REQ를 선택하면 상세 패널이 열립니다.</p>"
        + _req_table(report.get("today_actions") or [],
                     extra=_reason_cell)
        + "</section>")
    # --- 요구사항 ---
    owners = sorted({i["owner"] for i in items if i.get("owner")})
    options = '<option value="">전체 담당자</option>' + "".join(
        f'<option value="{_esc(o)}">{_esc(o)}</option>' for o in owners)
    requirements_panel = (
        '<section class="panel"><h2>전체 요구사항</h2>'
        '<p class="summary-line">REQ를 선택하면 상세 패널이 열립니다.</p>'
        f'<div class="filter-row"><label for="owner-filter">담당자</label>'
        f'<select id="owner-filter">{options}</select></div>'
        + _req_table(items, table_id="requirements-table",
                     owner_attr=True)
        + '<div class="empty-state" id="requirements-filter-empty" '
          'hidden>선택한 담당자의 요구사항이 없습니다.</div></section>')
    # --- 진척율 ---
    milestone_rows = []
    for name, v in sorted(report["by_milestone"].items()):
        pct = v["done"] / v["total"] * 100 if v["total"] else 0.0
        days = v.get("days_left")
        days_text = "미정" if days is None else (
            f"{days}일" if days >= 0 else f"{-days}일 초과")
        milestone_rows.append(
            f"<tr><td>{_esc(name)}</td>"
            f'<td class="num">{v["done"]}/{v["total"]}</td>'
            f"<td>{_bar(pct)}</td>"
            f'<td class="num">{v.get("remaining_weight", 0)}</td>'
            f"<td>{_esc(v.get('due') or '미정')}</td>"
            f'<td class="num">{days_text}</td></tr>')
    owner_rows = "".join(
        f"<tr><td>{_esc(name)}</td>"
        f'<td class="num">{v["total"]}</td><td class="num">{v["done"]}</td>'
        f'<td class="num">{(v["done"] / v["total"] * 100 if v["total"] else 0):.1f}%</td></tr>'
        for name, v in sorted(report["by_owner"].items()))
    blocked_rows = []
    for i in report["blocked"]:
        since = i.get("blocked_since")
        duration = (f"{i['blocked_days']}일째" if i.get("blocked_days")
                    is not None else "시작일 미기록")
        blocked_rows.append(
            f'<tr data-req-id="{_esc(i["id"])}">'
            f"<td>{_req_button(i['id'])}</td><td>{_title_cell(i)}</td>"
            f"<td>{_esc(i.get('owner') or '미정')}</td>"
            f"<td>{_esc(since or '미기록')}</td>"
            f'<td class="num">{duration}</td>'
            f"<td>{_links_html(i)}</td></tr>")
    progress_panel = (
        '<section class="panel"><h2>완료율</h2>'
        f'<p class="summary-line">건수 기준 <strong>{rate:.1f}%</strong>'
        f' (완료 {comp["done"]}/전체 {report["total"]}건)'
        f' · 우선순위 가중 <strong>{wrate:.1f}%</strong>'
        f' ({comp["weighted_done"]}/{comp["weighted_total"]})</p>'
        f'{_bar(rate)}</section>'
        '<section class="panel"><h2>상태별 건수</h2>'
        '<div class="table-wrap"><table><thead><tr><th>상태</th>'
        f'<th class="num">건수</th></tr></thead><tbody>{status_rows}'
        "</tbody></table></div></section>"
        '<section class="panel"><h2>마일스톤</h2>'
        + (f'<div class="table-wrap"><table><thead><tr><th>마일스톤</th>'
           f'<th class="num">완료</th><th>진행</th>'
           f'<th class="num">남은 가중치</th><th>마감</th>'
           f'<th class="num">잔여</th></tr></thead>'
           f"<tbody>{''.join(milestone_rows)}</tbody></table></div>"
           if milestone_rows else _empty("마일스톤이 없습니다."))
        + '</section><section class="panel"><h2>차단 현황</h2>'
        + (f'<div class="table-wrap"><table><thead><tr><th>ID</th><th>제목</th>'
           f"<th>담당</th><th>차단 시작</th>"
           f'<th class="num">차단 기간</th><th>링크</th></tr></thead>'
           f"<tbody>{''.join(blocked_rows)}</tbody></table></div>"
           if blocked_rows else _empty("차단된 요구사항이 없습니다."))
        + '</section><section class="panel"><h2>담당자별 진척율</h2>'
        + (f'<div class="table-wrap"><table><thead><tr><th>담당자</th>'
           f'<th class="num">전체</th><th class="num">완료</th>'
           f'<th class="num">완료율</th></tr></thead>'
           f"<tbody>{owner_rows}</tbody></table></div>"
           if owner_rows else _empty("담당자 정보가 없습니다."))
        + f'<p class="summary-line">담당 미정 {len(report["owner_missing"])}건'
          f' · 기한 미정 {len(report["due_missing"])}건</p></section>')

    # --- 검증 ---
    tdd_mode = quality.get("tdd_mode") or "off"
    last_verify = quality.get("last_verify") or {}
    if last_verify.get("available"):
        verify_freshness = (
            f"마지막 verify 실행 {_esc(last_verify.get('finished_at'))}"
            f" · 결과 {_esc(last_verify.get('result') or '알 수 없음')}"
            + (f" · 커밋 {_esc(str(last_verify['commit'])[:12])}"
               if last_verify.get("commit") else "")
            + (f' · <span class="reason reason-warn">오래됨'
               f" ({last_verify.get('stale_days', LAST_VERIFY_STALE_DAYS)}일 "
               "초과 — 다시 실행하세요)</span>"
               if last_verify.get("stale") else ""))
    else:
        verify_freshness = (
            '마지막 verify 실행 <span class="reason reason-warn">'
            "기록 없음</span> (.harness/last-verify.json 없음 — "
            "./verify.sh를 실행하면 기록됩니다)")
    q_rows = []
    for q in quality.get("items") or []:
        evidence_cell = (
            '<span class="reason reason-warn">증거 없음</span>'
            if q.get("done_evidence_missing") else
            '<span class="na">—</span>' if q["status"] != "done" else
            '<span class="yes">있음</span>')
        q_rows.append(
            f'<tr data-req-id="{_esc(q["id"])}">'
            f"<td>{_req_button(q['id'])}</td><td>{_title_cell(q)}</td>"
            f"<td>{_badge(q['status'])}</td>"
            f"<td>{_yes_no(q['acceptance'])}</td>"
            f"<td>{_yes_no(q['tests_linked'])}</td>"
            f"<td>{_yes_no(q['verify_linked'])}</td>"
            f"<td>{evidence_cell}</td>"
            f"<td>{_yes_no(q['tdd_evidence'], na=(tdd_mode == 'off'))}</td></tr>")
    verification_panel = (
        '<section class="panel"><h2>verify 결과</h2>'
        f'<p class="summary-line">{verify_freshness}</p>'
        f'<p class="summary-line">TDD 모드 <strong>{_esc(tdd_mode)}</strong>'
        f' · 수용 기준 없음 {quality.get("acceptance_missing", 0)}건'
        f' · 테스트 미연결 {quality.get("tests_unlinked", 0)}건'
        f' · done 증거 없음 {quality.get("done_evidence_missing", 0)}건'
        + (f' · TDD 증거 없음 {quality.get("tdd_evidence_missing", 0)}건'
           if tdd_mode != "off" else "")
        + "</p>"
        + (f'<div class="table-wrap"><table><thead><tr><th>ID</th><th>제목</th>'
           f"<th>상태</th><th>수용 기준</th><th>테스트 연결</th>"
           f"<th>verify 연결</th><th>완료 증거</th><th>TDD 증거</th>"
           f"</tr></thead>"
           f"<tbody>{''.join(q_rows)}</tbody></table></div>"
           if q_rows else _empty("검증할 요구사항이 없습니다."))
        + '<p class="summary-line">수용 기준은 spec-seed acceptance, '
          "테스트·verify 연결은 traceability.yaml과 REQ의 tests/verify 필드, "
          "완료 증거는 done REQ의 links.pr·verify 기록, "
          "TDD 증거는 REQ의 tdd_evidence 기록 기준입니다. "
          "마지막 verify 실행은 verify.sh가 남긴 "
          ".harness/last-verify.json 기준이라, 기록이 없거나 오래됐으면 "
          "통과 기록을 최신으로 보지 마세요.</p></section>"
        + _verification_records(report))

    # --- 변경이력 ---
    if not changes or not changes.get("available"):
        message = (changes or {}).get(
            "message", "변경 이력을 계산할 수 없습니다.")
        changes_panel = ('<section class="panel"><h2>최근 변경</h2>'
                         + _empty(message) + "</section>")
    else:
        def change_list(title, entries, render_entry):
            if not entries:
                return ""
            lis = "".join(f"<li>{render_entry(e)}</li>" for e in entries)
            return f"<h2>{title}</h2><ul class=\"plain\">{lis}</ul>"

        def field_detail(entry):
            detail = ", ".join(
                f"{f}: {_esc(v['from'])} → {_esc(v['to'])}"
                for f, v in entry["fields"].items())
            return f"{_req_button(entry['id'])} ({detail})"

        body_lists = (
            change_list("추가", changes["added"],
                        lambda e: f"{_req_button(e['id'])} "
                                  f"{_esc(e.get('title') or '')}")
            + change_list("삭제", changes["removed"],
                          lambda e: f"{_req_button(e['id'])} "
                                    f"{_esc(e.get('title') or '')}")
            + change_list("변경", changes["changed"], field_detail))
        changes_panel = (
            '<section class="panel"><h2>최근 변경</h2>'
            f'<p class="summary-line">추가 {len(changes["added"])}건'
            f' · 삭제 {len(changes["removed"])}건'
            f' · 변경 {len(changes["changed"])}건'
            f' · 비교 기준 {_esc(changes["basis"])}</p>'
            + (body_lists or _empty("최근 변경이 없습니다."))
            + "</section>")

    warnings_html = ""
    if report.get("warnings"):
        lis = "".join(f"<li>{_esc(w)}</li>" for w in report["warnings"])
        warnings_html = ('<section class="panel"><h2>경고</h2>'
                         f'<ul class="plain">{lis}</ul></section>')

    # 기록이 없는 탭은 버튼·패널을 만들지 않는다. 탭 JS는 존재하는
    # 탭만 순회하고, 숨긴 탭을 가리키는 해시는 무시된다.
    visible = _dashboard_tab_visibility(report)
    tabs = [("overview", "개요", overview),
            ("requirements", "요구사항", requirements_panel),
            ("progress", "진척율", progress_panel)]
    if visible["verification"]:
        tabs.append(("verification", "검증", verification_panel))
    if visible["changes"]:
        tabs.append(("changes", "변경이력", changes_panel))
    if visible["agents"]:
        tabs.append(("agents", "에이전트",
                     _agents_panel(report, live=live)))
    if visible["graph"]:
        tabs.append(("graph", "그래프", _graph_panel(report)))
    # 서버 모드에서 에이전트 탭이 숨겨져도 개요의 에이전트 상태
    # 요약 polling은 유지한다 (기록이 생기면 새로고침 시 탭 표시).
    live_anchor = ('<div id="execution-root" data-live="1" hidden></div>'
                   if live and not visible["agents"] else "")
    if live and visible["agents"]:
        mode_text = ("로컬 서버 접속 중 — 에이전트 탭과 개요 요약은 "
                     "실시간 갱신, 다른 탭은 새로고침 시 최신화됩니다. "
                     "기록 없는 탭은 숨겨집니다. 종료는 Ctrl+C.")
    elif live:
        mode_text = ("로컬 서버 접속 중 — 개요의 에이전트 상태 요약은 "
                     "실시간 갱신되며, 실행 기록이 생기면 새로고침 시 "
                     "에이전트 탭이 표시됩니다. 기록 없는 탭은 "
                     "숨겨집니다. 종료는 Ctrl+C.")
    else:
        mode_text = ("정적 파일 스냅샷 — 생성 시점 기준이며 실시간이 "
                     "아닙니다. 기록 없는 탭은 숨겨지며, 원장을 고친 "
                     "뒤 다시 생성하세요.")
    tab_buttons = "".join(
        f'<button class="tab" role="tab" id="tab-{key}" '
        f'aria-controls="panel-{key}" '
        f'aria-selected="{"true" if key == "overview" else "false"}" '
        f'tabindex="{"0" if key == "overview" else "-1"}">'
        f'{_TAB_ICONS[key]}{label}</button>'
        for key, label, _ in tabs)
    panels = "".join(
        f'<div id="panel-{key}" role="tabpanel" aria-labelledby="tab-{key}"'
        f'{" hidden" if key != "overview" else ""}>{content}</div>'
        for key, _, content in tabs)

    return f"""<!DOCTYPE html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{_esc(project)} PM 대시보드</title>
<style>{_DASHBOARD_CSS}</style>
<noscript><style>.skeleton{{display:none}}[hidden]{{display:block}}.req-detail{{display:none!important}}</style></noscript>
</head>
<body>
<main>
<h1>{_esc(project)} PM 대시보드</h1>
<p class="meta">생성 시각 {_esc(report.get('generated_at') or '')} ·
기준일 {_esc(report['today'])} · pm.mode={_esc(report['pm_mode'])} ·
{mode_text}</p>
<div class="skeleton" id="skeleton" aria-hidden="true">
<div class="skeleton-bar short"></div><div class="skeleton-bar"></div>
<div class="skeleton-bar mid"></div></div>
<div class="kpis">{kpis}</div>
<div class="tabs" role="tablist" aria-label="대시보드 보기">{tab_buttons}</div>
{panels}
{live_anchor}
{_req_detail_panel(report)}
{warnings_html}
</main>
<script>{_DASHBOARD_JS}</script>
</body>
</html>
"""


def _check_write_path(root, dest, label="쓰기 경로"):
    """실경로 기준 프로젝트 포함 검사. 문제면 한국어 오류, 아니면 None.

    프로젝트 밖을 가리키는 symlink는 거부하고 내부 symlink는 허용한다.
    """
    joined = dest if os.path.isabs(dest) else os.path.join(root, dest)
    joined = os.path.normpath(joined)
    ancestor = joined
    while not os.path.lexists(ancestor):
        parent = os.path.dirname(ancestor)
        if parent == ancestor:
            break
        ancestor = parent
    real_root = os.path.realpath(root)
    suffix = os.path.relpath(joined, ancestor)
    real_dest = os.path.realpath(ancestor) if suffix == "." else \
        os.path.normpath(os.path.join(os.path.realpath(ancestor), suffix))
    if real_dest != real_root and not real_dest.startswith(real_root + os.sep):
        return (f"오류: {label}가 프로젝트 밖을 가리킵니다: {dest!r} "
                f"(실경로 {real_dest}) — 심볼릭 링크를 제거하거나 프로젝트 "
                "안 경로로 지정하세요.")
    return None


def _resolve_write_dest(root, dest, label):
    """출력 경로 검사: 상대/절대 모두 실경로가 프로젝트 안이어야 한다."""
    problem = _check_write_path(root, dest, label)
    if problem:
        return None, problem
    joined = dest if os.path.isabs(dest) else os.path.join(root, dest)
    return os.path.normpath(joined), None


DASHBOARD_SERVICE = "harness-interview-dashboard"
DASHBOARD_DEFAULT_PORT = 8765
DASHBOARD_PORT_SCAN = 20


def _dashboard_project_id(root):
    """서버 신원 확인용 프로젝트 식별자 (경로 자체는 노출하지 않는다)."""
    return hashlib.sha256(
        os.path.realpath(root).encode("utf-8")).hexdigest()[:16]


def _dashboard_state_path(root):
    return os.path.join(root, ".harness", "dashboard-server.json")


def _dashboard_log_path(root):
    return os.path.join(root, ".harness", "dashboard-server.log")


def _dashboard_health(port, timeout=0.7):
    """127.0.0.1:port의 대시보드 신원. 아니면 None."""
    try:
        with urllib.request.urlopen(
                f"http://127.0.0.1:{port}/api/health",
                timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except Exception:
        return None
    if not isinstance(data, dict) \
            or data.get("service") != DASHBOARD_SERVICE:
        return None
    return data


def _read_dashboard_state(root):
    path = _dashboard_state_path(root)
    if os.path.islink(path) or not os.path.isfile(path):
        return None
    try:
        if os.path.getsize(path) > 64 * 1024:
            return None
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except Exception:
        return None
    return data if isinstance(data, dict) else None


def _write_dashboard_state(root, port):
    """서버 상태 기록. 프로젝트 밖 symlink면 쓰지 않는다."""
    if _check_write_path(root, ".harness/dashboard-server.json",
                         "대시보드 서버 상태 경로"):
        return
    path = _dashboard_state_path(root)
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = path + f".tmp{os.getpid()}"
        with open(tmp, "w", encoding="utf-8", newline="\n") as f:
            json.dump({
                "service": DASHBOARD_SERVICE,
                "project_id": _dashboard_project_id(root),
                "pid": os.getpid(),
                "port": port,
                "url": f"http://127.0.0.1:{port}/",
                "started_at": datetime.datetime.now().astimezone()
                .isoformat(timespec="seconds"),
            }, f, ensure_ascii=False, indent=2, sort_keys=True)
            f.write("\n")
        os.replace(tmp, path)
    except OSError:
        pass


def _clear_dashboard_state(root):
    state = _read_dashboard_state(root)
    if state and state.get("pid") == os.getpid():
        try:
            os.remove(_dashboard_state_path(root))
        except OSError:
            pass


def _running_dashboard(root):
    """신원이 확인된 실행 중 서버 상태. 없으면 None (추정 안 함)."""
    state = _read_dashboard_state(root)
    if not state or state.get("project_id") != _dashboard_project_id(root):
        return None
    port = state.get("port")
    if not isinstance(port, int) or not 1 <= port <= 65535:
        return None
    health = _dashboard_health(port)
    if not health or health.get("project_id") != state["project_id"] \
            or health.get("pid") != state.get("pid") \
            or health.get("port") != port:
        return None
    return state


def ensure_dashboard_server(root, port):
    """세션 시작용: 서버가 없으면 띄우고 주소만 출력한다.

    브라우저는 열지 않는다. 어떤 실패도 세션 시작을 막지 않도록
    항상 0을 반환한다.
    """
    if PM_CONFIG.get("dashboard_server", "auto") == "off":
        print("대시보드 서버 자동 실행이 꺼져 있습니다 "
              "(pm.dashboard_server=off). 수동 실행: "
              "python3 scripts/pm_report.py --serve")
        return 0
    running = _running_dashboard(root)
    if running:
        print(f"대시보드 서버: {running['url']} "
              "(이미 실행 중이라 중복 실행하지 않았습니다. "
              "브라우저는 자동으로 열지 않습니다)")
        return 0
    if _check_write_path(root, ".harness/dashboard-server.log",
                         "대시보드 서버 로그 경로"):
        print("대시보드 서버를 자동 실행하지 못했습니다: "
              ".harness가 프로젝트 밖을 가리킵니다. "
              "수동 실행: python3 scripts/pm_report.py --serve")
        return 0
    log_path = _dashboard_log_path(root)
    try:
        os.makedirs(os.path.dirname(log_path), exist_ok=True)
        log = open(log_path, "a", encoding="utf-8", newline="\n")
    except OSError as e:
        print(f"대시보드 서버를 자동 실행하지 못했습니다: {e} — "
              "수동 실행: python3 scripts/pm_report.py --serve")
        return 0
    cmd = [sys.executable, os.path.abspath(__file__),
           "--project-dir", root, "--serve", "--port", str(port),
           "--server-auto-child"]
    kwargs = {"cwd": root, "stdin": subprocess.DEVNULL,
              "stdout": log, "stderr": log, "close_fds": True}
    if os.name == "nt":
        kwargs["creationflags"] = (getattr(subprocess,
                                           "CREATE_NEW_PROCESS_GROUP", 0)
                                   | getattr(subprocess,
                                             "DETACHED_PROCESS", 0))
    else:
        kwargs["start_new_session"] = True
    try:
        child = subprocess.Popen(cmd, **kwargs)
    except OSError as e:
        log.close()
        print(f"대시보드 서버를 자동 실행하지 못했습니다: {e} — "
              "수동 실행: python3 scripts/pm_report.py --serve")
        return 0
    log.close()
    deadline = time.time() + 5
    while time.time() < deadline:
        running = _running_dashboard(root)
        if running:
            print(f"대시보드 서버: {running['url']} "
                  "(127.0.0.1 전용, 브라우저는 자동으로 열지 않습니다. "
                  "종료: python3 scripts/pm_report.py --stop-server)")
            return 0
        if child.poll() is not None:
            break
        time.sleep(0.1)
    # 자식이 같은 프로젝트 서버를 발견하고 종료한 경우 한 번 더 확인
    running = _running_dashboard(root)
    if running:
        print(f"대시보드 서버: {running['url']} "
              "(이미 실행 중이라 중복 실행하지 않았습니다. "
              "브라우저는 자동으로 열지 않습니다)")
        return 0
    print("대시보드 서버 자동 실행을 확인하지 못했습니다. "
          ".harness/dashboard-server.log를 확인하거나 수동 실행하세요: "
          "python3 scripts/pm_report.py --serve")
    return 0


def dashboard_server_status(root):
    running = _running_dashboard(root)
    if running:
        print(f"대시보드 서버 실행 중: {running['url']} "
              f"(pid {running['pid']})")
    else:
        print("대시보드 서버가 실행 중이 아닙니다.")
    return 0


def stop_dashboard_server(root):
    """신원이 확인된 이 프로젝트 서버만 종료한다."""
    running = _running_dashboard(root)
    if not running:
        print("대시보드 서버가 실행 중이 아닙니다 "
              "(신원이 확인된 서버가 없어 종료하지 않았습니다).")
        return 0
    try:
        os.kill(int(running["pid"]), signal.SIGTERM)
    except OSError as e:
        print(f"대시보드 서버를 종료하지 못했습니다: {e}")
        return 0
    deadline = time.time() + 3
    while time.time() < deadline:
        if _dashboard_health(running["port"], timeout=0.3) is None:
            break
        time.sleep(0.1)
    # 상태 파일은 서버가 스스로 지우지만, 남아 있으면 pid 대조 후 정리
    state = _read_dashboard_state(root)
    if state and state.get("pid") == running["pid"]:
        try:
            os.remove(_dashboard_state_path(root))
        except OSError:
            pass
    print(f"대시보드 서버를 종료했습니다: {running['url']} "
          f"(pid {running['pid']})")
    return 0


def serve_dashboard(root, port, build_current_report, auto_child=False):
    """같은 대시보드를 로컬 서버 하나로 127.0.0.1에만 띄운다.

    별도 대시보드가 아니다. GET /는 같은 탭 대시보드를 다시
    렌더링하고, 에이전트 탭과 개요 요약은
    /api/execution-events를 polling한다.
    그 외 경로는 전부 404다 (디렉터리 목록·파일 서빙 없음).
    /api/health는 중복 실행 방지용 신원(프로젝트 식별자·pid·포트)만
    돌려준다. 브라우저를 자동으로 열지 않는다. auto_child면 포트
    충돌 시 신원을 확인해 같은 프로젝트면 중복 실행하지 않고,
    다른 프로젝트/프로그램이면 다음 포트로 넘어간다.
    """
    project_id = _dashboard_project_id(root)
    class Handler(http.server.BaseHTTPRequestHandler):
        server_version = "pm-report"
        sys_version = ""

        def log_message(self, fmt, *fmt_args):
            pass

        def _send(self, code, body, content_type):
            data = body.encode("utf-8") if isinstance(body, str) else body
            self.send_response(code)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'none'; style-src 'unsafe-inline'; "
                "script-src 'unsafe-inline'; connect-src 'self'; "
                "img-src data:; base-uri 'none'; form-action 'none'")
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(data)

        def do_GET(self):
            path = urllib.parse.urlsplit(self.path).path
            if path in ("/", "/index.html"):
                report, _err = build_current_report()
                if report is None:
                    self._send(500, "보고를 만들 수 없습니다.",
                               "text/plain; charset=utf-8")
                    return
                self._send(200, render_html(report, live=True),
                           "text/html; charset=utf-8")
            elif path == "/api/health":
                self._send(200, json.dumps({
                    "service": DASHBOARD_SERVICE,
                    "project_id": project_id,
                    "pid": os.getpid(),
                    "port": self.server.server_address[1],
                }, ensure_ascii=False),
                    "application/json; charset=utf-8")
            elif path == "/api/execution-events":
                payload = load_execution_events(root)
                self._send(200, json.dumps(payload,
                                           ensure_ascii=False),
                           "application/json; charset=utf-8")
            else:
                self._send(404, "없음", "text/plain; charset=utf-8")

        do_HEAD = do_GET

        def _reject(self):
            self._send(405, "허용되지 않음",
                       "text/plain; charset=utf-8")

        do_POST = _reject
        do_PUT = _reject
        do_DELETE = _reject
        do_PATCH = _reject

    # 빈 포트는 probing이 아니라 실제 bind 시도로 정한다 (Windows에서
    # 닫힌 포트 거부가 느려 probing이 오판할 수 있다).
    candidates = [port]
    if auto_child and port:
        candidates = list(range(port, min(port + DASHBOARD_PORT_SCAN,
                                          65536)))
    server = None
    last_error = None
    for candidate in candidates:
        try:
            server = http.server.ThreadingHTTPServer(
                ("127.0.0.1", candidate), Handler)
            break
        except OSError as e:
            last_error = e
            health = _dashboard_health(candidate)
            if health and health.get("project_id") == project_id:
                print(f"대시보드 서버: http://127.0.0.1:{candidate}/ "
                      "(이미 실행 중이라 중복 실행하지 않았습니다. "
                      "브라우저는 자동으로 열지 않습니다)", flush=True)
                return 0
            if not auto_child:
                break
    if server is None:
        print(f"오류: 로컬 서버를 띄울 수 없습니다 (127.0.0.1:{port}): "
              f"{(last_error.strerror or last_error) if last_error else ''} "
              "— 다른 포트를 --port로 지정하세요.", file=sys.stderr)
        return 2
    actual_port = server.server_address[1]
    _write_dashboard_state(root, actual_port)
    print(f"대시보드 서버: http://127.0.0.1:{actual_port}/ "
          "(같은 대시보드, 브라우저는 자동으로 열지 않습니다. "
          + ("종료: python3 scripts/pm_report.py --stop-server)"
             if auto_child else "종료: 이 터미널에서 Ctrl+C)"),
          flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n서버를 종료했습니다.")
    finally:
        server.server_close()
        _clear_dashboard_state(root)
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(
        description=f"요구사항 PM 진행현황 보고 (pm.mode={PM_MODE}, harness-interview 생성). "
                    "정적 파일(--html)은 스냅샷, --serve는 같은 대시보드를 "
                    "127.0.0.1 로컬 서버로 띄웁니다. "
                    "pm.dashboard_server=auto면 세션 시작 훅이 "
                    "--ensure-server로 자동 실행합니다 (브라우저 자동 열기 없음).")
    ap.add_argument("--project-dir", default=".", help="프로젝트 루트 (기본: 현재 폴더)")
    ap.add_argument("--today", help="기준일 YYYY-MM-DD (기본: 오늘). 테스트·재현용")
    ap.add_argument("--json", action="store_true", help="마크다운 대신 JSON 출력")
    ap.add_argument("--changes", action="store_true",
                    help=".harness/spec-snapshot.yaml 대비 요구사항 추가/삭제/변경 표시")
    ap.add_argument("--output", metavar="PATH",
                    help="보고를 stdout 대신 이 파일에 저장 (프로젝트 기준 상대경로 가능)")
    ap.add_argument("--write", action="store_true",
                    help="보고를 seed pm.report_path에 저장")
    ap.add_argument("--html", nargs="?", const="docs/pm-dashboard.html",
                    default=None, metavar="PATH",
                    help="단일 파일 HTML 대시보드 저장 (기본: docs/pm-dashboard.html). "
                         "실경로가 프로젝트 안이어야 하며(밖 symlink 거부), --write와 동시 사용 가능")
    ap.add_argument("--serve", action="store_true",
                    help="같은 대시보드를 로컬 서버 하나로 "
                         "127.0.0.1에만 띄운다. 주소만 출력하고 브라우저를 "
                         "자동으로 열지 않는다. 종료는 Ctrl+C")
    ap.add_argument("--ensure-server", action="store_true",
                    help="세션 시작 훅용: 로컬 서버가 없으면 자동 실행하고 "
                         "주소만 출력한다. 이미 떠 있으면 중복 실행하지 "
                         "않고, 브라우저는 열지 않는다. "
                         "pm.dashboard_server=off면 실행하지 않는다")
    ap.add_argument("--server-status", action="store_true",
                    help="대시보드 로컬 서버 실행 상태와 주소·pid 표시")
    ap.add_argument("--stop-server", action="store_true",
                    help="신원이 확인된 이 프로젝트 대시보드 서버만 종료")
    ap.add_argument("--server-auto-child", action="store_true",
                    help=argparse.SUPPRESS)
    ap.add_argument("--port", type=int, default=DASHBOARD_DEFAULT_PORT,
                    help="--serve/--ensure-server 포트 (기본: 8765, "
                         "--serve에서 0이면 빈 포트 자동)")
    ap.add_argument("--spec-seed", help="spec-seed 경로 (기본: <project>/spec-seed.yaml)")
    ap.add_argument("--tasks", help="작업 원장 경로 (기본: <project>/tasks.yaml)")
    args = ap.parse_args(argv)
    server_modes = [args.serve, args.ensure_server,
                    args.server_status, args.stop_server]
    if sum(bool(m) for m in server_modes) > 1 or (
            any(server_modes) and (args.html or args.write or args.output
                                   or args.json)):
        print("오류: --serve/--ensure-server/--server-status/"
              "--stop-server는 서로, 그리고 --html/--write/--output/"
              "--json과 함께 쓸 수 없습니다.", file=sys.stderr)
        return 2
    if args.port != DASHBOARD_DEFAULT_PORT and not (
            args.serve or args.ensure_server):
        print("오류: --port는 --serve/--ensure-server와 함께만 "
              "쓸 수 있습니다.", file=sys.stderr)
        return 2
    if not 0 <= args.port <= 65535:
        print(f"오류: --port 범위 오류: {args.port} (0-65535)",
              file=sys.stderr)
        return 2

    if PM_MODE not in ("basic", "full"):
        print("오류: PM이 꺼져 있습니다 (pm.mode=none). seed에서 basic/full을 정하고 "
              "재렌더하세요.", file=sys.stderr)
        return 2
    root = os.path.abspath(args.project_dir)
    if args.ensure_server:
        return ensure_dashboard_server(root, args.port)
    if args.server_status:
        return dashboard_server_status(root)
    if args.stop_server:
        return stop_dashboard_server(root)
    if args.today:
        today = parse_date(args.today)
        if today is None:
            print(f"오류: --today 형식 오류: {args.today!r} (YYYY-MM-DD)", file=sys.stderr)
            return 2
    else:
        today = datetime.date.today()
    warn_days = PM_CONFIG.get("overdue_warn_days", 3)
    if isinstance(warn_days, bool) or not isinstance(warn_days, int) or warn_days < 0:
        warn_days = 3

    def build_current_report():
        """현재 파일 상태로 보고를 다시 만든다 (서버 새로고침용)."""
        spec_path = args.spec_seed or os.path.join(root, "spec-seed.yaml")
        tasks_path = args.tasks or os.path.join(root, "tasks.yaml")
        trace_path = os.path.join(root, "traceability.yaml")
        spec, spec_err = load_yaml_file(spec_path)
        tasks_data, tasks_err = load_yaml_file(tasks_path)
        trace, trace_err = load_yaml_file(trace_path)
        warnings = [e for e in (spec_err, tasks_err, trace_err) if e]
        spec_reqs = req_items(spec, "requirements", warnings)
        tasks = req_items(tasks_data, "tasks", warnings)
        if not spec_reqs and not tasks and not (args.html or args.serve):
            return None, ("오류: 읽을 요구사항이 없습니다. "
                          "spec-seed.yaml의 requirements 또는 "
                          "tasks.yaml의 tasks가 필요합니다.")
        sources = []
        if tasks:
            sources.append(os.path.basename(tasks_path))
        if spec_reqs:
            sources.append(os.path.basename(spec_path))
        if isinstance(trace, dict):
            sources.append("traceability.yaml")
        items = merge_items(spec_reqs, tasks)
        # TDD 모드는 harness-seed verification.tdd에서 읽는다 (검증 탭 표시용).
        # 없으면 off로 보고 증거 열을 해당 없음으로 둔다 (구버전 호환).
        seed_data, _ = load_yaml_file(os.path.join(root, "harness-seed.yaml"))
        tdd_mode = "off"
        if isinstance(seed_data, dict) and isinstance(
                seed_data.get("verification"), dict):
            value = seed_data["verification"].get("tdd")
            if value is False:
                value = "off"
            if value in ("off", "recommended", "required"):
                tdd_mode = value
        report = build_report(items, today, warn_days,
                              req_items(trace, "requirements", warnings), warnings,
                              tdd_mode=tdd_mode,
                              last_verify=load_last_verify(root, today),
                              execution=load_execution_events(root),
                              stage=load_stage(root))
        project = None
        if isinstance(spec, dict) and spec.get("project"):
            project = spec["project"].get("name") \
                if isinstance(spec["project"], dict) else spec["project"]
        if not project and isinstance(seed_data, dict) and isinstance(
                seed_data.get("project"), dict):
            project = seed_data["project"].get("name")
        report.update({
            "project": str(project) if project else os.path.basename(root),
            "generated_at": datetime.datetime.now().astimezone()
                            .isoformat(timespec="seconds"),
            "items": [brief(i, today) for i in items],
            "today": today.isoformat(),
            "pm_mode": PM_MODE,
            "overdue_warn_days": warn_days,
            "sources": sources,
            "warnings": warnings,
            "changes": compute_changes(root, spec_reqs)
                       if (args.changes or args.html or args.serve) else None,
        })
        return report, None

    report, report_err = build_current_report()
    if report is None:
        print(report_err, file=sys.stderr)
        return 2
    if args.serve:
        return serve_dashboard(root, args.port,
                               build_current_report,
                               auto_child=args.server_auto_child)

    def save(dest_path, content, label):
        try:
            os.makedirs(os.path.dirname(dest_path) or ".", exist_ok=True)
            with open(dest_path, "w", encoding="utf-8", newline="\n") as f:
                f.write(content)
        except OSError as e:
            print(f"오류: {label}를 저장할 수 없습니다: {dest_path} "
                  f"({e.strerror or e})", file=sys.stderr)
            return False
        # --json이면 stdout은 JSON 전용으로 두고 저장 안내는 stderr로 보낸다
        print(f"{label} 저장: {dest_path}",
              file=sys.stderr if args.json else sys.stdout)
        return True

    if args.html:
        html_path, html_err = _resolve_write_dest(root, args.html, "--html 경로")
        if html_err:
            print(html_err, file=sys.stderr)
            return 2
        if not save(html_path, render_html(report), "대시보드"):
            return 2
    text = json.dumps(report, ensure_ascii=False, indent=2) + "\n" \
        if args.json else render_markdown(report)
    dest = args.output
    if args.write and not dest:
        dest = PM_CONFIG.get("report_path") or "docs/pm-report.md"
    if dest:
        dest_path, dest_err = _resolve_write_dest(
            root, dest, "--write/--output 경로")
        if dest_err:
            print(dest_err, file=sys.stderr)
            return 2
        return 0 if save(dest_path, text, "보고") else 2
    if args.html and not args.json:
        return 0  # --html 단독 실행이면 마크다운을 stdout에 쏟아내지 않는다
    print(text, end="")
    return 0


if __name__ == "__main__":
    sys.exit(main())
