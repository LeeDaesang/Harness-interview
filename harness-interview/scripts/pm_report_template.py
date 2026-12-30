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
  .harness/interview-state.yaml  현재 진행 단계(stage 기록만, 없으면 단계 기록 없음)

모든 쓰기 경로(--write/--output/--html)는 실경로 기준 프로젝트 안이어야
하며, 밖을 가리키는 symlink면 거부한다.
파일 기반 보고다. 대시보드는 두 가지로 본다. 정적 파일
(--html, 기본 docs/pm-dashboard.html)은 생성 시점 스냅샷이며
실시간이 아니다. 서버 접속(--serve)은 별도 대시보드가 아니라
같은 대시보드(개요/요구사항/데이터베이스/검증/변경이력/에이전트 탭)를 로컬 서버 프로세스 하나로 127.0.0.1에만 띄운다. 주소만
출력하고 브라우저를 자동으로 열지 않으며, 에이전트 탭과
개요의 에이전트 상태 요약이 /api/execution-events를 polling해
갱신된다. 기록이 없는 탭(데이터베이스/변경이력/에이전트)은
버튼·패널을 만들지 않으며, 개요에 숨겨진 탭 힌트 한 줄로 알리고
기록이 생긴 뒤 다시 생성하면(서버 모드는 새로고침하면) 다시
나타난다. 개요/요구사항은 항상 표시하고, 검증 탭은 관계 그래프
때문에 요구사항이 있으면 검증 기록이 없어도 표시한다. 진척율은 개요에, 관계 그래프는 검증 탭에 통합했다.
pm.dashboard_server=auto(기본)면 SessionStart 훅이
--ensure-server로 서버를 자동 실행해 주소를 출력하고, 이미 떠
있으면 중복 실행하지 않는다 (off면 자동 실행 없음, 수동 --serve는
가능). 단 재렌더 후 옛 서버(버전·스크립트 지문 불일치)가 떠 있으면
--ensure-server가 새 서버로 교체한다. --server-status/--stop-server로
확인·종료한다. 수동 --serve 종료는 서버를 띄운 터미널에서 Ctrl+C이며,
어느 모드든 요청 없이 30분 지나면 서버가 스스로 종료한다
(탭이 열려 있으면 polling 요청이 있어 유휴로 치지 않는다).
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
import threading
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
    # covers(SRS가 덮는 RFP)와 구 source_requirements 합집합.
    out = []
    for field in ("source_requirements", "covers"):
        raw = item.get(field)
        if isinstance(raw, str):
            values = [raw] if raw.strip() else []
        elif isinstance(raw, (list, tuple)):
            values = [str(v) for v in raw
                      if isinstance(v, str) and v.strip()]
        else:
            values = []
        for value in values:
            if value not in out:
                out.append(value)
    return out


def module_texts(item):
    out = []
    for field in ("modules", "module"):
        raw = item.get(field)
        values = [raw] if isinstance(raw, str) and raw.strip() else \
            [str(v) for v in raw if isinstance(v, str) and v.strip()] \
            if isinstance(raw, (list, tuple)) else []
        for value in values:
            if value not in out:
                out.append(value)
    return out


def _interface_refs(item):
    """이 SRS의 BDD 시나리오가 검증하는 계약 ID 목록."""
    out = []
    raw = item.get("acceptance")
    if isinstance(raw, dict):
        raw = [raw]
    for ac in raw if isinstance(raw, (list, tuple)) else []:
        if not isinstance(ac, dict):
            continue
        refs = ac.get("interfaces") or ac.get("interface") or []
        if isinstance(refs, str):
            refs = [refs]
        for ref in refs if isinstance(refs, (list, tuple)) else []:
            if str(ref).strip() and str(ref).strip() not in out:
                out.append(str(ref).strip())
    return out


def normalize_interfaces(raw):
    """최상위 interfaces 정규화 (단독 파일이라 _spec_schema 사본)."""
    if isinstance(raw, dict):
        raw = [raw]
    out = []
    for item in raw if isinstance(raw, (list, tuple)) else []:
        if not isinstance(item, dict) or not item.get("id"):
            continue
        operations = []
        ops = item.get("operations") or item.get("operation") or []
        if isinstance(ops, dict):
            ops = [ops]
        for op in ops if isinstance(ops, (list, tuple)) else []:
            if not isinstance(op, dict):
                continue
            errors = op.get("errors") or op.get("error") or []
            if isinstance(errors, str):
                errors = [errors]
            operations.append({
                "name": str(op.get("name") or ""),
                "kind": str(op.get("kind") or op.get("type")
                            or "operation"),
                "request": str(op.get("request") or ""),
                "response": str(op.get("response") or ""),
                "errors": [str(e) for e in errors
                           if str(e).strip()]})
        def refs(*fields):
            values = []
            for field in fields:
                raw_value = item.get(field)
                if isinstance(raw_value, str) and raw_value.strip():
                    values.append(raw_value.strip())
                elif isinstance(raw_value, (list, tuple)):
                    values.extend(str(v).strip() for v in raw_value
                                  if str(v).strip())
            return list(dict.fromkeys(values))
        out.append({
            "id": str(item["id"]).strip(),
            "title": str(item.get("title") or item.get("name") or ""),
            "provider_module": str(
                item.get("provider_module") or item.get("provider")
                or ""),
            "consumer_modules": refs("consumer_modules",
                                     "consumer_module", "consumers"),
            "provider_srs": refs("provider_srs"),
            "consumer_srs": refs("consumer_srs"),
            "operations": operations})
    return out


def normalize_database_tables(raw):
    """최상위 database 정규화 (단독 파일이라 _spec_schema 사본)."""
    if isinstance(raw, (list, tuple)):
        raw = {"tables": list(raw)}
    if not isinstance(raw, dict):
        return []
    tables = raw.get("tables") or raw.get("table") or []
    if isinstance(tables, dict):
        tables = [tables]
    out = []
    for item in tables if isinstance(tables, (list, tuple)) else []:
        if not isinstance(item, dict) or not item.get("id"):
            continue
        def refs(*fields):
            values = []
            for field in fields:
                v = item.get(field)
                if isinstance(v, str) and v.strip():
                    values.append(v.strip())
                elif isinstance(v, (list, tuple)):
                    values.extend(str(x).strip() for x in v
                                  if str(x).strip())
            return list(dict.fromkeys(values))
        columns = []
        for col in item.get("columns") or []:
            if isinstance(col, dict):
                columns.append({
                    "name": str(col.get("name") or ""),
                    "type": str(col.get("type") or ""),
                    "primary_key": bool(col.get("primary_key")
                                        or col.get("pk")),
                    "nullable": col.get("nullable"),
                    "unique": bool(col.get("unique")),
                    "references": str(col.get("references") or "")})
        migrations = []
        for mig in item.get("migrations") or []:
            if isinstance(mig, dict):
                migrations.append({
                    "id": str(mig.get("id") or ""),
                    "path": str(mig.get("path") or "")})
        retention = item.get("retention") or ""
        if isinstance(retention, dict):
            retention = " ".join(
                str(retention.get(k) or "") for k in
                ("period", "duration", "action")).strip()
        out.append({
            "id": str(item["id"]).strip(),
            "name": str(item.get("name") or item.get("table") or ""),
            "title": str(item.get("title") or ""),
            "purpose": str(item.get("purpose")
                           or item.get("description") or ""),
            "owner_module": str(item.get("owner_module")
                                or item.get("owner") or ""),
            "modules": refs("modules", "module", "owner_module"),
            "srs": refs("srs", "requirements"),
            "columns": columns,
            "indexes": [str(i.get("name") or "")
                        for i in item.get("indexes") or []
                        if isinstance(i, dict)],
            "retention": str(retention),
            "code_paths": refs("code_paths"),
            "migrations": migrations})
    return out


def build_structure(items, interfaces, database_tables=None):
    """RFP-SRS-계약-BDD 구조: RFP 아래 SRS, 계약과 연결 시나리오."""
    by_id = {i["id"]: i for i in items}
    scenarios = {}
    for item in items:
        raw = item.get("acceptance")
        if isinstance(raw, dict):
            raw = [raw]
        for ac in raw if isinstance(raw, (list, tuple)) else []:
            if not isinstance(ac, dict) \
                    or ac.get("format") != "scenario":
                continue
            refs = ac.get("interfaces") or ac.get("interface") or []
            if isinstance(refs, str):
                refs = [refs]
            for ref in refs if isinstance(refs, (list, tuple)) else []:
                scenarios.setdefault(str(ref).strip(), []).append({
                    "id": str(ac.get("id") or "AC-?"),
                    "req_id": item["id"],
                    "scenario_type": ac.get("scenario_type"),
                    "given": str(ac.get("given") or ""),
                    "when": str(ac.get("when") or ""),
                    "then": str(ac.get("then") or "")})
    enriched = []
    for contract in interfaces:
        srs_ids = []
        candidates = list(contract["provider_srs"]) + list(
            contract["consumer_srs"])
        modules = {contract["provider_module"]} | set(
            contract["consumer_modules"])
        modules.discard("")
        for item in items:
            if requirement_kind(item) == "development" and \
                    modules & set(module_texts(item)):
                candidates.append(item["id"])
        candidates += [s["req_id"] for s in
                       scenarios.get(contract["id"], [])]
        for rid in candidates:
            if rid in by_id and rid not in srs_ids and \
                    requirement_kind(by_id[rid]) == "development":
                srs_ids.append(rid)
        enriched.append({**contract, "srs": sorted(srs_ids),
                         "bdd_scenarios": scenarios.get(
                             contract["id"], [])})
    rfp = []
    for item in items:
        if requirement_kind(item) != "planning":
            continue
        subs = [i for i in items
                if requirement_kind(i) == "development"
                and item["id"] in source_requirement_texts(i)]
        def weight(req):
            value = req.get("estimate")
            return float(value) if isinstance(value, (int, float)) \
                and not isinstance(value, bool) and value > 0 else 1.0
        total_weight = sum(weight(i) for i in subs)
        done_weight = sum(weight(i) for i in subs
                          if i.get("status") == "done")
        rfp.append({
            "id": item["id"], "title": item.get("title"),
            "subtasks": [i["id"] for i in subs],
            "done": sum(1 for i in subs if i.get("status") == "done"),
            "total": len(subs),
            "rate": round(done_weight / total_weight, 4)
            if total_weight else 0.0})
    enriched_tables = []
    for table in database_tables or []:
        srs_ids = list(table.get("srs") or [])
        modules = set(table.get("modules") or [])
        for item in items:
            if requirement_kind(item) != "development":
                continue
            declared = item.get("database_tables") or []
            if isinstance(declared, str):
                declared = [declared]
            if table["id"] in [str(x).strip() for x in declared] or \
                    modules & set(module_texts(item)):
                if item["id"] not in srs_ids:
                    srs_ids.append(item["id"])
        enriched_tables.append({
            **table,
            "srs": sorted(r for r in srs_ids if r in by_id)})
    return {"rfp": rfp, "interfaces": enriched,
            "database_tables": enriched_tables}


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
        # 번호 체계: RFP-=기획, SRS-=개발. 구형 REQ-는 개발 기본.
        rid = str(item.get("id") or "").strip().upper()
        if rid.startswith("RFP-"):
            return "planning"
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
                if joined and (v.get("proposed") or str(
                        v.get("origin") or "").lower() in (
                        "proposed", "proposal", "제안")):
                    joined += " [제안]"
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
        for key in ("verifies", "verification", "interfaces"):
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


