"""PyYAML이 없는 환경(사내 폐쇄망 등)을 위한 최소 YAML 파서.

harness-seed.yaml이 사용하는 부분집합을 지원한다:
중첩 맵, 블록 리스트(맵 항목 이어쓰기 포함), 인라인 리스트/맵(여러 줄 가능),
문자열/숫자/불리언/null, 주석, 블록 스칼라(|, > 와 chomping 지시자),
앵커(&이름)/별칭(*이름)/병합 키(<<), 문서 시작(---)/끝(...).

지원하지 않는 구문(태그, 명시적 키 ?, 탭 들여쓰기, 들여쓰기 불일치 등)은
조용히 버리지 않고 YamlLiteError(줄 번호 포함)로 명확히 실패한다.

입력 상한(_yaml_guard와 동일): 크기 1MiB, 중첩 깊이 64, 항목 수
(별칭 확장 후) 100,000개, 문자열 100,000자. 별칭은 deepcopy로
펼쳐지므로 펼치기 전에 확장 규모를 세어 billion laughs류 앵커
폭주를 거부한다. 초과 시 한국어 YamlLiteError를 던진다.

직접 실행:
  python3 _yaml_lite.py --help
  python3 _yaml_lite.py <파일.yaml>   # 파싱 결과를 JSON으로 출력
  python3 _yaml_lite.py -             # 표준 입력에서 읽음
"""
import copy
import json
import math
import os
import re
import sys
import os as _os
sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
from _pyversion import ensure_python_version  # noqa: E402
ensure_python_version()

MAX_YAML_BYTES = 1024 * 1024
MAX_YAML_DEPTH = 64
MAX_YAML_ITEMS = 100000
MAX_YAML_STRING = 100000
MAX_YAML_EXPANDED_BYTES = 4 * 1024 * 1024
MAX_YAML_INDENT = MAX_YAML_DEPTH * 2

# 별칭/병합 키 확장 누적 개수 (safe_load 호출마다 초기화).
# deepcopy 전에 세어 상한을 넘으면 펼치지 않고 거부한다.
_alias_expanded = [0]
_alias_bytes = [0]


class YamlLiteError(ValueError):
    """지원하지 않는 구문/형식 오류. 메시지는 한국어로 줄 번호를 포함한다."""


def _err(lineno, msg):
    return YamlLiteError(f"YAML 파싱 오류 (줄 {lineno}): {msg}")


def _limit_error(what, actual, limit):
    return YamlLiteError(
        f"YAML 입력 상한 초과: {what}이(가) 상한을 넘었습니다 "
        f"(실제 {actual}, 상한 {limit}). 파일을 나누거나 내용을 줄인 뒤 "
        "다시 실행하세요. (앵커/별칭 폭주 방지 상한 포함)")


def _count_nodes(value, cap):
    """노드 수를 cap에서 조기 종료하며 센다 (공유 구조도 펼친 규모로)."""
    total = 0
    stack = [value]
    while stack:
        node = stack.pop()
        total += 1
        if total > cap:
            return total
        if isinstance(node, dict):
            for key, item in node.items():
                stack.append(key)
                stack.append(item)
        elif isinstance(node, (list, tuple)):
            stack.extend(node)
    return total


def _count_bytes(value, cap):
    total = 0
    stack = [value]
    while stack:
        node = stack.pop()
        if isinstance(node, str):
            total += len(node.encode("utf-8"))
        elif isinstance(node, dict):
            for key, item in node.items():
                stack.append(key); stack.append(item)
        elif isinstance(node, (list, tuple)):
            stack.extend(node)
        if total > cap:
            return total
    return total


def _charge_alias_expansion(value, lineno=0):
    """별칭/병합 deepcopy 전에 확장 규모(노드·바이트)를 상한에 반영한다."""
    _alias_expanded[0] += _count_nodes(
        value, MAX_YAML_ITEMS - _alias_expanded[0])
    if _alias_expanded[0] > MAX_YAML_ITEMS:
        raise _limit_error("항목 수(앵커/별칭 확장 후)",
                           _alias_expanded[0], MAX_YAML_ITEMS)
    _alias_bytes[0] += _count_bytes(
        value, MAX_YAML_EXPANDED_BYTES - _alias_bytes[0])
    if _alias_bytes[0] > MAX_YAML_EXPANDED_BYTES:
        raise _limit_error("확장 바이트(앵커/별칭 확장 후)",
                           _alias_bytes[0], MAX_YAML_EXPANDED_BYTES)


