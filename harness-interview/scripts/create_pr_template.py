#!/usr/bin/env python3
"""PR/MR 자동화 스크립트 템플릿 — harness-interview가 프로젝트 scripts/create_pr.py로 생성한다.

생성 시 PLATFORM_PROVIDER/PR_AUTOMATION/PR_CONFIG 자리에 seed 결정이 내장된다.
GitHub는 PR(gh), GitLab은 MR(glab)이다. 단계: draft(1)=push+Draft까지 /
ready(2)=리뷰어+라벨+CI 체크 대기 / auto-merge(3)=2단계+베이스 브랜치
보호(필수 승인·필수 체크) 확인 후 자동 머지. 각 단계는 상위 단계 동작을
절대 실행하지 않는다 (1단계에서 리뷰어 지정·체크 대기·머지 금지).
전제: 사용자 CLI 로그인(gh auth login / glab auth login) + push 권한.
토큰은 이 스크립트·seed·policy 어디에도 저장하지 않는다.
원장(tasks.yaml/traceability.yaml)과 CODEOWNERS는 줄 단위로만 가볍게
읽되, 파일 크기 상한 1MiB를 넘는 파일은 읽지 않고 건너뛴다 (YAML 입력
상한과 같은 기준 — 거대 파일로 인한 지연 방지).
기본 PR 본문에는 교차 리뷰 섹션이 항상 들어가며, 원장의
ralph_post_steps.cross_note가 있으면 자동으로 실리고 없으면
"미기록"으로 표시된다 (--cross-review로 명시 가능).
--record-links를 주면 PR/MR 생성(2단계 이상은 CI 체크 통과) 뒤
spec-seed.yaml의 대상 SRS에 links.pr와 links.ci를 기록해 done
증거 경로를 닫는다. 대상을 생략하면 status: done인 SRS 전체다.
CI 링크는 --ci-url이 없으면 2단계 이상에서 PR checks/MR pipelines
주소로 유도하고, 1단계(draft)는 CI를 기다리지 않으므로 --ci-url이
없으면 pr만 기록한다. 기록은 줄 단위 텍스트 편집이라 주석·다른
필드를 보존한다. 지원 형태는 블록형 SRS의 flow/block mapping
links 또는 pr_url/ci_url 별칭이다. 시퀀스형 links(키와 같은
열의 대시 포함)·스칼라 links(다음 줄 포함)·다음 줄 flow
mapping·flow형 SRS·닫는 중괄호를 확신할 수 없는 flow links는
파일을 건드리지 않고 실패를 알린다.
기록된 spec-seed.yaml 변경은 사람이 커밋한다.
이미 만든 PR/MR(CI 실패 후 재시도·웹 UI 생성)은
--record-links --pr-url <URL>로 명령 실행 없이 기록만 한다
(CI 통과를 검증하지 않으므로 체크 결과를 확인한 뒤 실행한다).
이 기록 전용 경로는 자동화가 none이어도 동작한다.
"""
import argparse
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import urllib.parse
from pathlib import Path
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

PLATFORM_PROVIDER = "__PLATFORM_PROVIDER__"
if PLATFORM_PROVIDER not in ("github", "gitlab"):
    PLATFORM_PROVIDER = "github"  # 템플릿 원본 직접 실행/구형 생성본
PR_AUTOMATION = "__PR_AUTOMATION__"
try:
    PR_CONFIG = json.loads(r"""__PR_CONFIG_JSON__""")
except Exception:  # 템플릿 원본을 직접 실행한 경우
    PR_CONFIG = {}
LEVELS = {"none": 0, "draft": 1, "ready": 2, "auto-merge": 3}
MAX_LEDGER_BYTES = 1024 * 1024  # YAML 입력 상한과 동일 (1MiB)
MAX_LEDGER_ENTRIES = 10000
LEVEL = LEVELS.get(PR_AUTOMATION, 0)


def run(cmd, capture=False):
    # Windows CreateProcess는 PATHEXT(.bat/.cmd)를 찾지 못하므로
    # 경로 구분자 없는 실행 파일명은 shutil.which로 실제 경로를 찾는다.
    if cmd and os.sep not in cmd[0] and not (os.altsep and os.altsep in cmd[0]):
        found = shutil.which(cmd[0])
        if found:
            cmd = [found, *cmd[1:]]
    return subprocess.run(cmd, capture_output=capture, text=True, encoding="utf-8")


def git_output(*args):
    r = run(["git", *args], capture=True)
    return r.stdout.strip() if r.returncode == 0 else ""


def codeowners_reviewers(root="."):
    """CODEOWNERS에서 소유자(@user, @org/team)를 중복 없이 뽑는다."""
    for rel in ("CODEOWNERS", ".github/CODEOWNERS", ".gitlab/CODEOWNERS", "docs/CODEOWNERS"):
        path = os.path.join(root, rel)
        if not os.path.exists(path):
            continue
        try:
            if os.path.getsize(path) > MAX_LEDGER_BYTES:
                continue  # 상한 초과 파일은 읽지 않는다
        except OSError:
            continue
        owners = []
        for line in Path(path).read_text(encoding="utf-8", errors="ignore").splitlines(True):
            line = line.split("#", 1)[0].strip()
            for token in line.split()[1:]:
                if token.startswith("@") and token[1:] not in owners:
                    owners.append(token[1:])
        return owners
    return []


