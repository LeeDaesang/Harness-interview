#!/usr/bin/env python3
"""기존 스펙 문서 보강 점검: 차원별 누락·모호 지점을 찾는다.

검사: 요구사항/SRS/아키텍처 문서 존재, 필수 섹션(한국어/영어 키워드 병행),
섹션별 최소 본문(단어 나열만 있는 빈 문서 통과 방지), REQ 수용 기준,
범위 밖 명시, 열린 질문/TBD 잔존.
usage: audit_spec.py [project-dir]  (보강 필요 항목 출력, 있으면 exit 1)
"""
import os
import re
import sys
import os as _os
sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
from _pyversion import ensure_python_version  # noqa: E402
ensure_python_version()

# (라벨, 키워드 후보, 본문 유형, 제외 키워드)
# 본문 유형: prose=문장형 본문 필요, list=짧은 목록 항목 허용
CHECKS = [
    ("docs/requirements.md", [
        ("문제", ["문제", "problem", "background", "context", "배경"], "prose", []),
        ("사용자", ["사용자", "users", "user", "personas", "persona",
                    "stakeholders", "이해관계자"], "list", []),
        ("범위", ["범위", "scope"], "list", ["범위 밖", "out of scope", "out-of-scope"]),
        ("범위 밖", ["범위 밖", "out of scope", "out-of-scope", "non-goals",
                     "non goals", "exclusions", "제외"], "list", []),
        ("요구사항", ["요구사항", "requirements", "requirement"], "list",
         ["비기능", "nonfunctional", "non-functional"]),
    ]),
    ("docs/srs.md", [
        ("기능 요구사항", ["기능 요구사항", "functional requirements",
                           "functional requirement", "기능"], "list",
         ["비기능", "nonfunctional", "non-functional"]),
        ("비기능", ["비기능", "nonfunctional", "non-functional",
                    "non functional", "quality attributes"], "list", []),
        # 수용 기준은 별도 로직으로 검사 (REQ별 존재 + 본문 길이)
    ]),
    ("docs/architecture.md", [
        ("경계", ["경계", "boundary", "boundaries", "system context"], "prose", []),
        ("연동", ["연동", "integrations", "integration", "external systems",
                  "외부 시스템"], "list", []),
        ("데이터", ["데이터", "data ownership", "data model", "data"], "prose", []),
        ("인프라", ["인프라", "infrastructure", "infra", "deployment",
                    "배포 환경"], "list", []),
    ]),
]

HEADING_RE = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
MEANINGFUL_RE = re.compile(r"[0-9A-Za-z가-힣]")


def _normalize(text):
    return re.sub(r"[^0-9a-z가-힣]+", " ", text.lower()).strip()


def _contains_keyword(normalized, keywords):
    return any(_normalize(k) and _normalize(k) in normalized for k in keywords)


def _sections(text):
    """[(레벨, 제목, 본문)] — 제목 다음부터 같거나 상위 레벨 제목 전까지."""
    lines = text.splitlines()
    headings = []
    for idx, line in enumerate(lines):
        m = HEADING_RE.match(line)
        if m:
            headings.append((idx, len(m.group(1)), m.group(2).strip()))
    sections = []
    for pos, (idx, level, title) in enumerate(headings):
        end = len(lines)
        for next_idx, next_level, _t in headings[pos + 1:]:
            if next_level <= level:
                end = next_idx
                break
        sections.append((level, title, "\n".join(lines[idx + 1:end])))
    return sections


def _body_ok(body, keywords, kind):
    """단어 나열만 있는 본문을 걸러내는 최소 기준.

    - 키워드 자체를 뺀 실질 내용이 있어야 한다.
    - prose: 실질 12자 이상 + 문장형(마침표/여러 줄/3단어 이상 서술).
    - list: 목록 항목 또는 여러 줄 + 실질 6자 이상 (짧은 연동 목록 등 허용).
    """
    lines = [ln.strip() for ln in body.splitlines()
             if ln.strip() and not HEADING_RE.match(ln.strip())
             and not re.match(r"^\|?[\s:|-]+\|?$", ln.strip())]
    if not lines:
        return False
    joined = " ".join(lines)
    residual = joined.lower()
    for keyword in keywords:
        residual = residual.replace(keyword.lower(), " ")
    meaningful = len(MEANINGFUL_RE.findall(joined))
    residual_meaningful = len(MEANINGFUL_RE.findall(residual))
    has_bullet = any(re.match(r"^([-*+]|\d+[.)])\s+", ln) for ln in lines)
    has_sentence = any(re.search(r"[.!?。]\s*$|[.!?。]\s|다\.|요\.|음\.|함\.", ln)
                       for ln in lines)
    if kind == "prose":
        tokens = len(joined.split())
        return meaningful >= 12 and residual_meaningful >= 8 and \
            (has_sentence or len(lines) >= 2 or tokens >= 3)
    return meaningful >= 6 and residual_meaningful >= 5 and \
        (has_bullet or has_sentence or len(lines) >= 2 or meaningful >= 30)


