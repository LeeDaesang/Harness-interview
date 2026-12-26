#!/usr/bin/env python3
"""요구사항 → GitHub/GitLab Issues 동기화 — harness-interview가 프로젝트 scripts/sync_issues.py로 생성한다.

pm.mode=full 프로젝트 전용이다. 항목마다 `gh issue create`(GitHub) 또는
`glab issue create`(GitLab) 명령을 만들되
기본은 dry-run(명령만 출력)이며, --execute를 명시할 때만 실제로 실행한다.
이미 만든 이슈는 .harness/issue-map.yaml에 SRS→이슈 번호로 기록해
중복 생성을 막는다. issue-map 쓰기 경로는 실경로 기준 프로젝트 안이어야
하며, 밖을 가리키는 symlink면 gh를 부르기 전에 거부한다.

전제: GitHub/GitLab 레포 + 사용자 CLI 로그인(gh/glab auth login).
토큰은 저장하지 않는다. 라벨(SRS ID, milestone:<이름>)과 마일스톤은
레포에 미리 있어야 하며, 없으면 CLI가 실패한다.
담당자(owner)는 사용자명 형식일 때만 --assignee로 지정한다. Jira 미지원.
"""
import argparse
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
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


def _provider():
    value = str(PM_CONFIG.get("provider") or "github").lower()
    return value if value in ("github", "gitlab") else "github"


def _cli():
    return "glab" if _provider() == "gitlab" else "gh"


def _platform_name():
    return "GitLab" if _provider() == "gitlab" else "GitHub"

_USERNAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
_ISSUE_URL_RE = re.compile(r"/issues/(\d+)\b")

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


def load_yaml_file(path):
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


def req_items(data, key):
    if not isinstance(data, dict):
        return []
    items = data.get(key) or []
    return [i for i in items if isinstance(i, dict) and i.get("id")] \
        if isinstance(items, list) else []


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


def load_issue_map(path):
    """{SRS id: 이슈 번호} 반환. 맵 형식과 목록 형식 둘 다 읽는다."""
    data, err = load_yaml_file(path)
    if err:
        raise ValueError(err)
    out = {}
    if isinstance(data, dict):
        issues = data.get("issues")
        if isinstance(issues, dict):
            for rid, number in issues.items():
                if isinstance(number, int) and not isinstance(number, bool):
                    out[str(rid)] = number
        elif isinstance(issues, list):
            for entry in issues:
                if isinstance(entry, dict) and entry.get("id") \
                        and isinstance(entry.get("issue"), int):
                    out[str(entry["id"])] = entry["issue"]
    return out


def save_issue_map(path, issue_map, root=None):
    if root is not None:
        problem = _check_write_path(root, path, "issue-map 경로")
        if problem:
            raise ValueError(problem)
    lines = [f"# harness-interview 이슈 맵 — SRS → {_platform_name()} 이슈 번호 (중복 생성 방지)",
             "issues:"]
    for rid in sorted(issue_map):
        lines.append(f"  {json.dumps(rid, ensure_ascii=False)}: {issue_map[rid]}")
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")


def _acceptance_text(value):
    """구조화 AC(v0.10.0)와 구형 문자열을 이슈 본문 문구로."""
    if isinstance(value, (str, int, float)):
        return str(value)
    if isinstance(value, dict):
        value = [value]
    parts = []
    for ac in value if isinstance(value, (list, tuple)) else []:
        if not isinstance(ac, dict):
            parts.append(f"- {ac}")
            continue
        label = ac.get("id") or "AC-?"
        if ac.get("given") or ac.get("when") or ac.get("then"):
            body = (f"Given {ac.get('given', '')} / "
                    f"When {ac.get('when', '')} / "
                    f"Then {ac.get('then', '')}")
        else:
            checklist = ac.get("checklist") or []
            if isinstance(checklist, str):
                checklist = [checklist]
            body = "; ".join(str(c) for c in checklist)
        parts.append(f"- {label}: {body}")
    return "\n".join(parts)