def ledger_entries(root="."):
    """tasks.yaml/traceability.yaml에서 (id, title, status) 목록을 가볍게 읽는다."""
    entries = []
    for name in ("tasks.yaml", "traceability.yaml"):
        path = os.path.join(root, name)
        if not os.path.exists(path):
            continue
        try:
            if os.path.getsize(path) > MAX_LEDGER_BYTES:
                continue  # 상한 초과 원장은 읽지 않는다 (제목은 인자/커밋으로)
        except OSError:
            continue
        current = {}
        for line in Path(path).read_text(encoding="utf-8", errors="ignore").splitlines(True):
            m = re.match(r"\s*-\s*id:\s*(\S+)", line)
            if m:
                if current.get("id"):
                    entries.append(current)
                current = {"id": m.group(1).strip("\"'")}
                continue
            m = re.match(r"\s+(title|status|cross_note):\s*(.+)", line)
            if m and current:
                current[m.group(1)] = m.group(2).strip().strip("\"'")[:500]
            if len(entries) >= MAX_LEDGER_ENTRIES:
                break
        if current.get("id"):
            entries.append(current)
        if entries:
            break
    return entries


def extract_pr_url(text):
    """gh/glab create 출력에서 PR/MR URL을 뽑는다 (pull/merge_requests 우선)."""
    urls = [u.rstrip(").,;]") for u in
            re.findall(r"https?://[^\s\"\'<>]+", text or "")]
    for url in urls:
        if "/pull/" in url or "/merge_requests/" in url:
            return url
    return urls[-1] if urls else ""


def derive_ci_url(pr_url):
    """PR/MR URL에서 CI 결과 페이지 주소를 유도한다 (checks/pipelines)."""
    base = (pr_url or "").rstrip("/")
    if "/merge_requests/" in base:
        return base + "/pipelines"
    if "/pull/" in base:
        return base + "/checks"
    return ""


def _valid_link_url(url):
    return bool(re.fullmatch(r"https?://[^\s\"\'{}<>]+", url or ""))


def _line_indent(line):
    return len(line) - len(line.lstrip(" "))


def _requirement_blocks(lines):
    """spec-seed requirements 항목 블록 목록 (id/start/end/indent/status).

    줄 단위 가벼운 파싱이다. `- id: SRS-001` 블록형만 다루고
    flow형(`- {id: ...}`)은 블록으로 잡지 않는다 — 대상을 찾지
    못하면 기록을 거부하므로 파일을 잘못 고치지 않는다.
    """
    blocks = []
    in_requirements = False
    item_indent = None
    req_end = len(lines)
    for i, line in enumerate(lines):
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        indent = _line_indent(line)
        if not in_requirements:
            if indent == 0 and re.match(r"requirements\s*:\s*(#.*)?$",
                                        stripped):
                in_requirements = True
            continue
        match = re.match(
            r"-\s+id\s*:\s*[\"\']?([A-Za-z][A-Za-z0-9]*-\d+)[\"\']?"
            r"\s*(?:#.*)?$", stripped)
        if match and (item_indent is None or indent == item_indent):
            item_indent = indent
            blocks.append({"id": match.group(1), "start": i,
                           "indent": indent, "status": ""})
            continue
        if indent == 0 and not stripped.startswith("-"):
            req_end = i
            break
    for idx, block in enumerate(blocks):
        block["end"] = (blocks[idx + 1]["start"]
                        if idx + 1 < len(blocks) else req_end)
        child_indent = None
        for j in range(block["start"] + 1, block["end"]):
            child = lines[j].strip()
            if not child or child.startswith("#"):
                continue
            indent = _line_indent(lines[j])
            if indent <= block["indent"]:
                continue
            if child_indent is None:
                child_indent = indent
            if indent != child_indent:
                continue  # 중첩 자식(AC 항목 등)의 status는 블록 status가 아니다
            status = re.match(r"status\s*:\s*[\"\']?([\w-]+)",
                              child)
            if status and not block["status"]:
                block["status"] = status.group(1)
    return blocks


def _flow_value_end(inner, i):
    """flow 값 시작 위치 i에서 값 끝 위치를 반환한다."""
    if i < len(inner) and inner[i] in "\"'":
        quote = inner[i]
        i += 1
        while i < len(inner):
            if quote == '"' and inner[i] == "\\":
                i += 2
                continue
            if inner[i] == quote:
                if quote == "'" and inner[i + 1:i + 2] == "'":
                    i += 2
                    continue
                return i + 1
            i += 1
        return len(inner)
    depth = 0
    while i < len(inner):
        char = inner[i]
        if char in "{[":
            depth += 1
        elif char in "}]":
            if depth == 0:
                break
            depth -= 1
        elif char == "," and depth == 0:
            break
        i += 1
    return i


def _set_flow_key(inner, key, url):
    """flow mapping 본문에서 최상위 key 값을 교체하거나 뒤에 붙인다.

    인용 문자열 안의 `pr:` 같은 글자와 중첩 mapping 안의 같은
    이름 키는 건너뛴다 — 값 속 글자를 키로 오인해 손상하지 않는다.
    """
    quoted = json.dumps(url, ensure_ascii=False)
    i, depth = 0, 0
    while i < len(inner):
        char = inner[i]
        if char in "\"'":
            i = _flow_value_end(inner, i)
            continue
        if char in "{[":
            depth += 1
            i += 1
            continue
        if char in "}]":
            depth = max(0, depth - 1)
            i += 1
            continue
        if depth == 0 and inner.startswith(key, i) and (
                i == 0 or not (inner[i - 1].isalnum()
                               or inner[i - 1] in "_-")):
            match = re.match(r"\s*:(?=[\s,}]|$)\s*", inner[i + len(key):])
            if match:
                value_start = i + len(key) + match.end()
                value_end = _flow_value_end(inner, value_start)
                return (inner[:i] + f"{key}: {quoted}"
                        + inner[value_end:])
        i += 1
    inner = inner.rstrip()
    while inner.endswith(","):  # 끝 쉼표 flow에 붙이면 ,,가 된다
        inner = inner[:-1].rstrip()
    if inner:
        return f"{inner}, {key}: {quoted}"
    return f"{key}: {quoted}"