def _check_text_limits(text):
    size = len(text.encode("utf-8"))
    if size > MAX_YAML_BYTES:
        raise _limit_error("파일 크기(바이트)", size, MAX_YAML_BYTES)
    for line in text.splitlines():
        stripped = line.lstrip(" ")
        indent = len(line) - len(stripped)
        if indent > MAX_YAML_INDENT:
            raise _limit_error("들여쓰기 깊이(공백 수)", indent,
                               MAX_YAML_INDENT)
        dashes = 0
        rest = stripped
        while rest.startswith("- "):
            dashes += 1
            rest = rest[2:].lstrip(" ")
        if dashes > MAX_YAML_DEPTH:
            raise _limit_error("리스트 중첩 깊이", dashes, MAX_YAML_DEPTH)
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
                    raise _limit_error("중첩 깊이", depth, MAX_YAML_DEPTH)
            elif ch in "]}":
                depth = max(0, depth - 1)
        i += 1


def _check_value_limits(value):
    """파싱 후 항목 수·깊이·문자열 길이 검사 (반복 스택, 재귀 없음)."""
    total = 0
    total_bytes = 0
    stack = [(value, 0)]
    while stack:
        node, depth = stack.pop()
        total += 1
        if total > MAX_YAML_ITEMS:
            raise _limit_error("항목 수(앵커/별칭 확장 후)", total,
                               MAX_YAML_ITEMS)
        if depth > MAX_YAML_DEPTH:
            raise _limit_error("중첩 깊이", depth, MAX_YAML_DEPTH)
        if isinstance(node, str):
            total_bytes += len(node.encode("utf-8"))
            if total_bytes > MAX_YAML_EXPANDED_BYTES:
                raise _limit_error("확장 바이트(앵커/별칭 확장 후)",
                                   total_bytes, MAX_YAML_EXPANDED_BYTES)
            if len(node) > MAX_YAML_STRING:
                raise _limit_error("문자열 길이", len(node),
                                   MAX_YAML_STRING)
        elif isinstance(node, dict):
            for key, item in node.items():
                stack.append((key, depth + 1))
                stack.append((item, depth + 1))
        elif isinstance(node, (list, tuple)):
            for item in node:
                stack.append((item, depth + 1))
    return value


def _strip_comment(line):
    in_s = in_d = False
    i = 0
    while i < len(line):
        ch = line[i]
        if in_d and ch == "\\":
            i += 2
            continue
        if ch == "'" and not in_d:
            if in_s and i + 1 < len(line) and line[i + 1] == "'":
                i += 2
                continue
            in_s = not in_s
        elif ch == '"' and not in_s:
            in_d = not in_d
        elif ch == "#" and not in_s and not in_d and (i == 0 or line[i - 1] in " \t"):
            return line[:i].rstrip()
        i += 1
    return line.rstrip()


def _split_top(text, lineno=0):
    parts, depth, in_s, in_d, cur = [], 0, False, False, ""
    i = 0
    while i < len(text):
        ch = text[i]
        if in_d and ch == "\\":
            cur += text[i:i + 2]
            i += 2
            continue
        if ch == "'" and not in_d:
            if in_s and i + 1 < len(text) and text[i + 1] == "'":
                cur += "''"
                i += 2
                continue
            in_s = not in_s
        elif ch == '"' and not in_s:
            in_d = not in_d
        elif not in_s and not in_d:
            if ch in "[{":
                depth += 1
            elif ch in "]}":
                depth -= 1
                if depth < 0:
                    raise _err(lineno, f"닫는 괄호가 짝이 맞지 않습니다: {text!r}")
            elif ch == "," and depth == 0:
                parts.append(cur.strip())
                cur = ""
                i += 1
                continue
        cur += ch
        i += 1
    if in_s or in_d:
        raise _err(lineno, f"따옴표가 닫히지 않았습니다: {text!r}")
    if depth != 0:
        raise _err(lineno, f"인라인 컬렉션 괄호가 닫히지 않았습니다: {text!r}")
    if cur.strip() or parts:
        parts.append(cur.strip())
    return parts