def issue_body(req):
    lines = [f"요구사항 {req['id']} — harness-interview sync_issues 생성", ""]
    if req.get("success_goal"):
        lines += ["## 성공 목표", "", str(req["success_goal"]), ""]
    criteria = req.get("success_criteria")
    if criteria:
        lines += ["## 성공 기준", ""]
        if isinstance(criteria, dict):
            criteria = [criteria]
        for item in criteria if isinstance(criteria, (list, tuple)) else [criteria]:
            if isinstance(item, dict):
                proposed = " [제안]" if item.get("origin") == "proposed" \
                    or item.get("proposed") else ""
                verification = item.get("verification") or []
                if isinstance(verification, str):
                    verification = [verification]
                suffix = (" (검증: " + ", ".join(str(v) for v in verification)
                          + ")") if verification else ""
                lines.append(f"- {item.get('id') or 'SC-?'}: "
                             f"{item.get('text') or ''}{proposed}{suffix}")
            else:
                lines.append(f"- {item}")
        lines.append("")
    if req.get("acceptance"):
        lines += ["## 수용 기준", "", _acceptance_text(req["acceptance"]), ""]
    bdd = req.get("bdd")
    if isinstance(bdd, dict) and bdd.get("decision"):
        lines += [f"BDD 판정: {bdd['decision']}"
                  + (f" — {bdd['rationale']}" if bdd.get("rationale")
                     else ""), ""]
    lines.append("## PM 정보")
    for label, field in (("우선순위", "priority"), ("담당", "owner"),
                         ("기한", "due"), ("마일스톤", "milestone"),
                         ("상태", "status"), ("추정", "estimate")):
        if req.get(field) is not None:
            lines.append(f"- {label}: {req[field]}")
    return "\n".join(lines) + "\n"


def build_command(req, repo=None, extra_labels=()):
    if _provider() == "gitlab":
        cmd = ["glab", "issue", "create"]
        if repo:
            cmd += ["-R", repo]
        cmd += ["--title", f"[{req['id']}] {req.get('title') or ''}".rstrip(),
                "--description", issue_body(req), "--yes",
                "--label", str(req["id"])]
    else:
        cmd = ["gh", "issue", "create"]
        if repo:
            cmd += ["--repo", repo]
        cmd += ["--title", f"[{req['id']}] {req.get('title') or ''}".rstrip(),
                "--body", issue_body(req),
                "--label", str(req["id"])]
    if req.get("milestone"):
        cmd += ["--label", f"milestone:{req['milestone']}",
                "--milestone", str(req["milestone"])]
    for label in extra_labels:
        cmd += ["--label", label]
    owner = req.get("owner")
    if isinstance(owner, str) and _USERNAME_RE.match(owner.strip()):
        cmd += ["--assignee", owner.strip()]
    return cmd


def parse_issue_number(text):
    match = _ISSUE_URL_RE.search(text or "")
    if match:
        return int(match.group(1))
    match = re.search(r"#(\d+)\b", text or "")
    return int(match.group(1)) if match else None


