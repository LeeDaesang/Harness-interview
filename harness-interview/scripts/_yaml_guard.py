#!/usr/bin/env python3
"""YAML 입력 상한 가드 — 모든 YAML 로딩 경로의 공통 진입점.

seed/spec-seed/tasks/traceability 등 이 패키지가 읽는 YAML은 신뢰할 수
없는 입력으로 취급한다 (레포에 커밋된 파일을 그대로 읽는 경우가 많다).
파싱 전후로 다음 상한을 적용하고 초과 시 한국어 오류로 거부한다:

- 파일/텍스트 크기: 1MiB (1,048,576바이트)
- 중첩 깊이: 64 (블록 들여쓰기·플로우 괄호·리스트 대시는 파싱 전에
  근사 검사해 파서 재귀 폭주를 막고, 파싱 후 실제 깊이를 다시 검사)
- 항목 수: 별칭(앵커) 확장 후 노드 100,000개 — billion laughs류
  앵커/별칭 폭주는 확장 개수를 메모이제이션으로 세어 무력화한다
  (공유 서브트리를 실제로 펼치지 않으므로 검사 자체는 선형이다).
  자기 참조(재귀 앵커)도 거부한다.
- 문자열 길이: 100,000자 (키 포함)
- 앵커 확장 후 총 바이트: 4MiB (노드 수가 적어도 큰 문자열 별칭 반복으로
  수십 MB로 부푸는 경우 거부). 중복 키도 거부한다.

PyYAML이 있으면 PyYAML로, 없으면 내장 _yaml_lite로 파싱한다.
_yaml_lite도 같은 상한을 자체 적용하므로 폴백 경로도 동일하게 막힌다.
생성 스크립트 템플릿(pm_report/sync_issues)은 단독 실행 파일이라
이 모듈을 import할 수 없어 같은 검사를 내장 복사본으로 갖는다.
"""
import os
import sys
import os as _os
sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
from _pyversion import ensure_python_version  # noqa: E402
ensure_python_version()

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

MAX_YAML_BYTES = 1024 * 1024
MAX_YAML_DEPTH = 64
MAX_YAML_ITEMS = 100000
MAX_YAML_STRING = 100000
MAX_YAML_EXPANDED_BYTES = 4 * 1024 * 1024
# 블록 들여쓰기 상한(공백 수). 깊이 64를 2칸 들여쓰기로 표현한 값이며,
# 블록 스칼라 본문이 이보다 깊게 들여쓰인 경우도 거부될 수 있다.
MAX_YAML_INDENT = MAX_YAML_DEPTH * 2


class YamlLimitError(ValueError):
    """YAML 입력 상한 초과. 메시지는 한국어이며 상한값을 포함한다."""


def _limit_error(what, actual, limit):
    return YamlLimitError(
        f"YAML 입력 상한 초과: {what}이(가) 상한을 넘었습니다 "
        f"(실제 {actual}, 상한 {limit}). 파일을 나누거나 내용을 줄인 뒤 "
        "다시 실행하세요. (앵커/별칭 폭주 방지 상한 포함)")


def check_yaml_text(text):
    """파싱 전 검사: 크기·들여쓰기·플로우 깊이·리스트 중첩 근사."""
    if isinstance(text, bytes):
        size = len(text)
        text = text.decode("utf-8", "replace")
    else:
        size = len(text.encode("utf-8"))
    if size > MAX_YAML_BYTES:
        raise _limit_error("파일 크기(바이트)", size, MAX_YAML_BYTES)
    for line in text.splitlines():
        stripped = line.lstrip(" ")
        indent = len(line) - len(stripped)
        if indent > MAX_YAML_INDENT:
            raise _limit_error("들여쓰기 깊이(공백 수)", indent,
                               MAX_YAML_INDENT)
        # "- - - ..." 한 줄 리스트 중첩
        dashes = 0
        rest = stripped
        while rest.startswith("- "):
            dashes += 1
            rest = rest[2:].lstrip(" ")
        if dashes > MAX_YAML_DEPTH:
            raise _limit_error("리스트 중첩 깊이", dashes, MAX_YAML_DEPTH)
    # 플로우 컬렉션 괄호 깊이 (따옴표 안은 제외한 근사)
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
    return text