def _find_section_body(text, sections, keywords, exclude):
    """제목 매칭 섹션 본문. 제목이 없으면 키워드 뒤 문단으로 대체 판정용 본문."""
    for _level, title, body in sections:
        normalized = _normalize(title)
        if exclude and _contains_keyword(normalized, exclude):
            continue
        if _contains_keyword(normalized, keywords):
            return body, True
    # 제목 없는 문서: 키워드가 등장한 위치부터 다음 빈 줄까지를 본문 후보로
    lowered = text.lower()
    best = None
    for keyword in keywords:
        pos = lowered.find(keyword.lower())
        if pos == -1:
            continue
        if exclude and any(lowered.rfind(e.lower(), 0, pos + len(keyword)) >=
                           pos - len(e) for e in exclude):
            continue
        chunk = text[pos:pos + 600]
        paragraph = chunk.split("\n\n", 1)[0]
        if best is None or len(paragraph) > len(best):
            best = paragraph
    return best, False


def audit(root):
    gaps = []
    for rel, section_checks in CHECKS:
        path = os.path.join(root, rel)
        if not os.path.isfile(path):
            gaps.append(f"{rel} 없음")
            continue
        with open(path, encoding="utf-8", errors="ignore") as f:
            text = f.read()
        if not text.strip():
            gaps.append(f"{rel} 비어 있음")
            continue
        sections = _sections(text)
        for label, keywords, kind, exclude in section_checks:
            body, by_heading = _find_section_body(text, sections, keywords, exclude)
            if body is None:
                gaps.append(f"{rel}: '{label}' 섹션 없음")
            elif not _body_ok(body, keywords, kind):
                gaps.append(f"{rel}: '{label}' 섹션 본문 부족 "
                            "(단어 나열이 아닌 실제 내용/문장 필요)")
        if re.search(r"\b(TBD|TODO)\b|미정|추후 결정|to be decided", text, re.I):
            gaps.append(f"{rel}: TBD/미정 잔존 — 인터뷰로 확정 필요")
        reqs = set(re.findall(r"(?:RFP|SRS|REQ)-\d+", text))
        if rel.endswith("srs.md"):
            acceptance = re.findall(
                r"^\s*(?:[-*+]\s*)?(?:수용 기준|acceptance criteria|acceptance)"
                r"\s*[:：]\s*(.+)$", text, re.M | re.I)
            substantive = [a for a in acceptance
                           if len(MEANINGFUL_RE.findall(a)) >= 6]
            if not reqs and not acceptance:
                gaps.append(f"{rel}: RFP/SRS/수용 기준 없음")
            elif reqs and len(substantive) < len(reqs):
                gaps.append(f"{rel}: 요구사항 {len(reqs)}개 중 수용 기준 "
                            f"{len(substantive)}개만 있음 (본문 있는 기준 필요)")
            elif acceptance and not substantive:
                gaps.append(f"{rel}: 수용 기준 본문 부족")
    return gaps


USAGE = """usage: audit_spec.py [project-dir]
기존 스펙 문서의 보강 항목(누락/빈 섹션, 수용 기준 없는 요구사항, TBD 잔존)을 출력합니다.
섹션 키워드는 한국어/영어를 함께 인정하고, 단어 나열만 있는 본문은 부족으로 봅니다.
보강 항목이 있으면 exit 1, 없으면 exit 0, 잘못된 입력이면 exit 2."""


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if any(a in ("-h", "--help") for a in argv):
        print(USAGE)
        return 0
    if len(argv) > 1:
        print("오류: 인자가 너무 많습니다. 프로젝트 디렉터리 하나만 지정하세요.",
              file=sys.stderr)
        print(USAGE, file=sys.stderr)
        return 2
    if argv and argv[0].startswith("-"):
        print(f"오류: 알 수 없는 옵션입니다: {argv[0]}", file=sys.stderr)
        print(USAGE, file=sys.stderr)
        return 2
    root = argv[0] if argv else "."
    if not os.path.exists(root):
        print(f"오류: 디렉터리가 없습니다: {root}", file=sys.stderr)
        return 2
    if not os.path.isdir(root):
        print(f"오류: 디렉터리가 아닙니다: {root}", file=sys.stderr)
        return 2
    try:
        gaps = audit(root)
    except OSError as e:
        print(f"오류: 파일을 읽을 수 없습니다: {e.filename or root} "
              f"({e.strerror or e})", file=sys.stderr)
        return 2
    if gaps:
        print("보강 필요 항목:")
        for g in gaps:
            print(" -", g)
        return 1
    print("스펙 문서 보강 항목 없음")
    return 0


if __name__ == "__main__":
    sys.exit(main())