_ESCAPES = {"0": "\0", "a": "\a", "b": "\b", "t": "\t", "\t": "\t", "n": "\n",
            "v": "\v", "f": "\f", "r": "\r", "e": "\x1b", '"': '"', "/": "/",
            "\\": "\\", " ": " ", "_": "\xa0"}


def _double_quoted(text, lineno):
    out, i = [], 1
    while i < len(text):
        ch = text[i]
        if ch == '"':
            if text[i + 1:].strip():
                raise _err(lineno, f"닫는 따옴표 뒤에 알 수 없는 내용이 있습니다: {text!r}")
            return "".join(out)
        if ch == "\\":
            if i + 1 >= len(text):
                break
            esc = text[i + 1]
            if esc in _ESCAPES:
                out.append(_ESCAPES[esc])
                i += 2
            elif esc in ("x", "u", "U"):
                width = {"x": 2, "u": 4, "U": 8}[esc]
                digits = text[i + 2:i + 2 + width]
                try:
                    out.append(chr(int(digits, 16)))
                except (ValueError, OverflowError):
                    raise _err(lineno, f"잘못된 이스케이프입니다: \\{esc}{digits}")
                i += 2 + width
            else:
                raise _err(lineno, f"지원하지 않는 이스케이프입니다: \\{esc}")
        else:
            out.append(ch)
            i += 1
    raise _err(lineno, f"큰따옴표가 닫히지 않았습니다: {text!r}")


def _single_quoted(text, lineno):
    out, i = [], 1
    while i < len(text):
        ch = text[i]
        if ch == "'":
            if i + 1 < len(text) and text[i + 1] == "'":
                out.append("'")
                i += 2
                continue
            if text[i + 1:].strip():
                raise _err(lineno, f"닫는 따옴표 뒤에 알 수 없는 내용이 있습니다: {text!r}")
            return "".join(out)
        out.append(ch)
        i += 1
    raise _err(lineno, f"작은따옴표가 닫히지 않았습니다: {text!r}")


_INT_RE = re.compile(r"^[+-]?(\d[\d_]*|0x[0-9a-fA-F_]+|0o[0-7_]+)$")
_FLOAT_RE = re.compile(
    r"^[+-]?(\d[\d_]*)?\.\d[\d_]*([eE][+-]?\d+)?$|^[+-]?\d[\d_]*[eE][+-]?\d+$")


def _merge_into(out, value, lineno):
    sources = value if isinstance(value, list) else [value]
    for src in sources:
        if not isinstance(src, dict):
            raise _err(lineno, "병합 키(<<)의 값은 맵 또는 맵 리스트여야 합니다")
        for k, v in src.items():
            if k not in out:
                _charge_alias_expansion(v, lineno)
                out[k] = copy.deepcopy(v)