def _flow_mapping_span(value):
    """flow mapping 값에서 (본문, 주석)을 뽑는다. 확신 불가면 None.

    인용·중첩 괄호를 인식해 닫는 중괄호를 찾는다 — 주석 속
    `}`를 닫는 중괄호로 오인해 pr/ci를 주석 안에 쓰지 않는다.
    닫는 중괄호 뒤에는 주석만 허용하고, 주석이 닫는 중괄호보다
    먼저 시작하면(같은 줄에서 닫히지 않음) None이다.
    """
    if not value.startswith("{"):
        return None
    depth = 0
    i = 0
    while i < len(value):
        char = value[i]
        if char in "\"'":
            i = _flow_value_end(value, i)
            continue
        if char == "#" and i > 0 and value[i - 1] in " \t,{":
            return None  # 주석 시작 — 이 줄에서 닫히지 않는다
        if char in "{[":
            depth += 1
        elif char in "}]":
            depth -= 1
            if depth == 0:
                if char != "}":
                    return None
                rest = value[i + 1:].strip()
                if rest and not rest.startswith("#"):
                    return None
                return value[1:i], rest
            if depth < 0:
                return None
        i += 1
    return None


def _record_links_in_block(lines, block, pr_url, ci_url):
    """한 SRS 블록에 links.pr/ci를 기록한 새 줄 목록을 반환한다."""
    start, end = block["start"], block["end"]
    child_indent = block["indent"] + 2
    for j in range(start + 1, end):
        if lines[j].strip() and not lines[j].strip().startswith("#") \
                and _line_indent(lines[j]) > block["indent"]:
            child_indent = _line_indent(lines[j])
            break
    pad = " " * child_indent
    links_idx = pr_url_idx = ci_url_idx = status_idx = None
    for j in range(start + 1, end):
        if _line_indent(lines[j]) != child_indent:
            continue
        stripped = lines[j].strip()
        if re.match(r"links\s*:", stripped):
            links_idx = j
        elif re.match(r"pr_url\s*:", stripped):
            pr_url_idx = j
        elif re.match(r"ci_url\s*:", stripped):
            ci_url_idx = j
        elif re.match(r"status\s*:", stripped):
            status_idx = j
    pairs = [("pr", pr_url)] + ([("ci", ci_url)] if ci_url else [])
    if links_idx is not None:
        value = lines[links_idx].split(":", 1)[1].strip()
        if value.startswith("{"):
            span = _flow_mapping_span(value)
            if span is None:
                raise ValueError(
                    f"{block['id']} links 형식을 확신할 수 없어 "
                    f"기록하지 않습니다: {lines[links_idx].strip()}")
            inner, comment_text = span
            for key, url in pairs:
                inner = _set_flow_key(inner, key, url)
            comment = f"  {comment_text}" if comment_text else ""
            lines[links_idx] = f"{pad}links: {{{inner}}}{comment}"
            return lines
        if value and not value.startswith("#"):
            raise ValueError(
                f"{block['id']} links 형식을 확신할 수 없어 기록하지 "
                f"않습니다: {lines[links_idx].strip()}")
        # 블록형 links: 하위 pr/ci 줄 교체, 없으면 links 아래 삽입.
        # 하위 들여쓰기는 기존 하위 키에서 감지한다(4칸 스타일 등).
        # 첫 비주석 하위 줄만으로 형태를 판정한다 — 키와 같은 열의
        # 대시(PyYAML safe_dump 기본 출력)도 시퀀스이고, 매핑 내부
        # 중첩 시퀀스는 시퀀스형 links가 아니다. links보다 깊은 첫
        # 줄이 블록 매핑 키 줄이 아니면(다음 줄 스칼라·블록 스칼라·
        # flow mapping 등) 그 위에 pr/ci를 끼워 넣어 YAML을 깨뜨릴
        # 수 있어 무변경 거부한다. 따옴표 키 매핑은 정상이다.
        for j in range(links_idx + 1, end):
            stripped = lines[j].strip()
            if not stripped or stripped.startswith("#"):
                continue
            if _line_indent(lines[j]) >= child_indent and (
                    stripped == "-" or stripped.startswith("- ")):
                raise ValueError(
                    f"{block['id']} links가 시퀀스형이라 기록하지 "
                    "않습니다 (mapping형 links로 바꾸세요)")
            if _line_indent(lines[j]) > child_indent and not re.match(
                    r"(?:\"(?:[^\"\\]|\\.)*\"|'(?:[^']|'')*'"
                    r"|[^ \t#{\[>|&*!%@`,?\"'][^:#]*?)"
                    r"\s*:(?:[ \t]+.*|[ \t]*#.*)?$", stripped):
                raise ValueError(
                    f"{block['id']} links 형식을 확신할 수 없어 "
                    f"기록하지 않습니다: {stripped}")
            break
        child_end = links_idx + 1
        found = {}
        sub_indent = None
        while child_end < end:
            line = lines[child_end]
            if line.strip() and _line_indent(line) <= child_indent:
                break
            if line.strip() and not line.strip().startswith("#"):
                if sub_indent is None:
                    sub_indent = _line_indent(line)
                if _line_indent(line) == sub_indent:
                    key_match = re.match(r"(pr|ci)\s*:", line.strip())
                    if key_match and key_match.group(1) not in found:
                        found[key_match.group(1)] = child_end
            child_end += 1
        sub_pad = " " * (sub_indent if sub_indent is not None
                         else child_indent + 2)
        for key, url in pairs:
            quoted = json.dumps(url, ensure_ascii=False)
            if key in found:
                lines[found[key]] = f"{sub_pad}{key}: {quoted}"
        missing = [(k, u) for k, u in pairs if k not in found]
        for offset, (key, url) in enumerate(missing):
            quoted = json.dumps(url, ensure_ascii=False)
            lines.insert(links_idx + 1 + offset,
                         f"{sub_pad}{key}: {quoted}")
        return lines
    if pr_url_idx is not None or ci_url_idx is not None:
        # 구형 pr_url/ci_url 별칭을 쓰는 블록은 그 키를 갱신한다.
        # 없는 키는 pr_url이 ci_url보다 앞에 오게 끼워 순서를 지킨다.
        for key, url in pairs:
            quoted = json.dumps(url, ensure_ascii=False)
            idx = pr_url_idx if key == "pr" else ci_url_idx
            if idx is not None:
                lines[idx] = f"{pad}{key}_url: {quoted}"
            elif url:
                if key == "pr" and ci_url_idx is not None:
                    lines.insert(ci_url_idx, f"{pad}pr_url: {quoted}")
                    ci_url_idx += 1
                    pr_url_idx = ci_url_idx - 1
                else:
                    at = (pr_url_idx if pr_url_idx is not None
                          else ci_url_idx) + 1
                    lines.insert(at, f"{pad}{key}_url: {quoted}")
                    if key == "ci":
                        ci_url_idx = at
        return lines
    inner = ", ".join(
        f"{key}: {json.dumps(url, ensure_ascii=False)}"
        for key, url in pairs)
    at = status_idx + 1 if status_idx is not None else start + 1
    lines.insert(at, f"{pad}links: {{{inner}}}")
    return lines