def check_yaml_value(value):
    """파싱 후 검사: 확장 항목 수·실제 깊이·문자열 길이·재귀 앵커.

    별칭으로 공유된 서브트리는 id 메모이제이션으로 한 번만 세되,
    참조 횟수만큼 확장 개수를 합산하므로 billion laughs의 확장
    규모를 실제로 펼치지 않고 판정한다.
    """
    memo = {}
    visiting = set()

    def measure(node):
        """(확장 노드 수, 깊이, 확장 바이트) 반환. 상한 초과 시 YamlLimitError."""
        if isinstance(node, str):
            if len(node) > MAX_YAML_STRING:
                raise _limit_error("문자열 길이", len(node),
                                   MAX_YAML_STRING)
            return 1, 0, len(node.encode('utf-8'))
        if isinstance(node, (bytes, bytearray)):
            if len(node) > MAX_YAML_STRING:
                raise _limit_error("문자열 길이", len(node),
                                   MAX_YAML_STRING)
            return 1, 0, len(node)
        if isinstance(node, int) and not isinstance(node, bool):
            # 거대 정수 리터럴(자릿수 폭주)도 문자열 상한과 같은 기준으로 거부
            digits = node.bit_length() * 30103 // 100000 + 1
            if digits > MAX_YAML_STRING:
                raise _limit_error("숫자 자릿수", digits, MAX_YAML_STRING)
            return 1, 0, digits
        if not isinstance(node, (dict, list, tuple, set)):
            return 1, 0, len(str(node))
        node_id = id(node)
        if node_id in memo:
            return memo[node_id]
        if node_id in visiting:
            raise YamlLimitError(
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
                raise _limit_error(
                    "항목 수(앵커/별칭 확장 후)", total, MAX_YAML_ITEMS)
            if total_bytes > MAX_YAML_EXPANDED_BYTES:
                raise _limit_error(
                    "확장 바이트(앵커/별칭 확장 후)", total_bytes,
                    MAX_YAML_EXPANDED_BYTES)
            if depth > MAX_YAML_DEPTH:
                raise _limit_error("중첩 깊이", depth, MAX_YAML_DEPTH)
        visiting.discard(node_id)
        memo[node_id] = (total, depth, total_bytes)
        return total, depth, total_bytes

    measure(value)
    return value


def safe_load_yaml(text):
    """상한 검사 + 파싱(PyYAML 우선, 없으면 _yaml_lite) + 결과 검사."""
    if text is None:
        return None
    text = check_yaml_text(text)
    try:
        import yaml
    except ImportError:
        import _yaml_lite as yaml
    try:
        if hasattr(yaml, "SafeLoader"):
            class _NoDupLoader(yaml.SafeLoader):
                pass
            def _construct_mapping(loader, node, deep=False):
                seen = set()
                for key_node, _ in node.value:
                    if getattr(key_node, "value", None) == "<<":
                        continue  # 병합 키 재정의는 중복이 아니다
                    key = loader.construct_object(key_node, deep=deep)
                    try:
                        dup = key in seen
                    except TypeError:
                        dup = False
                    if dup:
                        raise YamlLimitError(
                            f"YAML 중복 키: {key!r}가 두 번 있습니다. "
                            "하나만 남기고 다시 실행하세요.")
                    seen.add(key) if not isinstance(key, (dict, list)) else None
                return yaml.SafeLoader.construct_mapping(loader, node, deep=deep)
            _NoDupLoader.add_constructor(
                "tag:yaml.org,2002:map", _construct_mapping)
            value = yaml.load(text, Loader=_NoDupLoader)
        else:
            value = yaml.safe_load(text)
    except RecursionError:
        raise _limit_error("중첩 깊이", "파서 재귀 한계 초과",
                           MAX_YAML_DEPTH)
    except ValueError as e:
        if "Exceeds the limit" in str(e) or "integer string conversion" in str(e):
            raise _limit_error("숫자 자릿수", "변환 한계 초과",
                               MAX_YAML_STRING)
        raise
    return check_yaml_value(value)


def load_yaml_file(path):
    """파일 크기 상한을 먼저 확인하고 읽어 파싱한다 (거대 파일 미적재)."""
    size = os.path.getsize(path)
    if size > MAX_YAML_BYTES:
        raise _limit_error(f"파일 크기(바이트, {path})", size,
                           MAX_YAML_BYTES)
    with open(path, encoding="utf-8") as f:
        return safe_load_yaml(f.read())


if __name__ == "__main__":
    print("usage: _yaml_guard.py — 직접 실행하는 도구가 아닙니다 (공유 모듈).")
    print("YAML 입력 상한(크기 1MiB/깊이 64/항목 100,000/문자열 100,000자)과")
    print("앵커/별칭 폭주 검사를 모든 YAML 로딩 경로에 적용합니다.")
    sys.exit(0)