def _scalar(text, lineno=0, anchors=None):
    """인라인 값(스칼라/플로우 컬렉션/별칭)을 파싱한다."""
    text = text.strip()
    if not text.startswith(("[", "{")) and len(text) > MAX_YAML_STRING:
        raise _limit_error("문자열 길이", len(text), MAX_YAML_STRING)
    if text.startswith("*"):
        name = text[1:].strip()
        if not name or any(c.isspace() for c in name):
            raise _err(lineno, f"잘못된 별칭입니다: {text!r}")
        if not anchors or name not in anchors:
            raise _err(lineno, f"정의되지 않은 별칭입니다: *{name}")
        _charge_alias_expansion(anchors[name], lineno)
        return copy.deepcopy(anchors[name])
    if text.startswith("!"):
        raise _err(lineno, f"YAML 태그는 지원하지 않습니다: {text!r} "
                           "(태그를 제거하거나 PyYAML 환경을 사용하세요)")
    if text.startswith("["):
        if not text.endswith("]"):
            raise _err(lineno, f"인라인 리스트가 닫히지 않았습니다: {text!r}")
        inner = text[1:-1].strip()
        return [_scalar(p, lineno, anchors) for p in _split_top(inner, lineno)] if inner else []
    if text.startswith("{"):
        if not text.endswith("}"):
            raise _err(lineno, f"인라인 맵이 닫히지 않았습니다: {text!r}")
        inner = text[1:-1].strip()
        out = {}
        explicit = set()
        if not inner:
            return out
        for part in _split_top(inner, lineno):
            if not part:
                continue
            kv = _split_key(part, lineno)
            if kv is None:
                raise _err(lineno, f"인라인 맵 항목에 ':'가 없습니다: {part!r}")
            key, rest = kv
            if key == "<<":
                _merge_into(out, _scalar(rest, lineno, anchors), lineno)
            elif key in explicit:
                raise _err(lineno, f"YAML 중복 키: {key!r}가 두 번 있습니다")
            else:
                explicit.add(key)
                out[key] = _scalar(rest, lineno, anchors) if rest else None
        return out
    if text.startswith('"'):
        return _double_quoted(text, lineno)
    if text.startswith("'"):
        return _single_quoted(text, lineno)
    if text[:1] in "|>":
        raise _err(lineno, "블록 스칼라(|, >)는 값 위치에서만 쓸 수 있습니다")
    if ": " in text or text.endswith(":"):
        raise _err(lineno, f"일반 스칼라 안에 ': '가 있습니다 (따옴표로 감싸세요): {text!r}")
    low = text.lower()
    if low in ("true", "yes", "on"):
        return True
    if low in ("false", "no", "off"):
        return False
    if low in ("null", "~", ""):
        return None
    if low in (".inf", "+.inf"):
        return math.inf
    if low == "-.inf":
        return -math.inf
    if low == ".nan":
        return math.nan
    if _INT_RE.match(text):
        cleaned = text.replace("_", "")
        try:
            return int(cleaned, 0)
        except ValueError:
            return int(cleaned)
    if _FLOAT_RE.match(text):
        return float(text.replace("_", ""))
    return text


def _split_key(text, lineno=0):
    """'key: value' → (key, value) 또는 맵 줄이 아니면 None.

    따옴표/플로우 안의 ':'는 키 구분자로 보지 않는다.
    """
    if text.startswith("? "):
        raise _err(lineno, "명시적 키(? key) 구문은 지원하지 않습니다")
    in_s = in_d = False
    depth = 0
    i = 0
    while i < len(text):
        ch = text[i]
        if in_d and ch == "\\":
            i += 2
            continue
        if ch == "'" and not in_d:
            if in_s and i + 1 < len(text) and text[i + 1] == "'":
                i += 2
                continue
            in_s = not in_s
        elif ch == '"' and not in_s:
            in_d = not in_d
        elif not in_s and not in_d:
            if ch in "[{":
                depth += 1
            elif ch in "]}":
                depth -= 1
            elif ch == ":" and depth == 0:
                nxt = text[i + 1:i + 2]
                if nxt in ("", " ", "\t"):
                    raw_key = text[:i].strip()
                    if not raw_key:
                        raise _err(lineno, f"키가 비어 있습니다: {text!r}")
                    if raw_key.startswith(('"', "'")):
                        key = _scalar(raw_key, lineno)
                    elif raw_key.startswith(("[", "{")):
                        raise _err(lineno, f"컬렉션 키는 지원하지 않습니다: {raw_key!r}")
                    else:
                        key = raw_key
                    if isinstance(key, str) and len(key) > MAX_YAML_STRING:
                        raise _limit_error("문자열 길이(키)", len(key),
                                           MAX_YAML_STRING)
                    return key, text[i + 1:].strip()
        i += 1
    return None


_BLOCK_SCALAR_RE = re.compile(r"^([|>])([+-]?)([1-9]?)([+-]?)\s*$")
_ANCHOR_RE = re.compile(r"^&([^\s\[\]{},]+)(?:\s+(.*))?$", re.S)