def record_links_text(text, ids, pr_url, ci_url=""):
    """spec-seed 텍스트에 links를 기록한다. (새 텍스트, 대상 id 목록).

    ids가 비면 status: done인 SRS 전체가 대상이다. 대상을 찾지
    못하거나 중복이면 ValueError — 부분 기록 없이 전체를 거부한다.
    """
    if not _valid_link_url(pr_url):
        raise ValueError(f"PR/MR URL 형식이 아닙니다: {pr_url!r}")
    if ci_url and not _valid_link_url(ci_url):
        raise ValueError(f"CI URL 형식이 아닙니다: {ci_url!r}")
    newline = "\r\n" if "\r\n" in text else "\n"
    lines = text.splitlines()
    blocks = _requirement_blocks(lines)
    targets = list(dict.fromkeys(ids or []))
    if not targets:
        targets = [b["id"] for b in blocks if b["status"] == "done"]
        if not targets:
            raise ValueError(
                "기록 대상이 없습니다 (status: done인 SRS가 없습니다. "
                "--record-links SRS-001처럼 대상을 지정하세요)")
    chosen = []
    for req_id in targets:
        hits = [b for b in blocks if b["id"] == req_id]
        if not hits:
            raise ValueError(
                f"spec-seed에서 {req_id} 블록을 찾지 못했습니다 "
                "(flow형 `- {id: ...}`은 지원하지 않습니다)")
        if len(hits) > 1:
            raise ValueError(f"spec-seed에 {req_id} 블록이 중복됩니다")
        chosen.append(hits[0])
    for block in sorted(chosen, key=lambda b: b["start"], reverse=True):
        lines = _record_links_in_block(lines, block, pr_url, ci_url)
    result = newline.join(lines)
    if text.endswith(("\n", "\r")):
        result += newline
    return result, targets


def record_links_file(path, ids, pr_url, ci_url=""):
    """spec-seed 파일에 links를 기록한다. (대상 id 목록, 변경 여부)."""
    if not os.path.exists(path):
        raise ValueError(f"{path}가 없습니다 (--spec-seed로 경로 지정)")
    if os.path.getsize(path) > MAX_LEDGER_BYTES:
        raise ValueError(f"{path}가 1MiB 상한을 넘어 기록하지 않습니다")
    # 바이너리로 읽어야 CRLF seed의 \r\n이 번역 없이 남아
    # record_links_text의 줄바꿈 감지가 파일 경로에서도 동작한다.
    with open(path, "rb") as f:
        text = f.read().decode("utf-8")
    new_text, targets = record_links_text(text, ids, pr_url, ci_url)
    if new_text == text:
        return targets, False
    tmp = path + ".tmp-record-links"
    try:
        with open(tmp, "wb") as f:
            f.write(new_text.encode("utf-8"))
        try:
            os.chmod(tmp, os.stat(path).st_mode & 0o7777)
        except OSError:
            pass
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise
    return targets, True


def cross_review_text(args, entries):
    """PR 본문 교차 리뷰 줄: --cross-review 명시 > 원장 cross_note >
    미기록 표시. 미수행 사실이 조용히 빠지지 않게 기본값도 보인다."""
    explicit = getattr(args, "cross_review", None)
    if explicit:
        value = str(explicit).strip()
        if value in ("performed", "수행"):
            return "교차 리뷰 수행"
        if value in ("skipped", "미수행"):
            return "교차 리뷰 미수행"
        if value.startswith("skipped:"):
            reason = value.split(":", 1)[1].strip()
            return f"교차 리뷰 미수행 ({reason})" if reason \
                else "교차 리뷰 미수행"
        return value
    notes = [e["cross_note"] for e in entries if e.get("cross_note")]
    if notes:
        return notes[-1]
    return "미기록 — 교차 리뷰 수행/미수행 사유를 채우세요 " \
           "(--cross-review performed|skipped:<사유>)"


def resolve_title_body(args):
    """제목·본문: 인자 > SRS 원장 > 마지막 커밋 메시지 순."""
    entries = ledger_entries()
    done = [e for e in entries if e.get("status") == "done"] or entries
    title = args.title
    if not title and done:
        last = done[-1]
        title = f"{last['id']} {last.get('title', '')}".strip()
    if not title and not args.dry_run:
        title = git_output("log", "-1", "--pretty=%s")
    if not title:
        title = "<MR 제목>" if PLATFORM_PROVIDER == "gitlab" else "<PR 제목>"
    if args.body:
        body = args.body
    else:
        lines = ["## 변경 요약", ""]
        if done:
            for e in done:
                lines.append(f"- {e['id']} {e.get('title', '')}".rstrip())
        elif not args.dry_run:
            commit_body = git_output("log", "-1", "--pretty=%b")
            lines.append(commit_body or title)
        else:
            lines.append(title)
        lines += ["", "## 검증", "",
                  f"- verify 결과: {args.verify_result}",
                  "", "## 교차 리뷰", "",
                  f"- {cross_review_text(args, entries)}",
                  "", "## 비고", "",
                  f"- {'MR' if PLATFORM_PROVIDER == 'gitlab' else 'PR'} 자동화 단계: {PR_AUTOMATION} "
                  "(harness-interview 생성 스크립트)"]
        body = "\n".join(lines) + "\n"
    return title, body