def main(argv=None):
    ap = argparse.ArgumentParser(
        description=f"요구사항 → {_platform_name()} Issues 동기화 (pm.mode={PM_MODE}, "
                    "harness-interview 생성). 기본은 dry-run이며 --execute일 때만 "
                    "실제로 만듭니다. Jira 미지원, 토큰 미저장.")
    ap.add_argument("--project-dir", default=".", help="프로젝트 루트 (기본: 현재 폴더)")
    ap.add_argument("--dry-run", action="store_true",
                    help="실행할 CLI 명령만 출력 (기본 동작과 동일)")
    ap.add_argument("--execute", action="store_true",
                    help="실제로 이슈를 만들고 .harness/issue-map.yaml에 기록")
    ap.add_argument("--repo", help="대상 레포 (GitHub OWNER/REPO, GitLab group/project)")
    ap.add_argument("--label", action="append", default=[],
                    help="모든 이슈에 추가로 붙일 라벨 (반복 가능)")
    ap.add_argument("--spec-seed", help="spec-seed 경로 (기본: <project>/spec-seed.yaml)")
    ap.add_argument("--tasks", help="작업 원장 경로 (기본: <project>/tasks.yaml)")
    args = ap.parse_args(argv)

    if args.dry_run and args.execute:
        print("오류: --dry-run과 --execute는 함께 쓸 수 없습니다.", file=sys.stderr)
        return 2
    if PM_MODE != "full":
        print(f"오류: {_platform_name()} Issues 연동은 pm.mode=full 전용입니다 (현재 내장 모드: {PM_MODE}). "
              "seed에서 full을 정하고 재렌더하세요.", file=sys.stderr)
        return 2
    root = os.path.abspath(args.project_dir)
    spec_path = args.spec_seed or os.path.join(root, "spec-seed.yaml")
    tasks_path = args.tasks or os.path.join(root, "tasks.yaml")
    spec, spec_err = load_yaml_file(spec_path)
    tasks_data, tasks_err = load_yaml_file(tasks_path)
    for err in (spec_err, tasks_err):
        if err:
            print(f"오류: {err}", file=sys.stderr)
            return 2
    reqs = req_items(spec, "requirements") or req_items(tasks_data, "tasks")
    if not reqs:
        print("오류: 읽을 요구사항이 없습니다. spec-seed.yaml의 requirements 또는 "
              "tasks.yaml의 tasks가 필요합니다.", file=sys.stderr)
        return 2
    map_path = os.path.join(root, ".harness", "issue-map.yaml")
    try:
        issue_map = load_issue_map(map_path)
    except ValueError as e:
        print(f"오류: {e}", file=sys.stderr)
        return 2

    pending = [r for r in reqs if str(r["id"]) not in issue_map]
    skipped = [r for r in reqs if str(r["id"]) in issue_map]
    for req in skipped:
        print(f"건너뜀: {req['id']} — 이미 이슈 #{issue_map[str(req['id'])]} "
              "(.harness/issue-map.yaml 기록, 중복 생성 방지)")

    if not args.execute:
        print(f"dry-run — 아무것도 실행하지 않습니다. 생성 예정 {len(pending)}건, "
              f"건너뜀 {len(skipped)}건. 실제로 만들려면 --execute를 붙이세요.")
        for req in pending:
            print("  " + shlex.join(build_command(req, args.repo, args.label)))
            owner = req.get("owner")
            if owner and not (isinstance(owner, str) and _USERNAME_RE.match(owner.strip())):
                print(f"  # 참고: {req['id']} 담당 {owner!r}은(는) 사용자명 형식이 "
                      "아니라 --assignee를 생략했습니다 (본문에는 기록됨)")
        return 0

    problem = _check_write_path(root, map_path, "issue-map 경로")
    if problem:
        print(problem, file=sys.stderr)
        return 2
    if not shutil.which(_cli()):
        print(f"오류: {_cli()} CLI가 없습니다. 설치하고 `{_cli()} auth login` 하세요.",
              file=sys.stderr)
        return 2
    created = 0
    for req in pending:
        cmd = build_command(req, args.repo, args.label)
        print("+ " + shlex.join(cmd))
        resolved = shutil.which(cmd[0]) if cmd else None
        result = subprocess.run([resolved or cmd[0], *cmd[1:]], cwd=root, capture_output=True, text=True, encoding="utf-8")
        output = (result.stdout or "") + (result.stderr or "")
        if result.returncode != 0:
            print(f"오류: {req['id']} 이슈 생성 실패 (exit {result.returncode}): "
                  f"{output.strip()}", file=sys.stderr)
            print(f"여기까지 {created}건 생성·기록했습니다. 라벨/마일스톤이 레포에 "
                  f"있는지, {_cli()} 인증이 됐는지 확인 후 다시 실행하세요 "
                  "(기록된 SRS는 건너뜁니다).", file=sys.stderr)
            return result.returncode or 1
        number = parse_issue_number(output)
        if number is None:
            print(f"오류: {req['id']} 이슈 번호를 출력에서 찾지 못했습니다: "
                  f"{output.strip()!r} — .harness/issue-map.yaml에 수동으로 기록하세요.",
                  file=sys.stderr)
            return 1
        issue_map[str(req["id"])] = number
        save_issue_map(map_path, issue_map, root=root)
        created += 1
        print(f"생성: {req['id']} → 이슈 #{number} (issue-map 기록 완료)")
    print(f"동기화 완료: 생성 {created}건, 건너뜀 {len(skipped)}건.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