class _Parser:
    def __init__(self, text):
        self.raw = text.splitlines()
        self.pos = 0
        self.anchors = {}
        self.virtual = []  # "- key: v"를 맵 줄로 바꾼 가상 줄 스택

    def _significant(self, index):
        while index < len(self.raw):
            raw = self.raw[index]
            if "\t" in raw[:len(raw) - len(raw.lstrip())]:
                raise _err(index + 1, "들여쓰기에 탭을 쓸 수 없습니다 (공백으로 바꾸세요)")
            stripped = _strip_comment(raw)
            if not stripped.strip():
                index += 1
                continue
            indent = len(stripped) - len(stripped.lstrip(" "))
            return index, indent, stripped.strip()
        return None

    def peek(self):
        if self.virtual:
            return self.virtual[-1]
        found = self._significant(self.pos)
        if found is None:
            return None
        index, indent, text = found
        return (index + 1, indent, text)

    def advance(self):
        if self.virtual:
            return self.virtual.pop()
        found = self._significant(self.pos)
        if found is None:
            return None
        index, indent, text = found
        self.pos = index + 1
        return (index + 1, indent, text)

    def parse(self):
        first = self.peek()
        if first is None:
            return None
        if first[2] == "---" or first[2].startswith("--- "):
            lineno, indent, text = self.advance()
            rest = text[3:].strip()
            if rest:
                self.virtual.append((lineno, indent, rest))
        elif first[2].startswith("%"):
            raise _err(first[0], "YAML 지시자(%...)는 지원하지 않습니다")
        value = self.parse_block(self.peek()[1]) if self.peek() else None
        nxt = self.peek()
        if nxt is not None:
            if nxt[2] == "...":
                self.advance()
                nxt = self.peek()
                if nxt is not None:
                    raise _err(nxt[0], "문서 끝(...) 뒤에 내용이 있습니다 "
                                       "(여러 문서는 지원하지 않습니다)")
            elif nxt[2].startswith("---"):
                raise _err(nxt[0], "여러 YAML 문서는 지원하지 않습니다")
            else:
                raise _err(nxt[0], f"들여쓰기가 맞지 않거나 해석할 수 없는 줄입니다: {nxt[2]!r}")
        return value

    def parse_block(self, indent):
        line = self.peek()
        if line is None or line[1] < indent:
            return None
        lineno, ind, text = line
        if ind != indent:
            raise _err(lineno, f"들여쓰기가 맞지 않습니다 (기대 {indent}칸, 실제 {ind}칸): {text!r}")
        if text == "-" or text.startswith("- "):
            return self.parse_list(indent)
        if _split_key(text, lineno) is not None:
            return self.parse_map(indent)
        self.advance()
        return self.parse_value(text, lineno, indent - 1)

    def parse_map(self, indent):
        out = {}
        explicit = set()
        while True:
            line = self.peek()
            if line is None:
                break
            lineno, ind, text = line
            if ind < indent or text in ("...", "---") or text.startswith("--- ") \
                    or (ind == indent and (text == "-" or text.startswith("- "))):
                break
            if ind > indent:
                raise _err(lineno, f"들여쓰기가 맞지 않습니다 (기대 {indent}칸, 실제 {ind}칸): {text!r}")
            kv = _split_key(text, lineno)
            if kv is None:
                raise _err(lineno, f"맵 항목 형식이 아닙니다 ('키: 값' 필요): {text!r}")
            key, rest = kv
            self.advance()
            value = self.parse_value(rest, lineno, indent) if rest \
                else self.parse_nested(indent)
            if key == "<<":
                _merge_into(out, value, lineno)
            elif key in explicit:
                raise _err(lineno, f"YAML 중복 키: {key!r}가 두 번 있습니다")
            else:
                explicit.add(key)
                out[key] = value
        return out

    def parse_nested(self, parent_indent):
        """'key:' 뒤의 중첩 블록. 리스트는 키와 같은 들여쓰기도 허용한다."""
        line = self.peek()
        if line is None:
            return None
        _lineno, ind, text = line
        if ind > parent_indent:
            return self.parse_block(ind)
        if ind == parent_indent and (text == "-" or text.startswith("- ")):
            return self.parse_list(ind)
        return None

    def parse_list(self, indent):
        out = []
        while True:
            line = self.peek()
            if line is None:
                break
            lineno, ind, text = line
            if ind < indent or text in ("...", "---") or text.startswith("--- "):
                break
            if ind > indent:
                raise _err(lineno, f"리스트 들여쓰기가 맞지 않습니다 "
                                   f"(기대 {indent}칸, 실제 {ind}칸): {text!r}")
            if not (text == "-" or text.startswith("- ")):
                break
            self.advance()
            if text == "-":
                out.append(self.parse_nested(indent))
                continue
            content = text[2:]
            extra = len(content) - len(content.lstrip(" "))
            content = content.strip()
            content_col = indent + 2 + extra
            if content == "-" or content.startswith("- ") \
                    or _split_key(content, lineno) is not None:
                # "- key: value" / "- - item": 같은 열에서 이어지는 블록으로 취급
                self.virtual.append((lineno, content_col, content))
                out.append(self.parse_block(content_col))
            else:
                out.append(self.parse_value(content, lineno, indent))
        return out

    def parse_value(self, text, lineno, parent_indent):
        anchor = None
        m = _ANCHOR_RE.match(text)
        if m:
            anchor, text = m.group(1), (m.group(2) or "").strip()
            if not text:
                value = self.parse_nested(parent_indent)
                self.anchors[anchor] = value
                return value
        if _BLOCK_SCALAR_RE.match(text):
            value = self.read_block_scalar(text, lineno, parent_indent)
        elif text.startswith("!"):
            raise _err(lineno, f"YAML 태그는 지원하지 않습니다: {text!r} "
                               "(태그를 제거하거나 PyYAML 환경을 사용하세요)")
        else:
            text = self.join_continuation(text, lineno, parent_indent)
            value = _scalar(text, lineno, self.anchors)
        if anchor:
            self.anchors[anchor] = value
        return value

    def join_continuation(self, text, lineno, parent_indent):
        """플로우 컬렉션/따옴표/일반 스칼라의 여러 줄 이어쓰기를 합친다."""
        def incomplete(t):
            if t.startswith(("[", "{")):
                depth, in_s, in_d = 0, False, False
                i = 0
                while i < len(t):
                    ch = t[i]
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
                    i += 1
                return depth > 0 or in_s or in_d
            if t[:1] in ("'", '"'):
                quote = t[0]
                i = 1
                while i < len(t):
                    if quote == '"' and t[i] == "\\":
                        i += 2
                        continue
                    if t[i] == quote:
                        if quote == "'" and t[i + 1:i + 2] == "'":
                            i += 2
                            continue
                        return False
                    i += 1
                return True
            return False

        while incomplete(text):
            line = self.peek()
            if line is None:
                raise _err(lineno, f"값이 닫히지 않았습니다: {text!r}")
            self.advance()
            text = text + " " + line[2]

        # 일반 스칼라 이어쓰기: 더 들여쓴 줄이 맵/리스트가 아니면 접어 넣는다.
        # 맵/리스트가 오면 조용히 버리지 않고 오류로 알린다.
        if text[:1] not in ("[", "{", "'", '"', "*", "&"):
            while True:
                line = self.peek()
                if line is None or line[1] <= parent_indent:
                    break
                nxt_lineno, _ind, nxt_text = line
                if nxt_text == "-" or nxt_text.startswith("- ") \
                        or _split_key(nxt_text, nxt_lineno) is not None:
                    raise _err(nxt_lineno,
                               "스칼라 값 아래에 맵/리스트가 올 수 없습니다 "
                               f"(들여쓰기를 확인하세요): {nxt_text!r}")
                self.advance()
                text = text + " " + nxt_text
        return text

    def read_block_scalar(self, header, lineno, parent_indent):
        m = _BLOCK_SCALAR_RE.match(header)
        style = m.group(1)
        chomping = m.group(2) or m.group(4)
        explicit_indent = int(m.group(3)) if m.group(3) else None

        collected = []  # 본문 줄 (빈 줄은 None)
        block_indent = parent_indent + explicit_indent \
            if explicit_indent is not None else None
        index = self.pos
        while index < len(self.raw):
            raw = self.raw[index]
            if raw.strip() == "":
                collected.append(None)
                index += 1
                continue
            indent = len(raw) - len(raw.lstrip(" "))
            if block_indent is None:
                if indent <= parent_indent:
                    break
                block_indent = indent
            if indent < block_indent:
                break
            collected.append(raw[block_indent:])
            index += 1
        trailing_blanks = 0
        while collected and collected[-1] is None:
            collected.pop()
            trailing_blanks += 1
        self.pos = index
        if block_indent is None:
            return ""
        lines = ["" if c is None else c for c in collected]
        if style == "|":
            body = "\n".join(lines)
        else:  # 접기(>): 빈 줄/더 들여쓴 줄 경계는 줄바꿈 유지
            parts = []
            for i, line in enumerate(lines):
                if i == 0:
                    parts.append(line)
                    continue
                prev = lines[i - 1]
                if line == "":
                    parts.append("\n" if prev == "" else "")
                elif prev == "" or line.startswith(" ") or prev.startswith(" "):
                    parts.append("\n" + line)
                else:
                    parts.append(" " + line)
            body = "".join(parts)
        if chomping == "-":
            return body
        if chomping == "+":
            return body + "\n" + "\n" * trailing_blanks
        return body + "\n" if lines else ""