def recheck_policy(root="."):
    """실행 시점 재확인: seed/policy의 현재 단계·evidence·CI와 대조.

    단계 하향 후 잔존 스크립트(내장 단계가 옛 값)가 그대로 실행되는
    경로를 막는다. policy.json이 있으면 그 값을, harness-seed.yaml이
    있으면 pr.automation 표기를 함께 본다. 문제 목록 반환.
    """
    problems = []
    policy = None
    policy_path = os.path.join(root, ".harness", "policy.json")
    if os.path.exists(policy_path):
        try:
            with open(policy_path, encoding="utf-8") as f:
                policy = json.load(f)
        except Exception as e:
            problems.append(f".harness/policy.json을 읽을 수 없습니다 ({e})")
    if isinstance(policy, dict):
        current = (policy.get("pr") or {}).get("automation")
        if current != PR_AUTOMATION:
            problems.append(
                f"policy pr.automation={current}인데 이 스크립트는 "
                f"{PR_AUTOMATION} 단계로 생성됐습니다 (단계 하향 후 "
                "잔존 스크립트일 수 있습니다)")
        if LEVEL >= 2 and not (policy.get("verification") or {}).get(
                "ci_gate"):
            problems.append(
                "ready/auto-merge인데 policy verification.ci_gate가 "
                "꺼져 있습니다 (CI 체크 없이 진행할 수 없습니다)")
        policy_provider = (policy.get("platform") or {}).get("provider")
        if policy_provider and policy_provider != PLATFORM_PROVIDER:
            problems.append(
                f"policy platform.provider={policy_provider}인데 이 "
                f"스크립트는 {PLATFORM_PROVIDER}용으로 생성됐습니다")
        if LEVEL == 3 and not policy.get("approval_evidence"):
            problems.append(
                "auto-merge인데 policy approval_evidence가 없습니다")
    elif LEVEL == 3:
        problems.append(
            "auto-merge인데 .harness/policy.json이 없어 승인 증거를 "
            "재확인할 수 없습니다")
    seed_path = os.path.join(root, "harness-seed.yaml")
    if os.path.exists(seed_path):
        try:
            with open(seed_path, encoding="utf-8") as f:
                text = f.read(MAX_LEDGER_BYTES)
        except OSError:
            text = ""
        match = re.search(r"(?m)^pr:\s*\n(?:[ \t]+.*\n)*?[ \t]+automation:"
                          r"\s*([A-Za-z-]+)", text)
        provider_match = re.search(
            r"(?m)^platform:\s*\n(?:[ \t]+.*\n)*?[ \t]+provider:"
            r"\s*([A-Za-z-]+)", text) or re.search(
            r"(?m)^platform:\s*([A-Za-z-]+)\s*$", text)
        if provider_match and provider_match.group(1).lower() != \
                PLATFORM_PROVIDER:
            problems.append(
                f"harness-seed.yaml platform.provider="
                f"{provider_match.group(1)}인데 이 스크립트는 "
                f"{PLATFORM_PROVIDER}용으로 생성됐습니다")
        if match and match.group(1) != PR_AUTOMATION:
            problems.append(
                f"harness-seed.yaml pr.automation={match.group(1)}인데 "
                f"이 스크립트는 {PR_AUTOMATION} 단계로 생성됐습니다")
    return problems


def base_problem(args, level=None):
    """auto-merge에서 --base로 seed 결정과 다른 베이스를 지정하면 거부.

    보호 규칙을 확인한 베이스와 실제 머지 대상이 달라지는 경로를 막는다.
    """
    if (LEVEL if level is None else level) != 3:
        return []
    configured = PR_CONFIG.get("base_branch") or "main"
    if getattr(args, "base", None) and args.base != configured:
        return [f"auto-merge 베이스는 seed 결정({configured})으로 고정됩니다 "
                f"(--base {args.base} 거부). 바꾸려면 seed pr.base_branch를 "
                "고치고 재렌더하세요"]
    return []


def auto_merge_preflight(base, runner=None):
    """브랜치 보호·필수 리뷰·필수 체크 확인. 문제 목록 반환.

    확인 불가(API 실패·파싱 실패·저장소 확인 불가)도 문제로 본다 —
    보호가 없으면 gh pr merge --auto가 사실상 즉시 머지이기 때문이다.
    """
    runner = runner or run
    if PLATFORM_PROVIDER == "gitlab":
        return _gitlab_auto_merge_preflight(base, runner)
    problems = []
    r = runner(["gh", "repo", "view", "--json", "nameWithOwner",
                "--jq", ".nameWithOwner"], capture=True)
    slug = (r.stdout or "").strip() if r.returncode == 0 else ""
    if not re.fullmatch(r"[\w.-]+/[\w.-]+", slug or ""):
        return ["auto-merge 사전 확인 불가: gh repo view로 저장소를 "
                "확인할 수 없습니다 (브랜치 보호 미확인 상태에서는 "
                "auto-merge를 실행하지 않습니다)"]
    api = f"repos/{slug}/branches/{urllib.parse.quote(base, safe='')}/protection"
    r = runner(["gh", "api", api], capture=True)
    if r.returncode != 0:
        return [f"auto-merge 사전 확인 실패: {base} 브랜치 보호를 "
                "확인할 수 없습니다 (보호 없음 또는 권한 부족). "
                "브랜치 보호를 설정한 뒤 다시 실행하세요"]
    try:
        protection = json.loads(r.stdout or "")
    except Exception:
        return ["auto-merge 사전 확인 실패: 브랜치 보호 응답을 "
                "해석할 수 없습니다"]
    if not isinstance(protection, dict):
        return ["auto-merge 사전 확인 실패: 브랜치 보호 응답 형식 오류"]
    reviews = protection.get("required_pull_request_reviews") or {}
    count = reviews.get("required_approving_review_count") or 0
    if not isinstance(count, int) or count < 1:
        problems.append(
            f"{base} 브랜치 보호에 필수 승인 리뷰가 없습니다 "
            "(required_approving_review_count >= 1 필요)")
    checks = protection.get("required_status_checks") or {}
    contexts = checks.get("contexts") or []
    check_list = checks.get("checks") or []
    if not contexts and not check_list:
        problems.append(
            f"{base} 브랜치 보호에 필수 상태 체크가 없습니다 "
            "(required_status_checks 필요)")
    return problems