def _success_criteria_display(value):
    """SRS success_criteria를 'SC-ID: 기준 [제안] (검증 ...)' 목록으로."""
    if isinstance(value, dict):
        value = [value]
    out = []
    for item in value if isinstance(value, (list, tuple)) else []:
        if isinstance(item, dict):
            text = next((str(item[k]) for k in
                         ("text", "description", "title", "name")
                         if item.get(k)), "")
            label = str(item["id"]) if item.get("id") else ""
            joined = f"{label}: {text}" if label and text else label or text
            if item.get("proposed") or str(
                    item.get("origin") or "").lower() in (
                    "proposed", "proposal", "제안"):
                joined += " [제안]"
            verification = item.get("verification") or item.get(
                "verify") or item.get("measure") or []
            if isinstance(verification, str):
                verification = [verification]
            if verification:
                joined += " (검증 " + ", ".join(
                    str(v) for v in verification) + ")"
            if joined:
                out.append(joined)
        elif str(item).strip():
            out.append(str(item))
    return out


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
           "covers": source_requirement_texts(item),
           "modules": module_texts(item),
           "interfaces": _interface_refs(item),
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
           "success_goal": _text_list(item.get("success_goal")
                                      or item.get("goal")),
           "success_criteria": _success_criteria_display(
               item.get("success_criteria")
               or item.get("success_criterion")),
           "success_metrics": _text_list(item.get("success_metrics")),
           "scope_out": _text_list(item.get("scope_out")),
           "journey": _text_list(item.get("journey")),
           "policy_rules": _text_list(item.get("policy_rules")),
           "approver": str(item["approver"])
           if item.get("approver") not in (None, "") else None,
           "exceptions": _text_list(item.get("exceptions")),
           "planning_trace": _text_list(item.get("planning_trace")),
           "code_paths": _text_list(item.get("code_paths")),
           "database_tables": _text_list(
               item.get("database_tables")),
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
    source_requirements의 RFP 요구사항 ID와 derived_from의 실제 REQ ID를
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
           "covers": source_requirement_texts(item),
           "modules": module_texts(item),
           "interfaces": _interface_refs(item),
                "derived_from": derived_texts(item), "orphan": False}
        req_nodes.append(node)
        # "(미정)" 리터럴은 노드를 만들지 않으므로 엣지도 만들지 않는다
        # (엣지만 만들면 레이아웃에서 KeyError로 크래시한다).
        if item.get("milestone") and item["milestone"] in by_milestone and item["milestone"] != "(미정)":
            add_edge(node["id"], f"milestone:{item['milestone']}",
                     "milestone")
        if item.get("owner") and item["owner"] in by_owner and item["owner"] != "(미정)":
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
    최신처럼 보이지 않게 검증 탭에 'verify 실행 기록 없음'으로 표시한다.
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
    "waiting": "대기 중", "bypassed": "우회됨",
    "warning": "경고",
}
# 상단 에이전트 요약용 짧은 상태 표기 (작업 중/대기/완료/차단 중심)
AGENT_STATUS_LABELS = {
    "running": "작업 중", "passed": "완료", "failed": "실패",
    "blocked": "차단", "done": "완료", "skipped": "건너뜀",
    "waiting": "대기", "bypassed": "우회",
    "warning": "경고",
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
    추정하지 않고 단계 기록 없음(available=False)으로 둔다. 프로젝트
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


_UX_DEPTH_LABELS = {"simple": "간단 UX", "detailed": "상세 UX",
                    "not_applicable": "해당 없음", "unset": "미선택"}
_UX_DEPTH_ALIASES = {"simple": "simple", "간단": "simple",
                     "detailed": "detailed", "상세": "detailed",
                     "not_applicable": "not_applicable",
                     "해당 없음": "not_applicable", "해당없음": "not_applicable"}


def _ux_depth(value):
    return _UX_DEPTH_ALIASES.get(str(value or "").strip().lower())


def build_ux_progress(spec):
    """UX 진행 현황: spec-seed interview·design 기록만 읽는다.

    깊이 선택, 화면 흐름·상태 화면·기기 대응·접근성 답변 여부,
    연결 요구사항 수, 디자인 스킬 참고 이름을 모은다. 기록이
    없으면 available=False라 패널에 기록 없음으로 표시하고
    추정하지 않는다.
    """
    empty = {"available": False, "depth": None, "depth_label": "미선택",
             "answers": {"flow": False, "states": False,
                         "device": False, "accessibility": False},
             "requirements": [], "skill": "", "status": ""}
    if not isinstance(spec, dict):
        return empty
    interview = spec.get("interview") if isinstance(
        spec.get("interview"), dict) else {}
    depth = _ux_depth(interview.get("ux_depth"))
    skill = str(interview.get("ux_design_skill_name") or "").strip()
    record = None
    reviews = spec.get("perspective_reviews") or []
    if isinstance(reviews, dict):
        reviews = [reviews]
    for item in reviews if isinstance(reviews, (list, tuple)) else []:
        if not isinstance(item, dict):
            continue
        name = str(item.get("perspective") or "").strip().lower()
        if name in ("design", "ux", "디자인", "디자인·ux"):
            record = item
            break
    if record is None and depth is None and not skill:
        return empty
    answers_raw = (record or {}).get("ux_answers")
    answers_raw = answers_raw if isinstance(answers_raw, dict) else {}
    reqs = (record or {}).get("requirements") or []
    if isinstance(reqs, str):
        reqs = [reqs]
    depth = depth or _ux_depth((record or {}).get("depth"))
    return {
        "available": True,
        "depth": depth,
        "depth_label": _UX_DEPTH_LABELS.get(depth or "unset", "미선택"),
        "answers": {key: bool(str(answers_raw.get(key) or "").strip())
                    for key in ("flow", "states", "device",
                                "accessibility")},
        "requirements": [str(r).strip() for r in reqs
                         if str(r).strip()] if isinstance(
                             reqs, (list, tuple)) else [],
        "skill": skill or str((record or {}).get("skill") or "").strip(),
        "status": str((record or {}).get("status") or "").strip(),
    }



def build_report(items, today, warn_days, trace_entries, warnings,
                 tdd_mode="off", last_verify=None, execution=None,
                 stage=None, interfaces=None, database_tables=None,
                 ux=None):
    by_status = {s: 0 for s in STATUSES}
    by_owner, by_milestone = {}, {}
    overdue, due_soon, blocked = [], [], []
    owner_missing, due_missing = [], []
    total_weight = done_weight = 0
    trace_by_id = {str(e["id"]): e for e in trace_entries}
    quality_items = []
    # 기획 RFP는 구현 대상이 아니다 — 진척율·상태·담당 집계에서 빼고
    # RFP 공정율은 structure의 SRS 완료율로 따로 본다.
    planning_items = [i for i in items
                      if requirement_kind(i) == "planning"]
    progress_items = [i for i in items
                      if requirement_kind(i) != "planning"]
    for item in progress_items:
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
    for item in planning_items:
        trace = trace_by_id.get(item["id"], {})
        quality_items.append({
            "id": item["id"], "title": item.get("title"),
            "status": item["status"],
            "acceptance": _has_value(item.get("acceptance")),
            "tests_linked": _has_value(trace.get("tests"))
                            or _has_value(item.get("tests")),
            "verify_linked": _has_value(item.get("verify"))
            or _has_value(trace.get("verify")),
            "done_evidence_missing": False,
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
    total = len(progress_items)
    done = by_status.get("done", 0)
    trace_ids = {str(e["id"]) for e in trace_entries}
    linked = [e for e in trace_entries if e.get("code") or e.get("tests")]
    return {
        "total": total,
        "planning_total": len(planning_items),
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
        "structure": build_structure(items, interfaces or [],
                                         database_tables or []),
        "execution": execution or {"available": False,
                                    "path": EXECUTION_EVENTS_REL,
                                    "events": [], "agents": []},
        "stage": stage or {"available": False, "stage": None,
                           "label": "기록 없음",
                           "path": INTERVIEW_STATE_REL},
        "ux": ux or build_ux_progress(None),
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
              f"(완료 {comp['done']}/구현 {comp['total']}건, 기획 RFP {report.get('planning_total', 0)}건 별도)",
              f"- 구현 전체 {report['total']}건, 완료 {comp['done']}건 (기획 RFP {report.get('planning_total', 0)}건 별도)",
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
                     "(실행 이벤트 기록 없음 — 추정하지 않음)")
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
.agent-status-list li{display:flex;flex-wrap:wrap;align-items:center;gap:4px 12px;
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
.structure-rfp{border:1px solid var(--border);border-radius:8px;
padding:12px;margin:0 0 12px}
.structure-rfp h3{margin:0 0 6px;font-size:14px}
.structure-sub{margin:8px 0 0 16px;padding:0;list-style:none}
.structure-sub li{margin:4px 0}
.erd-details{margin:8px 0 12px}
.erd-details summary{cursor:pointer;font-weight:600}
.erd-wrap{overflow:auto;max-height:640px;border:1px solid var(--border);
border-radius:8px;margin-top:8px;background:var(--surface)}
.erd-wrap svg{display:block}
.erd-table rect{fill:var(--panel);stroke:var(--border)}
.erd-table .erd-head{fill:var(--surface);stroke:var(--border)}
.erd-table text{fill:var(--text);font-size:12px}
.erd-table .erd-title{font-weight:600;font-size:13px}
.erd-table .erd-sub{fill:var(--muted);font-size:11px}
.erd-badge{fill:var(--accent);font-size:10px;font-weight:700}
.erd-edge{fill:none;stroke:var(--accent);stroke-width:1.5;opacity:.75}
.erd-edge-label{fill:var(--muted);font-size:10px}
.contract-chip{appearance:none;background:var(--surface);
border:1px solid var(--border);border-radius:6px;color:var(--accent);
font:inherit;font-weight:600;padding:2px 8px;cursor:pointer}
.contract-chip:hover{border-color:var(--muted)}
.contract-chip:focus-visible{outline:2px solid var(--accent);
outline-offset:2px}
.interface-dialog{border:1px solid var(--border);border-radius:8px;
background:var(--panel);color:var(--text);width:min(640px,92vw);
max-height:88vh;overflow-y:auto;padding:20px}
.interface-dialog::backdrop{background:rgba(0,0,0,.35)}
.interface-dialog h2{margin:0;font-size:16px}
.interface-dialog table{width:100%;border-collapse:collapse;margin:8px 0}
.interface-dialog th,.interface-dialog td{border:1px solid var(--border);
padding:6px 8px;text-align:left;vertical-align:top;font-size:13px}
.exec-note{color:var(--muted);font-size:12px;margin:0 0 12px}
.exec-office{display:grid;grid-template-columns:repeat(auto-fill,minmax(168px,1fr));
gap:12px;margin:0 0 16px}
.office-desk{appearance:none;text-align:left;background:var(--panel);
border:1px solid var(--border);border-radius:8px;padding:12px;
font:inherit;color:var(--text);cursor:pointer}
.office-desk:hover{border-color:var(--muted)}
.office-desk.selected{border-color:var(--accent)}
.office-desk:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
.char-stage{position:relative;display:block;margin-bottom:8px}
.char-photo{display:block;width:100%;aspect-ratio:1/1;border-radius:8px;
background-image:url("data:image/gif;base64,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TEdt1e70/gaQK1S5PzeM3xF0sAl0jvKSILHhTdrxJOlxnsAQnNSWIGfDiJ52apXWROX0XW+SKS+7kMi70YVxcEcIHMgxgzh2TPF1AYliMdlM8W4P//KviK5CX+5e6tbvSVHxfM/3ssvuB4ntexulYhf3vEu0+wVkfjvLHBoTzjirEJfh4aBpmE7X94lfcSAwAxcndi33m4AndXFPCCtXO0c3TgUK4S/tXxZN112HEopfcbLzhQ3YWpxd31HX+Hs6IoH3eJDYkgfrPpbGdwCRlm0XEF5n+X2vtXc7DLvYF0I93o4P95wPddE9CJz98j7XvqFHkpUveoonu+iwcsPAeagX+7FPCC3/cuTaeqPv+itf+rAn+7d/+5P2HR6w+CJItLvH++i4eCn4+rngcmFfEbeH+8EnfISQ+YaQ+bev+cJn/MbPecEXfMeX/Mnnk8in/MvH/MzX/M3nfDmy/M4H/c7//LcPCAAh+QQBCwC/ACwGAAgAqgCjAIf//////fv//O/7/v38+vj/9+3/9+f+9ej+9eX99ez79ej99eX/9eH+9O7/9Oj+9Oj+9OT79Oj+9OD98+398+n+8+j98+j88+n88+j/8+f+8+P98+T989/+8ur98uv98ur+8uj+8uL/8t/88un88uj88uf78uf88uL78uL88t768un68uf08vP18uf+8Ob98ej88en98eH+8d7+8N798N7+8N3+8Nv98Nz9793+79f87tv+7Nr/7NX78er78en78eT78Or78Of78OP78N377dz/6tP/6tL86tb76tL86NP75NT75NP469706Nn84sjy4tXy4tH53s/128r128nu4NLn4NTy18fl1sv71ary1cby1cXl1cf3z674xKj3v6f3v6D2tZr2s5fb3+fkzsDezsDazMDLycbhxbfTwrXIytnHvb6/wtCNzNDbvLDSs6XPu6zHubjHuLfEubS7tLq/s6+qtdOiu6zvqI/BrqK4sbW3pqK3pqHNpZO2npK0iHe0iHapqLKeorikoqZyo5KXk5+diIKJiKaNhI6Gi6F4grqPcGd2boaLaV1xc4lkbaNqcI9hgJ1aZZ1lZX1RVIFaVGI+VZs8U5g8Upc7UZY7UJQ6UJU6UJQ6UJM4TpI3TI0zR4Y5RXUrOnE2M0ovMlAzL0clMGItKUItKD8rKEIrJz4oJkEeJVAcJlUgI0kcJE4bI04aI08aIk8aIk4aIk0aIUsWJGAZIk8ZIEsVG0QTGDoPFkESFjgQEzQMFEEFCzQAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAI/wB/CRxIsKDBgwgTKlzIsOFCFw4jSpxIsSLBEhhLWNxYUYDHgSA4ihxJ8qALjSUdQoTx6yOQDgU//npyxYyZMU9aptzJE6HHjz8FuoDYM+FQAS1sthBA9GOVNnqiuoEDx03UKwJ+oSzKlWPWK3Ci6oGjZkyVrgohVhnEdpCZlgKehNXjBueOglf0mMmKtu9EA1Wiwhlz5coYNXPrMpEZcShFIALsDLJDeXJgumOW7LCxY0cOG6BbMtGD1a9phgLG/Gmjc+DHJ2askm7d8WfQgy3Y2uHDx82gRW6mGBnuRDNoGzNA5/iVF8jp5wir/DmTdYZAEShce2QyJqoanSEHEv8V+NPALyZPqlQxXPhKlSdM4H7MPZl35TZO8iNB8hl5cuXLubEXdAT+AtEfbpw3gwQLeXRFHnp8xxd5WbXwlGx/ZJihWBz+IVUbVzBxxSKTSUaZHX/k5wR/OfRHUIu/BCaQcwWaJsAZf8zABBMzWJdQdnAFJsgYQYGlx4a9nTHGFEsgsQSTx+2AxBNjtOEGbxmO0hZbf0jGhRE2DGSACD1qcQYXLeYgAGkT1tiXAKuJsEOPPjbk4FVubFjXEnUeB9qUT7S4WZgDzXDFGSRuOdkgY9gAhyCDeFjFFHzcEUYYZ7SYWh5tuslVan8w0ZlnMzihxRR3oSZAnnycMUWYnEn/OWpnsc6wQ6CxdrYfEqW6kaiicGyp4R+WhvFFGE7kMMMTerTg6ZtR/eJZi1zcYe0dbSyRFnlnuDGcEUgY4Zmf5M5pA3z/IQfaDlpw8cevbE1C4om85fnHsZeieRebz3b1xB9X/NKiDVMUey0fbSDxC6EJaRGuETnQSi5oPR43k8LILfynkn9oydYoHreVIZaXXvqFplR12m9JN/6xGYxf3IHvpXfwpoVBzg7E4qyDanycCBoPBF+h/yExRneLLDJK0sLysRsffxgrdbK/dLdyUWvyYUOaBX8xs7Vh3LFanQSRmeaoyvoIGoMDgQa0QFWQnZxASEyhWpZtUeY0ivca/+s11TJe3dN0LRrxCxd+l3yttX/wgURoA5EJ4KCQL2QdE2cZ5OPdi7yrqGSLyOz3F2jmMFpOgpPkggDSaTHcZ8d6je/i1vKmbduSb92fxQ0BXUV8CPGRdF16JG38KMSW7HUYXPD3C7+pjySAGX8ssQTEOZi8fNi0X0tuxd+T7VDmByFB10xLaHFk4xmKrv0XzuvRBlPRi5S19Z85Mfrs3Yu9BGcT89MM3iaR+DCGIB8RAdCMYCrhtIFY+JJdk37hBjfQr34bEYAg3LCEZOVAC6NTXPdWg70A0kl8dmKCGQoDvLIRBEA2UJhq3Pc3hUFFACzB4EZWo58cIE52JePewf+44ATs7Y5iPaqIAcBiEzOcgXwJ0V2LDDAFCErNdb+4oQ43woQ/nGpFPgyhCMPGByJ+ZmBIPKFFzACH9VSBjSorSLpgVEWZHct1OdDiFikigCt4cQpFzEHstkez2gGSRbtD4UbAQhUztFAhftLUv2R2hy85QY97lAiopqCFQMqOkDTjQyeXkKbjDDByBIwIetJDk6PR5ApTgOV7HvfCSGrKjzEj4iX1EMdMKmR6KdKC64ywvyDWrJNFNOJnTvkLBSqQIee6ghYIcwX4PJIgM0DCegrznraRS004qmR+MOlLO6khRVwYpaWAGMpDfquUyHmbM4GWyoFgrj1D62UU0+P/HkJNTABQ0yU5JWIBC9RPAHAIpjoTVzJR7idNaGTYQcRHJbPExwD6dEg0q6Awny3nF9PJj1UyqhALmOAXJxUcQoOZziWsMwxtYEMYWpWfHCiTdwch00DsFiKuiOgKGFPOL7QgSifwgZcVKagJlpq6lZpKmPqTGhvYkAdkTeFhEUMjCunpIypBsStVwMnCxkVBNxjVghQpqEmZqlLqcVKYU8BXTKcKVex1RqsGIdPlCCNRvxQmV79AQhlXQ1KEKNUEK0jpyjYpzFPFLAxzmCobrpAsu06LYpoTyKGeUNiUEOqvtLpRnoiUVqWWAAFNrcIiGivMx0p2qoiEaH/Et9eA/xUoNLEU6i+gds2GKAADFsBACZKCgBVcTQBMWMQZpinMar12qlWQLTzlNpMzoO62C5vJFUCzmDx1liAK+K0FVmCAqeZMcKuxW3Pd8NypZjVi37sO0KgUn2dCp0cEnEJOloOEP+QkPL79LQYe0ALoGuC8z4ITH5wwBi402AztZUN0PUM5zP7COlTKTj3P0xf/vC1MQP3Mqiw4HoaEFwMmUACEzVsB4/ZrTX+wW4PHMFVIJOLGkn1vRAeI4TE0s04WWEAVlGSGLWxACCHgyQBlcIMapOAGUBbRZvqoB4l84MojIPBrq7CVBKumuVxgg41fmwgbTxie8TyPjy8skBjEoP+PcHBPFeAAvBCcYAMlwUENDBKmJ0wBB0OIAPQWcmUsP2DFklUpHJTbLjYkgg17KTCZAwVRJFYtJ2FKskCEoIc39KEPhehDGcjQhIHgmSNs+8UQtkAGPLgaD2gYAxmeMAMBxAEOWSnxQQr9gRFI+rVmMICLPaWADLmBC3Z4NBtasJTnPpozpbQVc66gUxkIhAx9UAQjFMHtbjOCEYVAQ3ZOXREOXDvb2+42t79diDds4Ap7MJCuC8LrHpQ3wi1YwbALxLoYnynZkmWdsxMBbTTOxMdAM/cWCrFtcIf61YVgeLfR8AtyS0ThEt92IV6Nh4inWxFv+AMUDJSQQlMgy7//fm4VUOupVVVvDE6Yg7Ij7Gg2FHyZNjgD8DjAgS1o/A3XLQgTyiBxilu8IRyQgc8V0e6RV8w6PWpCGyROiAGV/MoUQCyi29uCCrQcQenrJMAj/GjpLqcwbOY5FDYuEAQceUdCEAIKNsByoucEAhNRO9ubWQMiNOHvRCACDkAzhanTgZfzHkihB6yAqd748cquQuJt1MUlNdYJYob8jSHBBuluhglngLr4REAEIBkEBXNnuUjI1AQdmFIC/tEBEajwBANYTSFX7gEGyovjgbNBIPs+TR/9y9r8xBLyZqC0bO/inoUl8RccEAEOrKOBJqiBEBEnhBqaUIEKbOAECMC7/0VkIH0pScD62D8EIeBABdAcwQoM8COhe0AB3ps35Y5ngwEwEPy+rO6BYQdV+fE6Zgdfm7EDoadXPiICN9AjcrAIooAKpjCBpoAKorAIcIAAbqd6E6FAOrADBqAGECiBFGiBiyAHBKMDXcRZAFYQwVVgnLdsSIF/YrZs/BYV7HJ5+rErsYVGdxFLF0YnzZQCIjAiEpgKp4AKSogKp5AKFbgIV6ABG5BqCmFfvyAB0pcDVyAJR5gKXpgKTOiEqLAIaPAECzBoBjFgLRCDEsZsNChmXUcgcOIGOSiAyfROsmUxOCEndCJ9GgAHomAKTagKreAKszALrtAKqoCEpiAKcv+gASlAhVWIX0LABGpACqbghYRoiIioiIwoCnggAHugBvqkhjPHBh7xhokQhwQyHQGITHdIgBC1Gdk0BqNCJ0QgAoKACl7YCrNgC8AoC7IAjLYwC63QhKggCKrmEBWjgrvYi78YjMMIjMaIjIKgB3GAQwhhiqdIczfGis/RAgDziiryLd/Sg8w3BraCizOgB4KYCq5gC8I4j/Q4jK7AiHggfZFThUSABHmQifAoj/VIj7Zwj6dgCoqgBwXwCzBxEClmBmxIc2JmBgpgAhjwHMg1jsVXjuaIjlUzBc43A9NHBqLQhPE4kANZkEgoCtS2gAqRHFcgCl54kihJkAZJCoT/IABBAAIUgBAmMD1jRnaQsBcXCR399gRPsJED2JF5mHO8chxEQAOUkIkn6QqrsAquUJP2eJCUQAM4QE/yNU8KhANHIAlUKY9WiZVaWZAHCQo6CQIGhRA+YAAQZmOax3nB5gMlUJTCJx1IqZTJ9DCxtRlIcAZ+ogMzsAeC2AryuAq40Au9gAursJbHaAp6IH32hV969QvTp5ipwJiy4JiQKZmUeZCAIARBUFAJQV4PUAWalwhV8ADCZgFdZiN+uQRXwAZ2GIuyGDG/YDfSYgM4gANNAAqmoArC6Aq9AAqGYAig0AtZqZWqYAqg0AQyIAMDpFcK1CM4IAPFeZzJuZzN//mc0VmTiwgKTPACJRCXCGFcBmAADxCf8WkeKzAC9ukDRumXTgBhZqAiHDkcWOWbR5NduUgHmciYq9ALjUAAAAAABNAIvbAKsICStlCZdDADRCB6alSgB2oLCbqgDfqgETqhKVmZc2ABqcmXCGGfCeEDLvocJdBv+iVZsLiUAEqAc7Ik2TWcZpkKsuAKuAAKIcqgAAAKuXALskCi9eiEkjCcGiqE3dmjPxqkQ9qgRoqkSkqPTGpSwVUR+OmiYGoaBhUXXoRo/emf4PIw5rgZS2Irc1IFMqkKHtoLhuCgIQoAiOALuXCkSBoL82gLiygKVCCST8qZM0AFcTqndUqkDP+ap3t6C336p4HaBBRAAg/AnhGBZWDqdX5Bmw/QRbn5WjBXjvthjsOxGdbFGa5noJ+pqHZqp466C7tQCrJwCyRaoQcpBxhaqBkqB4vpqoyKp3oqq7Rqq8KIq6agBhQQBJdKEZrqombgAz3ZFQUFAhhQbIbwXGfqn0UkmOGSA65iU0eQA4VAlVMKCgxKAEQqCsPKC6zwCbBgrD8qgYWwqyfUIxlarqiQlUCKrg66ru36rvFKoq5ArxbwAxSQsFaGZS0AGMs2AtSqVivwAHkQYUoCSKYKoN8arkaQBDmgCOApjAlapyHaCMMqq7zwCZ4Qr/MogYdAqKJ3YRl6CBU4jyP/26AOarK5IKu7kLIri6TC6LImlbDT6hCF1gO+JlkPQCM8oVZKpWI0xwVnMLVfVKqlxLEeSwmpIKey8Aq3EAqdMAmHgAjsurM8ywurUAmfcAt+CqipQAkwG4QXNn1ay7VeC7ZiS7Yni7Jpu7Ztu4iUYAJBsJ6Y2hBgagFVIFmxWRROawEV8ACOZ5fK9gROMAV2M7VTezRHowX4YVP8IQmkIKdeWwqYUAm34Auoa7Y8uwu54AmVEAq38AqASgqSELdJRKigK7q3QLqmi7p7y7Ot+7qxO7uSILiE6xBAAAMuqm8V8FwIlhJEm7AC4GgR+Xhnij1OMiWWOwV1YVPgYgQH/xAIERoLt/AJltAJt7Cnqru6u2C+nsAKt7AKuhAJBKBG6kInBSC+q0C+5ou+6su+POu+8Cu/9IsBwKWaDdEBHrDA5JW4r9UCRZsSR9t4yuYRzrateMgfbTAG3msERWAEDqC/u3sJmOAJ6wvAvBAKl2AJsJugj1C//zEqoFEDM5C/ETrCJXzC7JvCK9zCvfAIAdC4yAsEC8xsEfYAEVwSH2BvVRCDVdBszpYfTXKO4Opj5vjBISDCoWAJm2DCALy6KWwJl7C2CUq/OyA5TnIXM1ADNmDDq/C1XOzFX4yyWzzG8dsLkRDETrsQHkAeBqAADevAKvcAKpoSgMGGRhzFxf9hPUZASoWXA7vCQFJARGtww59wCZuAvnO8pykbx1ZJpwJAJ+tSKzNwAJX8xpecybewybnQyV38yYYgAEKcEM7BOu7RsG84VcLWE/TnmhLpaInwn8OxXJC8H07ABV7DBWJwC4joCZjQCZawCrwAwK2Mtp6wCZmACaXwCr1QB5VoADuAAE/AB6miBG6gAcvczM8czdPMvtW8CteczdvczbK8xwrRApLBFoJgBoLcXlVgHjyxxIDRjZJ1Y18kxcRxBmp6zLLTBSxQCrfACp3wzK/LCzq8C4EgBnWQyZZQCrSAC2nQBqwxAy5lLaeCMAzw0BE90Z1Q0Red0RsNzR4N0hf/MMs+YQb14TR/ELmaZ14rUMgicWVAMNCvadC7WUROcAbfYiqf9AUu8Ai9INGYwAk57M6+8AgDIAYDYAifUAmlgAulwAJWUC+tsgRtUC9bQwBQLdVULcfAe9VZvdVd/dVhXdP27BOSoSF8MAi9R2Y39s8rUJsWwWsfMNQt0HjUOwestZtGYCZLjcxeAwZhMAWn7MybwAkdbdFvjdVazdUd3QuIQAAcsARjoAXaghxS8gtsXACVjQmXndmqmwtw3dnmWwqgTQCEi8AJIQBckiF8/WhL0c/AvBTzwREmRwH89wC/gFFfttgHXUSOjdTLgy9eoNKXzAmbsAmY4ArTrL4W/10HGr0JmtAJ8isGB/BRArE1frIZImDdl4Dd2s3drMvJuQDeGz3e5V3PatUgvc3XAQfFfm0GasDPAqAAg11oCpBqLdADrNM5zPXggFREU6DUKgJKYaAEgeALW9wJl/3MrMALIM4LtPAJLd0JnTDGeBwAN7AuFfZP4rvhHd4JHx7iI17iJ/4JKU4Cd73bkJIhfY0U09teiRApuvG8mVpoJoACBt4SLWAIkyAvetAumttYEW5WDBRXM3MpXkAApcAKlgDfVG0Jn1AKpRAKm2AJmTDRnPC6vWDephRAfhICXO7lYI4JYk7mZo7mas7mYpAANr3bef0HQSmDqjgIezMZ3/9Fb4vXAwqwAqzz5I7gCJEAHGYy5XB1SWPAQE7Q1CUTBWnQC+YL5phdCZXAxRyeCdp9CaAdAK5nSukSQALw6aGe3Zww6qWeydic6qt+AhQgn3aC05HS17885MMyCF/VEIRtwCjw6JGQCJEQCU++CKKkJJt7NBNuVvkB2YTkBQ2ACLhQCfBN6ybO4dmdyZVQC0IKewL06hNzAwHg7eBe7pc97vLe0ugOAAngAhVAtA5BH2xB0EJO5BoyCL1FaLyG3BqgAD2wCM0u6U/+8FFO7Zpb2m7gKtne1MkcAI1QC5WA6vL+8S0dCkJ6AH6S3uXCMzsQAwCw8R3/8SD/ukKaAAr/oO/xGRGRsSXC7tdEHil/wBZGbvC85gGO7uSJEOkPf/QRL/FK0i3pxEkYn/GIUAuXcAkeL++ZcAmvOwkAcN7Std4o3xni8u5ST/Uuf/VZj+/65gK6nRAe0AMC4QH+3hZFXWbC0vOIvrCEXQKAPAmRHunQfvTRvlyYS7UV1C7t8vSkMwGA8AkkjglTP/XP/AmhYAgEAAEFeDazMosfTAQEsPiN//gk3AmST/kqIAT6tgKF+0tZ0eCKMgiQ8Pqv3/o7XxpHzmsWIAQCMAeTUPSOcGN/f/RLE+VjMPha4AZtwAXIn/zILztcYAUZ0AKBEAmewPiM3wmRYAhiIAA64MFf/w/2HcmD4fLBRVAA0C/91M/41y8GuJ1YiaUQQEAj26EeVeARZgAvbWH/wjIIgpDoAkHYH3D7ACHAUKREjhIdLDhJ4ahRCif9aTPmzMQzWty00cKFixYtTjx+NGJkRwECYtLUqbNGDAsBNJAgKSJyx0yaM0PefJkTyc2QI0ueTLkyQJAVRU2Y+JVU6VKmV+wMgjrIDpwWVaJexZp1UBWmXbv68HG0hAWyQgQSdGQQYcFICycxfBhR4pkxFzNq1DIF5JKYRpDsCOHAQYYaPPy+5JlY8eHDiJcYKeLRShQhTdBcCWKACYoVGBSs8NoVxi+rf0yfhlpFgJmoi54OWqR1kP+ZXy5ChwYrlqwFs4LQql2L0FHbt6MW/dFDd6IbN2Pu4tX7sa/inIsT0wz5cskS7UaWOJmiJYuWM3oWwREAQogQzgpuLwUSf/Wg06ihXhFQ1c6kp7G1qv4FhPeYAissE8YqS4A8JikoreAebNCh49ygq42LKpJoDOem4NCJ75woIsSYtrOOup2y2w688DQMrw0/FlHIDAFqK+G2+IBISgAddSTtuD9gWyTIqLjKzz//sFKthdpsGzCpAnUjqwQPqpgkLSshhDAtCf+gsA0v6cpQww075OmxEhPbCYnvOFyRI/Lc+APGSByZRJD83ttxx6quMCMPPfQQRBA94IBjDDP/BPHPjvxagG2SI6Gi7ZcbmWyywAJhoIACCx7ojUErPwUOy4PodPQ4PphroyIuzlgVLzfZ/ChWWT/i0E0xNzwDziAnmXO4SWRsAcfR8pyRCT7h8DNQPeZQY4wqmMARCCGeqKIFRCFtQYD9ghTEDjOy1VEIIHjEcUBLL/3ggygVaIHX4SKBt1cHRV3L11L/OHUijjTi4lbn3AQ4YC38BXgMC+N0SF5HGiL2lz3V8BNQPfKAw4wrnr2RCSaquIJPM9SoGA5Ho3LKUUV1bMEMM+wwzVslKz3XBxjSTZDKeOWlN2ctS/VRj1QFtpXggQWeC9BdEzYoLeLqrOLjZAUd1Iwq/56AFggmnqDWYzVAhmPrrtUww7xHYduKNEGuYplkSd+LWWaaKTBrwUTgnTdnu0ddmmfk+Dj1S4r+nshLN/g+7a2Ee41QQm6Xtbja+BzO2mMzCKV8a8svN8OQrEwWwCr6/nitvrLL9artmdWFWwBBPK07S1Cv1PndvIOsr3bbTQPUcMTZciTIRQzRA+xnmZAUiBZa2Fjry5dnnvmxgZRRts/5kGpGtp88cLfUfWswVOFkdyh8hXanV2kJof4zffX/pHh1d9eKxJA81LiYeKU05lhly79uvv/m5xDSVWJTledFxTSzsd71DIQgC1BgBar7zbysdDOHNER84aOb97JEnP9FCCIPfmJOCCOWB0MoBHZzM4T9rFYFjvHJaxSrnP9kuLxD+U5IQmJUAaHyIzscrzbmWqD2Hrig4bxOdnkjn3Dy9j6dKaSD61OfnIIznEVcjFqTo9wcYjhDLjbPELGBkUKA1Cjj2BAqsaHNy5r0iyCS5QMjWE2V5HUzeB1Ogw+qIwZbB6G2dBAO6YMDABk0KvONwhAtpNwWu7hI57WGNYMwTqOMFBVBfCuBa3SS29TVgQ48QAB0o2O8kHZCUU3wgu4KFXDgZQgzTAQOiyDIQSIRRofkoWNq0GIg57DLXTLSlxAz0iSkMjJIxiZOXMnRJTHJFJqBoAOdOuLSGqKwu83/TWH2wuCcBgK/ReTBDItQCyRm2QI5zRJsZuBlOnn5yy52LVB22JVrnAgj36lGmcsUTboy9QAF5MddotQjKe1Gpz36qi2G/AUsgZMWQySNg7/gXu/0p051spOLXQNeXXQVRhsiBw5nQCY+l5ktM4xiThfM4B4HysR6yXIRELWjKeNlCAWhpZIfo2g6LSpDZr0SVYODUUNsyIczWEgPbrCfSDEZR17lMaUqtVtbYpmlRawmglhyBE3nYJBuqiynOr0c/3bKrDwsgg9xWgRDGqJW45gmX23QQ1KVmszQdI5U43tdNR9kwlJW5Y4PoqkZuDoHr34VrLsUKzuZJQi2Ntax/ww5jgAodM818khjv7inB3SUORPmVa+ElCrdHrSIalVzEUAQbO/AhkvD5rRrzFoeoS6qBuD9oTiPVSvtnvCLNqBnmQJKyhXcoL4z3EZHRfTsZzdYt0hcoQWmbRpDC9vaiiKWa6/lZWKZN4cU/uIKZzjr7QZ1BcxeLVcBwqRtmPAnZ2FtDH96gjLHNYcqGVG5WGJDQtRynufezRAeaEFavDk56lJ0tV3z5hNYW2A1BGoJWngCCjA7I2LxSAJqmkJ51DigGj3hqEqxgVLg6hUBIPdTc7qvqPIbS0eoRhB3c4TKHHXOAmd3Dt6syvCQ16caN1gP4eHQdh4zkxnMBAk2YP/CDh78hS/EtUkuYJLPfmEDKlc5xEe9ZBxfl8EUu64tw1HDEwxxt0h4cxKGWG0eavy1OVRLjcaDWI3ngC83hOELXOiQh4T8kYww+Qta0AOA3gPlXwz3FzuYAVNC7GG5nmXLAu3y6+rUgjEPVA3tYiU65azFG9tPXI/jcYFJ+N2J+JnJ/EL1Rjw0BQ8L+jYu6NwfnrCDEC9lBjbIwQ70gB+ltMvESktil1EMv0nAoaFRnQMQOjjdHnsTCB1LisUEcAU1U7fBgnjCFaiWIo8ImUQ7UMoTOBRoyjJFsnA4NFNmcGsl79p6AqDvr99VxC7LMjizFMQfBfHFSmN1V4RdsJz/88AVi3VMY8+udmtpCweOTU1jSaWUUjRwtSlcwclNWi9XEG3rW6uJ3DkayJbp+NeoBqdOpPsFE86AqFL20asJl/MTgNCDX2CN5i2Ic4FZ2TGHJ5nI6wa6CEQwcffq4cnT1kORES0Cpdw6B0iYgh7iW4L8zOmadYwXycsXqg7OaCZITjQTWD5FutUJp5ve5cAdBgQPJCVlH7T2vlvY84cD3e4zEMLVnoCso+fKBYieAdNvbYMdICEHcE0glYxoUC5/djjwE8QvDB/0IuOa5cCmYCVzvun5uRkI1ILYB2FuYEMcsmPaXsLDk3z3dV+NhXqQ0Q+NC4c2MEELS6jylHPw//Ql8IHXmC3h3LZswpTqtUprWUQLdm+DwCeFyrufQjlPCdvR1/iDsr2xmkVPXUP8oeBWpJrqAb/uHVytY0avLBwoBCbD4zoH3gG0/TrHugbJa3w3g+qD6H2QSeRB8r9YNwC0MicQAT0In98xhH1bhK25MbTjJdGDu+xLuwhUpzzAl13TEPDDGqzxuZnImidwA0G4AuIptxyBAz7Qixz4LvdDgo5oAz4QANs4iwb5Hqu7v6zTOlmaKjqpgt1LNBCjshnYDjfoIA/6oEApPaepPuujwAnMviUUhD+4gz+gnzE4vQ3UGA50vY45Ay7hGz5oAydIiogzQTfgCCfIAbqYgv8xOZUY9KdPIbulCaX8Y4v6mptF2AEjyIEAnLIQyzUn0AI+kJ99K73SW7bQg8B0gsBFXMInhLtEbMDuu4OzskIx6ZgN3MCOqUR8wQIs+IIw+MIpIDH1O0Mj0JAceIz3a0PMoi8a1D/xCaWnApXQohND8Ig9XLfnMzwnwAIu+INCBEZEISxHjEBGZMQHJMbtM8Y5k8Ip/AM4OL1olMaOgQPTuIMv6MRsPKvdMjfwKkXneL+QyAHmEIC4YZBhe8VsisVYvME60YgpMLzdCwku6EQnOCtACRQkDJKtMcZ+9Md/XEY9aEY+cMZ8o4tp/C44wZc7sLNsrEe+uacr+IO82I7/M3CCxACvlFOQc/wrgDqcdaQgXhFJQ5iCVsmLDtEIe1yEiSEh31EIVkpGgJTJf7wx2voDLAiDO9DJ8Lqd+iDIhnRIh/wDuUoKJgBDjqALxZgCWYO1Vgw2tpib8IELkAQoUVrJVMELfgkvG6IlhxAEXJrJsATI7DMPbOzETwyDtJxEnuSbazTLoAzKKeRGphicXLHIxEDDVfQ15Lo3rroX0+hKkBQfobodjjoaR5EQZolJsWRMQPmim3xLuJTMyczGT9RJWesKAXivM7zIm/AII+hCJtCREpq3epklU7EzJsvJszrMU5onBKydtBIflzxAsmLM20TCL/KdP0hNyvTN/7NUzZzUycskSqXwGecACSPwCA45Kx1ZHfxzEHgxK8lEy8sETK4ETGAsPQ+CxkPRTa7kqDObwNvsR0HJx++knYU0td+kTrUczvckTtkbw9X4gzWMjljBC4Ekpxuko4eoTE80NWw0NeF8T9b0He0UFMJSGQUEzzoBS/L8oD85T/RMz59kMvYMyuB0z+EkUJ0MA9NIj66wDS4ZmPsERH7RAtMQSf6sIymMzLPEUNV0RhtKQEJMwPnxKkThqGpjzHzMTex0K4ZMzRf1zeCEzyPtUIacwjGgLFiTyH+5T1SbCAN8l49si2ZkSCLF0E7kgk/cyiDZzmA8p2uTH0T8Rx81xP+OskYhvdAtPcsNPVIkTUsCNQ03KEFYE8iSTDV+yZUxgJGkOSUsfc82ddMMncTrRMBg9KZ9e1DR89HzBNIgzVJCjVE4JdAkFdI53UmfjK9BG9GJZJU9zRW4QiXzcQhBHU6CdMtChUvLNFAwRcJ9+0o/OcIJjdSfHFI3RcsknVNM7VXhtB2+gRPRRDmvsA0hQI4MA5xVsZA2sC2rKyIOitMj1dJCVc0vRcBHZVA1XUid9DNd1VT4VMsN/dX3rB1h9ZJ05YOQWiMmwBfyoAiNKCoLOYMwglZfMZVpjdNqBVdnRCvw9BF8UVWgdEh+1VB9FddeHc5z7Zt0ddiJ4IPdIsP/0MiWFjANVvmbdL2IsyohVKqjgFVVhB3YMGDVDL3Wc/XQb91SI01YOM1UTeVJtzoVVElXwKGI9+KK0VgmARBIoppXh33BP8iVwCQO20FYceVXa1VZXa3Oo23ZhWXYi3jYfxmYubjZvXO1nR0Dt6IICwkhiHgTRBEfQRgco3Xa4aRUa1VaTEXYct1Un2zYmqWLqi2qEFIONVyCGfg4pZoRNTgNMJzXLuSDoeEIuNJRLkEVwqmPs+XQpC1ZP2PbtlVYf/3buP2bf9GQXIEi9hqDKRCyjAvRpACB0W0SJdGRK4jZ+uhcEw0POAmh1y1bn2TclC3ZyvyC2fXQyU1ddE0V/78JGqPa3IhJH29LPXIDrgAh3Z2dET4xD+RYBDcwAhO9yC4UHNgNIcWVVMbtzd+0zDiN3Jd928ql2aKaCA0ZmLodLihygw9iDvUZritQsu3QNdWokbkyN9WBrTydFdDcNa+1XjdQP+zNXu391QI+W7elXIGl2Zr1F83dXEJhyfQR3j/5ozMQwiVAtECTT/v9BbNAltWomJX8DuXsNrh6MInQ2BBKny+8Hdz13px0WQ51z9SlM6nt3VQBE4loX/VNJMpZRMpp3z9qg5nAYL0lr4kVqWMlN2OZHC6piJDwiOFaAjYhD//9k+p9XQFGVX0tYF7V3WA1jYfN4cwFXvXpYf8I7OE0JhQAXuM2ULodEIJdq43jnStYqwJBUCOVMY+6ZZUxOJUpDjKLYA4+8BnYBdqgrR0XNmDrRFmdLFscFhP0hSI1puRKTmMKeeM4PmI6/i3gWg1BSComMJQoPN+KYI4l2MAl0Kjh6pJDThWFnNlD/duW7eLwneUjnVmh9dr1CSFL9uVf7q0z+Dsi02AkFqnVGDiUu4L3EtqhOeUnQGVVFpzkKF+OyFw/5hKrDZzYXVxcvh2+SU0Zfk/mQA73DaHe+uV0ruRgron53eBlsg31+oVDmRqmqAJmTo5AHGJohua6MKqJUDWQgJMpUM41DBzBScueVOjXTdcu7eKDOar/S2ZjdfblrXHlVEG0mWACN+AKYx60acFCeq7npeCYaoQIMNwBaK7Ii6hLVrlPU/wDwzM8EtYII/0C0xDe9I3gCTlnL5HR3GUy8III9Ztoik7n3rroL6mJGeBo9MInF9A7TLS4KxQCpRAAY2FmoU1pIRvVlu6Iz0SCweWJWOkzJmNIONlcx1xJhl4VVuniL2CVMKYcdDbqSlYDv7lo8l1qN5hLTKqRqM7EKlCzuaMapYDqKujCM9jqinxlPpCIr0bDXAlHKObM8KjpO/OoQMoDBq1hVPmbXe1VuHbWi6A9L6nr0k7qG3ZliqgJIVA7Tn6PEgBscWu4K/jK02OhqaEa/6j2MMX2XFQm38EZg42IjrDWgrH2iI4g4efggrMiRPA8qp4GaNCe0zs7K7pW50POWDG22e5WbI127U6F59muOJ47FKnB7dx2uOTYgd9eguAmKry4SItAgs4kYbLeUz440O3UR0Oe7rcW3KIilHS1ZLntWu8u3wwZ48w9AwwuPyaAg+LEOEwUt2gUbEGYg2lkoSuIujEA5IqcUj5olY0AzTZQTij+TCfYU34hQm2FVIYG6DYo4D+77tRObQS/W3/RcW3ejofra3wC7PLumEPZ7K/8vivUAw9nNRCvC3yJ1ym4iM+8bxVfcY3QbxfPxyABQ+b47NC2CC5J6p/VbgQPE/8xCZqAuQJrZoKqFl3YxqSojsa9I6wix/AjtzgP9zaKEMgw1heimhUqr/JA7KZAcVRCFMgJoddl3QjXJd8xx/Ed13GgeRVWW/M5XgqPfrKaq/BLHDCw9FFmMYP3wvPtUNbyGJQ6pQvmAA9ZqXK8wGkPslGoGWS3Wj+qJQ9Ux3EwWfBbWWZJBxg2+W04rmooc3MOhjLezjYODx6VUUJZVRYR9DZlfa9B+aN3fcG8YPVWT9EE5O+JYelzZstTwd67BRxIN3df5whW00JC4+D0YhKopjhDYfaPCZSeKvLbE7JSnxiuscAtD+iPaHUoX0lvl1oxB1pudiu52HVeX2bzRff/X09lcGv3iV+S2kjpDc9R2iPtP0I9UtdzDHfU42iDVYFsQN/TFCUq1a7Z1b7cqjV3hu8YgJnGvMBCirf5rjjeNU8eP/Hf9h0DrPF4utAD7UxTN+AX/Ey1jjirwP3ZXL/cSEf3NEdzDsdCiX+1m8f6+8m2MVhjOPn5IJN2fIT1LDerfbnPfVG1pSdfp1/4h3d7db+srJf7udoYg9GDk/RceC0PI3xCZalTvOezjAhjbb7Zc7d1vAd2Kk58Dgm/Sp/7x2/3vMtCrCG1vVfEzU5yRO4biojdcof6t1/80IdmwGN3yDd9ioeyaWl49tGpo/obhE9455B9hwd9YBc326dwf+I5duQt/dP3ffsVEK/bQmn0l1ox87xwe18X/c8tP6sPjWL9/egH/kuHd73jEKlP91pJ/loJ/SXfjsLufekX//H3CtWj8NvvftwHetXDdPJ3f+kv9mMXghlQvfpXvQ4+dkzf/ffn//437N0HCBcCfxEsaPAgwoQKFzJs6PAhwoAAIfkEAQsAvQAsBgAHAKgAowCH//79//zv+/7+/Pr3//fu//fn/vbq/vXl//Xh/fXt+/Xo/fXl9/Xw/PTw/vTo/fTk/vTg/vPo/fPp/fPo/fPn/vPj/fPj/fPf/PPp/PPo/PPj9/Pt/vLq/fLr/fLq/vLo/fLp/fLi//Lf/PLp/PLo/PLn+/Ln+/Li+vLn9PLo/PHp/PDq/vDm/PHn/fHh/vHe/vDe/fDe/vHd/vDc/vDb/fDd/e/c/+/X/O7c/uza/OzW+/Hs+/Hq+/Hp+/Dm+/Di+/Dg++3b9O/o/urT/urS/OrY+Ove9+rd9ujZ++TU++TT++LJ++LI9+PP8uLV8uLR7+LS+9/N9dvK9dvJ7+HU9dnJ8tXG8tXF+9Wq+dC498+u6c6++MOn97+g97eb97OX4+jy5uDU39rY5dbL5NbE4tPF3s7D3s7C3s680c3SysnF4ca44cW31sS4v8LTx72+jM3X27yw2rut0rOlz7usx7q5x7m4x7i3xrq1u7S6pbu976iPubK1wa2gtK+tuKahuKagzqWTt6KYtIh2rrHEp6OloKW6cqKempSdoIiCiIimnoZ8gYyweIK6jHRwjGpddm6GcXWOZG2jbGNtYH6fWmadYGaHUVSBW1RkPVSaPFOZPFKXO1GVO1CUOlCVOlCUOlCTPEyENkyOL0SJLD18PTpQJzVsLzJPJC5aLSlDLShAKyc+KCZCISZLHSVSHSNNGiNPGiJPGiJOGiJMGSJPGSBKFBtDFBg6EhY4EhY3ERQ1CxNBCA0zAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAACP8AewkcSLCgwYMIEypcyLChw14rVjycSLGixYsYMz78MVCixo8gQ4ocSbKkyYcmBqL4weJkQ48CYfZKOZBjrzM4XercyVOhETVnUsSsGabXn6MEkfZcytCmwKN/BJ4J45Tm0jCDDh0apKYg0jMI/4BtybRswTBfwYI1GnXtUomFIM0JFGiQHrRRt/S6MZCvV7OAB7pNCPboGasOfzh9iGIr3UC9Bg0kQpkJQr9/eMgM7JJj0cECFwtWilD02c8Dix5MAWnQ40BzJDNhQlmJ34I3/HblzLshn0IEWSD+oZr0U6hQ2Roc5HrQH7q9ZjOxndtgdSdRe/XobRLxxtR/CoH/NvoUci+9vYgcVHL+uMBTzOMblaxeYW6+2bnrV1goP3n0CNWXw20ItRafc5CgV4hkfxQF2Rdf7MXXGXzMtB9JoPFlmUXmFVRfQjl4mIN6G2oVn1a9mCgZQRD28gUTmAl14UhK3QegRZTluFdGW6Cn1SGQHCLQIXo8B91AEEaI2YwnVSdQiwJB9uFCRNxQJYEMGbFee6doBckpXaoY5YNJ7hUik00SmGSERxZ0AkFXkkREj9mdIhAkBvbymot8vjhhVKahSdFzEqoJZYQM3dcXRapt6VaX8e355EAw9oJWoIIyJpCV6m0R4ZoGBTKldVhO1OhBoBl4IJIEVedfphWp/6Yjny5CSVCbBzlp0amhDrTFq3bW2mKEVZIHa0UpuXXfobYyxSucr2bXobCTqffqsQ2lROiOTCD6pLewEmEZbSyCOyq2EwEXXXXelhmgriONZx9fnSKJKLnGokvRbMW26+5AkNGmKIZATdXQgPD2md5T+lokMK3CIspmdOol/BFYRYWx20M30GCQkvg1XNHD/toa8JWlkrQxxymLm6/ICoE1brHllhlwoSY5IdUYBhWlc0IDEzTbyzAjJLNelEkcsZ7R0Yayxx/xvNCbSjT6LEFnUmrZtUUftOGGEttMcY5BMxqSzwqZNzTXXRf09aQRn3yfxU3dZDBJU7DXqtBbt/+90IasdpFkwDDOnXJCHN3oEoF+BRwI234LpHd0a37RxR5xWIayhBNtQRVPYShLIBPTRk7QykgKfvkeMztJN6r73VB6Rt7xNhiAXcARmxZTwLj56/rKO5EJxO9XlF49DpQHHIV0wa/hZcN+YeMaTUD89Uwmrycc3PdOGfTAm86Q9dfX3luPeqnBPRxqOD13Q8L3Rm9GE5BPfAnmAxYIEz1qccb63BPY+xZyBkz1woA6sc1H6mcCFEwgAykoXm+ykzz1AVANRECY4YxmEApYym5jsAAQQnCSGszgAjVI4RH+UhEPeEACDUwBHFJwAP2sBX0AXJ8TwJey+AkkDKcKgQb/HhASHMxAITaogQIgpxAXSgAFB5AhHGrIpByuLwwZ1GD0BkPC0ERFEIJIhCDOUAYkDMQCIgkCGdDQhzb2oQ1nMINBEGgQF47ABA5YXwpQkD+zbIENVlwfyja4EDQIwhGPeIQjFonIRCaiDRwhokYM2UhGNvIRi+iFBnoBCIpI4JMZmEAYAFgACwVGNemDQyMowcpVNoJ9PCQIaMiQCEVichGCcGMiFpFIRyyiDb2QpEVoactFJMKNfdhlLzNZCCo8RAL1mwAKCpBDGXHnCmpoRC9mOMr1NeKVRoBeQsiQyEwm5AhnqKUjgInGipATkwpBghx46YhEgIWOAonmNLu5/z41KICP3PnmDFMQAClyb5VhgF7WCgKFRfRhIA8IgQtcoIGKCjOdzhTmRBr6UIG8wAY4yAEOaoADGxAkEXxgIkGgOQH8GRSAKYiA7Zigh1cONAX8PCgcxMkQGzxAA0AAggtacAKhPsACGv1ISXMQhCDg4AJNLekMfnYGlQrkhfUrQRQDCQcHmBIwTBDoDAMQgEBSQoupOcgLXpDCXhygAnCtAAIQUEMfPICISaXIWnuxwgIgQAQ0IAINYACDXgShCFWoyUKcmNWXVpOPfdTJFPJgUzjk1Js7xZLwXoCDXogACXhAxCRGOwlEvOEIMh2iRmxQhF4EgAp+EC0mMFFaPP88wWNVMGlDoilNanKVe1E0i1LCSonfIvQGC03IBV5wACggohSqSIUqphtdVZQCEVSoQAjy+hAb3CAAbcDEdKVLXeleFwpTcKtKeWsCBRj0m/DVowm2w5kzxDeHlGiEGsomrxeEoACQKEUqerEKVbDiwKyYbi9ScV3tXsAiPzhCACARXQKvAsGsKPCCr5veTkIEIbydpirhS+L4FoC+nGGC+ljJ4lcSshc5GI8NXhAESAz4wq14hSxoQQtZvKIVCV5FKiAxwgdPxAZH0AAmbsyKHO+4xz8OciomoQEPJySaPaBmfrlX1hz2orilXIo1+TaGMgNxh4O8jeJA2oQlG7j/FTw2CI+BHF1MICEGL+iuDlIg4F40Oc4FmXOCU4EJQfwhAGQ5iDTLWlzupeDRVlylGgKAAt7wK0eYJqTiYICDG9jYzztWSI8HDQkR2EAEDRFBDiAwiQGzItQJGXV0J/EHAqDYICNwryrXV9Au5/CVKchAT64mnelgOs2TIQgORIAIVwsEFq5wBSwUMmhEmLohNshBIZzdC2hLm9rRhUQvfJCQaaqh0dwLQ0G5SokwFKDSOyG2dI49SIH8bCAhMoMqLiyLXrjCFrvYhS1ckRBZJFgVZehFYRVSWH2D2t8AFzjBEWLw6YrhBy1AiLnRne7ftvvdoLP3Fa4gkGLTe4Dt/xEIp20wiX2/ghaw2EUoFKGIUOxi2gehxSumO4kXxADVCIFBDFjucpjLnOY2x7mcX1HgSaCgBRM4CB7DUNnfejMMGYC3ToqiBCWMfOTFdhrZBqa9XnT2DKrws793EYkBAAAAA4jELlzR74McXI6dRcjZne0Ktrsd7nKnO0IynAo5ZvwgKGC01ddX3IIO+4dfb9q8M012ZcPg06+AhS1C8fYB/D0UtoAFLOpOkJ0PmdMJWTbmNc95uH8+9KM3yCsWDAkHkBshJpAhx806Q8Cw7+u9mzy96wMgk1KhFGrvuyLg3nkAKIIXtqhF7Emv9lKYUbcFMSkSkM+KtS//725/fv/0p0+Q7pdCSwkZwbtVuWUAuhIOvYjArXmyPDho4esmH/65QtSGtLfC+8zHfM93C7pgC7IwC7EnEK1QYMCUdwXRWf23Cv+nfAEYfrxAgAaIgKS3gKrQFYd3ECMwAgEARHCQX99UXGFAUAKxHfNnEpW2Pm/QBWxwBWF3acfmF7lRBDnQbL0we6zXeX9XChfYC7owC64gfXVneohgWAcRBL3QbKrgg5sHhG8nhLdAhEaIhAKhhOO2ED3gAAXAASnAA2SYAhxQAA6QAj2whmu4EwpQAfXHPX8UB+0hdsOHg0SgA56WCt0nEH0XCW8Hd5AwhL2QC7dACqggfQMRbkxoEE7/aGNp54dsF4gDMIhXWIiHmIhKJ2TidnsKQYa9wAGiKIq9wAPawYY9IAEtOBIs4GvcMwZMMHJsIBDJI3ZBwyk3gAlq1wuyUAuuQAq9QHNWOBC3wAuosAmaKBDdp4sOqGy9oIt92Iu/GIyKMIwCUYzHmIxqp4ueeBFsOAIfoIYukQEOcFlwgAU0WBkpR4voU3K42GrdJwuxUAujkAm0wAv4eIkDoQu38AmicIT9xgpTZnYH0VnwyIvzWI/3mI8FwY/+CJB+NpDd2BDzx4YfYFkFMGYjkWWBpAZasAXzlhvqMTm0yClDQAQGwAhzBwu1YAqaAAq1cAsyiRD1SAq1EAt9/2cJA7AQBKCS0taSLxmTM3kQNXmTObmTGaEAChCCI9ADjuYSBWCO3HN/YTd2lNELY8ApRHCSDmAIc+eLorAJokCACaELpKAJyOiLu2AJAZAQR0QAXnmErhCWY6kLZXmWaZmTAGARESEQSikBPOBblsUBI0ASIehYAHQGVDk0N9gemHaSGhCXQNkLdXmXm6AJNqmXBEGSbymZLkmZZIkQZnmZmbmWe4kRJ4ACCpABEvBSDhBKJSFD8GWCAnUFvDM0AvE9AjEiObIhS+AGXwmMlGkLdmkQMskLo6AJnCAK0LYLjMAQBgCcRyicokCcB3GcybmczckISPkSPzQVJ6CUJv/AAw5gQen2VSAhAVS3TZDmTd+0BTRogzSjlYDTC2JQC7IAC6LACaCgCa5QnARBgLzQCqIACr0ACqgQc4SAfgAzEHpzn/m5n/35n8apCwNaoAeaoLtACN3ZECnwB/FRCHagblv1WMIGEjygeI/WnoynB1ggeenhMphWn1zAAKA3l/yZCabAjw3ZC4wABoRwoJqQiLYgBnKQEOZhowMnoTrKowRhlz8apP1JpGKQABOhBq1BF+HBFQVgnlcUZh8RmNnkaCsaaTJjcpqjjgVhBIqwC6iwn72wnKF5jbwQCQIABgLACPWICjIHAFUAHR1yJEUQAG36ppwQp5VJjHV6p3n/uqd9+hBwsSKR8Th2wVUpIBwNlBEpWoLpRlbmSAm7YXK5qabfkgVpMHdw2gs6Soi9UIx2iqd6iozOGQAQkASKszBHZACniqMCsar66KqMGqt8yp1R9xALMhCu8Ti/pW4EoXUUwQMdQHWL955agy/i4jIR4wUDYHOjMBCggIy8oAu4MK68IAuEAKQCwZyzAAYPgCWl8gIAwK3eCq7iSq7miq6UCQvraqXpIiSRER96YHVjoAYEezUPsam7h1958JHowS+5KR3fkiRVAJxnaaCf8AmbYAoEyI9vKgqZIAqi0AujsAuKEABQwxAEQLEv2QsXm7Ebewsd+7EhO7LLV6zG/+qv8fEH7nlfcKAHkpEVhaCREzECspmw36QH59GOJTczgFM5XtAAlmALmfAJAnGxH0sKpCAKyrmch5oJqIAKA1ABDyEDABC1U1u1n3C1Wbu1cOq1YHuiE6EHOMsch1CCr1RiW6alIKouF5F4o1RijSAJBIE+2mMZW6AEuGkvX6AFDOAKppAJA0G1nKAJygkKktuforALaUAAJ9sQD8AArfC4kRunlMufl6sJmbu5YosSvaAGW/GvhyBWLLo+KUIQg3BvFgFFrdsLktC7lQAwyEO4yAOjNdMFUQAGrlCPBlq1oNC887oJtkAIJjsRM0ADBIC8yhu5zbu8B7oJ0EsIAP8AtxORAj+SFbL7aObYCP5auxqBAkLxu70AvwPxB8JLuHVYnwTRBUUABqhACplwqAfBCR+LCuDrhBVRBNeLCvUIwAYhwP8IvviUEHpgIEKiR2UaaUKSFUJbEYqwEPnRjuhRdgdhvGBQCVnrvSjMCd4rCqRwCWkQAHrIUwuRGw5QwieMwpugwmLZwmkAAAxqEaxhvtWEmAe1FYfAtxihkfK7EGV3q/mbBQNACJIgCqNQxVY8CpVgCBtQADx0H8n1PjkCAwAgxVR8xVWcxRswAEbwJhlRFLG7eO63FZDgQ3VzEEv8HkbRxL6yEFewBCAAAGngBobwTYxACGnAAATAmzT/syl9cR/6t5VbaQCALMiEbMhCAAAJEMGneBqqARYJa1xbgcQQFox3XBBgUhAivMdLW2wnuZUz4ABkRVYEUAGt3MqM08gi+ci1PAMusAMN0ABH0Abq9sMMARNnUAhbwRxRgVOH0H5Wp76DAAkG+x2KUMoDAb92csrsmLS+UrgOC8m6/MiUl8uYpgRXSRlLEItXoARs4BzEDKmWIm4FkRVFYbfPrL6QgDqjXM0Ngc3BkhfaE7zezC9DUNA5YtDijGnVcpW9YM4LY7hXYAVrEBV1EBqaHBN9qQaSiqzMIRArVnUjpr5bMc0TwRF5ABIinDwiPC52WB8JrX96AzhlJ6ld/0FHEbEZaSUQG53M6pYC59ZiIo0nhVAUG7wrF0EJDFG/N2KHMfrSOYK49ZnKAgG/wFHUCIFTrZtShbDVf1AhZ6AGwBHNVR0AkiFueCLUavAmN/0RHCHKHzEt9suODSt5NVjX3ay0igO/v9sV4qgQXaHV/eHVRSERK6AlKRjW+SwUhXAKl9ALhcAHamBNP2CKQ6ER7xu/lZDZ1swQd2weIZy0Ss3EcU2LdkwQwVIQOAUWKRUeXb27RdEDoPhBrbsbbhEkh3AGSOvYA+HTapAdfxDZGuEZmJ3ZLkFB26zU9YvKT+HWSyy/Q/3X4dEfbaEasf1BX50QYK3TJ9IL0mwpyP8MJJAQFXQLFjidGL1w0phdEpttJAlxq7hy2sS9EIHdFSmoGb0gFJ/x1fqMEGqgCAfS0bodBngSJQCu04NtESnh1ieh2RoRHr1gJ3e8xIoAHGrQKBHxaB9EsBpBt0CyIl0BJMm8KnoyCBXSt47d2Jwd36X9EEss3cjx4kdRIeoS4Yog2AfxGft9EWpQ4llh29yN1WeNJyI+CHTMEIWw2VPN4HicECrO2QPx2ClVEKvNBx1sx1WuHZaC4wNR4iKR3QQhz4dAvtwt5P8dGX+A4RiR29as2c3N5AWB5Ajh4i8+4wYBvxmT4ybR39z95Xey5AMx4ER+3xqxG/LL5ire5Ez/HuH9LBDAkRxufgqKQNI70eOtqxV2sr7RnCJaUQhqUGkXnRApQNyGruTxaxFrrhCZrQgrU+gGARxFXhIVMuApkttAYicrIukX8SYzzuYD0dhwjhCIXsrEzc/X3AuQTRCU8LsyEt/XbRZbnduMjhC88ukMcdmkPtXqXeqQju0FceUtLr8aDhgTXuTZgetA3LqnsOa/7uQJgeJ8ewltrtkdzAdUHe69YR6nHSXze0AnQejxjegV8bvrrgbrHoxSbu9MUSEdAibZzPANyjAnwSsFHxJY3RAdvDIIvxSLzfAc3/EcnxGfrucjIfAA/0NWbRA8gPGBoQh14vEdDxKF4egL/zHxpv7mQfEQGiMQqo7nOnHlTHMQVtUQhtHJxtERPAHtqO0QHSwjkM3zhLHlTt/qCq4QWXPmDwE5bJPsdT4SSCu/RTH1BmHvGc8QfBAUQCQQQrHjDtEflJJscAL0V68QXLPfJa8Req3z/XzsF2/sjJICTsEDQsHlDPEgfMM3+GsU5k40BnEtxE4QNH8RQevzCyEUO18RXP4Da2iKak/2kt8QgNMgH5YQJO0qSV/qjv/4qL71VL7oij32CwHZPOAWGyP4CbHVBgGxbx8a84u7GZEfixHhAm/3b67b4dHBnY/dll8UqBP7tI8QHYw2NaEYDBH0oJ8Q1nIqjX/Nho4Rpf8ctAVxzDPv0X89ERVC2QQR+Ba/FrwPP9RvQCPyMqFu+to/3CIB9lMf35xuEXygM2h+3zve/ADRS+DAQorCCDw4UOHCXj8U8mHI8ExEhURu9PojkEWvhBEr9aoUkuLIgR9LFuplMeINlCVDvuxVSE0viCQZQgyTQidHmnx82lRk0CbFMWH+THQ4dOUNIr0CDdyoSKBJhVRFKrWZ4sZFhjS4gqQasSbWnmN7ljXLUOpMhGQF/kmKlc0WlVubbsk4sGPVhS+vYg1Ls1eOkUwwLgxa8KHbgT4dC3z8+KbTjGcm7qXohCDWp0y+blXSy3BegYoClwQ51S/gwGG2Ki1UyHH/7KAzfzIu+/Cn5IUtB04cijnQcNEM4wr03GuL8uJPB6aw+dfv35FhTapkeNFwoEF8CgYNGtO249uQyZ+niJ485F5SnfaaaBk4xfjvBXYZ7rwwkS1bLm69wbnjyJoOJoo+ukoRJpIbyK4bDCsNPPBaGm89tM7jDSIMd8MQN84WMgG+P5Zjgr9emCICu4Z6yWMqAguE8SqYfLPIrqaQe+qP2HZ0z7wNfwQySPR8Iy4m+Oaj6KkvGGKiyF5OGGi5gUpMUSXSajrNpcBiLNDFj3pcCMImMfIJzPYqFDJNNX9yb0mB9CNJScYykpKuKlM8sLrUBjrlFLC4NMlAOhmCc6SW/9ZENE3fBvqi0SWddNItFBTSj8o7byANOhcZytKjGBfy08ObEiWVPNpEHcrNgSZ16Aw6F7yTiBKlLE01TgcKRNVHcQsPVLdKTZQ2M1VFVaAv9oCNuQWpXPDNzaZzyT6GGsVKwsQgOkMNxYDyEdjzdjyVoUGKNZZYrNgicdlm3+pF0z+hZcxcaSOc8A8+1Mh2W4YO9Rbc75LsRV6yHDW3YKXSXfdW1VYj19iIFBEWYojUmGlRwS4U0t9eCQ1YYKWoJQlZhdxEkiFal2UoL+kMZLThLwpNTEKUKI6poBbVBHfjiL7oQlSQP3bULdKipFUgNhouFmZrZdPWvW/91ZfjgP99JlbXaR0VGc5CsVquP1ozCnTPOJF2GGbaCkKJD3s1NhPXXvbw2KZGRR4I7p8ZJThJOFewyaGhSUIwtU7JpuhlxCDWeKSt3Qp6IWr3oJvguCN9UzO+lVo8z7CdJTxVt4qMm6TGU807IsoXwkugy0diNUrF29uUunkBfrtnlwt1LnTR5S29boKRxT3ziFzFbKiMhM9cds4/7hzVu4F2c+vTmVOuv4WAK34o4J4qGnUje5u9+eZ1d7z34Cnqunvqv86eMempf8viN4X3XPypGe99oenXl/IP///33xm694f2kcRd4RMIwhL2Okoxzn67m9vy5oe+BPYPgP9TGwBTVkD/xqghL3lpirpKhDmtORArHoub3aKnv8xZr2gX9N9ZLniYhRCQcLJhl2hE2JS/6U1/8ZIc1o4FvefhqoVesyAM0YLBGWbkODYkl0N+MpOZZKREKKOh+t7iv/yI73EoBNn70Oe1gcCwh91KS0Z6eEYP/QCK2TJLipo1tAGycX82sZsKy9c4MZoMiWWcYWMsJEi3uJFsYSiEpn5gmR5ugX4xtAn9iBhG0zWQaC8M5AMFYsgo9kJbmxRIvqqXwIh87UMSLFQQS9dHS9ZQg5okCRTJpQY+hGFSApmUq1wXkaPlkH/KcY4WJSlBIxZMYJmEpU1kyZiNJEVbxQuDLkcUvl5m/3EL6rrRFeGHN/cVLohlTOacODiSAT0TmguZQywVsiwTecYisoKQsehGk/9hxH8+kZ/jfOe2cOJmnGRZ1IBENJRASImdRHjKndQ1rRwB0Cc6kgobOyY5UvYzmRuJSBhw0pZeYJSjcbLesriCIjkiJ541bIy+6KdKi7aRD5op1kEOsqgw1DRlIA1piRJaJZRd8aTv+RdKR8JSBLaUIj9IS0y1pYaO1NSpvjRd10RzI1nxVIQRSSe9eCS3bxLTfmc4Wnzkw4ZqalKj+bQpRsqqkD8UtCICqaoctUmS2OhBD4kbKkWL2rBezsVrAkSiFkXl0YhoyzsoGUNE/rBWoy3vmv8mlesCOQY1cHm1XF2w3QOPFtgKCnY5PwCtqAS6EFruyJNImqZiFSKlzojwpxw7rF3v+h2Jig+sgA3sH4dC2IaN9l5suSviBIKv1KaMjgZ1rVL4YNfvIC4vztEPGRljmV6wQT6ctR5jQMtbTWaEYuNBW2VLCcnjce6qQPlObOxVyQlGSotIxG1upWtUUWXruxXDIU1ig771sgdO541lfzH3QxfKN7u6bSN9KWJTmsmPjXhBSR7wySQsMlBUBsawaEE7WgUPxCEOiabaUvbeP1hLZyaVLI4aJt8Ot1ghcSkZiQshW+a25L+SHRNjDOxiHi9kBatDyEQerCM9tEjChz1YY4V3iToMZxdpHI7Ij3uMGyhjZMYDKXIhjkLDYLKWyU3mrIJ/LOUpFysp/dFRGqXWwB3br8pl5nHxwlw9wYoZyHDGc4ffnGc+963PfwY0Sfa8yUEH2i0BAQAh+QQBCwC+ACwGAAgAqACiAIf//////fn//O/6/v7/+vL/9+f7+vj89u//9ej+9eX/9eL/9eH99eb79ej+9Oj+9Ob89OX+9OD/8/L98+n88+n+8+j98+j88+j/8+X+8+P98+P989/+8ur98uv98ur+8uj98uP/8t/88un88uj88uf78uf88uL78uL88t368uf68uTz8vL08uj88en78er78en88Or98ef+8Ob98eH78eP78Ob78OP78OH+8d7+8N7/8N3+8N3+8Nv98N3/79f/7Nj97tz77d3/6tT/6tH96NX74sn669v669r36tr349b349Xx4tLn4NP83c7128r128n22cr816zy1cby1cXo3M7l1srl1cb606n3z67lzsH7wrL3wKL8tKjxtIjd29vhxrjew7XbvbHTx77JxMPTwLKXwMCOzdbQu63ctJ3JtK/HurrHubnCuLK8tbuvuNH8s6f7s6fwqJDErqK6s7W6p6O6p6LQppLQpZG5oJa3iXetpqitpKGjqcR5pJuZlaCkinyMiqSliXyjh3t7h7+OhIl3f7SRbmFvbpNigaJbZ55lZ4FjXGhRVYNAVpk9VJk8U5g8Upc7UZU7UJQ6UJU6UJQ6UJM6T5M5T5NHSWY4TY81SYsyRYQvQn4yNlkwMk8yL0clLVotKUItKT8sKEAsJz4qJ0AnJUAeJlEdJVAiJEceI0ocI08aI08aIk8aIk4aIk0aIUkZIk8XIlMYIEkVGkIUGDoTFzkOFkQSFjgSFjcPFDsQEzMJED0DBywAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAI/wB9CRxIsKDBgwgTKlzIsCFDGw4jSpxIsaLFixgzatzIcSBEgTZCdhz5EaSSKl/GVFEysqXLly1ZqDxog0kYOjjTpFGTBmcVmEAxfqzSM6eaKkxKlgw6kEmfp33GNFWTM4uSIwWr6PniaynTrwqZVK1SJcuYommyeP2qpw+aO3fyzBFLJ22RH75+4C14hM5PsIATZskTJiGTLEWrrF0okuJTuHfQ9DmUxteQy0WG7DVYhU7gzx59McnDteAJgzay4JSKcLGvI0qYMClLFunVg48hoyFcJPPlhWlYg/6cpzJWh0T1CG8M0mbRPNCh45yOM0/OMFWOMDnUJ0/cPG/z9P8uwnKh2OGAIYbJ8/r4wtMCxebJQpAoneh0wnyhf7WIr/KvKfFEFmE8l4cn3eXxlHd5RDFEQqUN5Bd6gBX3mkVa+ZWGdGkBaNARTyjhQ14HMfEFVCg+RV8aC9LBhC93xPFGHBEi1hWFQQ12BA88CuSfLzxEtOEdhQ2k15FH5oUXbFghqRlWRaDBSIpPqYFidHnI+MaWPyqhB45M4USiQFjEYWYcYXio0BdoXObmZgftdZtBP2SBRR5ToshInpB10QV0W24pEFYTgvmSEnn8tJmMZ8ZB5IgNafbgD0E2NGdBQ3zxxYFQeYIgVNF1EVegb2xxoRpqGPrSpk0KNCOpM8L/xdBxSFbaEBPuEXREFqodwogne14JWVxacimQajeq2hEdd4zpS7EzNgqeQnslOdGLCLG0KXQIRjcsdFuQ+kR8dLimbEU2kOaLDw9iAWu0Z3oHJ0K2SqSdQoNFlyeo0EH7xkB9qXnuRaNZNsSI4cLaqJlwCcwRrgnFxQgag/m6569ZvmuZQIUOfBFEY4j3oKvvLswwGkBhe9AQdf334H0MZgzrFgf7kp/HQvnS0xA/FlGyyWaK52xHuTLEsy9PDLGbv2/8phPOGemRxtECMQ00YSO7ZMMXZBW90IOD+ZuZzp5BfRFvY/vy7paNypp2S1WokZKmKis04mYyC/rgTWZb/3QEe76kvTa8jgYOqUuIzcbEGKlWlPdAfPdNURWAjz04vM2+/VLcOo3htUNPZByHZUVELrlEg/mX2Q+XM4x01iMdoZ1stJ30E1myOXwQ5TNu0ZvppzuU+hQGt565bxzZXhuun0Ok3fK6X7hpHL6XXnbwDqkhdOBFMB1r4G7CTtHzSEFcUWxIKRQX98Bjv5D2PQ/hfeaTzhvRCUrwav5GJzGhO9pouJ773re9wDHtDtUTiP0acposZAcmR+iargSSuTsIcIAJgd9AugeryPhnZHqZSP6YAJ+gHGZczkIDGopwh8pgcCEhK8ir2HYH1YFwgQjZ1V8CQxYlVapZhHnhQv8GMxDizTAOlduYkpDzhegFpYch9AWb5iPEsOSBeFMg3ha0hMDeiK8hR+CaoXZIwTx8roqDUlcWiOeLLHkQeRJRwhfqRqGTDMoXu0GjQoK4xhV55wle1MxA6lWiLJwRPSh8TR6cKJESKMs7RbCTncwwhikA8jJwImRB8ldC03QSMCuRkAsvUoJSOlJV9/EFr1RpBjNEIZDWUkj+DGIBBjABDFkAgxV8cQMQAGUHKBgIEh4omgtSxJSmNBQRp4AFLLSSkr6p30J2hRCilC8N8AGBCSDAkSDsIFu+6EEwO3ZMZFrglDhKwyFKk4VnmiF8sURIEwfiS4GwoA5nwAMe/oD/B14h4SVBsEIW5EBQOeAylL5YQ2XMlZAJ+MKUKXgkeCbpTiYM4QhIopcv0leQLODBECANqUj/QAYa+EIDGvGoSFdqiD+cQQVVqINFJmDKBLDADIYqGH3G4M5Whs889CGIFf4QUkEIAg8F/YMgikqGk15kqEX9Qx2SulSQCuIMeaCjQ85ZghQkoJWG2hBLptDTVlr0YD44nEG+kCsrWPUMS0CIEcRAVEM01SJuNcRV43oQJJAhECD9A1cYSkuupuCmZtAqcdLAkiqU1aeXSatBRtRDgUTAF0v4gxwGAoF6msAEGuCmQOga1wRM5LKZ3exAehAEIATBF0HowUDIoFlj/zKEBCToagF4ClYKsWA+TyDrYxMbWbWSKIwK6UECEpABEICABBDIQAZMK9pu8ogHQJAtEHKQAx7sQECqtO1CcOtVxD6TQpRTwhQca4ZBIGIQ7n2mD46QVrXihaMEuawvcICDG5zABPk9QQ1IkABumjYjQDgCCiCgX6wEIQhHAMIPxkU5whqEvBdgQk8ptB4lFMEM723lIET8XibMF1JBWlKEChIC1voiBN1FwhKWgIQIJKACJ11uRrDLgNfIBglzmIMRuJsDXwDhCTz4GyMJYoEmX6AEFnhsAYaDkxyMYcQsEIAAegpfEY0IUnsh40Ai0AMILAAJYiDEIjrxiTYvgv8QY7hBc2dw4IoUeaOH8EQo9hyKT3TizWIgQgj+UwByKqTJTU5BAYbrizpXKAxMGLEZWEDpssJXsVYBEkFCcAOd+QETpQiFKEhBalKIIhSlwMQeLnsD/U7kBP/UwydGEepRl/rUqd4DSw5AB+EsBNEXuIB5ezoGdFboC/BtJaW3XFZEmCHJmn5NFnh0Z1/koAc8qAImQjEKUpTCFKkIdypM0e1RhGIRWchAqyfCAyQU4BB77va3xT3ucp/7DAWowygPjWhFa3i4LHBoYBKVbGUP+5kjvhCJyuKsHATBB2T4RChIAW5XxOLiGHdFKkpx6k+IIQRBGLRDcoAEAfjB3BT/T4XFMX5xjXO8z2Kgg0wZimgLXMABBy9rAaAMlr89ob3DdScifI2XoBLktWL4hLdVHguExELjo/a4tSMCBF+woRRLt7jToU6KT+yBDgLgN7At8G/3IuK9IZ60sU2Y1SEUfLhDH5oUc/VaNnyiFKVQRSxWcYpTrMLpqvD2J+hTbYXk4AheuHve9973vx8kFqrA+yf+8GtEi8ACi44vl0NcABaQ4CujUYKAyvB2EcN3DPM10n9W7NojYKLbekcFLXjBC1qgAvCiGAUmYouDheAAwq8nRexnX/vbP14Vuf9EA24QA4RYXtEgfmbOTy8QBzAl9CwpQhlIf/azjxj1GK3W/7HGFIQc+GHiqfDFKm6BCUAAAhO3cPxBUnFqP7R4IT0wP/rVz373w1/+BpEKpBAKfuALNeB8TpZ50ldpzTYGBZACH8B2oucjRVAFY3CBYyAib5JRDrRaOEAFnyAKpuALqHALhzAAAAAAA3AIt2B8B2EKovAJVNADsoUQPfCBITiCJXiCKbiCLZgQMPgJTIBbzicCCmhwlJZzIDYGDXB97OEh4+EmSrCBSWJ0sOUL5yd8q0ALmJCCBmAAKYgJttcKBgF59XeFCPFaWagKW9iFAPCFYTiGZRh4BLgQRvh2TCAADNhsZqCHQYEoK8FGvjAF4xFI4YNJUqRAPNADSYAJIv/oC6fAC4Dwhl4IAIDQC7PwCggBg5hwBPl3ENfmeo8YiZMIhpR4iZm4iaKACSwwAgKHEKWXh0HnbJ0XFOlCFmEgiIV4iPAkRePyA1WXBftHipR4ir3gC7kwC6zgCq5AEAIYCvTxWgbxWsJICulHjKYIhpeIjMrIjM44gD/xAghxh5IWdEJnBrUIFA1QHPkTBvrBPYUYTT9VGj9ABD6wBxOnd23ohabYCbsgEMn4Ct7oC2YYCnuAhgXxWvgoCvrIhfyYgv4IkJk4kJAXal+SEC7QASxQekE3Yk0YFIqmB20gIE+ABe64H+DDi26SiJZBBL5ACKg2EDuIgm94CMcoELj/gAunIJDNKBDmRggIeXQvyW0yaYI0aQA2ORA5uZMD6QuhBpQK4QKdx5GWho4twBQl0ACtFFxZ9COaoinEE01JUhq/sQgUNxCsMAugwAiEAAidcJMCYQu7AAqcMAsDiXWLEJQD8VpmGQpoqZZs6ZZw6QtySZd22ZOmQAp5uRAwgHPwVY7ulGx6KI5AYQEVcAGtpF5ZFJaYoUpfqSm8Qh9h8EEPsgifMIK+kJag4Aiy0Au98I8FkQu+8Aic8Apk6AumcG56KRB8eZoCoZqs6ZqwSRCySZu2KRC5uZgL4QK+IABX1n3dh2UO8ALUSZ0wIQIOwFtmwJWbGYUCwTMTKBBp//ED4YMAfqALp+ALrwAKkWAJs7AQm+AIdckKJagIBLAQB3Ce6bme7fmeChGf81mfASARBbBbGMhTeegLLuACIiACFSACr9gRHuACw8YEmxmWu4iImoEdBuMmCMAHvHAKzKgJj5AJyIgQchmfmbCTAkoQPEApAvFNBwCiIuoKJGqisnkQKeoIK/oKLRoRC1qgHaBlBfoCHnCkHiACLOACEboRE1oA//ZMF4qh8vgbKMmLIECjavkIkYCjKLoLmzCbdbmDAVBtU7gXMqqloMClXqqjYCqms0CmEwEDHdAADXBYLBBRSOoCDmAGHdCkG2F9ZVUFmzmI3HOIAhEG7OImP//yBGLQgrPACb5gCZcwCzlaELYglyTqC5rgCpHoB/c5QT3iCw/wqKgQqZNaqZdKEJm6C5vaqZ96ABShOASxpw6gYYqVES6QYWVVSRcKj/DEFeTZmeGiBV6wCpqoCb5wCY5wCrtgC5i6C7twCppwCZFACaDgCrfgBkaAFVihBHcgJ2kwA8earMvarM8ardNardearbzgBrIqEXQAFXqgBi+SAvh6WOc1Ekc6AcNFqL8ahZgRBuHjH4HCBRIghqdgoszKCek6ELYgm37gBW4wqY8ACsroBWhQJEqABnGAMjASBgoQAArLsPL5sHEpsRRrsRjrCl7weRExBt0BGQoiFSf/wAI29Uy5WhET2qdBhwUBu4tF8AWMqjZbwgVv0AR+EKImSgmUMAmwgLK+0Asn6AUDAAjxCQq3oAgBMAV2EBl38AU/EAZwgQY74AP5ybS+4LRQK7VUOwBWi7WOAAq6wLUw6xBtgSUW1Ad00AAysAAbdiMWphAi8AKI5V7wlXYAm0UU6EVSVLQH+wZasAK2qayTCgmaUAu5kKnQ+rZxuwkXywtjIKtJwB9GghVBkgGU2wqWawmYq7mcO7VVe7WgCwqiG68RsSDeAhd9MAcCEKVm1RHOmXYId3autEa66LhEmxlFkDBHCwcyAAhvegkWuwm1IK3Smguc4AYr26XsBwC9/6cQQQIEAQAIvBCm1GsJj2C92LsL2su9Feu9XUgBE6G73uIdfcBePWWBF7izy/m7WKZlwNteY4AFfcRGysszRfAEsIK0WmAAnbCa1DupvpAJnIAKqwAKmoC5jaAJmSCfuuAFCGAkmkQQGQDBEiwQllDBF5zBG6wJHfzBnBDCuJu7CYIf0dEHj1UGOXyREsGkkYaE05cqoZm8K3Q074K0TeAFt6AJjjDBlhAJjvAIkOAIkFAJFewLkfAItwCqJUwvB8DETgzFUkzFVozFJrrFvOAHATC4BZG30GG/fVAGwwUZ8+rDDuECWyZpyzZ9gxAF+8ErjBs4YZAFCuy8kSsDbv8wC5PwCCu8tpdgCZQ6EJIgxbJwCABQgxHBAwTgBrLQyI9MCZE8yQJRyayJySowESBDJTkcdDycw/5rEHoMdAb3WO51B1MQyH1EH2wyHkabxDDgBhrsCJEwEE5LCQKxxZEACpOYAewGWwEgzE5czAJxzMnMpcwMAB9ZEawMHeZoBljSB7FcEFIZfd88CInACHSQy6HZzmjAFQv8y5ELB0bgBYywCZqgzJGwz1x6CZuwCW4QADjwxS7KI0jyA0dAAPaMz/rMz5HgzwAdACXwSRLRFimiICQGnZL2ygpCETCwZc7Wkem8J54BmlkAmmwCtCTTwFsCBSvgBomgCf880///3Ah84AUHIFni+6IHfSRDgAEHANMyTdM1zQdIEAAN4MYJwcp9oHk99V6DEMd4HBFZBmLEa3qJACwXAwhc8ZlfMAUq5AtYsNIsjQU3oNBuAAiPyb0rQAA5YFyT1dNO4iY+gABordbwxb0swAQEcAHMYRHb0R2CXXB+LNhiFhEv4JytBNWPiQhafTGecAjrfNJfiUdhMNYGsQXh4gtSYBlCoAMPQACiTQAIgAESNqyaIdeqrReScohCQAQPcACyfQBMIAdpIAAWoNQFsdeyIRBVwB0KUo5JaMuIQAc7ZxEvYFplkAjuVQjOXQgj/SuPTRiUrSmWLdYbFI8qiUkHTYWr/z3X240ZmxkXXMECGGLRClKvovEUkKmHexiZZVAAV2kREAEIifDchfCYzj3SwOIpjEDdlJ0FGyvWzdS44X3g4d3TBx44UiAFSrAedGAEyTKrN5zD4uwLtCzEtjwIBUCZ6OIL9o3fjznihYAI/B3Z1rEfmqJC9NFMBQ6PVYrg263gvNgbhko8dMAILvTXEhEyWGLhGhbSz6SHwwVfHf4xvtAGjADdZ5ffI/7kJR7dh1Ac+xEGKvTVJk0QzBvjMh7evnwsQbUeFiMVum0QToEl3MEd3VEGQv7NQHfcGMEEjJAIdE7nTv7kUG7iFzPl7+yO+qHiuqzlXX7gNj4QayQQX/+wIb5C54ww1Q4xG2MwB3SgB5ReF2pgFpOhIHSQ4eYIXxsBEXqw5HVu5/h951BeCIdgMVNOByqkH7n8BVhQGoUaODAej7aeSFPQzoi+GxZz34zuazlkgWog6ZU+B5fOBOZtEi8CCHmiYZC54QIBAxwx56Ne54hQ4iKO5/AV5XuS6t7xzqUx1gasy1lkhQfRzlZIIPdhMXNu4nQOLCVigcSuBzihBiqB7ANBabPBv5HOOIyg5n0A1RuOCNYB7B8u59Vu5yRe6s6t7fu954cACNbh6gLBuJuJ7oJ86ARx0jeRB4DA7tS+39GtB4sz7JRO73Rw7PjuCywQG/vOOKgS8zH/PwZ64CugEvDR+ZhynL85o+TQTeqmPgh3zvDavu2MDvGrXrYn6dWf6Y5v8R148tjWzu1IT+lzcO8FQTv8LvMzf6CMMwaAQCXBwgRsDhVQD8tIHuo/X+oLH+V07u7X3vAO//PR3e0/fvd4P+m/EvLOfQiJkOoRDwj1OgbMs0mQfoFcn/hd7/VTniJ7IhUKksM/fge9m/aift8MT/dHfzGcD/RF79xnJ+UoTx2kPx1pEOrtjt8Rb+xIkeyD8jwHqviIjyowP/tef4FzkOqO3weiAfAXHR2HPRFqX+elPuqQ/dic3/mYP/dCr+f/rgdz0BM6Mf1FQQfMzghx/9wR7x6z/0MWGDjssk/7tl/75O/1Nc/5kzElvtAH+9LN4iURc3D5CV/nyQ/0+L35e4L5z+3wI30Io0/6AKGHEaNEhQwaRMToUBUmSpiMUaOmzcQ2ES1exDhG40aIajh+1AjoUB9GnkqSHFnS5KFDCvvkydOnii+aNW3exGmTCcFEPX36HDjQ58FCg4weHVSoZ1ChBQ8iPapUoZ40dKymadPyYCJESz0BYlKlCtaLFTGetQhSLUg1h2L2OTSmTx+TJF2SnNtHzxiaNnL+Bezr52CmPAshMggVqlKuiQo3fVroUFHGgMaE+dI20VGWhfWIlViRIkW0ETuWRm16DqO5hzz1Wc2a7v/IPIeYBMYd2K9AxkAHmuxJVPHw4D27Oi7c8xCgzUaVHpoz5tDmw4kO+WqpfEyVMaO9m0V7OvVZiGMA6ZkDs25Q1y3z3LbpN/f8mjwJPjb+dDhxw0SXOv4KO4ISs04pxga6To+CWNrou9HGgxCtNszTI4s00KiNvZbcoiONMOCjL0SaxvBkqeSCQ6yo/fgLTkWDnFLIF4GCarEr+xJcEBDuHHwwQh8ligiQC9FA446WVkLwji/CqCoN+USkb4ymkPvJwBVXdMypyCi7boyCWqQssUESAcSXNhbcqzseJ/rRxwnTuwMmlUzypE6TYLoDjSXpOALKEJloicbBCrpyOIP/BhLTORWvA7TQpLpE7JAJ1VzzuzYlHEMPOzfllFNG8vAljS+gfPKIPgMzD7LeVHQ0qd54Cs5Vo2zzhdUrIUUkLo3mqNRSIC9NCxD1Ou1UoTyU8CUMNfwcyyqrRg1sukEJbXXFF52adSZbV7RtDEQQsYzSXr3jFaMeUesOEL+q+IIOmN59t8OZfDlCiS/SENGGZxtSIgurkM2pDVgH27ZaqMpIiqBZ56jVUYNoYinN0MYlTaOKonuI13Ez1QNZgHOr15d2Q1QiD3xxCoOOv7rqrUqDC0WYUFr1KFgxXRWalGI225hjJiaYYIEFX1gYQ+NezVOZpiKKUGKIH56m11R6/38YwpcttqBD6PnoCAOwDnGSctr8XrbWxp7aYAKQmqFKJDpGwi2aYovmuO1JmtQwuldA8kRji5qWXnqIIQCn6Wq/6QAxsKro/YsJPm9i7jjjXCZ7sRaX0sMXtR1NhK+3Lc573Dm0tjvucfXQ8QvVDTf8Jr99YdoXJRDPjYljeQDsCNptGnjatau1MirH0jgEEcXELCqRNnxhJE2d2YzOF7FGnKmK0B2kUIkqlDhicMADZxpqX04AeHfF8T0VJ6rpmNcvgXuTvMpEDVYKqojVoAP1yYji/7DOojOdzujmi+2IhQXIst7GAKGGnzXEVDaAoN1sErIqPC4wursN7nLyg/8imE9zg/nWf8BUueYc5W03OcIXRNK/g9hIVzx7Hs9A9LOa4G0i1xuNjsTiQFMdIQe5c4i/clPBHIgPhX2iw8ewA8IDyY9sPUHKITIXNcbRSw+TcdVWlhKuGN4wcTUp2hxwSBrUhYUh3OvhD3NigyP8TA0nC8y9fKHGm/DgCD9IWV98sZOffKuJTgReCcdUpqqhkCZXvNZPBpKmMa4JYzVxoxgluSbzgEUs20Ojqeg4QYc4ji8SvImH+lQE9QnuDu3THCNa5hQqyW9++1EYZ+aTnccMZEI2pBivJDkHi/BMl7u8Hq+EVcAzKiGTOdhkDtooFjqAEidpUJLqslBImgz/bgoW3KMqa1ScKQ0lMb/LUmIYwbD04YSUdGDKcs4jEtB9Z5IOAqYYfRlPd8KJfVnIQjGNacwemsohVXhCGj5TzpxAE3bSG9UPZAe7PNaEOYzxj28GlSLhIEUq32TEF805BOLpAT1z8CjqwiXPd8bTpJPU2EnnySs95CEOedhOPsWyz3rxs15mHEMeinSHO4SBlDfxy4WUJrIs+KKopLwDHJlXnf75pnf50Y+iHJMi63QPMBz0xR0AMQdAdNWrUuzOScVq0tGM1ZdtEFYc4pRPfMp0n8Y0I1vzcIcr1LULPL1DTtSQV9gNAZ8H9cUPkuoL92lTS/w70bT82EIROgYQ/0vLSdWKEAVf5MGrlxXJhFY6VrNyFphtwFOcTHZJ0pYWNDDpwhbqeoUoXCFOH/PLF+4whb4W1ReCq9odVFZYiLIQOYIS26CmdMJq1kRwUUBuFOIU0vPoLy5482x0pcvSPHRBraI12RdkWtp74akLqV1tXYtQpJqsKw9HHcIXioDbqo3ML6vpbVNNBNzgmihLxIXW35RmpI+KpDOf2+x0BQxMNQjrClv4Lk/htWB43eG74WVtXVubh3LqLgy01S57BVdZgL0PTBGVSlDq9FTh3scxh+BafmsiWoVs6DF7CfCAZdxS1dYVwd+1roJDG4caQ5i1yY1CF45F2BX3FDPr1f+wL75Gk4HJVzLGeleg6PufwtyJwXnQkJS1LJqPynjAHgXEpw7sYx8DubXhTa6Nv/tSZPnFL1kA1RQCx971foHCNAmz5PhnHbc42HAJzlAtf4MglnR1wa4pDEukjKCLddnLYmWuf1mi06uR2dISPvOBb4zj7w75JnkIw1HnDNmsgiqVBEOMcuiaaTXjOMqEftfbMIseNXBHf4RWNILedkNHPxqkkVb0pFHLukujOdOb5nSy73yTnBoVdt/7aWVBFSixidnGNjYctq+G4zjEAdAbUudl0bOdTEka3M2TyK8FHFJ2dzXYbvFuants6TRjO9n3VrapcaJTZ3/v01j+rXD/q6ta5BabzNsWcm0Ujdmu6sEj6fovdHjda5OyG8zmbjCOsw3hNNf7wPgGebJfalucVOG8fyM1TfYEK+AOZK4OBq/BL221u8Jk4QzXw6Q4tlW8ocejkuyyxd0d7HfBXN4GB3KrQ750QPPba/qmCRawUJMv6Ck7IS6MS/Gq8XnL3MdbKJLNCz3rvaAurGK0eLsxXnSYb5ze9UY200OO3blqdN+ggtbUpY6FqqdsQE51uVqTzdOje9zran6p2NUp0vPwLO1fVXSDvS3vrnO84B+Xu9wZzFMMORMnNsiDylQ3+lFVHQ1hCHNjFPmpO0x+6Zhm9eG3LdqbP/7d8J4r1yu//1ozYz7zS6f7y4kUBuKH4Q52z8kRYCKy0as8DERSoVBaZizCZ77GsT885qP8biiHVuNITzPCfw/y4HP+9MUvvuo8iBvQg5rvxF/S808fpzCz/MRF53a3Od1to3chwtkPL8MJu4z7rkortqSLu/EbvAUzv/ODP9IbPX9BvqeLJvQbvji5l/qjEZdbMP0DvgL8MezLPmIDv0xTwLnbPCNDP+2iCXyCQO1SgjSYQMCAs7kaPfkjElATmTC4oqwzPgY7QYITwWKbtyE8M/E7wf0rvzxBP/grKhdkkjQQlSyQpoVavxDJKTxZwblyNppImR40GSk0vuBbuslzvesbwgM0s/8/S8IFZEAmhD8nbMEsYBJnsUM6+CvuUYIcuEIRqYLgexdRI5xQCUMpNMQBxD8FFMLes7zL8702xLEldMAHpC2josOquMOruMO32sM+ZJYxoAMOMRnJ+p70AjVDREVD1LF4Gz80NLPLS8A2lMTzi78qpMIozMQOQUU7rIoqyIF94sMZhBJawx9QgbY6Y58oTEVUXEU88UBIhEZOm8Um1K62usRc1EVDdBYp5EU6+IJf5B4lE8b5eK/MKY/QA5/ASRlkuUUP2UWrwKsrc71o/D212rzhi0PMkCYq5MY7XMZ/BEiuKaJw9ERS0YO64Y400KlREZylqYqPacd+LD4iocj/Zsw9eiS/zYMJarTGW9QtfwTIkAzJrvmBBypIEWGCKSIsjXCXJdETo0qqj0EWbeQaMWzC4gPE/oNEQJyrbouDsNPHtlqSfuRFkTTKkByVHtKXcWQ/AtIDoXGzLMiUPJgCKvyCKUCDNNinJ+gXbfSQm4Q/hZyripS8eWS6nPTJtOSbPBhKTCzKo4RLgGSSpJSak8TCg4yPKvAXtnS2rFQCrjSm+KuKoGxBaYoTNLDKG0REtmu96+JJzrsaNPDJN/BJigy9t4zLuLyINIiI4hMVZOohuwQMN+uTTKEhndhLb8yqMPiBt7qXOlQdLJAzwBkCDFkvUrpF4qNIDLmy3tSp/90MA8OhzLT8SQzJxsw8ytIAS8zok5IMRj8hrLc6AtNsiJsICzXYSIF0TXf0RmihTTsjparxnsIBOyLZAphwS7ekA5ByiyKhSOK7muH0yauRrVNEzlR8I1Q8i+VcQR8qyVBhShSCK4fQns8ICyWwGxtggr1ky9bcJyaBzVGhzSHIKzobxPgszsu8QzBDMeBkPl/otjeQzy34AizYyH/cTJFEjfTjzyX5Av/8IRnMFxt4q59hCDpAmx1C0FJhAjt7UdfEDGiiwmcjpaq7Ldz6qZSzGr8JPSn8ta5iPb45PdLbAhG1Usok0TAwGQj1TIyQQotYRv4UUxZ90afJARuQ0f8QqSm4stGw2ItLaqCf6ZN68UaF2icXhaYSpa3AqVAkLYIn6CslLTWRWjiWoIPdnNJRudIr9Zs4YZIfWc4bvMkXpNQyfaA0pY81/Uvp2aFMGQMzYog4ZQLd+QI7DcwgVc2pW6+sGhw/9TecMJKxay79kcL3VB1fWFQrJdG5elT0s8mI+FI1SD9JfcAXTMx9PFYlKEk2SgOCYr+3AlTSYgKuaoPSaqCZ8EaAOdV2uQO+M64ladWGvE3AQAMpSjsOHZJETRY0WNRGBbUxFdNarNRq7EhrJD2bCpl8aSO44lSGyBSuelPTcpwv8JjAVB2FjKYSfYLTG7VB/AutOteQYon/noK+0atSEb0aX8CQr4RXapxXZP0rSyQ5mpiXLDiCCIJOwqopJniCS1KCiSga1Mk5YmKmLODE0XOXjbxVJTnGaHvYrQqpXxOploKJ09MTCKyJjY2/SR3WSq3XesUNY/K8lKXR27ikJwCgsJLZmR0Df8kCB0UWnO2QotUuIvlTaMMNyxJar/KoDhnAPJGmKahEO8uuj61GkH1aknkgCEpZkPnL6aGDj0A7tvUoTDIm5vMXXXSXvCIvIhXUfVunhkMPd7RJ7OK8VdQup33azc0NmtqkvhURZQpbkPi5Nwop2dkn5msXOrCInH0+pXnVv8AQPbiKr1zam1xMXnXBzW0r/71sqxABTB8iMtAlXnrpJO7oDqqA0Ihgn7dS3fyZJ9TRQQl12JwIPRftWH2MQN59WtKyCdOiieCNoKktXug8gQgKiyZJRTz8y8OVJjpgOJFwOsfNiSLAwHxsWrul198NjHn53pl4Aq6UmvIlYHJcpswwxPNClth5X0AogzLwKAiWX76CXVJCLl+IAvtlywcsVkrlXJL1X5LhHvIt4BK+oAVtqKEavZCiCLSj3aK1CYfVWc192qok3idQShPWYeJlI38yJnZRHY8iF9qlw5xlQtV5PtGCwBqW26p04pTlpx2WYimmUb28F/R4kA5x0arLyVDDp6r8YuhUItSVThKe4kEzLl7RBdVL6sia4F8Tlk5NQuM5puM1qilAlR4p5sSTreM+9mPd6KetDGD62OMe+uNDRuR8mSNl6qdGRtlE/uOAAAAh+QQBCwC6ACwGAAcAqgCkAIf//////fr//O/7/v7/+vL/9+z/9+f7+fj/9er+9eX/9eH99e379ej99eX39fD/9Oj+9Oj/9OX+9OD+8+j98+n98+j88+n88+j/8+T+8+T+8+P+8ur98uv98ur+8uj98uL/8t/88un88uj88uf78uf88uP78uP78uL88t768ufy8uf88en88Or+8Oj98eT+8d7+8N798N7/8Nz+8N3+8Nn/7tj979397tz+7dj+7Nr87dv78ez78er78en78Ob78OP78OD77dzw7u3/6tP/6tL96tb86tL76tP86Nj74sn74sj469766db55tX648vw5t314NP738312sn12sj72cvv3M7m4NPl1sv71ary1cby1cXl1cf50Lj3z674w6f3v6D3t5v3s5fa297kzsDdzsDYysDhxbjXwrPHv73avLDSvK3Ss6XHu7rHurm+0bfAwM27tLq1us6uua+ktNiFyMnvqI/CrqG4sbW3pqK3pqHNpZO5oJS3iXavqrJypI2koqWVm7WejYqMiaKQhIx6hLmTcGJ6dX+Ja2Fvd5JvbpJkgZ9pbYlbZ55rYWxRVYNAVpo8U5k8Upc7UZY6UZU6UJU6UJQ6UJNCTX45T5I3TI8zR4gtRIw7PVorPX0wMk8lMmQvLEMtKUMtKUAtKD8oKUosJz4qJj4oJkIdJVIgJEgbI08aI08aIk8aIk4aIkwZIk8ZIEoTHEgVGj0UGDoSFjgSFjcRFDULE0ELEDYDBy0AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAI/wB1CRxIsKDBgwgTKlzIsOHCFrpaQHRIsaLFixgzatw4EOJEjiBDiiz4caTJgyVPqlx5cERElgg9EpSYEMoVM2PGQIHJs6fAES59doSows0VFS8JWkmDp+maNm3WNL0itKrFK22a4mmDZowVqzN1WfFD1o+bgVay4lmjM0fBK3jMgJ2L0ErTNmOuXBmDRi3bJRhpYvxjVo4eP3Lsrh3TpIaMHDlo0JBBQ+ASPFTpatY1hk+ahEvGSMVslaweN6fJrplCpLUSIzlkyJZNo4YuuJvpWuEjl2Hopmg6Egx6cAkUK1b26r1ipQnggipM65nuxqwSJUSMGHE8WwYMyZXX9P/O7VODLj5rdD1veOUOnuAJl47mQ5++1vt8nKa5smSsHz6HmaUHH9e9JlkNkxEkmVh4kFdVGnyot55Ddv0xBkFY4WGfHmngNEUTRkDxIW05NAHFGGmsMR19upTloh9dECEDQnIhWBlpDvbkmS6x6TJjRVf8gdka9rHVxI8+yhabiVDU4GSCSpnxootj0FDdf4lBoUcdYYRhxoJj3JEjT50tAVlkMiihyxRuOUSkHmZMURkNOdQA25l48ghFbE5Cpp0RuiiR3pRmvVgfl2F8EYYSlV2G1JgrNaWLkwjqUseldaTRhELmCWTGGq1lR8ST3XUXmwxQbHqqkjlocV6LLsL/ith0p9GnaJeTuoUjpCYtwQdVT06BKKYcAopkQka0Ril4pZaqS6o+CjSbEThFWJZAhgI4YJddfmGnLlDxepIZfERW6Rd13NplHdMd9KhA21Hap2xJziYtklCs150ROeFBlqwunrZiogQzylmD4o6Ehx4yBJuuupeGUYdnxxLUcG3y0qsLDDAUxLFSBv3YxBSdsRiwHnJUx4eiX7QsJ4MJj8RbDa0JRDC3mF4KoBESVFYQZRh3R1F/CpVs8pR8pJtoy7pIdtlOMWvk0m66tGYEDSxDnPPEemw60I/gISg0RVZMWNBh6I2BRyKynodot2Hosp0uu0adEblQJFtbt1pv/5000KVKNrZFXyFkxFrPbqohgPQpzfcX2tH9WUp2U7QwiAgqsXTL626tsxKPBe7sRWYvRIQSU7AGoeMtf5GdLmukR3nlDf0BqhKVbo6z556Nyl2zFVe0hBl6lf4zeDQA2hnrX7ymC1NJOUQC7eelcd3cuu9ObKCjMmvvRljxZYYZhSvU8JNrJs1y3EQ8j3BFE6RQua9rvmZb9p1LrAf3tXkf/EVjaENyrNAXhtCmf+l7GPtoAD2KXAACyDGA3a4QoSlgpwZZU5fELqUHC17NeybBClTMYLyQ0cZJz1JfHaqmhAZKzwB0oANS5Jewzqjpgq3jHLf0t6bugZAjSzARcv/2ohO9TEEvyGmCzwQyGeTV5jYrq0MXruNChqTAAFaIoRUSQENx2VAgrVnazda1v+u0BnkaswgMbKKFvDBnCSXURROSg0SvNe2ACyKXFKn4PiuqIIYxfGDM0EAggVyHSzokowdDhcb/gYaOyImjQmAwR+b4jFnf0cWAAtXCPiokBQnIIiCtYIAQJKwNheQeIjVYxng9SXAVOZFXJCm8JjBnU0Bb0HnMcB2pOGQCFwAkIFPQRUihUk31WyW39NA83PlOcGlcyIn4w5Il6AVQyBNIGfXgSYQ8UJTCJGUxc3TMgWhuh+iy3hSS5TtSNeRE5eOJFXTSNPTFTgl6SI8VYSj/TECqYATjJA8hpzCQKagLXXW4YTvrJLaFhOYKHbOKXugEGbntb0cLuaIoFUGIjmqRi7zqDEEFYtC3VdCZ8nJnQm5iR6H8SC+PqdSn+HChhTCAAXTgqDAJoQg6GIA4OaIaQdDVJWaaMaU2gpJBHqqZBdmEMrbRJB8keQGB0IEQdLCCAP4ISKwaIKCb8ZVcauq2fJqxncuCpUGaYAao0aVjM3qqDABDpIwK4Kox3CpXAakIN3wVUp4hmS60oAWuWRA7aP1dNAVyIlpaBQo7qYwR+LCp2ekiBXfFqgwFAM4Y9vSvYwKQEi5E2C58IXWITezoBnIi0PQkol+7TWPCIzuE/2AWr/0U5mfBqhkNkawLWugCcLWQWqQ2ciBNICtBGmAFnJhhCxkAwgdYMgNdoGAG2LVmZGCmkAuowKO5xSsDeKsZkQ5EuFqwYKgSe1z1KFcXH5guVpiTlud8oAQZEMkNDjKjkdkABXTLjG0h8Eed8vWzLpnemNaQiN6MwQ1dUK+ojPtDxkRrugL5AR7UsIc9BGIPZbCwQPIrkiBsgQx2SLEdzpAXr4VLFx4YsAoI2NGOIgcCxCSBjkObNl3E8AqvyQ47U4pGtzDHIGTYQyEOUYgmO/kQhwjEGU6gCxJjRAICSfKSnfzkKKuhBFfIgy5GEGOE8GADBoDABiDAZgP8Vf/HcHbQbgQ7hhi6IcjaURZSbfSsC3UMy1sIBJOZ/GEVB0LQTj5Dla+si0APuhCBULEdDs3kJqvhD18BqkFCwANTDoQE8oOzqMlDJK+5AZBQEJWQ91wpGpBQIBKQwBYIrYaWEmQJZUC0oq3sEEDTGmr2kg0T0oDoQIwHI6KOc27Qs6krhHO92dnzE/VCEAlUIdIDycAHpFuCbls51zvhda+vbYeNCUQH6NbBDNBNmSmcIRDuiV5Fkj1qzaiApgTNLbRdmdK5HtsgNshACYAABBfowgTSzYDCTaIDG+AACehGQbp18KydqC0j9K43XSjY7Ny6QVTaYfVtvvI/7GogAZ3/EogCEjABHyxc3BjBQRMkYAAFNO1Is9FBDghKQYxnfMdzcQkqRxberOq537HJgVxgO5AX3KBjTWhDIBpB9UYIAg2ASQB+OaIDJEjQCn0YRCMucYlGDKINR6JBFmjgq8pWpAK6SHYKRqDsuTQlB84OrxXy3O/H3EbABXlBKAfhCVGEQhSIN7woPDEIK2jgAzCniA0qU4ZLIP7wiT8846sA2QTUzSEVoDcXUwD0uaBnCUWPYRMS+zvOqIogL5guIjwRilLY/hS4P4UoRlGKUHjiD/CtCNMBYwjDl8IUpsj9KUrBe98LAgoCyAN8KFKB0MOZ9H8EqWZ4g/qrKuL7BrZC/7T7ntwzDcQGLwiCIWpfilOkwhWteMUrWuGKVJyi+YaQrhptsIQSXKL2yfd+8Td/9Xd/vWcIJZAHbSBvC1F9onZFH5UCPTAX91Zn4LVTHZUs/EYntzEGfnduN+AEjhAKo+B+8tcKKJiC8md/hucITRADLyB5R5ACnBAKAXiCKYiCK3h/oeAIedBNClF9Qhh6BrBX41V9VsEATcAH4KUCnNVPWBVyy+IWY0BQ9qIDNLB+JRh/rYAQXKh7oWAIumADFIEDurB+yceFXjh/YOgIeFAA1KcLQ3gBDABOKvBVSFgVS2BgKtCHe8VXdMBvNmIGR3IqFBcItXcK86cKqIAKqv+whmAoCGPYEJP3BzaoiK3AiI4IiYYnhqAnh0NIYP00dySgaTBRhJolQ34YXooABRjjJDLAVqEjAzoAA2QgCu2HgqgQC7dwC7GACl7YCvcnClsAAkx3EBxzi2nYCrvYi78YjMNoBT9gWQMxhEJIAvwkTP9EeiQAdz2Bitq4VeFFCE0iL2tyIT1yAzbQCKJgCq6gC6pwC5cgCIJwCbfwiAjhCqMgCo1gA0+3MccoEDGwju34jvE4j/V4jwnxjvzYENYYAiTgXeHFRToWAp52it+ViqnXUeVIKZyBjjJwAyBQBrh4CrqACreACAMgEAOACLcAjAgxjGQAA/uFECJZBon/eJIpuZK60JIvmRDLFwpXUAE+kBDWWAE90AMQpHcQkJQT6BNQIAgaWXR9JYU1EBtVyCO6QHFo6AqqEAuXIBAHcAACcQmxoAqrYBD014lbmRBcGQq64JVgKZZkqQtmiZZq+Y5h2IDW2AMUwFUcdYEM4JRPKU98AAcXCIWKcAWq1hpYSVCRsUae0H46KYl1SZaCkAuxAAsxWQqe0AQwQIYAR0mTaZIoaZliqQuZuZmd6QlLQAEigBBCSAEd0AFollMayVOEoAJNmZQ+4StacAW6WWMd1VPix06hEhtt9Rg4QANnIAq6kAqV2ZOpmZmyYAuxQH9pORDSKQploAs1WRD7/0WS0TmdPImZuXCd2ekK2ykQ3fmdsXkQs9kBPIBTmiWO/aQCIeCbPsEHbUAEKFJjgIRY2MFOeeZq5YgENYCIcZmJc6kLYykQnIALAmELroAKsLCdaxkKwBcEB+GhligK8PeVYQmhdTmhFXqhGSoQGwp8CVGbtckDd9VTqviHeCVBQiEAQrIE6aULwtUFWJBa+5YsNdBWNFMENbB+JikQKIkIACCWi5ALA1ELs9AJGNqehocIuuChBuGhiHB4A9GkTwqhUTqlVXqlA9F7WqoQMCqjOQVI+NlVPiUUPyAAePAHbbImnjI+cuFBRPokcUIz2+EIyTcQsIAKnaALgzAInP8gpQMxC7jwCZGAprpgko4AngexX4S6pLpwqIm6qI1KEJAqqZRqqQzRARwgo25Ao0XnVXQqAJ3hVobkGiTDpziRExdiPTRzBDXQCKCwpKwAC5rwCK+QC7lAoQVhC7JQCZmAoQJxCqDQCJhqEPvlq8AqrMRqrMhKEMrKrM5aqdHaEBygCzwAQ1Mpp1VBAR4gAL5CTwRRIERQG9phIhY0BWxBM0RwBESAAH/wk7DwCZCACZwpCwkxrJ0AC6yAkotgMfUiAzMgAwTQr8D4rwE7sAX7CAebsLewCHXpEPKDmzvVUwxAAZ3WEyHwRzqKB7ZWIGflO8mSBmOAr0QwBETwAH3/8JKHmgmSkAnXiRC0YAudAAmS8AmHurEEwEQUdSo+UgA3i6GooLM8aws+C7RCS7QKGwAVwQEcsAEzRpxooAI8AAE8AKM9kUUqQEi2xkmvgZzbgRNVEyo06wISS7HM2rMH8bOJCgkHe7VtQklNoLQ5ELE4C7B1K7V3C7S6oLdFuwhYexECIAAGkABulmYbMLZkCxN79QOJkAYjVVBmZKA1MAVpYCd5pgRSoAtJ8AY4m6jMGguGWxCzAKmaAAmTkAmMeAuSOBDfkQMwUFG6gACqi6GsmwmuexCxiwuzW7u3KwhHSzjM8SgpwGm6UJsUUL15qBJ2qCFpC6/rFah/oiYt/9MFYgALmagJkoAJkIAKtkALsGsLuEAKmmAJlWAJjngLcQBHTfMsetAmULAGGTC+5Xu+6bu+7fu+8Tu/9RsHC1ARKiAHZfEHbhBPY1t9F1DBK7EB/WQFiZCVBHFYqaUEZoCc4NsyXuAAnPCLOou+n2ALs0AQP6sLfyAEc6ALlgAJRBsLYpAGn4EqmLImHKIAB3DCTyvAK9zCA/HCMTzDNXzDYmABFXEltEIWZ3FZKsAAFVDBWHwSWJSfGtJa78qyp2MGoTLCrbMEgvCSOmsJO3ud7CsQspALKikEAwAIm/AInyCPACAF06EihJgGeywDOEAAZzzEahy1bawLbxzHc/9cx3d8CQDgxBRBGP9BHyiDGBFxAglAZh4wAR7wAyZxshOZCGuATJ4Lr7ogxq6hC63TJVxwBS9pvjRsw7gwC7RQy4k8AHJMxzZ8C39wtMklR9GSA4AyAzRgAK6MCrC8xLNcy7Rwy7m8CbvcyxZRFvURxXKgCz/wA6V4AsSkxZ3lT51BWMrlwe0jxtihBIkUBmAQAPaoCTRMw5OKC+tby7jQCnMgw7pACbbrCk8QAVGFtJMBVTQwAwDQzu9sCfE8z7RQz/c8w/qsCvy8wBVBzWUxIIdxBRyQzSfAAFt1BW7w0fF0ESEgikWnAonAB23kKjV1WEQwBeaMOukcBlSgukH/iwkCUQm68AnXycKfkAmZ8Ag+HQmagLsEMBuQQQMwYNTdUQA0HbA3ndM7PQs9/dNBPdSC0LgTTRZ8UBaLQxYncAJOuAQO/CJy8C4V0QEhQAHfLEyM4AiJgAcqnROlPMqnY1AapM4E0Aix8AiVgNO6UAmQkAmd0AmzKwm1KwmWYMefcAAYADyO/QIBoNd87deALdiELbSHndifsNiQXBFjjTRS7IRjUNG04sAuehEdcFfex1GBGUOMkAiirAW3SlYWBLOng845xC1dIASo8AmPgAl+jQmSAAlCOxCIDQlD/QYF4NjMHQFCQAq+DdwCIdzELQnGXcPJ3bwWcSWEQhZy/yAAV1If4r3VIc0QPGBViRlDNdbWbr0/s/2RLj3K16HKq9wtUcDbwyrdAmEJ/H3TmBAJkhALcUAAAc3cpfKwBYDfv+3XNNzff/3fAR4HWEuNCREd3e3d/kEo9OEHjlUQbqpZTmijHeUIJE43p4yruKoF4lGv9J1DLYMEQvAJnfAIktDXNm7jkwDUqCDhWFjgwIMnZxLIMV7HNX7jOK7jEu7JFJ4Qn00oTQ7afmDW5g0Bb5pXTphbIz4QDTI+uOpc+kRQLp5DUfAEi9AJmRAJaJ7maC7YjnAFBICk8oI8QA4ZKUUEEEDmZq7mas7mV4DVptgQFn7hgk4Wp+0QYQteWv915VjuCJ4wEIIgF7YqF7EzVGHeMlxAAHHACJqwCZze6ZvACDGMAKwWNniCVFYTAwGQ6Zvu6ZwO6kJAAB2+EBk+6N0NeA1x6OFoo+qtC40+EG/NGbYKO59xEK0zWE6AAAEgBm8ACB0FCHEgBg5QADgwZKwmL0L2J+xEs0WA7MrO7ITg7GIgBAEg0RgxY8ghEFdA6939BwJwkbcOAek9joTACAfhGWMQ7Gsw7CTFstdBs/lqAxBAAAJPAAWAAUegHfrKent27X8Ct60xBDbgAjuwAAvwBMSjHhYxEUHiIikzY+o+JVtUZtT3XanXVcWJEPZ+7ziR7wVBzg/fmNB28Mj/CW2hYu15hu3rFSiEBQXkggeAEeth4R/jTRZfwd2O8ORT4lc/IPIei4qsqpjEWWOKUBAnHRcqHzvvVT/wOgRcD7dD0PA0D22UYjXYzk7XMVJZYAYNwgYbAREqs+EvolV1KAeOwN2EolUn0AJM3xAhcEVnG/WAH/hSTxAnLR4oku9jdatrglq3vW9h//h5RvZGgDqpkxMEBSFsowvwseQKMet3L6Mq4AiCnugdoPcYkQIQ4GYHRggDIfiAP/W+jh5moMMdkhOzfSGpI2GPv/sgd/apwxkDMVOZLxDXLOULMWNXgAbucadCcgddgQZ/kAjerVdkIfov4gYSQAEswALY/6wRFqkLkAvDusD6BBGYrk+csC0QJ51PiO+jkG4Q9crv8s/vnYviayL8A0Hv6K4LjzI71tQXAHEHz58/eOCgGWNliS6GuqBYUfHHz0Q3KgT88eTIzx83FQV8/MGD4YqGJU2ePJnihy4VKBkyUqSI0EyaNWsqaphIEB89a8yYMTlGqFCGWlw2HEoUaZo1fBKVZHSUoQorV9AIHIjnThs0VxQ2XLKkqlU0aOCMaaNr4sQrchw5kvNRgIqOcv7wkVNR6t6TVlzaBByYJk6GiQzvxJMGqMukQo2OOTnm50BBT00SItzwj5WyAgniwYPQylddYUdfGVMWTRuuq1XjWRt7ov8VA1Ykyl57he9uXXd0EWooU/Dw4ScNJ+KDR0/PNIp/PofefM1yPtVdyoxa8njBg15bThV7BbVq1qxVn1ctCLfaPwKsrOWJ24/fFryP/vn9knjM4AyF73cJueoGJLDAAQcySbiojhNEkNASCquhHlQID72yuGrNQgsTkc8PN9Tq0I/45LBPKvyA0+W/mkpUUTCYtCsINBlnlHEr/PyrSac7uiKNIdPGI688DYe0EA4O5aMqRBH58LDE+/Jj6CYnEyRupswS+eMOgdbgkkus7hDkpZho0mkhH08ja7WthCSyTQv/4BDE2FTwQ84O5VChJQ+mLMk3FFkE7Loq/8SSxhn/G7IJp0S8emg11uCAo7wM3aQUPfUmaii2kjrU7Ts+S/LLyUGPajFQXbBcQ8Y2jPxtphRLEmSsVSU1z7VKb1VNNjcwXcvOtTj69CgBWCw1MP+kUjERmhgSBA3F2niKTMsaukO8WVeFNNtaca3Ut16bBNHOUIPl60S+rBzU1VfXDTDMFRPZMVrMTlUhzMK6MitbfSHdllsiuSJIDkzVYohXtcYldy9PpYIp3RURfRjWU6N01TAoC9PlRMPI2nffWtn097yDHByDSybrDFdEPNowA+GETxIJjXMbdlhdilesOOOTZsoup95+w1K8fDuG9DxJQ1Yt0jYE4ZIpPVC2Uw8z/5jCYw0zX3ZJZmRTrHnZmwFT5CmZUSwWuDDhAHrHoYlWmtZJ/T3oDp6sO6q6nqbG42qs+5r2r669LpuQRKgKPEdd0JApkYPWZltpfvslz81V0bixRD508SnhCKVCw96Xev77z8tsSgQih5+6IqZEkm6c6EctBFlD8xy8fDfkoNAljbTsq4+hK1KVcbGj+i4p9MAI+29RFU7nLKZmGW+d38eF1NdtWs0SZKErzNDDwOpW1q00KMxYQ5fe+apvCdASagKKMUBrwiW0/Ta+JjrmbTWRNpZPN0wVwpbDhaLXsTakhjU7WgL02Ea5P+Aufrtp3xTMgIeV2AcKiWmIDBqSBv88XIddxasfYO6XP7/8IV2LktnqyjLAx8GhWlRRSJ4SeAcWUg4PU9CFEpQAhSY0wQg5yIEugNgEGiwhB0TQxRe+kDe+eKB3GIQBDaQoAxposGonCZ9LGBHCRGVGF22AgiDS1RuZPe8qLCwPHCBiEhWckYWC6EkYvqCLKUxBh0poAhGIcEeGKHGOeHAZSjywklQJ8SQavKDedBGmnumikVwEXGb+kAIxjgoNLXkeC7XlQkUyxI3RA9P2fuJHJXbBJKbMIRSmcMFAnmQEurACH4hIA5NQsQY5wEMWWXIuSHLtYXdIROFcBQeR/GGFmozUjnQhHk/q5go0jB4DoXAFHu7/8Y463KMPg8iQJtQRkLzhkiFLIgNbNiGXJUFbzxoJsfq1Slp/aANldLIfiy0OmZC6g1+6Ip4IPXOAnWtDVazQhLBcTQMoWYIqr8BEvqjPL9vMIBWNoIRvNsRznzuJMItjk4yJpCFNMENlhkMYFbrwnnC42mim8snWCUI8XumhEYF4lIRa4X1NXGYHgajBiNbACFNgKEuI96Kdhe5riSCREHMgAzMtAU5gK4kxFQhKv6jAoyy5CjQbR7lYiWegBC0oTaEAhTb45nwoeSX5NBBEnuqCnD6tAQdBZRKYeBGEXXMncPBjhCoyBAYyyIEUn7pOzXTmpDuCiFXFklUtta5z/10VDw8LakSENmE0eFjMWVHShjQsBArk1KAUfWoEPejSXVQSlMOOqoIpjpOKNJgC8UyyOK0iU0tpbKyWaku0Bu2TUTEtKESFmFDxdBCcPjGDUIxQAxrUoAZ71EVQ/UIYQjAiO3YtiUb/tCzfGMG1VaSBEqKrnQb9oTIr3K0mddtYF0JTt0STmx5yKRRGjZWHPQTiEKsChTX84Qqd3Kwe7FiD7TXXpzlMgx7MxywoRYxUo8orLJ07TinSUglEWAOWsqQlgvQ2qyfFJ3uzlVsR6+sudeBDV8bwUvsuoYcxfYh4zMCH6SwnDeJd8EnasAYcKqEGyZ0CZJQwhZ4suCWKiP+KqfayRcEQpmGnOqJ3GyJFXTRXvHoQxB3M26AGYakz660tmMHMtjGvF59w2EkdurfioUTWvmMVD5t5ggUsKHE5esAdStBQvhwSQSg1uLBzi8wQtKFIMLyxbkwUjRJB6JCWbn3tcpWABV3wgcuXhtNB2mvmTYv5vWf2NA09DYfq1AHFNH5pqlVtrVJ/gc6v7l6eTcI9hlwYMs/VIw3CyRA/fc3BL7OXEpbrXD12gc5K6N5ACNJhw3w51M+GdrRpiAc+mFoPp4Zncle9vabwpA5yfPWxl4OSK/BBC3Y0ghkurEc90nohvc7rrxMmCByaso51xDGyE6EVMB2HWWaRdsD/Be7CzvEBC2EwtZq9Z6Brgzvc4eZDJ5eghzQwJLnsZvcU+ACF+hTa1+oSHbn2rZiTdO9yFpOtMTstcJaXWSCJcDWdvxAGmiOcOna7thIfvnMsoPiBJpkOU9SNcT3WYNALcyRHgXYqAsmWNwvPicUwVhhNt9zqYKZMpevMc653/dUzN7UsUXLTHK6b3ReesZnClBkpGYYnclSizZ1iu8NwuTqVMY7UcxK3q7O8w5U5Dh/g7nXC+xHhCQ/7z03yhzQIGZvWrGP3GFK54MikMHrg+cwPPyDLuN06ly7vVqxi3s4fp/OLDHHfPa3sLpt+QHUgJeEzT3PE1x7FCznrK9HA/4cg2/GaOK40H1Tg9JIYXOZ1JqWrSXl4xHePQaB3UHe4avpTPUXlqsfKslsfeLt9W+eyD3fca1575ps6DNbR7IJprIsx+F6HJqGbVKod8/CDP+6nNr0g/q7/HVkFDnDqPPfyu2XbMtcbkIaDO/qTPfGzvQZEPITjA8hAifooNwl0v5KYDL6oNvNTQPALtyQKA5N7vi0rL3y5CvPakYAjwO3zvA1MQA/8OtpzQNurOearDj5ziZWgNhxyCfIZA8sIuYbYwNr7Phh8uC9QOKeoO0zbEfMCOC2RA7sgwL8zwO7zviK0Pxk0v4QrP/Mbv7AjED1opZLQgFeqDglCCfKRq/+Lgb8GvDbY60AjrDMIrI666zDz+gMX4rcVBLwW9LYrjMOu07wG/MIHrEEwDMOeiLjdqKDkkCDoAIqpWYM0sBfCqrQZRLxANMK4E0E7nMI+5L5SMzU/gkHN68JvO8UaLL8CWY5JbA7FEMMSWQKe0AXosDjpCKn+0A5RxMSE08RSpEMlpD4BwTkO3LlfFL9TdEBVTDhWZI5XhMafwDPzSb+64YNIfI5XnMTuuahdfL1efEPYk8Mj5ERW5EAsLLxBJL9C5MIvNLkD7ImmeUVIfI73oQ8noTapmRpobI7uIZ9uFMIC6cUH/MVNJEWD1MKB9EIbdEZXnEcJ1AKhgMQxaIL/gPqUMbCbbOySpqg48oGTxZsOA1FIXyxIrytJclTGGWRGRIRHh2yOn4AMiWQKLkkumJyC+KmoT9k9u1GMl6RFyMAhDvpIGmuam/vGkXS4ceQ6wxvJdvxChntG54BJhpBI4DEUobjJmPqm82mBruQLT7mCdyyQMfi9IcMcotxILhFLXlTIpBxHJWrKhWS+tWzFl5RKpBgDqjEUraCRF9PKe2SIrqxGvrAKPEAOalsDInA/bJox6UjLLjHKP0RKdJy9ZcREd2xIV5wamIxJSbTKGVkDLeES0MylHHgxXBrDYMnDsqC2skS7XJrJx1yDHYtMyURKVRy/lKTBQ2RJnohH/35MrqQgn73kt+IEDayQkVQBiheLLsB8GTggEddIDmy6IyLgoPiRDG3sEhm5M++JS0I8vJTETFaUx550jqEgn89MTusBsx3bznhKgyHCSd14JXI5qOYsDf+jMaDQIx1KlQiaAi3wTOBxzI2szaakPXZExfEMw+qIxuBET70Ezdksq/WilduSlC5xz4ozzSA6J68MloOyjRTAS2qTRKAYg55oH/vCHLVMjC5hCn5MMJGMS9xsRoZLuJA8T5kcTRqxnrL60SCl0B0DivyKLt0AUSdJ0iv4g6tZAqG4C/b7iRZd0bEqmdH0CRl9yW6LxyS0QqfEzcNbS9tMuHi8xpmkEf8NDdI1ZVPW0B0z+AEj3UqsuQqXQQ0TZT8qfbO8pJp6pErJSFEak4zoCEmBtL2FWw64a0fEM5k0hdE2hdQfjcb8AqI5nZL6WImFoByVApX3SQ7IoLgcsK8mKJk+XYxrwjA+uLAhG1RtpLmFg9WNbI4v6AJTrEGmSI7Z1B335JJIhdSy0FLFCCIgWoI1cE7eKY0VTaDN6BGGqIo2cNBQHVU1nI4pdT8/44Pl4itr6iOwg73qQE6r5DDkkNVZ9dZz5B4+iE1fZddgnVQjNdYcsw8PSKg3m6ZciiyTWII7rQ4zENWxAinp0MeyuzDS0gWMuyYc8qNvawriJL2qgdFaBIr/MP0CoHDQ8thVdl3Tl9xHGd1MSsWc1JSKen0zr6ChsVCIq2kBsZgxM6jSgCUfPZAMgv2xNcC1/qy1IeNBJaq0lVkVLWuQSovHpoEOW625ik0DGtMdaNRYd51Hd30OkM0ned0NkrUvgWJS3xqN0YCCJVjZC/LXN9vM6bBAHTJYhNXZVQU+huieAjwMw4BYeZxSo6W5OeqeXW2ONtXS6HhQevRblyXW3pA13hgBq4Uzr6IcNBgLr9haK+hazFrR9hlbqWmIC8OciTq730MJPXg+/WO2tHQOEMTNiuWJqeGsV3TTjMVYjs3Gv4VJ6GiM52gCYl2CNgCwvTDcKUg1K9Ay/zhYtdMA28gdn8lQMOEhgqnZo8yFLpfIsICZwn6T1SlNg9HVhbt1Wqd1XdhtjO2FjhcLi8GVxTfT3ZcagywhCN9KteAFWJD6iabQR6BQgkl8vGuSCiybwik0DIqjyefQPD86S5e83r71W0BNiqJQioYInzHQmyR1Ehc73MgqGi0jiO5INTygSLGdjAEJXalxzb3AMgnWrb+jthsUOkhsiKbI0o6dx+yF0O1NCqNwCVXiocA8q8HcjT1ZURZTG4DDw9VECAuu0uGdoJW5weTikg4+Co3LMvPlshhRS7tBLgm0uCJmYYl0YfoaAxhO4nu7r4b4AQZ+GQ8YJAd+qdA4D/8O89yC8K8qfcT38dl8zB0FW8y1RQlL27LPuIMC3caWNMqapMcrBuQkpqMWWwINuM+9cQkxZggN+N4ge5M8PCCC0IXIfcQJ2pED4gmmyFk+cokpaFitkFt3LdQDbDwCvuI4cwzeeLPZReRPcSJdWCvLqooVgqcYZY1couTnGIhNw4Od6EiCpWP4kxrzjMa9hd2IBOTGSLWSWLVBHqvbbWU+OZ+FCA+BiM3RHINRbeNehj5yrVxONglkO1PnWGEW5szG2Atd8h1qajHhEqRoRmTiQgv3jEBthkll2zAJRg4FY4gL1AJT0gJx/gmprOLt1WIt0GLeWKWuhWZ4duiS6B3kscjLDpJh3NHlDdu0z7hBOsI3HeJBBx3UiQxkKe7nezPpOuLok5ashn7olsZdB4azi9YXDrPgGeWJSTSDLojZftVedG4Io0johjjpoebiHmKIL3bppLbPg5omoThOfUGDqoGOUSblLI7JA96LobbXUfVeWPZKwbRhpRZrqTifHKipVWsMlB6Kfs5qk+DBlObi9TUiyhrrun7oGl7Z71Ul3S2Je+MLotbqUV0IQ7brwjZsfQ2LILYvk97qhV5l4Drkw5bswh5MJ6qgycLsyTrqHyDsoxDjPZns0JZssKbGsBZtuw4IADs=");
background-size:cover;background-position:center}
.char-role-implementer{--role:#5e6ad2}
.char-role-reviewer{--role:#0e7490}
.char-role-cross-reviewer{--role:#7e57a8}
.char-role-verify{--role:#1a7f37}
.char-role-subagent{--role:#b45309}
.char-role-gate{--role:#b42318}
.char-role-pr{--role:#175cd3}
.char-role-orchestrator{--role:#363f72}
.char-role-unknown{--role:#737373}
.char-role-reviewer .char-photo{filter:hue-rotate(-40deg)}
.char-role-cross-reviewer .char-photo{filter:hue-rotate(42deg)}
.char-role-verify .char-photo{filter:hue-rotate(-92deg)}
.char-role-subagent .char-photo{filter:hue-rotate(158deg)}
.char-role-gate .char-photo{filter:hue-rotate(132deg)}
.char-role-pr .char-photo{filter:hue-rotate(-16deg) saturate(1.15)}
.char-role-orchestrator .char-photo{filter:hue-rotate(12deg) saturate(1.2)}
.char-role-unknown .char-photo{filter:grayscale(.55)}
.char-status-waiting .char-photo,.char-status-skipped .char-photo{
background-image:url("data:image/gif;base64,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YaNDymqB2q+zZ68XKBEDS063dKh82K4yUa8U8bBhlRDYSUSxOa+L8a8IMbAEG1jvB58HyiYDC3CNmhA3sbH2qK2LurJ9QqO+4xBC/3iyMvsW4ZKd6wiXeSdtOauzusmz6+iuZRq0tuRfy4i0C0U9d0GlI8u0BZsRISa1MqGOzbGkcfEIAWu1V7uaKfEFNOu1Vrmg0tOZCCC2KOE+ZLsYlBFH0cl7aTu2CdW1GJGkERMzdtu2EYG3faae8AO4fIuei+QQW1Kke+uwJuW3HgEYTbaGlxK158O4CrGx1YlLZ7oYFEtOJNp7mNS3SZm4hGh/DJtMr3O6GrgTt9S5WYq5LdF+rECBzMkmUPI6IrSz91ein+u6LMG2IXuvNkhyF4GH38e7SWm8blG6+IS6HOEcLtsLzahHQ5FJoqu4yxu83PJKNSi9nbJMa4i64WJCt1wZveJTvTOKu61FvLeLvoPLaezbvly5PjHCRosxG86buRahvB6lvs/UjAGrv7vJGFzzGnezuG37vBRlEebLEuRLtgh8Pg8ctFXrE58KvxZ8wYxRwRgMEtgpvwJRJkEbEAAh+QQBEQDAACwHAAkApQChAIf//PP//PL/+/H/+e3/+ej/9+j/9eb+9eb/9eX/9eH89ef79ej+9Oj+9OX+9OD+8+j98+n98+j+8+b+8+X/8+P+8+P/8+L+8+L98+f98+X/8+H88+j28+b+8ur98uv98ur+8uj/8uL/8uH98uX+8uH/8uD/8t//8t7+8uD88un88uf78uf68uf78ub88uP78uP88en78ev78en88On+8ej+8eP/8eD+8eD/8OD+8OD/8d/+8d/+8d7/8N7+8N/+8N788eT78eT88Oj98eH98eD98d/98OD88OD88N/+8d3/8N3/8Nz+8Nv+8Nr/793/79z/79r+79z+7tn/7tf+7dn97tf/7db97db+7Nb/7NT97NX97NT+69b879/779/67+H67t377Nz7693869n369v96tT96dH96NH96ND85M/94sr74s774s326Njx5NXt5Nny4tP73cT728X627/82MDw28v31bvs1cX81Lj706vy08Ho3dDr287r283n1sf30Lnqzr36yq76x6f6xqXfzsHYzcfYy8LXzML1xLDnxLDnw6/3uqbauqrVvbTSz8Cqy4LPxL2+vrG/urO9trv1taH0tZT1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jYyjCOjprCF8SAj+plIR/1IQSTzgGZH2cve9nuioNQQD3kjWR5LTLCha0yoE0VBxCq4RLnUmymBVyNZC13zpWoNSXqkUUbnuDaKIYuEK8hRitenwbkGt2qHrdiUyi9FlMGCzYEMG4Rj19c6LSYPfEUnYE4u9JA5qcIMTq1M+aWmkclD52RTbM5Kb0YU/gLthz1zWNqNhIlIOsdEYS7gXNW4JjW5UF7AWNS0v5cRlLLzbFfPIEDrcJHKbEaRg2nJIAiaEjb/45IcO8AICdg5RDkljj+bIxYiEpWtxKGPYMmQy5gzmS2OhzKhCyaiBjU95CIxS6TRolVYKLnph+5WIaqm7XKJRDOU7AAEOYAFeLnrml21C3oNKd5KEWGV4O7uQr2z5KEECp4DVPKG0VNkZn6nwmgrZzrCWQ0LdiO+c6EwPwW5SlR7ia19i+QMSNzmmaUXtnviUkV9SeCGB/u1ahSRklBayS4RWtCFQG5D7LLpR1rgPog3R6EsoylGSbuWgl7naAUZaUq0EBAAh+QQBEQC9ACwHAAgApQCiAIf//PD//O//+uz/9+j/9+f/9+b/9ub/9eX+9eX/9eT/9eH89ef79ej+9Oj+9OT+9OD+8+j98+n98+j/8+T/8+L+8+b98+f98+b+8+T+8+P98+P+8+L/8+H88+j28+b+8ur98uv98ur+8uj/8uL/8uH98uX+8uH/8uD/8t//8t7+8uD88un88uf78uf68uf78ub88uP78uP88en78ev78en88On+8ej/8eD+8eD/8OD+8OD/8d/+8d/+8d7/8N7+8N/+8N788eT78eT88Oj98eL98eD98d/98N/88OD+8d3/8N3/8Nz+8Nz+8Nv+8Nr/793/79z/79r+7tv/7tj+7dj97tf/7db97db+7Nb/7NT97NT+69X879/779/67+H77t767t/77dz57d77693369v96dT96dH96NH96ND75ND649L848r26djy5tjx5NXt5Nnz49P84sj84sf83sb728X627/w4dLv28vr287r283n3M/7173707v706vv18bv1cHs1cXu1MHk1sn6zrPqzr3YzcXYy8H6yKf2xrL6xqXnxLDnw6/gx7fQxL7VvbTLurK9truyxpa8u7L1taH0tZT1sJz0rJfXtKHPtKvRsJ7TrZvFsanSqZbVpo7FnYq/jnq9tLW8tLS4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")}
.char-status-skipped .char-photo{opacity:.72}
.char-status-passed .char-photo,.char-status-done .char-photo{
background-image:url("data:image/gif;base64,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")}
.char-status-blocked .char-photo,.char-status-failed .char-photo{
background-image:url("data:image/gif;base64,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HMJ9+6RfBlzD3jHj0gXt+7/fTtaNFvoJDBHX9x8B9qD/0t/HAQxccCmgXi/FQS+VtVMF7d8UftDlH0DVwvkLYXZmZ6OF7hJ6f/wsnPzqG+rj7x3Kzt4AIcYNMIIE4RRESNBNKVTARD1EFVGUJ4SlLCasWArjRo4dEbrh40bkSDFlsHhEmRJYmYEeRaGC+FChGIEFPVEE5umiwYMIe2I86CqiRJwcLR4FdlSjSqYE+fBRGFJkGapNraJkuVFmwa1uxABrmTOhqKXAfqIcWPbqzqtt3VAt01auyrgIRWGkyHJgWE8P/b50ZdZs2LMFD6qdm7jj1KqKHaesuxGnSLA2h15GFdgOHM6GEx5G/BjlU6hPKYOFK1p108gFNY6sTLAvkye7gDVy7mwWN2e2qzmaFhlSjpy3rTvSoOFb9YwZCFuTrI1R5k7OLd107p145Hbu3d9eRY5c+fiNqbneHVsUacLsV713//gWy0m54ZOTx5+w8dr1Hkn//+897qjCwor8DjwQAOeeS0hAkEAK0EEB4aIPQQsv7IgqytwYDhippJJQQrhMwrBEE5kaMcTtRqzwRAQDAgAh+QQBDQDAACwHAAAApQCqAIf//PX//PT/+/P/+un/+On/9eb+9eb+9eX/9eH79ej+9Oj/9OT+9OD+9N/+8+j98+n98+j/8+T/8+L98+f+8+T+8+P98+P+8+L/8+H88+j88+T58+Tz8+X+8ur98uz98ur+8uj+8uf98uf88un88uf78uf/8uL/8uH/8uD/8t//8t7+8uL+8uH+8uD88uP98t/68ub98en88en88Or78er78en+8ej/8eD+8eD+8OD+8d/+8d7/8N7+8N7+8d3/8N3+8N3+8Nz+8dv+8Nr+8Nn98eL98eD98OD98N778eb78Of78OP58OT/79v/7tz/7tr/7tj/7Nb979z879/87t387Nj77+D67t/679z47+L57dz/69T/6tP/6tL86tb76tL469v86NL85c785c366dv659b259jx5dfw5dj94dD338/3383x4tP328v12cn727v62LP62LLs3s7p3dDp3c/s2sv81L360avr1MX6yrj8w7P4w6T7uaro0sPf1MvczsLRzMrRy8Pkyb7mybPXysHUx77hv67Vv7DWuqvPxb7Nv7y/vrjOu7bJvbfIt62+t7q8tbuOx6D7tKXwtIf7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/BjlU6hPKYOFK1p108gFNY6sTLAvkye7gDVy7mwWN2e2qzmaFhlSjpy3rTvSoOFb9YwZCFuTrI1R5k7OLd107p145Hbu3d9eRY5c+fiNqbneHVsUacLsV713//gWy0m54ZOTx5+w8dr1Hkn//+897qjCwor8DjwQAOeeS0hAkEAK0EEB4aIPQQsv7IgqytwYDhippJJQQrhMwrBEE5kaMcTtRqzwRAQDAgAh+QQBDQDAACwHAAAApQCqAIf//PX//PT/+/P/+un/+On/9eb+9eb+9eX/9eH79ej+9Oj/9OT+9OD+9N/+8+j98+n98+j/8+T/8+L98+f+8+T+8+P98+P+8+L/8+H88+j88+T58+Tz8+X+8ur98uz98ur+8uj+8uf98uf88un88uf78uf/8uL/8uH/8uD/8t//8t7+8uL+8uH+8uD88uP98t/68ub98en88en88Or78er78en+8ej/8eD+8eD+8OD+8d/+8d7/8N7+8N7+8d3/8N3+8N3+8Nz+8dv+8Nr+8Nn98eL98eD98OD98N778eb78Of78OP58OT/79v/7tz/7tr/7tj/7Nb979z879/87t387Nj77+D67t/679z47+L57dz/69T/6tP/6tL86tb76tL469v86NL85c785c366dv659b259jx5dfw5dj94dD338/3383x4tP328v12cn727v62LP62LLs3s7p3dDp3c/s2sv81L360avr1MX6yrj8w7P4w6T7uaro0sPf1MvczsLRzMrRy8Pkyb7mybPXysHUx77hv67Vv7DWuqvPxb7Nv7y/vrjOu7bJvbfIt62+t7q8tbuOx6D7tKXwtIf7s6Twq5LvqI7Ws6HStKbItK66s7XErKK6p6POppTDnpG1rbCupqh+pYOqlpC5iXeNiaKnhnh6hLuCeX+ScGWLal5nf51vcJtub5pkZYhsYm1XYpqaTk5fWmtWUWFVTmBKSW1KQVM5NUszL0UwLEIvKkIuKUMtKUMtKUItKUAsKEErJ0AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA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")}
.char-bubble{position:absolute;top:8px;left:8px;background:var(--panel);
border:1.5px solid var(--border);border-radius:8px;padding:2px 9px;
font-size:11px;font-weight:700;color:var(--text)}
.char-status-running .char-bubble{border-color:var(--accent)}
.char-status-passed .char-bubble,.char-status-done .char-bubble{
border-color:var(--ok)}
.char-status-failed .char-bubble,.char-status-blocked .char-bubble{
border-color:var(--danger)}
.char-status-skipped .char-bubble{border-color:var(--warn)}
.char-badge{position:absolute;right:8px;bottom:8px;background:var(--role);
color:#ffffff;border-radius:8px;padding:2px 9px;font-size:11px;
font-weight:700}
@keyframes char-bob{0%,100%{transform:translateY(0)}
50%{transform:translateY(-3px)}}
@keyframes char-nod{0%,100%{transform:translateY(0) rotate(0deg)}
50%{transform:translateY(3px) rotate(1.2deg)}}
@keyframes char-shake{0%,100%{transform:translateX(0)}
25%{transform:translateX(-2px)}75%{transform:translateX(2px)}}
.char-status-running .char-photo,.char-status-passed .char-photo,
.char-status-done .char-photo{animation:char-bob 1.6s ease-in-out infinite}
.char-status-waiting .char-photo,.char-status-skipped .char-photo{
animation:char-nod 2.6s ease-in-out infinite}
.char-status-blocked .char-photo,.char-status-failed .char-photo{
animation:char-shake .5s ease-in-out infinite}
.agent-dialog{border:1px solid var(--border);border-radius:8px;
background:var(--panel);color:var(--text);padding:0;
width:min(440px,92vw);max-height:88vh}
.agent-dialog::backdrop{background:rgba(0,0,0,.45)}
.agent-dialog-body{padding:20px;overflow-y:auto;max-height:88vh}
.agent-dialog-head{display:flex;gap:14px;align-items:flex-start;
margin-bottom:14px}
.agent-dialog-head .char-stage{width:104px;flex:none;margin:0}
.agent-dialog-head h3{margin:2px 0 4px;font-size:16px}
.agent-dialog-close{appearance:none;background:var(--panel);
border:1px solid var(--border);border-radius:6px;color:var(--text);
font:inherit;padding:4px 10px;cursor:pointer;margin-left:auto;flex:none}
.agent-dialog-close:hover{border-color:var(--muted)}
.agent-dialog-close:focus-visible{outline:2px solid var(--accent);
outline-offset:2px}
.agent-dialog dl{display:grid;grid-template-columns:104px 1fr;gap:6px 12px;
margin:0 0 16px}
.agent-dialog dt{color:var(--muted);font-size:12px;padding-top:2px}
.agent-dialog dd{margin:0;overflow-wrap:anywhere;
font-variant-numeric:tabular-nums}
.agent-dialog h4{margin:0 0 8px;font-size:13px}
.agent-recent{list-style:none;margin:0;padding:0}
.agent-recent li{display:flex;gap:10px;padding:7px 0;
border-top:1px solid var(--border);font-size:12px}
.agent-recent li:first-child{border-top:none}
.agent-recent time{color:var(--muted);flex:none;
font-variant-numeric:tabular-nums}
.agent-recent .what{color:var(--muted);overflow-wrap:anywhere}
.exec-recent{margin-top:14px}
.exec-recent h4{margin:0 0 8px;font-size:13px}
@media (prefers-reduced-motion:reduce){
.char-photo,.skeleton-bar{animation:none}}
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
    try{if(history.replaceState){history.replaceState(null,'','#'+tab.id.replace('tab-',''));}}catch(e){}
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
  // --- 인터페이스 계약 상세 팝업 ---
  var interfaceDialog=document.getElementById('interface-detail');
  var interfaceClose=document.getElementById('interface-detail-close');
  var lastInterfaceOpener=null;
  function openInterfaceDetail(interfaceId,opener){
    if(!interfaceDialog){return;}
    var found=null;
    interfaceDialog.querySelectorAll('[data-interface-detail]').forEach(function(el){
      var match=el.getAttribute('data-interface-detail')===interfaceId;
      el.hidden=!match;
      if(match){found=el;}
    });
    if(!found){return;}
    lastInterfaceOpener=opener||null;
    if(typeof interfaceDialog.showModal==='function'){
      if(!interfaceDialog.open){interfaceDialog.showModal();}
    }else{
      interfaceDialog.setAttribute('open','');
    }
    if(interfaceClose){interfaceClose.focus();}
  }
  function closeInterfaceDetail(){
    if(!interfaceDialog){return;}
    if(typeof interfaceDialog.close==='function'&&interfaceDialog.open){
      interfaceDialog.close();
    }else{
      interfaceDialog.removeAttribute('open');
    }
    if(lastInterfaceOpener&&document.contains(lastInterfaceOpener)){
      lastInterfaceOpener.focus();
    }
    lastInterfaceOpener=null;
  }
  if(interfaceClose){
    interfaceClose.addEventListener('click',closeInterfaceDetail);
  }
  if(interfaceDialog){
    interfaceDialog.addEventListener('click',function(event){
      if(event.target===interfaceDialog){closeInterfaceDetail();}
    });
    interfaceDialog.addEventListener('cancel',function(){
      if(lastInterfaceOpener&&document.contains(lastInterfaceOpener)){
        lastInterfaceOpener.focus();
      }
      lastInterfaceOpener=null;
    });
  }
  document.addEventListener('keydown',function(event){
    if(event.key==='Escape'&&interfaceDialog&&interfaceDialog.open){
      closeInterfaceDetail();
    }
  });
  document.addEventListener('click',function(event){
    var chip=event.target.closest('[data-interface-id]');
    if(chip){
      openInterfaceDetail(chip.getAttribute('data-interface-id'),chip);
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
    function charRoleStatus(agent){
      return [charRoles.hasOwnProperty(agent.agent_role)
          ?agent.agent_role:'unknown',
        charBubbles.hasOwnProperty(agent.status)
          ?agent.status:'waiting'];
    }
    function deskChar(agent){
      // 캐릭터는 내장 이미지 하나를 쓰고 역할은 색조·명찰,
      // 상태는 말풍선·필터로 구분한다. 이벤트 문자열은 넣지 않는다.
      var rs=charRoleStatus(agent);
      var stage=el('span','char-stage char-role-'+rs[0]
        +' char-status-'+rs[1]);
      stage.setAttribute('aria-hidden','true');
      stage.appendChild(el('span','char-photo'));
      stage.appendChild(el('span','char-bubble',charBubbles[rs[1]]));
      stage.appendChild(el('span','char-badge',charRoles[rs[0]]));
      return stage;
    }
    function agentKeyOf(ev){
      return [ev.run_id||'',ev.agent_role||'',ev.agent_label||'',
        ev.agent_key||''].join('|');
    }
    function recentActivity(agent,events){
      return events.filter(function(ev){
        return agentKeyOf(ev)===agent.key;}).slice(-8).reverse();
    }
    var dialogTriggerKey=null;
    function fillAgentDialog(agent,events){
      var dialog=document.getElementById('agent-detail-dialog');
      if(!dialog||!agent){return;}
      var head=document.getElementById('agent-dialog-head');
      var body=document.getElementById('agent-dialog-detail');
      var recent=document.getElementById('agent-dialog-recent');
      if(!head||!body||!recent){return;}
      head.textContent='';body.textContent='';recent.textContent='';
      head.appendChild(deskChar(agent));
      var titleBox=el('div');
      titleBox.appendChild(el('h3',null,
        agent.agent_label||'에이전트'));
      titleBox.appendChild(el('div','office-desk-task',
        (charRoles[charRoleStatus(agent)[0]]||'에이전트')+' · '
        +(execLabels[agent.status]||agent.status||'대기 중')));
      head.appendChild(titleBox);
      var closeBtn=el('button','agent-dialog-close','닫기');
      closeBtn.type='button';closeBtn.id='agent-detail-close';
      closeBtn.addEventListener('click',function(){dialog.close();});
      head.appendChild(closeBtn);
      var rows=[['담당 요구사항',agent.req_id||agent.task_id||'-'],
        ['작업',agent.task_id||'-'],
        ['상태',execLabels[agent.status]||agent.status||'-'],
        ['마지막 이벤트',agent.last_event||'-'],
        ['메시지',agent.last_message||'-'],
        ['시도 횟수',agent.attempts||0],
        ['이벤트 수',agent.event_count||0],
        ['경과',fmtElapsed(agent.elapsed_seconds)],
        ['마지막 시각',agent.last_ts||'-']];
      var dl=el('dl');
      rows.forEach(function(row){
        dl.appendChild(el('dt',null,row[0]));
        dl.appendChild(el('dd',null,row[1]));
      });
      body.appendChild(dl);
      recent.appendChild(el('h4',null,'최근 활동'));
      var acts=recentActivity(agent,events||[]);
      if(!acts.length){
        recent.appendChild(el('p','exec-note',
          '최근 활동 기록 없음 — 추정하지 않습니다.'));
      }else{
        var ul=el('ul','agent-recent');
        acts.forEach(function(ev){
          var li=el('li');
          li.appendChild(el('time',null,
            String(ev.ts||'').replace('T',' ').slice(0,19)));
          li.appendChild(el('span','what',
            (ev.event||'')+' · '
            +(execLabels[ev.status]||ev.status||'')
            +(ev.task_id?' · '+ev.task_id:'')
            +(ev.message?' · '+ev.message:'')));
          ul.appendChild(li);
        });
        recent.appendChild(ul);
      }
    }
    function openAgentDialog(agent,events){
      var dialog=document.getElementById('agent-detail-dialog');
      if(!dialog||!agent){return;}
      dialogTriggerKey=agent.key;
      fillAgentDialog(agent,events);
      if(typeof dialog.showModal==='function'){
        if(!dialog.open){dialog.showModal();}
      }else{
        dialog.setAttribute('open','');
      }
      var closeBtn=document.getElementById('agent-detail-close');
      if(closeBtn){closeBtn.focus();}
    }
    (function wireAgentDialog(){
      var dialog=document.getElementById('agent-detail-dialog');
      if(!dialog){return;}
      dialog.addEventListener('click',function(ev){
        if(ev.target===dialog){dialog.close();}
      });
      dialog.addEventListener('close',function(){
        // 닫으면 눌렀던 캐릭터 버튼으로 포커스를 되돌린다
        if(dialogTriggerKey){
          var btn=document.querySelector(
            '[data-agent-key="'+CSS.escape(dialogTriggerKey)+'"]');
          if(btn){btn.focus();}
        }
      });
    })();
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
            '실행 이벤트 기록 없음 — 원장에 이벤트가 없습니다. '+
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
          '실행 이벤트 기록 없음 — 원장에 이벤트가 없습니다. '+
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
        btn.setAttribute('aria-haspopup','dialog');
        btn.setAttribute('aria-label',
          (agent.agent_label||'에이전트')+', 상태 '+
          (execLabels[agent.status]||agent.status||'대기 중')+
          (agent.task_id?', 작업 '+agent.task_id:''));
        btn.appendChild(deskChar(agent));
        btn.appendChild(el('div','office-desk-name',agent.agent_label));
        btn.appendChild(el('div','office-desk-task',
          agent.task_id||agent.run_id||''));
        var st=el('span','exec-status '+(agent.status||''));
        st.appendChild(el('span','dot'));
        st.appendChild(el('span',null,
          execLabels[agent.status]||agent.status||''));
        btn.appendChild(st);
        btn.addEventListener('click',function(){
          selectedKey=agent.key;renderExec(lastData);
          openAgentDialog(agent,events);});
        office.appendChild(btn);
      });
      var sel=null;
      agents.forEach(function(a){
        if(a.key===selectedKey){sel=a;}});
      detail.textContent='';
      if(sel){
        var rows=[['에이전트',sel.agent_label],
          ['담당 요구사항',sel.req_id||sel.task_id||'-'],
          ['작업',sel.task_id||'-'],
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
        var recentBox=el('div','exec-recent');
        recentBox.appendChild(el('h4',null,'최근 활동'));
        var acts=recentActivity(sel,events);
        if(!acts.length){
          recentBox.appendChild(el('p','exec-note',
            '최근 활동 기록 없음 — 추정하지 않습니다.'));
        }else{
          var ul=el('ul','agent-recent');
          acts.forEach(function(ev){
            var li=el('li');
            li.appendChild(el('time',null,
              String(ev.ts||'').replace('T',' ').slice(0,19)));
            li.appendChild(el('span','what',
              (ev.event||'')+' · '
              +(execLabels[ev.status]||ev.status||'')
              +(ev.message?' · '+ev.message:'')));
            ul.appendChild(li);
          });
          recentBox.appendChild(ul);
        }
        detail.appendChild(recentBox);
        var dialog=document.getElementById('agent-detail-dialog');
        if(dialog&&dialog.open){fillAgentDialog(sel,events);}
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
    "database": '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" aria-hidden="true"><ellipse cx="12" cy="5" rx="7" ry="3"/><path d="M5 5v14c0 1.7 3.1 3 7 3s7-1.3 7-3V5"/><path d="M5 12c0 1.7 3.1 3 7 3s7-1.3 7-3"/></svg>',
    "verification": '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" aria-hidden="true"><path d="M12 3l7 3v5c0 5-3.5 8-7 10-3.5-2-7-5-7-10V6z"/><path d="m9 12 2 2 4-4"/></svg>',
    "changes": '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" aria-hidden="true"><path d="M3 12a9 9 0 1 0 3-6.7M3 4v5h5"/><path d="M12 7v5l3 3"/></svg>',
    "agents": '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" aria-hidden="true"><circle cx="9" cy="8" r="3.5"/><path d="M3 20c.6-3.2 3-5 6-5s5.4 1.8 6 5"/><circle cx="17.5" cy="9.5" r="2.5"/><path d="M16.5 15.2c2.4.3 4 1.9 4.5 4.8"/></svg>',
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
    for term, key in (("목적", "purpose"),
                      ("성공 목표", "success_goal"),
                      ("성공 기준", "success_criteria"),
                      ("성공 지표", "success_metrics"),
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
        _detail_row(rows, "covers (RFP)",
                    _related_html(sources, known_ids))
    if item.get("modules"):
        _detail_row(rows, "modules (담당 모듈)",
                    _esc(", ".join(item["modules"])))
    if item.get("interfaces"):
        _detail_row(rows, "인터페이스 계약",
                    ", ".join(
                        f'<button type="button" class="contract-chip" '
                        f'data-interface-id="{_esc(ref)}" '
                        f'aria-haspopup="dialog" '
                        f'aria-controls="interface-detail">'
                        f'{_esc(ref)}</button>'
                        for ref in item["interfaces"]))
    linked_dev = dev_links.get(item["id"]) or []
    if linked_dev:
        _detail_row(rows, "연결된 SRS",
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


def _contract_chip(contract):
    flow = " → ".join(
        [contract.get("provider_module") or "(제공 모듈 미정)",
         contract["id"]]
        + (contract.get("consumer_modules") or ["(사용 모듈 미정)"]))
    return (f'<button type="button" class="contract-chip" '
            f'data-interface-id="{_esc(contract["id"])}" '
            f'aria-haspopup="dialog" aria-controls="interface-detail">'
            f'{_esc(flow)}</button>')


def _erd_html(tables):
    """DB ERD: 테이블 박스(PK/FK·타입)와 FK 연결선 SVG.

    외부 라이브러리 없이 서버에서 그린다. 테이블이 많으면
    접힌 details와 스크롤 영역으로 감싼다.
    """
    if not tables:
        return ""
    cols = 1 if len(tables) == 1 else 2 if len(tables) <= 4 else 3
    box_w, gap_x, gap_y, pad = 260, 76, 40, 16
    head_h, row_h = 32, 19
    heights = [head_h + max(1, len(t.get("columns") or [])) * row_h + 8
               for t in tables]
    pos = {}
    y = pad
    for start in range(0, len(tables), cols):
        row = tables[start:start + cols]
        row_hgt = max(heights[start:start + cols])
        for j, t in enumerate(row):
            pos[t["id"]] = (pad + j * (box_w + gap_x), y)
        y += row_hgt + gap_y
    width = pad * 2 + cols * box_w + (cols - 1) * gap_x
    height = y - gap_y + pad
    by_name = {}
    for t in tables:
        by_name[str(t.get("name") or "")] = t
        by_name[t["id"]] = t
    height_by_id = {t["id"]: heights[i] for i, t in enumerate(tables)}

    def col_y(table, col_name):
        x, ty = pos[table["id"]]
        for i, c in enumerate(table.get("columns") or []):
            if c.get("name") == col_name:
                return ty + head_h + i * row_h + row_h // 2
        return ty + head_h // 2

    def trunc(text, limit):
        text = str(text or "")
        return text if len(text) <= limit else text[:limit - 1] + "…"

    edges, relations = [], []
    for t in tables:
        sx, sy = pos[t["id"]]
        for c in t.get("columns") or []:
            ref = str(c.get("references") or "").strip()
            if not ref:
                continue
            target_name, _, target_col = ref.partition(".")
            target = by_name.get(target_name.strip())
            if target is None:
                continue
            tx, ty = pos[target["id"]]
            y1 = col_y(t, c.get("name"))
            y2 = col_y(target, target_col.strip())
            edge_id = (f"{t['id']}.{c.get('name')}->"
                       f"{target['id']}.{target_col.strip()}")
            relations.append(
                f"{t.get('name')}.{c.get('name')} → {ref}")
            if target["id"] == t["id"]:
                x1 = sx + box_w
                points = (f"{x1},{y1} {x1 + 28},{y1} "
                          f"{x1 + 28},{y2} {x1},{y2}")
                label_x, label_y = x1 + 30, (y1 + y2) // 2
            elif tx > sx:
                x1, x2 = sx + box_w, tx
                mid = (x1 + x2) // 2
                points = f"{x1},{y1} {mid},{y1} {mid},{y2} {x2},{y2}"
                label_x, label_y = mid + 4, (y1 + y2) // 2
            elif tx < sx:
                x1, x2 = sx, tx + box_w
                mid = (x1 + x2) // 2
                points = f"{x1},{y1} {mid},{y1} {mid},{y2} {x2},{y2}"
                label_x, label_y = mid + 4, (y1 + y2) // 2
            else:
                x1 = sx + box_w
                x2 = tx + box_w
                route = x1 + 34
                points = (f"{x1},{y1} {route},{y1} "
                          f"{route},{y2} {x2},{y2}")
                label_x, label_y = route + 4, (y1 + y2) // 2
            edges.append(
                f'<polyline class="erd-edge" data-erd-edge="{_esc(edge_id)}" '
                f'points="{points}" marker-end="url(#erd-arrow)"/>'
                f'<text class="erd-edge-label" x="{label_x}" '
                f'y="{label_y}">{_esc(trunc(c.get("name"), 18))}</text>')
    boxes = []
    for t in tables:
        x, ty = pos[t["id"]]
        h = height_by_id[t["id"]]
        rows = []
        for i, c in enumerate(t.get("columns") or []):
            ry = ty + head_h + i * row_h + 14
            badges = []
            if c.get("primary_key"):
                badges.append("PK")
            if c.get("references"):
                badges.append("FK")
            if c.get("unique"):
                badges.append("UQ")
            badge_html = "".join(
                f'<tspan class="erd-badge">{b}</tspan> '
                for b in badges)
            rows.append(
                f'<text x="{x + 10}" y="{ry}">{badge_html}'
                f'{_esc(trunc(c.get("name"), 24))}</text>'
                f'<text class="erd-sub" x="{x + box_w - 10}" y="{ry}" '
                f'text-anchor="end">{_esc(trunc(c.get("type"), 16))}'
                f'</text>')
        if not rows:
            rows.append(
                f'<text class="erd-sub" x="{x + 10}" '
                f'y="{ty + head_h + 14}">컬럼 없음</text>')
        boxes.append(
            f'<g class="erd-table" data-erd-table="{_esc(t["id"])}">'
            f'<title>{_esc(t["id"])} {_esc(t.get("name"))}</title>'
            f'<rect x="{x}" y="{ty}" width="{box_w}" height="{h}" rx="6"/>'
            f'<rect class="erd-head" x="{x}" y="{ty}" width="{box_w}" '
            f'height="{head_h}" rx="6"/>'
            f'<text class="erd-title" x="{x + 10}" y="{ty + 20}">'
            f'{_esc(trunc(t.get("name") or t["id"], 26))}</text>'
            f'<text class="erd-sub" x="{x + box_w - 10}" y="{ty + 20}" '
            f'text-anchor="end">{_esc(t["id"])}</text>'
            + "".join(rows) + "</g>")
    desc = ("테이블 " + ", ".join(
        str(t.get("name") or t["id"]) for t in tables)
        + ("; 관계 " + "; ".join(relations) if relations else ""))
    svg = (
        f'<svg width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" role="img" '
        f'aria-label="데이터베이스 ERD">'
        f'<title>데이터베이스 ERD</title><desc>{_esc(desc)}</desc>'
        '<defs><marker id="erd-arrow" viewBox="0 0 10 10" refX="9" '
        'refY="5" markerWidth="7" markerHeight="7" '
        'orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" '
        'fill="var(--accent)"/></marker></defs>'
        + "".join(edges) + "".join(boxes) + "</svg>")
    open_attr = " open" if len(tables) <= 8 else ""
    return (f'<details class="erd-details"{open_attr}>'
            f'<summary>ERD 구성 (테이블 {len(tables)}개, '
            f'관계 {len(edges)}개)</summary>'
            f'<div class="erd-wrap">{svg}</div></details>')


def _structure_panel(report):
    """RFP 아래 SRS 서브 태스크와 인터페이스 계약·BDD 연결."""
    structure = report.get("structure") or {"rfp": [], "interfaces": []}
    if not structure.get("rfp") and not structure.get("interfaces"):
        return ""
    items = {i["id"]: i for i in report.get("items") or []}
    contracts = structure.get("interfaces") or []
    by_srs = {}
    for contract in contracts:
        for rid in contract.get("srs") or []:
            by_srs.setdefault(rid, []).append(contract)
    parts = ['<section class="panel"><h2>RFP-SRS 구조</h2>'
             '<p class="summary-line">RFP 요구사항 아래 SRS 서브 태스크, '
             '서브 태스크입니다. 계약을 누르면 제공 모듈→계약→사용 '
             '모듈과 연산·이벤트, 요청·응답·오류, 연결된 BDD '
             '시나리오를 봅니다. BDD는 계약을 검증할 뿐 계약 정의 '
             '자체가 아닙니다.</p>']
    for rfp in structure.get("rfp") or []:
        parts.append(
            f'<div class="structure-rfp"><h3>{_req_button(rfp["id"])} '
            f'{_esc(rfp.get("title") or "")} '
            f'<span class="na">RFP · 공정율 {rfp["rate"] * 100:.1f}% '
            f'(SRS 완료 {rfp["done"]}/{rfp["total"]})</span></h3>')
        if rfp.get("subtasks"):
            lis = []
            for rid in rfp["subtasks"]:
                item = items.get(rid) or {"id": rid}
                meta = []
                if item.get("owner"):
                    meta.append(f"담당 {_esc(item['owner'])}")
                if item.get("modules"):
                    meta.append("모듈 " + _esc(", ".join(item["modules"])))
                if item.get("status"):
                    meta.append(_esc(STATUS_LABELS.get(
                        item["status"], item["status"])))
                chips = " ".join(_contract_chip(c)
                                 for c in by_srs.get(rid) or [])
                goal = "; ".join(item.get("success_goal") or [])
                criteria = "; ".join(
                    item.get("success_criteria") or [])
                success_html = ""
                if goal:
                    success_html += (f"<br><span class=\"na\">성공 목표: "
                                     f"{_esc(goal)}</span>")
                if criteria:
                    success_html += (f"<br><span class=\"na\">성공 기준: "
                                     f"{_esc(criteria)}</span>")
                lis.append(
                    f'<li>{_req_button(rid)} '
                    f'{_esc(item.get("title") or "")} '
                    f'<span class="na">SRS 서브 태스크'
                    + (f' · {" · ".join(meta)}' if meta else "")
                    + "</span>" + success_html
                    + (f"<br>{chips}" if chips else "")
                    + "</li>")
            parts.append('<ul class="structure-sub">'
                         + "".join(lis) + "</ul>")
        else:
            parts.append(_empty("연결된 SRS 서브 태스크가 없습니다."))
        parts.append("</div>")
    orphan_contracts = [c for c in contracts if not c.get("srs")]
    if orphan_contracts:
        parts.append("<h3>연결된 SRS 없는 인터페이스 계약</h3><p>"
                     + " ".join(_contract_chip(c)
                                for c in orphan_contracts) + "</p>")
    elif contracts and not structure.get("rfp"):
        parts.append("<p>" + " ".join(_contract_chip(c)
                                      for c in contracts) + "</p>")
    parts.append("</section>")
    return "".join(parts)


def _database_panel(report):
    """데이터베이스 탭: ERD와 테이블 상세."""
    structure = report.get("structure") or {}
    tables = structure.get("database_tables") or []
    if not tables:
        return ""
    parts = ['<section class="panel"><h2>데이터베이스</h2>'
             '<p class="summary-line">테이블 관계와 연결 SRS·코드·'
             '마이그레이션을 봅니다.</p>']
    parts.append(_erd_html(tables))
    lis = []
    for t in tables:
        cols = ", ".join(
            c["name"] + ("(PK)" if c.get("primary_key") else "")
            + (f"→{c['references']}" if c.get("references")
               else "")
            for c in t.get("columns") or [])
        migs = ", ".join(
            f"{m['id']} {m['path']}"
            for m in t.get("migrations") or [])
        lis.append(
            f"<li><strong>{_esc(t['id'])} {_esc(t.get('name'))}</strong> "
            f"{_esc(t.get('title') or t.get('purpose') or '')} "
            f'<span class="na">소유 모듈 '
            f"{_esc(t.get('owner_module') or '')} · 연결 SRS "
            f"{_esc(', '.join(t.get('srs') or []))} · 보관 "
            f"{_esc(t.get('retention') or '')}</span>"
            + (f"<br><span class=\"na\">컬럼: {_esc(cols)}</span>"
               if cols else "")
            + (f"<br><span class=\"na\">인덱스: "
               f"{_esc(', '.join(t.get('indexes') or []))}</span>"
               if t.get("indexes") else "")
            + (f"<br><span class=\"na\">코드: "
               f"{_esc(', '.join(t.get('code_paths') or []))}</span>"
               if t.get("code_paths") else "")
            + (f"<br><span class=\"na\">마이그레이션: "
               f"{_esc(migs)}</span>" if migs else "")
            + "</li>")
    parts.append('<ul class="structure-sub">' + "".join(lis)
                 + "</ul>")
    parts.append("</section>")
    return "".join(parts)

def _interface_detail_dialog(report):
    """계약 상세 팝업. 본문은 서버에서 이스케이프해 미리 만든다."""
    contracts = (report.get("structure") or {}).get("interfaces") or []
    if not contracts:
        return ""
    articles = []
    for contract in contracts:
        flow = " → ".join(
            [contract.get("provider_module") or "(제공 모듈 미정)",
             contract["id"]]
            + (contract.get("consumer_modules")
               or ["(사용 모듈 미정)"]))
        rows = []
        for op in contract.get("operations") or []:
            kind = "이벤트" if op.get("kind") == "event" else "연산"
            rows.append(
                f"<tr><td>{_esc(op.get('name'))} ({kind})</td>"
                f"<td>{_esc(op.get('request'))}</td>"
                f"<td>{_esc(op.get('response'))}</td>"
                f"<td>{_esc('; '.join(op.get('errors') or []))}</td></tr>")
        scenarios = contract.get("bdd_scenarios") or []
        if scenarios:
            scenario_html = "<ul class=\"plain\">" + "".join(
                f"<li>{_esc(s['id'])} ({_req_button(s['req_id'])}): "
                f"Given {_esc(s.get('given'))} / "
                f"When {_esc(s.get('when'))} / "
                f"Then {_esc(s.get('then'))}</li>"
                for s in scenarios) + "</ul>"
        else:
            scenario_html = _empty("연결된 BDD 시나리오가 없습니다.")
        srs_html = _related_html(
            contract.get("srs") or [],
            {i["id"] for i in report.get("items") or []})
        articles.append(
            f'<article data-interface-detail="{_esc(contract["id"])}" '
            f'hidden><h3>{_esc(contract["id"])} '
            f'{_esc(contract.get("title") or "")}</h3>'
            f'<p class="summary-line">{_esc(flow)}</p>'
            + (f"<p>영향 SRS: {srs_html}</p>" if srs_html else "")
            + "<table><thead><tr><th>연산·이벤트</th><th>요청</th>"
              "<th>응답</th><th>오류</th></tr></thead>"
            f"<tbody>{''.join(rows)}</tbody></table>"
            "<h4>BDD 시나리오 (계약 검증)</h4>"
            + scenario_html + "</article>")
    return ('<dialog class="interface-dialog" id="interface-detail" '
            'aria-label="인터페이스 계약 상세">'
            '<div class="req-detail-head"><h2>인터페이스 계약 상세</h2>'
            '<button type="button" class="req-detail-close" '
            'id="interface-detail-close">닫기</button></div>'
            + "".join(articles) + "</dialog>")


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
    "skipped": "건너뜀", "bypassed": "우회 실행",
    "warning": "경고",
}
def _char_role_status(agent):
    role = agent.get("agent_role")
    if role not in _CHAR_ROLE_LABELS:
        role = "unknown"
    status = agent.get("status")
    if status not in _CHAR_BUBBLES:
        status = "waiting"
    return role, status


def _desk_char(agent):
    """역할·상태별 에이전트 캐릭터 (내장 이미지, 외부 자산 없음).

    귀여운 캐릭터 이미지(data URI, CSS에 한 번만 내장)를 쓰고
    역할은 색조·명찰, 상태는 말풍선·필터로 구분한다. 역할·상태는
    허용 목록 값만 마크업에 넣는다. 에이전트 이름 등 이벤트
    문자열은 들어오지 않는다.
    """
    role, status = _char_role_status(agent)
    return ('<span class="char-stage '
            f'char-role-{role} char-status-{status}" '
            'aria-hidden="true">'
            '<span class="char-photo"></span>'
            f'<span class="char-bubble">{_CHAR_BUBBLES[status]}</span>'
            f'<span class="char-badge">{_CHAR_ROLE_LABELS[role]}</span>'
            '</span>')


def _agent_recent_events(agent, events, limit=8):
    """이 에이전트의 최근 이벤트 (키 필드가 같은 것만, 최신순)."""
    key = agent.get("key")
    matched = [e for e in events
               if "|".join(str(e.get(f) or "") for f in
                           ("run_id", "agent_role", "agent_label",
                            "agent_key")) == key]
    return list(reversed(matched[-limit:]))


def _recent_activity_html(agent, events):
    acts = _agent_recent_events(agent, events)
    if not acts:
        body = ('<p class="exec-note">최근 활동 기록 없음 — '
                '추정하지 않습니다.</p>')
    else:
        items = []
        for ev in acts:
            what = ((ev.get("event") or "") + " · "
                    + EXECUTION_STATUS_LABELS.get(
                        ev.get("status"), ev.get("status") or "")
                    + (f" · {ev['message']}" if ev.get("message")
                       else ""))
            items.append(
                f'<li><time>{_esc(str(ev.get("ts") or "")[:19].replace("T", " "))}</time>'
                f'<span class="what">{_esc(what)}</span></li>')
        body = f'<ul class="agent-recent">{"".join(items)}</ul>'
    return f'<div class="exec-recent"><h4>최근 활동</h4>{body}</div>'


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
            f'aria-haspopup="dialog" '
            f'aria-label="{_esc(aria)}">'
            + _desk_char(agent)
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
                ("담당 요구사항",
                 selected.get("req_id") or selected.get("task_id")
                 or "-"),
                ("작업", selected.get("task_id") or "-"),
                ("상태", EXECUTION_STATUS_LABELS.get(
                    selected.get("status"), selected.get("status"))),
                ("마지막 이벤트", selected.get("last_event") or "-"),
                ("메시지", selected.get("last_message") or "-"),
                ("시도 횟수", selected.get("attempts") or 0),
                ("경과", _fmt_elapsed(selected.get("elapsed_seconds"))),
                ("마지막 시각", selected.get("last_ts") or "-")]
        detail = ("<dl>" + "".join(
            f"<dt>{_esc(k)}</dt><dd>{_esc(v)}</dd>"
            for k, v in rows) + "</dl>"
            + _recent_activity_html(selected, events))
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
        summary_rows = ('<tr><td colspan="4">실행 이벤트 기록 없음 — '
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
        '실행 이벤트 기록 없음 — 랄프 루프가 '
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
        '<dialog class="agent-dialog" id="agent-detail-dialog" '
        'aria-label="에이전트 상세">'
        '<div class="agent-dialog-body">'
        '<div class="agent-dialog-head" id="agent-dialog-head"></div>'
        '<div id="agent-dialog-detail"></div>'
        '<div id="agent-dialog-recent"></div>'
        '</div></dialog>'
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
    읽는다. 기록이 없으면 뜻별 라벨(단계 기록 없음 / 실행 이벤트
    기록 없음)로 두고 추정하지 않는다 — 같은 '기록 없음'이 다른
    뜻으로 나란히 뜨지 않게 한다.
    """
    comp = report["completion"]
    rate = comp["rate"] * 100
    stage = report.get("stage") or {}
    stage_text = stage.get("label") if stage.get("available") \
        else "단계 기록 없음"
    agents = (report.get("execution") or {}).get("agents") or []
    if agents:
        rows = []
        for agent in agents:
            label, req, ts = _agent_status_text(agent)
            rows.append(
                '<li>'
                + f'<span class="who">'
                f'{_esc(agent.get("agent_label"))}</span>'
                f'<span>{_esc(label)}</span>'
                f'<span class="what">맡은 요구사항 {_esc(req)} · '
                f'마지막 이벤트 {_esc(ts)}</span></li>')
        agent_html = ('<ul class="agent-status-list" '
                      'id="agent-status-list">' + "".join(rows) + "</ul>")
    else:
        agent_html = ('<ul class="agent-status-list" '
                      'id="agent-status-list"><li>'
                      '<span class="what">실행 이벤트 기록 없음 — '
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
        f"(완료 {comp['done']}/구현 {comp['total']}건, 기획 RFP {report.get('planning_total',0)}건 별도)</p>"
        f"{_bar(rate)}"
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


def _ux_panel(report):
    """개요 UX 진행 현황 패널. 기록 없으면 기록 없음 한 줄."""
    ux = report.get("ux") or {}
    if not ux.get("available"):
        return ('<section class="panel"><h2>UX 진행 현황</h2>'
                + _empty("UX 기록 없음 — 간단/상세 UX 선택과 "
                         "화면 흐름·상태 화면·기기 대응 답변이 "
                         "기록되면 여기에 표시됩니다. 추정하지 않습니다.")
                + "</section>")
    labels = (("flow", "화면 흐름"), ("states", "상태 화면"),
              ("device", "기기 대응"), ("accessibility", "접근성"))
    answers = ux.get("answers") or {}
    rows = "".join(
        f"<tr><td>{label}</td><td>"
        + ('<span class="yes">답변 있음</span>' if answers.get(key)
           else '<span class="reason reason-warn">미답변</span>')
        + "</td></tr>" for key, label in labels)
    reqs = ux.get("requirements") or []
    skill = ux.get("skill") or "없음 (내장 질문으로 진행)"
    return (
        '<section class="panel"><h2>UX 진행 현황</h2>'
        f'<p class="summary-line">깊이 <strong>'
        f'{_esc(ux.get("depth_label") or "미선택")}</strong>'
        f' · 연결 요구사항 {len(reqs)}건'
        + (f' ({_esc(", ".join(reqs))})' if reqs else "")
        + f' · 디자인 스킬 참고 {_esc(skill)}</p>'
        '<div class="table-wrap"><table><thead><tr><th>항목</th>'
        f'<th>답변 여부</th></tr></thead><tbody>{rows}</tbody>'
        "</table></div></section>")



def _dashboard_tab_visibility(report):
    """기록이 있는 탭만 표시한다 (개요/요구사항은 항상).

    - 데이터베이스: database 테이블 기록이 있을 때.
    - 검증: last-verify 기록이나 verify/게이트/리워드 해킹 이벤트,
      또는 관계 그래프로 표시할 요구사항이 있을 때.
    - 변경이력: 스냅샷 대비 추가/삭제/변경이 실제로 있을 때.
      스냅샷이 없거나 변경이 없으면 '없음'만 보여 주는 탭이라 숨긴다.
    - 에이전트: 실행 이벤트가 있을 때.
    기록이 생긴 뒤 다시 생성하면(서버 모드는 새로고침하면) 나타난다.
    """
    events = (report.get("execution") or {}).get("events") or []
    last_verify = (report.get("quality") or {}).get("last_verify") or {}
    changes = report.get("changes") or {}
    return {
        "database": bool((report.get("structure") or {}).get(
            "database_tables")),
        "verification": bool(last_verify.get("available")) or any(
            _is_verify_event(e) or _is_gate_event(e)
            or _is_reward_event(e) for e in events)
        or bool(report.get("items") or report.get("total")),
        "changes": bool(changes.get("available")) and bool(
            changes.get("added") or changes.get("removed")
            or changes.get("changed")),
        "agents": bool(events),
    }


_HIDDEN_TAB_LABELS = (("database", "데이터베이스"),
                      ("verification", "검증"), ("changes", "변경이력"),
                      ("agents", "에이전트"))


def _hidden_tabs_hint(visible, live=False):
    """개요 힌트 한 줄: 기록 없어 숨겨진 탭 이름과 나타나는 조건.

    숨긴 탭이 없으면 빈 문자열이라 힌트 자체가 뜨지 않는다.
    """
    hidden = [label for key, label in _HIDDEN_TAB_LABELS
              if not visible.get(key)]
    if not hidden:
        return ""
    when = "새로고침하면" if live else "다시 생성하면"
    return ('<p class="summary-line" id="hidden-tabs-hint">'
            f"기록이 없어 숨겨진 탭: {'·'.join(hidden)} — "
            f"기록이 생기면 {when} 나타납니다.</p>")


def _verification_records(report):
    """검증 탭 기록: verify·게이트·리워드 해킹 이벤트만 추린다.

    실행 이벤트 원장에 있는 기록만 표시하고, 없으면 각 절에
    뜻별 라벨(verify 실행/게이트 이벤트/리워드 해킹 검사 기록
    없음)로 둔다. 게이트는 실패 이벤트만 기록되므로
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
                "verify 실행 기록 없음 — 추정하지 않습니다.")
        + section("게이트 기록",
                  [e for e in events if _is_gate_event(e)],
                  "게이트 이벤트 기록 없음 — 게이트는 "
                  "실패할 때만 기록되므로 통과를 뜻하지 않습니다.")
        + section("리워드 해킹 검사 기록",
                  [e for e in events if _is_reward_event(e)],
                  "리워드 해킹 검사 기록 없음 — 추정하지 않습니다."))


def render_html(report, live=False):
    """자급자족 HTML 대시보드 (탭: 개요/요구사항/데이터베이스/검증/변경이력/에이전트).

    정적 파일(--html)과 로컬 서버(--serve)가 같은 렌더러를 쓴다.
    live=True면 에이전트 탭과 개요 요약이 이벤트 엔드포인트를
    polling한다. 기록이 없는 데이터베이스/변경이력/에이전트 탭은
    만들지 않는다. 검증 탭은 요구사항이 있으면 관계 그래프 때문에
    검증 기록이 없어도 만든다 (_dashboard_tab_visibility 참조).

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
        f'<div class="kpi-sub">구현 {comp["total"]}건 중 완료 {comp["done"]}건 (기획 RFP {report.get("planning_total",0)}건 별도)'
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
    visible = _dashboard_tab_visibility(report)
    overview_head = (
        _progress_overview(report)
        + _ux_panel(report)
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
        _structure_panel(report)
        + '<section class="panel"><h2>전체 요구사항</h2>'
        '<p class="summary-line">REQ를 선택하면 상세 패널이 열립니다.</p>'
        f'<div class="filter-row"><label for="owner-filter">담당자</label>'
        f'<select id="owner-filter">{options}</select></div>'
        + _req_table(items, table_id="requirements-table",
                     owner_attr=True)
        + '<div class="empty-state" id="requirements-filter-empty" '
          'hidden>선택한 담당자의 요구사항이 없습니다.</div></section>')
    # --- 개요에 통합한 진척율 상세 (완료율 요약은 진행 현황과 중복이라 제외) ---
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
    progress_sections = (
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

    overview = (overview_head + progress_sections
                + _hidden_tabs_hint(visible, live=live))

    # --- 검증 (관계 그래프 통합) ---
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
            '<span class="reason reason-warn">verify 실행 기록 없음</span> '
            "(.harness/last-verify.json 없음 — "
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
        + _verification_records(report)
        + (_graph_panel(report)
           if items or report.get("total") else ""))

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
    tabs = [("overview", "개요", overview),
            ("requirements", "요구사항", requirements_panel)]
    if visible["database"]:
        tabs.append(("database", "데이터베이스",
                     _database_panel(report)))
    if visible["verification"]:
        tabs.append(("verification", "검증", verification_panel))
    if visible["changes"]:
        tabs.append(("changes", "변경이력", changes_panel))
    if visible["agents"]:
        tabs.append(("agents", "에이전트",
                     _agents_panel(report, live=live)))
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
{_interface_detail_dialog(report)}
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
# 서버 신원에 싣는 버전. render_harness.py의 SKILL_VERSION과 같은
# 값이어야 하며(버전 올릴 때 함께 바꾼다), 같은 버전 안 재렌더로
# 스크립트만 바뀐 경우까지 구분하려고 아래 지문(build)을 함께 싣는다.
DASHBOARD_VERSION = "0.12.28"
# 유휴 종료 기본값 30분: 탭이 열려 있으면 2초 polling 요청이 계속
# 와서 유휴로 치지 않으므로, 탭을 닫고 30분간 아무 요청이 없을 때만
# 스스로 종료한다. 세션마다 자동 실행된 서버가 무기한 쌓이는 것을
# 막되, 잠깐 자리를 비웠다 돌아와도 주소가 살아 있게 잡은 값이다.
# 다시 필요하면 --ensure-server/--serve로 새로 띄운다.
DASHBOARD_IDLE_TIMEOUT_SECONDS = 30 * 60

_dashboard_build_cache = None


def _dashboard_build():
    """이 스크립트 파일 내용의 지문 (sha256 앞 12자).

    재렌더로 pm_report.py 내용이 바뀌면 버전이 같아도 지문이 달라져
    옛 서버를 구분할 수 있다. 파일을 읽을 수 없으면 None이며, 그때는
    지문만으로 옛 서버라고 판정하지 않는다 (교체 반복 방지).
    """
    global _dashboard_build_cache
    if _dashboard_build_cache is None:
        try:
            with open(os.path.abspath(__file__), "rb") as f:
                _dashboard_build_cache = hashlib.sha256(
                    f.read()).hexdigest()[:12]
        except OSError:
            _dashboard_build_cache = ""
    return _dashboard_build_cache or None


def _is_stale_dashboard(state):
    """실행 중 서버가 현재 스크립트와 다른 옛 서버인지 판정.

    버전이 다르거나(버전 기록이 없는 구버전 포함), 같은 버전이라도
    지문이 다르면 옛 서버다. 현재 지문을 모르면 지문으로는 판정하지
    않는다.
    """
    if not state or state.get("version") != DASHBOARD_VERSION:
        return True
    build = _dashboard_build()
    return bool(build) and state.get("build") != build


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
                "version": DASHBOARD_VERSION,
                "build": _dashboard_build(),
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
            or health.get("port") != port \
            or health.get("version") != state.get("version") \
            or health.get("build") != state.get("build"):
        # 버전·지문까지 상태 파일과 health가 일치해야 같은 서버로 본다.
        # 구버전 서버는 둘 다 없어(None==None) 신원 확인은 통과하고,
        # 옛 서버 판정(_is_stale_dashboard)은 따로 한다.
        return None
    return state


def _stop_running_dashboard(root, running):
    """신원 확인된 서버를 종료하고 상태 파일을 정리한다. 성공하면 True."""
    try:
        os.kill(int(running["pid"]), signal.SIGTERM)
    except OSError:
        return False
    deadline = time.time() + 3
    while time.time() < deadline:
        if _dashboard_health(running["port"], timeout=0.3) is None:
            break
        time.sleep(0.1)
    else:
        return False
    # 상태 파일은 서버가 스스로 지우지만, 남아 있으면 pid 대조 후 정리
    state = _read_dashboard_state(root)
    if state and state.get("pid") == running["pid"]:
        try:
            os.remove(_dashboard_state_path(root))
        except OSError:
            pass
    return True


def ensure_dashboard_server(root, port):
    """세션 시작용: 서버가 없으면 띄우고 주소만 출력한다.

    브라우저는 열지 않는다. 재렌더 후 옛 서버(버전·지문 불일치)가
    떠 있으면 신원 확인 후 종료하고 새 서버로 교체한다. 어떤 실패도
    세션 시작을 막지 않도록 항상 0을 반환한다.
    """
    if PM_CONFIG.get("dashboard_server", "auto") == "off":
        print("대시보드 서버 자동 실행이 꺼져 있습니다 "
              "(pm.dashboard_server=off). 수동 실행: "
              "python3 scripts/pm_report.py --serve")
        return 0
    running = _running_dashboard(root)
    if running and not _is_stale_dashboard(running):
        print(f"대시보드 서버: {running['url']} "
              "(이미 실행 중이라 중복 실행하지 않았습니다. "
              "브라우저는 자동으로 열지 않습니다)")
        return 0
    if running:
        # 옛 서버를 못 끄면 새 서버를 겹쳐 띄우지 않는다 (두 서버가
        # 상태 파일을 서로 덮는 상태 방지). 주소는 옛 서버 것을 알린다.
        if not _stop_running_dashboard(root, running):
            print(f"대시보드 서버: {running['url']} "
                  "(재렌더 전 옛 서버가 실행 중인데 종료하지 못해 "
                  "교체하지 않았습니다. python3 scripts/pm_report.py "
                  "--stop-server 후 다시 실행하세요)")
            return 0
        print("재렌더 전 옛 대시보드 서버를 종료하고 새 서버로 "
              "교체합니다.")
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
        if running and not _is_stale_dashboard(running):
            print(f"대시보드 서버: {running['url']} "
                  "(127.0.0.1 전용, 브라우저는 자동으로 열지 않습니다. "
                  "종료: python3 scripts/pm_report.py --stop-server)")
            return 0
        if child.poll() is not None:
            break
        time.sleep(0.1)
    # 자식이 같은 프로젝트 서버를 발견하고 종료한 경우 한 번 더 확인
    running = _running_dashboard(root)
    if running and not _is_stale_dashboard(running):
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
        version = running.get("version") or "알 수 없음"
        line = (f"대시보드 서버 실행 중: {running['url']} "
                f"(pid {running['pid']}, 버전 {version})")
        if _is_stale_dashboard(running):
            line += (f" — 현재 스크립트(버전 {DASHBOARD_VERSION})와 "
                     "달라 재렌더 전 옛 서버입니다. "
                     "--ensure-server를 실행하면 새 서버로 교체합니다.")
        print(line)
    else:
        print("대시보드 서버가 실행 중이 아닙니다.")
    return 0


def stop_dashboard_server(root):
    """신원이 확인된 이 프로젝트 서버만 종료한다 (옛 서버 포함)."""
    running = _running_dashboard(root)
    if not running:
        print("대시보드 서버가 실행 중이 아닙니다 "
              "(신원이 확인된 서버가 없어 종료하지 않았습니다).")
        return 0
    if not _stop_running_dashboard(root, running):
        print("대시보드 서버를 종료하지 못했습니다: "
              f"{running['url']} (pid {running['pid']})")
        return 0
    print(f"대시보드 서버를 종료했습니다: {running['url']} "
          f"(pid {running['pid']})")
    return 0


def _fmt_idle_timeout(seconds):
    if seconds >= 60:
        return f"{int(seconds // 60)}분"
    return f"{seconds:g}초"


def serve_dashboard(root, port, build_current_report, auto_child=False,
                    idle_timeout_seconds=DASHBOARD_IDLE_TIMEOUT_SECONDS):
    """같은 대시보드를 로컬 서버 하나로 127.0.0.1에만 띄운다.

    별도 대시보드가 아니다. GET /는 같은 탭 대시보드를 다시
    렌더링하고, 에이전트 탭과 개요 요약은
    /api/execution-events를 polling한다.
    그 외 경로는 전부 404다 (디렉터리 목록·파일 서빙 없음).
    /api/health는 중복 실행 방지용 신원(프로젝트 식별자·pid·포트와
    버전·스크립트 지문)만 돌려준다. 브라우저를 자동으로 열지
    않는다. auto_child면 포트 충돌 시 신원을 확인해 같은 프로젝트의
    현재 서버면 중복 실행하지 않고, 옛 서버거나 다른 프로젝트/
    프로그램이면 다음 포트로 넘어간다. 허용된 Host의 요청이
    idle_timeout_seconds(기본 30분) 동안 없으면 스스로 종료한다 —
    탭이 열려 있으면 polling이 있어 유휴가 아니고, Host 거부
    요청은 활동으로 치지 않는다.
    """
    project_id = _dashboard_project_id(root)
    # 지문은 시작 시점에 고정한다. 재렌더로 파일이 바뀐 뒤 첫 health가
    # 새 파일 지문을 읽어 옛 코드가 새 서버인 척하지 않게 한다.
    _dashboard_build()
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

        # DNS 리바인딩 방지: 127.0.0.1에만 bind해도 악성 사이트가
        # 자기 도메인을 127.0.0.1로 다시 해석시키면 브라우저가 그
        # 도메인을 Host로 실어 이 서버에 닿을 수 있다. 그래서 Host
        # 호스트명이 로컬 이름일 때만 응답하고, 없거나 다르면 403이다.
        # 포트는 대조하지 않는다 — 리바인딩 요청은 접속 포트와 맞는
        # Host 포트를 그대로 실어 오므로 포트 대조는 방어를 더하지
        # 못하고, 포트 포워딩처럼 Host 포트만 달라지는 정상 접속만
        # 깬다. (health 확인은 127.0.0.1:<실제 포트>로 오므로 통과한다.)
        _ALLOWED_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})

        def _host_allowed(self):
            hosts = self.headers.get_all("Host") or []
            if len(hosts) != 1:
                return False
            host = hosts[0].strip()
            if host.startswith("["):
                end = host.find("]")
                if end < 0:
                    return False
                name, rest = host[1:end], host[end + 1:]
                if rest and not rest.startswith(":"):
                    return False
                has_port, port = bool(rest), rest[1:]
            elif host.lower() == "::1":
                name, has_port, port = host, False, ""
            else:
                name, sep, port = host.partition(":")
                if ":" in port:  # 대괄호 없는 IPv6 등 형식 오류
                    return False
                has_port = bool(sep)
            if has_port and (not port.isascii() or not port.isdigit()
                             or len(port) > 5
                             or not 1 <= int(port) <= 65535):
                return False
            return name.lower() in self._ALLOWED_HOSTS

        def _check_host(self):
            if self._host_allowed():
                # 유휴 종료용 활동 기록. 거부된 Host 요청은 세지
                # 않으므로 외부 스캔·리바인딩 시도가 서버를 살려
                # 두지 못한다.
                self.server.last_activity_at = time.monotonic()
                return True
            self._send(403, "허용되지 않은 Host",
                       "text/plain; charset=utf-8")
            return False

        def do_GET(self):
            if not self._check_host():
                return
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
                    "version": DASHBOARD_VERSION,
                    "build": _dashboard_build(),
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
            if not self._check_host():
                return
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
            if health and health.get("project_id") == project_id \
                    and not _is_stale_dashboard(health):
                print(f"대시보드 서버: http://127.0.0.1:{candidate}/ "
                      "(이미 실행 중이라 중복 실행하지 않았습니다. "
                      "브라우저는 자동으로 열지 않습니다)", flush=True)
                return 0
            # 같은 프로젝트 옛 서버가 포트를 쥐고 있으면(상태 파일이
            # 없어 ensure가 교체하지 못한 경우) health만으로는 pid를
            # 믿고 종료하지 않고, auto_child는 다음 포트로 넘어가
            # 새 서버를 띄운다. 옛 서버는 유휴 종료·수동 종료 대상이다.
            if not auto_child:
                break
    if server is None:
        print(f"오류: 로컬 서버를 띄울 수 없습니다 (127.0.0.1:{port}): "
              f"{(last_error.strerror or last_error) if last_error else ''} "
              "— 다른 포트를 --port로 지정하세요.", file=sys.stderr)
        return 2
    actual_port = server.server_address[1]
    server.last_activity_at = time.monotonic()
    _write_dashboard_state(root, actual_port)
    idle_note = ""
    if idle_timeout_seconds and idle_timeout_seconds > 0:
        idle_note = (f", 요청 없이 "
                     f"{_fmt_idle_timeout(idle_timeout_seconds)} "
                     "지나면 자동 종료")
    print(f"대시보드 서버: http://127.0.0.1:{actual_port}/ "
          "(같은 대시보드, 브라우저는 자동으로 열지 않습니다. "
          + ("종료: python3 scripts/pm_report.py --stop-server"
             if auto_child else "종료: 이 터미널에서 Ctrl+C")
          + idle_note + ")",
          flush=True)
    stop_watchdog = threading.Event()
    if idle_timeout_seconds and idle_timeout_seconds > 0:
        def _idle_watchdog():
            interval = min(5.0, max(0.05, idle_timeout_seconds / 10))
            while not stop_watchdog.wait(interval):
                idle_for = time.monotonic() - server.last_activity_at
                if idle_for >= idle_timeout_seconds:
                    print("대시보드 서버: 요청이 없어 유휴 종료합니다 "
                          f"({_fmt_idle_timeout(idle_timeout_seconds)}). "
                          "다시 보려면 --ensure-server/--serve로 "
                          "실행하세요.", flush=True)
                    server.shutdown()
                    return

        threading.Thread(target=_idle_watchdog, daemon=True,
                         name="dashboard-idle-watchdog").start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n서버를 종료했습니다.")
    finally:
        stop_watchdog.set()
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
                         "자동으로 열지 않는다. 종료는 Ctrl+C, 요청 없이 "
                         "30분 지나면 자동 종료")
    ap.add_argument("--ensure-server", action="store_true",
                    help="세션 시작 훅용: 로컬 서버가 없으면 자동 실행하고 "
                         "주소만 출력한다. 이미 떠 있으면 중복 실행하지 "
                         "않고(재렌더 전 옛 서버면 새 서버로 교체), "
                         "브라우저는 열지 않는다. "
                         "pm.dashboard_server=off면 실행하지 않는다")
    ap.add_argument("--server-status", action="store_true",
                    help="대시보드 로컬 서버 실행 상태와 주소·pid·버전 표시 "
                         "(재렌더 전 옛 서버면 함께 알림)")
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
        raw_interfaces = []
        raw_database = None
        for source in (spec, tasks_data):
            if isinstance(source, dict) and source.get("interfaces") \
                    and not raw_interfaces:
                raw_interfaces = source["interfaces"]
            if isinstance(source, dict) and source.get("database") \
                    and raw_database is None:
                raw_database = source["database"]
        report = build_report(items, today, warn_days,
                              req_items(trace, "requirements", warnings), warnings,
                              tdd_mode=tdd_mode,
                              last_verify=load_last_verify(root, today),
                              execution=load_execution_events(root),
                              stage=load_stage(root),
                              interfaces=normalize_interfaces(
                                  raw_interfaces),
                              database_tables=normalize_database_tables(
                                  raw_database),
                              ux=build_ux_progress(spec))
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