def safe_load(text):
    """YAML 부분집합을 파싱한다. 미지원 구문은 YamlLiteError를 던진다."""
    if text is None:
        return None
    if isinstance(text, bytes):
        text = text.decode("utf-8")
    if not isinstance(text, str):
        raise YamlLiteError(f"YAML 입력은 문자열이어야 합니다 (받은 타입: {type(text).__name__})")
    _check_text_limits(text)
    _alias_expanded[0] = 0
    _alias_bytes[0] = 0
    try:
        value = _Parser(text).parse()
    except RecursionError:
        raise _limit_error("중첩 깊이", "파서 재귀 한계 초과",
                           MAX_YAML_DEPTH)
    return _check_value_limits(value)


USAGE = """usage: _yaml_lite.py [--help] [파일.yaml | -]

PyYAML이 없는 환경을 위한 최소 YAML 파서 모듈입니다.
다른 스크립트에서 import해 safe_load(text)를 사용합니다.
직접 실행하면 파일(또는 - 로 표준 입력)을 파싱해 JSON으로 출력합니다.
지원: 중첩 맵/리스트, 인라인 컬렉션, 블록 스칼라(| >), 앵커/별칭/병합 키, 주석.
미지원 구문(태그 등)은 조용히 버리지 않고 한국어 오류로 실패합니다."""


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if any(a in ("-h", "--help") for a in argv):
        print(USAGE)
        return 0
    if len(argv) > 1:
        print("오류: 인자가 너무 많습니다. 파일 하나만 지정하세요.", file=sys.stderr)
        print(USAGE, file=sys.stderr)
        return 2
    if not argv:
        print(USAGE)
        return 0
    path = argv[0]
    try:
        if path == "-":
            text = sys.stdin.read()
        else:
            if os.path.getsize(path) > MAX_YAML_BYTES:
                print(f"오류: YAML 입력 상한 초과: 파일 크기(바이트, {path})"
                      f"이(가) 상한을 넘었습니다 (상한 {MAX_YAML_BYTES}).",
                      file=sys.stderr)
                return 2
            with open(path, encoding="utf-8") as f:
                text = f.read()
    except FileNotFoundError:
        print(f"오류: 파일이 없습니다: {path}", file=sys.stderr)
        return 2
    except OSError as e:
        print(f"오류: 파일을 읽을 수 없습니다: {path} ({e.strerror or e})", file=sys.stderr)
        return 2
    try:
        value = safe_load(text)
    except YamlLiteError as e:
        print(f"오류: {e}", file=sys.stderr)
        return 2
    print(json.dumps(value, ensure_ascii=False, indent=2, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