def _gitlab_auto_merge_preflight(base, runner):
    """GitLab 보호 브랜치·필수 승인 확인. 확인 불가도 중단(fail-closed)."""
    quoted = urllib.parse.quote(base, safe="")
    r = runner(["glab", "api",
                f"projects/:id/protected_branches/{quoted}"],
               capture=True)
    if r.returncode != 0:
        return [f"auto-merge 사전 확인 실패: {base} 보호 브랜치를 "
                "확인할 수 없습니다 (보호 없음 또는 권한 부족). "
                "보호 브랜치를 설정한 뒤 다시 실행하세요"]
    try:
        protected = json.loads(r.stdout or "")
    except Exception:
        return ["auto-merge 사전 확인 실패: 보호 브랜치 응답을 "
                "해석할 수 없습니다"]
    if not isinstance(protected, dict) or not protected.get("name"):
        return ["auto-merge 사전 확인 실패: 보호 브랜치 응답 형식 오류"]
    r = runner(["glab", "api", "projects/:id/approval_rules"],
               capture=True)
    if r.returncode != 0:
        return ["auto-merge 사전 확인 실패: 승인 규칙(approval_rules)을 "
                "확인할 수 없습니다"]
    try:
        rules = json.loads(r.stdout or "")
    except Exception:
        return ["auto-merge 사전 확인 실패: 승인 규칙 응답을 "
                "해석할 수 없습니다"]
    if not isinstance(rules, list) or not any(
            isinstance(rule, dict)
            and isinstance(rule.get("approvals_required"), int)
            and rule["approvals_required"] >= 1 for rule in rules):
        return [f"{base}에 필수 승인 규칙이 없습니다 "
                "(approval_rules approvals_required >= 1 필요). "
                "파이프라인 성공만으로 자동 머지하지 않습니다"]
    return []


def build_commands(args, branch, title, reviewers):
    """단계별 실행 명령 목록. 상위 단계 명령은 하위 단계에 절대 포함되지 않는다."""
    base = args.base or PR_CONFIG.get("base_branch") or "main"
    if PLATFORM_PROVIDER == "gitlab":
        cmds = [["glab", "auth", "status"]]
        if args.create_branch:
            cmds.append(["git", "checkout", "-b", branch])
        cmds.append(["git", "push", "-u", "origin", branch])
        create = ["glab", "mr", "create", "--source-branch", branch,
                  "--target-branch", base, "--title", title,
                  "--description", "<본문>", "--yes"]
        if LEVEL == 1:
            create.append("--draft")
        if LEVEL >= 2:
            for label in PR_CONFIG.get("labels") or []:
                create += ["--label", label]
            for reviewer in reviewers:
                create += ["--reviewer", reviewer.lstrip("@")]
        cmds.append(create)
        if LEVEL >= 2:
            cmds.append(["glab", "ci", "status", "--branch", branch])
        if LEVEL == 3:
            merge = ["glab", "mr", "merge", branch, "--auto-merge",
                     "--yes"]
            method = PR_CONFIG.get("merge_method") or "squash"
            if method == "squash":
                merge.append("--squash")
            elif method == "rebase":
                merge.append("--rebase")
            cmds.append(merge)
        return cmds
    cmds = [["gh", "auth", "status"]]
    if args.create_branch:
        cmds.append(["git", "checkout", "-b", branch])
    cmds.append(["git", "push", "-u", "origin", branch])
    create = ["gh", "pr", "create", "--base", base, "--head", branch,
              "--title", title, "--body", "<본문>"]
    if LEVEL == 1:
        create.append("--draft")
    if LEVEL >= 2:
        for label in PR_CONFIG.get("labels") or []:
            create += ["--label", label]
        for reviewer in reviewers:
            create += ["--reviewer", reviewer]
    cmds.append(create)
    if LEVEL >= 2:
        cmds.append(["gh", "pr", "checks", branch, "--watch"])
    if LEVEL == 3:
        method = PR_CONFIG.get("merge_method") or "squash"
        cmds.append(["gh", "pr", "merge", branch, "--auto", f"--{method}"])
    return cmds


def main(argv=None):
    ap = argparse.ArgumentParser(
        description=f"{'MR' if PLATFORM_PROVIDER == 'gitlab' else 'PR'} 자동화 ({PR_AUTOMATION} 단계, harness-interview 생성). "
                    "사용자 CLI 로그인 전제, 토큰 미저장.")
    ap.add_argument("--dry-run", action="store_true",
                    help="실행할 명령만 출력하고 아무것도 실행하지 않음")
    ap.add_argument("--allow-dirty", action="store_true",
                    help="작업 트리가 더러워도 진행 (기본은 거부)")
    ap.add_argument("--title", help="PR/MR 제목 (기본: SRS 원장 → 커밋 메시지)")
    ap.add_argument("--body", help="PR/MR 본문 (기본: 원장/커밋 기반 자동 작성)")
    ap.add_argument("--verify-result", default="미실행 — verify.sh 결과를 확인해 채우세요",
                    help="본문에 넣을 verify 결과")
    ap.add_argument("--cross-review", default=None,
                    metavar="performed|skipped:<사유>",
                    help="본문 교차 리뷰 섹션 값 (기본: 원장 "
                         "cross_note 자동 연동, 없으면 미기록 표시)")
    ap.add_argument("--branch", help="헤드 브랜치 (기본: 현재 브랜치)")
    ap.add_argument("--create-branch", metavar="SLUG",
                    help="branch_prefix+SLUG 브랜치를 새로 만들어 사용")
    ap.add_argument("--base", help="베이스 브랜치 (기본: seed pr.base_branch)")
    ap.add_argument("--record-links", nargs="?", const="", default=None,
                    metavar="SRS-001[,SRS-002]",
                    help="생성 뒤 spec-seed 대상 SRS에 links.pr/ci 기록 "
                         "(대상 생략 시 status: done 전체)")
    ap.add_argument("--ci-url", default=None,
                    help="links.ci로 기록할 CI 결과 URL (기본: 2단계 "
                         "이상에서 PR checks/MR pipelines 주소 유도)")
    ap.add_argument("--pr-url", default=None,
                    help="이미 만든 PR/MR URL — 명령 실행 없이 "
                         "--record-links 기록만 수행 (재시도·수동 경로)")
    ap.add_argument("--spec-seed", default=None,
                    help="links를 기록할 spec-seed 경로 (기본 spec-seed.yaml)")
    args = ap.parse_args(argv)
    if args.ci_url and args.record_links is None:
        print("오류: --ci-url은 --record-links와 함께 써야 합니다.",
              file=sys.stderr)
        return 2
    if args.ci_url and not _valid_link_url(args.ci_url):
        print(f"오류: --ci-url 형식이 아닙니다: {args.ci_url}",
              file=sys.stderr)
        return 2
    if args.pr_url and args.record_links is None:
        print("오류: --pr-url은 --record-links와 함께 써야 합니다.",
              file=sys.stderr)
        return 2
    if args.pr_url and not _valid_link_url(args.pr_url):
        print(f"오류: --pr-url 형식이 아닙니다: {args.pr_url}",
              file=sys.stderr)
        return 2
    if args.spec_seed and args.record_links is None:
        print("경고: --spec-seed는 --record-links와 함께 쓸 때만 "
              "쓰입니다. 기록 없이 진행합니다.", file=sys.stderr)
    args.spec_seed = args.spec_seed or "spec-seed.yaml"
    if args.pr_url:
        # 기록 전용 경로: 생성·머지·CI 확인을 하지 않는다.
        ci_url = args.ci_url or (derive_ci_url(args.pr_url)
                                 if LEVEL >= 2 else "")
        ids = [part.strip() for part in args.record_links.split(",")
               if part.strip()]
        if args.dry_run:
            target = args.record_links or "status: done인 SRS 전체"
            print(f"기록 예정(dry-run): {args.spec_seed}의 {target}에 "
                  f"links.pr={args.pr_url}"
                  + (f" links.ci={ci_url}" if ci_url
                     else " (ci 미기록)"))
            return 0
        try:
            targets, changed = record_links_file(
                args.spec_seed, ids, args.pr_url, ci_url)
        except Exception as e:
            print(f"오류: links 기록에 실패했습니다 ({e}). "
                  f"{args.spec_seed} 대상 SRS links에 pr"
                  + (f"와 ci({ci_url})" if ci_url else "")
                  + f"를 직접 기록하세요: {args.pr_url}",
                  file=sys.stderr)
            return 1
        print(f"links 기록 {'완료' if changed else '이미 같음'}: "
              f"{args.spec_seed} {', '.join(targets)} "
              f"links.pr={args.pr_url}"
              + (f" links.ci={ci_url}" if ci_url else
                 " (ci 미기록 — links.ci가 있어야 done 증거로 "
                 "인정됩니다)"))
        if changed:
            print(f"{args.spec_seed} 변경을 커밋하세요 "
                  "(기록만으로는 원격에 반영되지 않습니다).")
        return 0

    if LEVEL == 0:
        print("오류: PR/MR 자동화가 꺼져 있습니다 (pr.automation=none). "
              "seed에서 단계를 정하고 재렌더하세요.", file=sys.stderr)
        return 2

    problems = recheck_policy()
    if problems:
        for problem in problems:
            print(f"오류: 실행 시점 재확인 실패: {problem}", file=sys.stderr)
        print("seed/policy 현재 결정과 스크립트 내장 단계가 다릅니다. "
              "재렌더해 스크립트를 현재 단계로 다시 생성하세요.",
              file=sys.stderr)
        return 2

    base_problems = base_problem(args)
    if base_problems:
        for problem in base_problems:
            print(f"오류: {problem}", file=sys.stderr)
        return 2

    prefix = PR_CONFIG.get("branch_prefix") or "feature/"
    if args.create_branch:
        branch = args.create_branch
        if not branch.startswith(prefix):
            branch = prefix + branch
    else:
        branch = args.branch or ("<현재-브랜치>" if args.dry_run
                                  else git_output("rev-parse", "--abbrev-ref", "HEAD"))
    reviewers = []
    if LEVEL >= 2:
        reviewers = list(PR_CONFIG.get("reviewers") or []) or codeowners_reviewers()
    title, body = resolve_title_body(args)
    commands = build_commands(args, branch, title, reviewers)

    if args.dry_run:
        print(f"{'MR' if PLATFORM_PROVIDER == 'gitlab' else 'PR'} 자동화 단계: {PR_AUTOMATION} (dry-run — 아무것도 실행하지 않음)")
        print(f"제목: {title}")
        print("본문:")
        print(body)
        print("실행할 명령:")
        for cmd in commands:
            print("  " + shlex.join(cmd))
        if args.record_links is not None:
            target = args.record_links or "status: done인 SRS 전체"
            if args.ci_url or LEVEL >= 2:
                ci_note = args.ci_url or "PR checks/MR pipelines 주소 유도"
                print(f"기록: {args.spec_seed}의 {target}에 links.pr"
                      f" + links.ci({ci_note})")
            else:
                print(f"기록: {args.spec_seed}의 {target}에 links.pr만 "
                      "(ci 미기록 — draft는 CI 대기 없음)")
        if LEVEL == 1:
            print("1단계(draft): Ready 전환·리뷰 요청·머지는 사람이 합니다.")
        elif LEVEL == 2:
            print("2단계(ready): 머지는 사람이 합니다.")
        else:
            print("3단계(auto-merge): 실행 시 베이스 브랜치 보호·필수 리뷰·"
                  "필수 체크를 먼저 확인하고, 미충족·확인 불가면 중단합니다.")
        return 0

    # --- 실제 실행 전제 확인 ---
    cli = "glab" if PLATFORM_PROVIDER == "gitlab" else "gh"
    if not shutil.which(cli):
        print(f"오류: {cli} CLI가 없습니다. 설치하고 `{cli} auth login` 하세요.",
              file=sys.stderr)
        return 2
    if not shutil.which("git"):
        print("오류: git이 없습니다.", file=sys.stderr)
        return 2
    base = args.base or PR_CONFIG.get("base_branch") or "main"
    if not branch or branch == "HEAD":
        print("오류: 현재 브랜치를 확인할 수 없습니다 (detached HEAD?).", file=sys.stderr)
        return 2
    if branch == base and not args.create_branch:
        print(f"오류: 베이스 브랜치({base})에서는 PR/MR을 만들 수 없습니다. "
              "작업 브랜치로 이동하거나 --create-branch를 쓰세요.", file=sys.stderr)
        return 2
    if not args.allow_dirty and git_output("status", "--porcelain"):
        print("오류: 작업 트리가 더럽습니다. 커밋하거나 --allow-dirty를 명시하세요.",
              file=sys.stderr)
        return 2
    if run([cli, "auth", "status"], capture=True).returncode != 0:
        print(f"오류: {cli} 인증이 안 돼 있습니다. `{cli} auth login` 후 다시 실행하세요.",
              file=sys.stderr)
        return 2

    if LEVEL == 3:
        preflight = auto_merge_preflight(base)
        if preflight:
            for problem in preflight:
                print(f"오류: {problem}", file=sys.stderr)
            return 2

    pr_url = ""
    for cmd in commands[1:]:  # auth status는 위에서 확인 완료
        actual = [body if part == "<본문>" else part for part in cmd]
        print("+ " + shlex.join(cmd))
        result = run(actual, capture=(cmd[1:3] in (["pr", "create"], ["mr", "create"])))
        if result.returncode != 0:
            detail = ((result.stdout or "") + (result.stderr or "")).strip()
            print(f"오류: 명령 실패 (exit {result.returncode}): {shlex.join(cmd)}"
                  + (f"\n{detail}" if detail else ""), file=sys.stderr)
            if cmd[1:3] in (["pr", "checks"], ["ci", "status"]):
                print("CI 체크가 실패했거나 완료되지 않았습니다. PR/MR은 열려 있으니 "
                      "체크 결과를 확인하세요.", file=sys.stderr)
            if args.record_links is not None and pr_url:
                retry = ["--record-links"]
                if args.record_links:
                    retry.append(args.record_links)
                retry += ["--pr-url", pr_url]
                if args.ci_url:
                    retry += ["--ci-url", args.ci_url]
                if args.spec_seed != "spec-seed.yaml":
                    retry += ["--spec-seed", args.spec_seed]
                print("links는 아직 기록하지 않았습니다. 체크를 고친 뒤 "
                      + shlex.join(retry)
                      + " 로 기록만 다시 실행하세요.", file=sys.stderr)
            return result.returncode or 1
        if cmd[1:3] in (["pr", "create"], ["mr", "create"]) and result.stdout.strip():
            print(result.stdout.strip())
            pr_url = extract_pr_url(result.stdout) or pr_url
    if args.record_links is not None:
        ci_url = args.ci_url or (derive_ci_url(pr_url)
                                 if LEVEL >= 2 else "")
        ids = [part.strip() for part in args.record_links.split(",")
               if part.strip()]
        try:
            if not pr_url:
                raise ValueError(
                    "create 출력에서 PR/MR URL을 찾지 못했습니다")
            targets, changed = record_links_file(
                args.spec_seed, ids, pr_url, ci_url)
        except Exception as e:
            print(f"오류: PR/MR은 생성됐으나 links 기록에 실패했습니다 "
                  f"({e}). {args.spec_seed} 대상 SRS links에 pr"
                  + (f"와 ci({ci_url})" if ci_url else "")
                  + f"를 직접 기록하세요: {pr_url}", file=sys.stderr)
            return 1
        print(f"links 기록 {'완료' if changed else '이미 같음'}: "
              f"{args.spec_seed} {', '.join(targets)} "
              f"links.pr={pr_url}"
              + (f" links.ci={ci_url}" if ci_url else
                 " (ci 미기록 — draft 단계라 CI 결과가 없습니다. "
                 "links.ci가 있어야 done 증거로 인정됩니다)"))
        if changed:
            print(f"{args.spec_seed} 변경을 커밋하세요 "
                  "(기록만으로는 원격에 반영되지 않습니다).")
    if LEVEL == 1:
        print(f"Draft {'MR' if PLATFORM_PROVIDER == 'gitlab' else 'PR'} 생성 완료. Ready 전환·리뷰 요청·머지는 사람이 합니다.")
    elif LEVEL == 2:
        print(f"{'MR' if PLATFORM_PROVIDER == 'gitlab' else 'PR'} 생성 + 체크 대기 완료. 머지는 사람이 합니다.")
    else:
        print(f"{'MR' if PLATFORM_PROVIDER == 'gitlab' else 'PR'} 생성 + 체크 통과 + 자동 머지 활성화 완료.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
