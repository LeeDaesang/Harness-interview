#!/usr/bin/env python3
"""spec-seed 요구사항 적합성 휴리스틱 점검 (Grill Me 보조 도구).

검사: ID 중복, 제목 유사 중복(동의어 정규화, 부분 겹침은 P2로 하향),
scope_out과 겹치는 REQ(완전 포함 P1/부분 겹침 P2), 수용 기준
없음/측정 불가 표현/숫자 토큰만 있는 기준, RFP 요구사항의 목적·성공 지표·
제외 범위 누락(P1), 목적·근거·해당 없음 이유의 채우기 문구·실질 길이
부족(명백하면 P1, 짧으면 P2), 자명하거나 기준선보다 훨씬 나쁜 수치
지표 임계(P1/P2), kind 누락+기획 신호 시 기획 검사 승격(P1),
clarity 전 차원 만점인데 실질 결정 근거가 없는 자기 채점(P1),
측정 불가 성공 지표(P1), SRS 예외/오류 조건
누락(P1), 열린 질문 잔존(P1), depends_on 참조·순환 오류(P1),
SRS 제외 범위 누락(P2), 제외 범위 '없음' 단독·승인자 누락·
priority 누락(P2), 모호 표현(P2),
must REQ의 PM 필드 누락,
문제·사용자·범위 누락, 기획/개발 요구사항 구분과 기획-개발 연결 누락,
비기능·보안·데이터 신호 부재, KPI 신호 부재(PM 모드),
구조화 AC·정책/지표/예외/테스트 ID 연결, BDD 판정·범주 누락,
데이터베이스 설계(database.tables DB-, 컬럼·키·인덱스·마이그레이션·
보관 기간·SRS 연결·code_paths, 스냅샷 대비 스키마 변경 시 새
마이그레이션 필수),
SRS마다 성공 목표(success_goal)·성공 기준(success_criteria SC-,
측정 가능 문장+verification 검증 방법, 제안은 origin: proposed 표기)
누락(covers 연결 SRS는 P1, 구형 미연결은 P2),
제품 방향(product_direction 형태·구조) 누락·형식 오류·decisions
로그 누락(P2 경고 수준),
기획 지표 기준선(baseline)·측정 계획(measure 담당·시점·관찰 방법)
누락(P2), 성능 신호가 있는데 비기능 수치 상한(budget/tolerance 또는
수치 포함 문자열)이 없으면 허용 회귀 범위 누락(P2),
code_paths 경로 형식(P2)과 --project-dir 지정 시 AC verification이
가리키는 tests[].path·code_paths 실재(P2, 차단 아님),
status done인데 증거 레코드(reports/evidence.jsonl, 지문 일치)·
CI 연결 PR이 없으면 증거 없음(P2, verify 자유 문자열·CI 없는 PR은
구조화되지 않은 증거로 P2),
고위험(project.risk high/regulated/sensitive-data, harness-seed에서
읽음)이면 감리 관점 perspective_reviews 기록 강제(P1),
화면 있는 형태(web/mobile-app/desktop)·화면 신호가 있는데 UX
디자인 관점 기록이 없으면 P1,
같은 폴더 traceability.yaml 원장과 REQ 행 불일치(원장은 사람이 채우며
자동 등록되지 않으므로 누락 행을 P2로 알린다).

이 도구는 키워드·토큰 기반 휴리스틱이다. 요구사항이 실제로 적합한지는
판정하지 못하며, 발견 항목은 Grill Me 인터뷰
(references/requirement-grill.md)에서 사람이 확정해야 한다.
구조 누락 점검은 audit_spec.py, 적합성 점검은 이 스크립트와 Grill Me가 맡는다.

usage: req_check.py [spec-seed.yaml] [--json] [--pm-mode none|basic|full]
                    [--harness-seed harness-seed.yaml]
                    [--project-dir 프로젝트폴더]
발견 항목이 있으면 exit 1, 없으면 exit 0, 잘못된 입력이면 exit 2.
"""
import argparse
import datetime
import json
import os
import re
import sys
import os as _os
sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
from _pyversion import ensure_python_version  # noqa: E402
ensure_python_version()
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _yaml_guard import load_yaml_file  # noqa: E402
import _spec_schema as schema  # noqa: E402

HEURISTIC_LIMIT = ("휴리스틱 한계: 키워드·토큰 기반 점검이라 요구사항의 실제 "
                   "적합성을 판정하지 못합니다. 발견 항목과 미발견 모두 "
                   "Grill Me 인터뷰로 사람이 확정하세요.")

VAGUE_WORDS = ["빠르게", "빠른", "적절히", "적절하게", "충분히", "안정적으로",
               "최대한", "사용자 친화", "직관적", "원활", "효율적", "잘 동작",
               "잘 처리", "문제없이", "자연스럽게"]
# 기획 명확성(v0.9.8): 목적·성공 지표·제외 범위·수용 기준에 남으면
# 대표 질문으로 되물어야 하는 모호 표현. 키워드 기반 P2 경고 수준이다.
PLANNING_VAGUE_WORDS = ["대략", "일반적으로", "적당히", "상황에 따라",
                        "필요시", "필요하면", "추후", "나중에", "등등",
                        "여러 가지", "다양하게", "어느 정도", "가능하면"]
# 측정 기준은 숫자+단위/비교를 요구한다. 단위 글자 단독(원활의 원,
# 명확의 명)이나 비교 표현 단독은 부분 매칭이라 세지 않는다.
MEASURABLE_RE = re.compile(
    r"\d[\d,.]*\s*(?:%|퍼센트|ms\b|s\b|초|분|시간|일|주|개월|년|건|회|명|"
    r"원|단계|개|점|배|이내|이하|이상|미만|초과)"
    r"|\bp9[59]\b[^0-9]{0,12}\d")
SECURITY_KEYWORDS = ["보안", "암호화", "인증", "인가", "권한", "개인정보",
                     "security", "auth", "encrypt", "permission"]
DATA_KEYWORDS = ["데이터", "data", "소유", "저장", "백업", "마이그레이션",
                 "migration", "retention", "보존"]
KPI_KEYWORDS = ["kpi", "지표", "성공 기준", "목표 수치", "success_metrics",
                "success metrics", "측정 지표"]
PERSPECTIVE_SIGNALS = {
    "planning": ("기획", ["kpi", "지표", "success_metrics", "성공 기준",
                           "사용자", "고객", "users"]),
    "developer": ("개발자", ["계약", "api", "연동", "마이그레이션",
                             "integration", "migration", "contract",
                             "데이터 소유", "멱등"]),
    "infrastructure": ("인프라", ["배포", "관측성", "백업", "롤백",
                                  "헬스체크", "인프라", "infrastructure",
                                  "observability", "backup", "rollback",
                                  "deploy", "aks", "kubernetes"]),
    "quality": ("품질", ["수용 기준", "acceptance", "테스트", "test",
                         "회귀", "경계값"]),
    "security": ("보안", SECURITY_KEYWORDS + ["감사 로그", "감사로그",
                                              "audit"]),
    "architect": ("설계자", ["경계", "계약 호환", "데이터 소유", "소유권",
                             "adr", "마이그레이션", "아키텍처",
                             "architecture", "일관성", "장애 격리",
                             "결합도", "호환성"]),
}
VALID_PERSPECTIVES = {"기획", "개발자", "인프라", "품질", "보안", "설계자",
                      "디자인", "감리", "데이터", "운영",
                      "planning", "developer", "infrastructure",
                      "quality", "security", "architect",
                      "design", "audit", "data", "operations"}
VALID_STATUS = {"todo", "in-progress", "in-review", "done", "blocked",
                "pending"}
VALID_PRIORITY = {"must", "should", "could", "wont", "won't"}
# 종류 정규화 표는 _spec_schema가 단일 기준이다 (모듈별 표 금지).
REQUIREMENT_KINDS = schema.REQUIREMENT_KINDS
DUE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
# "없음" 단독 값: 이유가 붙으면("해당 없음 — ...") 인정하고, 단독이면 P2.
NONE_ONLY = {"없음", "해당 없음", "해당없음", "none", "n/a", "na", "-"}
# 정책·권한 신호가 있는 RFP 요구사항은 policy_rules 기록을 요구한다 (P2).
POLICY_SIGNALS = ["권한", "정책", "금액", "상태 전이", "환불", "과금"]
# 성능·품질 저하가 문제 되는 신호. 있는데 수치 상한이 없으면
# 허용 가능한 회귀 범위가 정해지지 않은 것으로 보고 P2 경고한다.
PERFORMANCE_SIGNALS = ["성능", "응답", "지연", "처리량", "오류율",
                       "커버리지", "빠르게", "p95", "p99", "latency",
                       "throughput", "error rate", "coverage",
                       "performance"]


class KoreanArgumentParser(argparse.ArgumentParser):
    def error(self, message):
        print(f"오류: 잘못된 인자입니다 ({message})", file=sys.stderr)
        self.print_usage(sys.stderr)
        sys.exit(2)


SYNONYMS = {
    "생성": "create", "등록": "create", "추가": "create", "신규": "create",
    "조회": "read", "검색": "read", "읽기": "read", "목록": "read",
    "삭제": "delete", "제거": "delete",
    "수정": "update", "변경": "update", "갱신": "update", "편집": "update",
    "로그인": "auth", "인증": "auth",
    "사용자": "user", "고객": "user", "회원": "user",
    "기능": "", "구현": "", "화면": "", "페이지": "",
}
_PARTICLES = ("으로", "에서", "에게", "을", "를", "이", "가", "은", "는",
              "의", "에", "로", "와", "과", "도", "만")


def _tokens(text):
    return [t for t in re.split(r"[^0-9a-z가-힣]+", str(text).lower()) if t]


def _norm_tokens(text):
    """동의어·조사·불용어를 정규화한 토큰 집합 (유사도 비교용)."""
    out = set()
    for token in _tokens(text):
        for particle in _PARTICLES:
            if len(token) > len(particle) + 1 and token.endswith(particle):
                token = token[:-len(particle)]
                break
        token = SYNONYMS.get(token, token)
        if token:
            out.add(token)
    return out


def _corpus(value):
    """신호 코퍼스: 값만 모은다. 빈 acceptance: 키나 거절된 제안
    (rejected_suggestions)만으로 관점이 통과하는 거짓 안심을 막는다."""
    parts = []
    if isinstance(value, dict):
        for k, v in value.items():
            if k == "rejected_suggestions":
                continue
            if v not in (None, "", [], {}):
                parts.append(str(k))
            parts.append(_corpus(v))
    elif isinstance(value, list):
        parts.extend(_corpus(v) for v in value)
    elif value is not None:
        parts.append(str(value))
    return " ".join(parts)


def _valid_date(text):
    try:
        datetime.date.fromisoformat(text)
        return True
    except ValueError:
        return False


def _requirement_kind(req):
    """요구사항 종류 정규화. 필드가 없으면 개발로 보되, 기획 신호가
    있으면 check()가 기획 검사로 승격하고 P1을 낸다."""
    raw = req.get("requirement_kind", req.get("kind"))
    if raw is None or str(raw).strip() == "":
        return "development", None
    return schema.normalize_requirement_kind(raw), raw


def _source_requirement_refs(req, known_ids):
    """covers/source_requirements와 derived_from의 REQ ID 참조를 모은다.

    covers는 SRS 서브 태스크가 덮는 RFP N:M 연결이고,
    구 source_requirements와 같은 뜻으로 합쳐 읽는다.

    반환: (참조 ID 목록, 형식 오류 여부). derived_from의 자유 텍스트는
    실제 REQ ID와 정확히 일치하는 토큰만 연결로 인정한다.
    """
    refs = []
    invalid = False
    for field in ("source_requirements", "covers"):
        raw = req.get(field)
        if raw is None:
            continue
        if isinstance(raw, str):
            values = [raw]
        elif isinstance(raw, list):
            values = raw
        else:
            values = []
            invalid = True
        for value in values:
            if isinstance(value, str) and value.strip():
                refs.append(value.strip())
            else:
                invalid = True
    derived = req.get("derived_from")
    derived_values = []
    if isinstance(derived, str):
        derived_values = [derived]
    elif isinstance(derived, list):
        derived_values = [v for v in derived if isinstance(v, str)]
    for text in derived_values:
        for req_id in sorted(known_ids):
            if re.search(r"(?<![A-Za-z0-9_-])" + re.escape(req_id) +
                         r"(?![A-Za-z0-9_-])", text):
                refs.append(req_id)
    return list(dict.fromkeys(refs)), invalid


def _field_text(req, names):
    """별칭 필드 중 비어 있지 않은 첫 값을 텍스트로 돌려준다."""
    for name in names:
        value = req.get(name)
        if value is None:
            continue
        if isinstance(value, list):
            parts = []
            for v in value:
                if isinstance(v, dict):
                    text = next((str(v[k]).strip() for k in
                                 ("text", "rule", "metric", "description",
                                  "title", "name") if v.get(k)), "")
                else:
                    text = str(v).strip()
                if text:
                    parts.append(text)
            if parts:
                return ", ".join(parts)
        elif str(value).strip():
            return str(value).strip()
    return ""


def _none_only(req, names):
    """필드 값이 "없음/해당 없음" 단독인지 (이유 없는 빈 선언)."""
    for name in names:
        value = req.get(name)
        if value is None:
            continue
        values = value if isinstance(value, list) else [value]
        texts = []
        for v in values:
            if isinstance(v, dict):
                text = next((str(v[k]).strip() for k in
                             ("text", "rule", "metric", "description")
                             if v.get(k)), "")
            else:
                text = str(v).strip()
            if text:
                texts.append(text)
        if texts:
            return all(t.lower() in NONE_ONLY for t in texts)
    return False


# 약한 기획 채우기 탐지(전수감사 P1-3): 길이만 채운 문구(반복·순서 나열·
# "해당 없음" 반복·추후 작성 예정)를 실질 내용으로 세지 않는다. 질 자체는
# 판정하지 못하므로, 명백한 채우기/한 글자 수준은 P1, 짧지만 의미가 있을
# 수 있는 문구(실질 5~9자)는 P2 경고로 나눈다.
_FILLER_PHRASES = (
    "해당사항없음", "특이사항없음", "추후작성예정입니다", "작성예정입니다",
    "결정예정입니다", "검토예정입니다", "예정입니다", "추후작성", "추후결정",
    "추후검토", "작성예정", "결정예정", "검토예정", "나중에작성", "나중에결정",
    "해당없음", "이유없음", "사유없음", "문제없음", "이상없음", "loremipsum",
    "placeholder", "알아서", "적당히", "적절히", "필요시", "미정", "없음",
    "tbd", "todo", "dummy",
)
_FILLER_SEQUENCES = (
    "가나다라마바사아자차카타파하", "ㄱㄴㄷㄹㅁㅂㅅㅇㅈㅊㅋㅌㅍㅎ",
    "abcdefghijklmnopqrstuvwxyz", "0123456789",
    "qwertyuiopasdfghjklzxcvbnm", "asdfghjkl", "zxcvbnm",
)


def _normalized_text(text):
    return re.sub(r"[^0-9a-z가-힣]", "", str(text or "").lower())


def _substantive_text(text):
    """채우기 문구를 뺀 실질 텍스트 (길이 판정 기준)."""
    out = _normalized_text(text)
    changed = True
    while changed:
        changed = False
        for phrase in _FILLER_PHRASES:
            if phrase in out:
                out = out.replace(phrase, "")
                changed = True
    return out


def _is_filler_text(text):
    norm = _normalized_text(text)
    if not norm:
        return True
    remainder = _substantive_text(text)
    # 채우기 문구를 빼면 남는 것이 거의 없으면 이유가 없는 선언이다.
    # ("해당 없음 — 읽기 전용 조회라 실패 상태가 없다"는 나머지가 길어 통과)
    if len(remainder) < len(norm) and (
            len(remainder) <= 2
            or (len(remainder) < 6 and len(remainder) < len(norm) * 0.3)):
        return True
    if len(norm) >= 6:
        # 같은 단위 반복으로 길이만 채운 경우 (목적목적목적, aaaaaa 등)
        for period in range(1, len(norm) // 2 + 1):
            unit = norm[:period]
            if (unit * (len(norm) // period + 1))[:len(norm)] == norm:
                return True
        # 가나다…/1234…/qwerty… 순서 나열
        for seq in _FILLER_SEQUENCES:
            if norm in seq:
                return True
            for i in range(len(seq) - 7):
                if seq[i:i + 8] in norm and 8 >= len(norm) * 0.7:
                    return True
        if len(norm) >= 8 and len(set(norm)) <= 2:
            return True
    return False


def _weak_text_severity(text):
    """목적·근거·이유 문구의 약함 판정: 'P1'|'P2'|None.

    빈 값은 누락 검사가 따로 맡으므로 None이다. 채우기 문구이거나
    실질 5자 미만이면 P1, 실질 5~9자면 짧다는 P2 경고만 낸다
    ("문의 비용 절감"·"흐름이 단순하다" 같은 짧은 정상 문구를
    차단하지 않기 위해서다).
    """
    if not str(text or "").strip():
        return None
    if _is_filler_text(text):
        return "P1"
    substantive = len(_substantive_text(text))
    if substantive < 5:
        return "P1"
    if substantive < 10:
        return "P2"
    return None


def _planning_signals(req):
    """kind 누락 REQ가 기획으로 보이는 신호 목록.

    기획 전용 필드(purpose·journey·approver·REQ 수준 success_metrics)가
    있거나 제목이 정책·기획이면, kind를 빼서 기획 검사를 피한 것으로
    보고 더 엄격한 기획 검사를 적용한다. 명시적 development 선언이
    있으면 이 신호는 쓰지 않는다.
    """
    signals = []
    for field in ("purpose", "why", "journey", "approver",
                  "success_metrics", "success_metric", "kpi"):
        if _field_text(req, (field,)):
            signals.append(field)
    title = str(req.get("title") or "").lower()
    for keyword in ("정책", "기획", "성공 지표", "kpi"):
        if keyword in title:
            signals.append(f"제목 '{keyword}'")
    return signals


# 무의미한 수치 지표: 품질 비율의 자명한 임계만 본다. 전환율·클릭률처럼
# 낮은 값이 실제 사업 목표일 수 있는 비율은 건드리지 않는다.
_POSITIVE_RATE_WORDS = ("성공률", "정확도", "완료율", "가용성", "통과율",
                        "적중률", "정밀도", "재현율", "정상 처리율",
                        "처리 성공", "응답 성공", "커버리지")
_NEGATIVE_RATE_WORDS = ("오류율", "실패율", "누락률", "장애율", "에러율",
                        "불량률", "이탈률", "문의율", "반품률", "취소율")
_GROWTH_WORDS = ("성장률", "증가율", "상승률", "growth")


def _trivial_metric_severity(text, baseline=None):
    """자명하거나 기준선보다 훨씬 나쁜 % 임계 지표 판정: 'P1'|'P2'|None."""
    text = str(text or "")
    baseline_match = re.search(r"(\d+(?:\.\d+)?)\s*(?:%|퍼센트)",
                               str(baseline or ""))
    baseline_value = float(baseline_match.group(1)) \
        if baseline_match else None
    severity = None

    def consider(candidate):
        nonlocal severity
        if candidate == "P1" or (candidate and severity is None):
            severity = candidate

    thresholds = []
    # 지표명은 임계 앞("성공률 1% 이상")에도 뒤("1% 이상의 성공률")에도
    # 올 수 있어 양쪽 문맥을 함께 본다.
    for m in re.finditer(
            r"(\d+(?:\.\d+)?)\s*(?:%|퍼센트)\s*(이상|초과|이하|미만)", text):
        thresholds.append((float(m.group(1)), m.group(2),
                           text[max(0, m.start() - 24):m.start()]
                           + text[m.end():m.end() + 16]))
    for m in re.finditer(r"(최소|최대)\s*(\d+(?:\.\d+)?)\s*(?:%|퍼센트)",
                         text):
        thresholds.append((float(m.group(2)),
                           "이상" if m.group(1) == "최소" else "이하",
                           text[max(0, m.start() - 24):m.start()]
                           + text[m.end():m.end() + 16]))
    for value, direction, context in thresholds:
        if any(w in context.lower() for w in _GROWTH_WORDS):
            continue  # 성장률 150% 이상 같은 값은 자명/불가능이 아니다
        positive = any(w in context for w in _POSITIVE_RATE_WORDS)
        negative = any(w in context for w in _NEGATIVE_RATE_WORDS)
        if direction in ("이상", "초과"):
            if value == 0 or value > 100:
                consider("P1")  # 자명하거나 비율로 불가능한 임계
            elif positive and value <= 10:
                consider("P1")  # 성공률 1% 이상 수준
            elif positive and value <= 50 and "커버리지" not in context:
                consider("P2")
            if baseline_value is not None and value < baseline_value:
                if value <= baseline_value - 20 \
                        or value <= baseline_value * 0.5:
                    consider("P1")
                else:
                    consider("P2")
        else:
            if value >= 100:
                consider("P1")
            elif negative and value >= 90:
                consider("P1")  # 오류율 99% 이하 수준
            elif negative and value >= 50:
                consider("P2")
            if baseline_value is not None and value > baseline_value:
                if value >= baseline_value + 20 or (
                        value >= baseline_value * 2
                        and value - baseline_value >= 5):
                    consider("P1")
                else:
                    consider("P2")
    return severity


def _open_questions(value):
    """열린 질문 목록을 텍스트 목록으로. 문자열 1건도 목록으로 본다."""
    if isinstance(value, str):
        return [value] if value.strip() else []
    if isinstance(value, list):
        return [str(v) for v in value if str(v).strip()]
    return []


def _acceptance_body(req):
    """수용 기준 본문만 (AC ID·연결 ID 제외 — 측정/모호 검사 오염 방지)."""
    parts = []
    for ac in schema.normalize_acceptance(req.get("acceptance"),
                                          req.get("id")):
        if ac.get("format") == "scenario":
            parts += [ac.get("given", ""), ac.get("when", ""),
                      ac.get("then", "")]
        parts += ac.get("checklist") or []
    return " ".join(p for p in parts if p)


def _finding(findings, severity, code, message, recommendation, req_id=None):
    findings.append({"severity": severity, "code": code, "req_id": req_id,
                     "message": message, "recommendation": recommendation})


def _ac_bdd_findings(seed, req_by_id, kind_by_id):
    """v0.10.0 구조화 AC·ID 연결·BDD 판정 검사.

    - AC/POL/MET/EXC ID 중복·형식 오류 P1
    - verifies(정책·지표·예외 ID)·verification(테스트 ID) 끊긴 참조 P1
    - BDD 신호 있는 SRS의 판정·근거 누락 P1 (간이 경로는 기본값)
    - BDD required REQ의 범주(정상·예외·권한·경계·상태) 누락 P1,
      대안 범주 누락은 P2
    - 구형 문자열 acceptance는 호환을 유지하되 마이그레이션 안내 P2
    """
    findings = []
    interview = seed.get("interview") if isinstance(seed, dict) else None
    simple_path = isinstance(interview, dict) and str(
        interview.get("planning_path") or "").strip().lower() in (
            "simple", "간이", "light")
    registries = {"AC": {}, "POL": {}, "MET": {}, "EXC": {}, "SC": {}}
    kind_names = {"AC": "acceptance", "POL": "policy",
                  "MET": "metric", "EXC": "exception",
                  "SC": "success-criterion"}

    def register(prefix, item, req_id):
        item_id = item.get("id")
        if not item.get("legacy") and not schema.valid_id(prefix, item_id):
            _finding(
                findings, "P1", f"{kind_names[prefix]}-format"
                if prefix == "AC" else f"{kind_names[prefix]}-id-format",
                f"{req_id or 'seed'} {prefix} 항목 ID가 없거나 형식이 "
                f"올바르지 않습니다: {item_id!r}",
                f"{prefix}-001처럼 {prefix}- 접두 ID를 부여하세요", req_id)
            return
        if item_id in registries[prefix]:
            _finding(
                findings, "P1", f"{kind_names[prefix]}-id-duplicate",
                f"{prefix} ID 중복: {item_id}가 "
                f"{registries[prefix][item_id] or 'seed'}와 "
                f"{req_id or 'seed'}에 모두 있습니다",
                "한쪽에 새 ID를 부여하고 verifies 연결을 함께 고치세요",
                req_id)
        else:
            registries[prefix][item_id] = req_id

    for item in schema.normalize_id_items(
            seed.get("success_metrics"), "MET", "REQ-000"):
        register("MET", item, None)
    per_req = {}
    for req_id in sorted(req_by_id):
        req = req_by_id[req_id]
        acs = schema.normalize_acceptance(req.get("acceptance"), req_id)
        groups = {
            "POL": schema.normalize_id_items(
                req.get("policy_rules") or req.get("policy"),
                "POL", req_id),
            "MET": schema.normalize_id_items(
                req.get("success_metrics") or req.get("success_metric")
                or req.get("kpi"), "MET", req_id),
            "EXC": schema.normalize_id_items(
                req.get("exceptions") or req.get("exception")
                or req.get("error_conditions"), "EXC", req_id),
        }
        per_req[req_id] = (acs, groups)
        for ac in acs:
            register("AC", ac, req_id)
        for item in schema.normalize_success_criteria(req):
            register("SC", item, req_id)
        for prefix, items in groups.items():
            for item in items:
                register(prefix, item, req_id)

    linkable = set(registries["POL"]) | set(registries["MET"]) \
        | set(registries["EXC"]) | set(registries["SC"])
    for req_id in sorted(req_by_id):
        req = req_by_id[req_id]
        acs, groups = per_req[req_id]
        if any(ac.get("legacy") for ac in acs):
            _finding(
                findings, "P2", "acceptance-legacy-format",
                f"{req_id} 수용 기준이 구형 문자열 형식입니다 "
                "(읽을 때 구조화 AC로 정규화해 호환은 유지됩니다)",
                "마이그레이션: acceptance를 [{id: AC-001, format: "
                "scenario|checklist, scenario_type, given/when/then 또는 "
                "checklist, verifies, verification}] 목록으로 바꾸고 "
                "정책·지표·예외에도 POL-/MET-/EXC- ID를 부여하세요",
                req_id)
        test_ids = schema.declared_test_ids(req)
        has_link_targets = any(groups[p] for p in ("POL", "MET", "EXC"))
        for ac in acs:
            label = ac.get("id") or "AC-?"
            if not ac.get("legacy"):
                if ac.get("format") not in ("scenario", "checklist"):
                    _finding(
                        findings, "P1", "acceptance-format",
                        f"{req_id} {label} format이 올바르지 않습니다: "
                        f"{ac.get('format')!r}",
                        "format은 scenario 또는 checklist로 적으세요",
                        req_id)
                elif ac["format"] == "scenario":
                    missing = [k for k in ("given", "when", "then")
                               if not ac.get(k)]
                    if missing or ac.get("scenario_type") is None:
                        _finding(
                            findings, "P1", "acceptance-format",
                            f"{req_id} {label} 시나리오에 "
                            f"{', '.join(missing + ([] if ac.get('scenario_type') else ['scenario_type']))}가 없습니다",
                            "Given-When-Then과 scenario_type(normal|"
                            "exception|permission|boundary|state|"
                            "alternative)를 모두 적으세요", req_id)
                elif not ac.get("checklist"):
                    _finding(
                        findings, "P1", "acceptance-format",
                        f"{req_id} {label} 체크리스트가 비어 있습니다",
                        "checklist에 판정 항목을 적으세요", req_id)
                if ac.get("scenario_type_raw") is not None and \
                        ac.get("scenario_type") is None:
                    _finding(
                        findings, "P1", "acceptance-format",
                        f"{req_id} {label} scenario_type이 올바르지 "
                        f"않습니다: {ac['scenario_type_raw']!r}",
                        "normal|exception|permission|boundary|state|"
                        "alternative 중 하나로 적으세요", req_id)
            dangling = [v for v in ac.get("verifies") or []
                        if v not in linkable]
            if dangling:
                _finding(
                    findings, "P1", "acceptance-verifies-dangling",
                    f"{req_id} {label} verifies가 존재하지 않는 "
                    f"정책·지표·예외 ID를 참조합니다: {', '.join(dangling)}",
                    "실제 POL-/MET-/EXC-/SC- ID로 고치거나 해당 항목을 "
                    "먼저 등록하세요", req_id)
            dangling_test = [v for v in ac.get("verification") or []
                             if v not in test_ids]
            if dangling_test:
                _finding(
                    findings, "P1", "acceptance-verification-dangling",
                    f"{req_id} {label} verification이 선언되지 않은 "
                    f"테스트를 참조합니다: {', '.join(dangling_test)}",
                    "tests에 {id: TEST-001, path: ...}로 테스트를 "
                    "선언하고 그 ID를 참조하세요", req_id)
            if not ac.get("legacy") and has_link_targets \
                    and not ac.get("verifies"):
                _finding(
                    findings, "P2", "acceptance-verifies-missing",
                    f"{req_id} {label}에 verifies 연결이 없습니다",
                    "이 수용 기준이 검증하는 정책·지표·예외 ID"
                    "(POL-/MET-/EXC-)를 verifies에 적으세요", req_id)

        # 판정 기록이 있으면 종류와 무관하게 근거·해당 없음 이유의
        # 실질을 검사한다 (kind를 빼거나 기획으로 바꿔 채우기 문구를
        # 숨기는 우회 방지). 판정 누락·범주 커버리지는 SRS만 본다.
        decision = schema.bdd_decision(req)
        req_simple = simple_path or str(
            req.get("planning_path") or "").strip().lower() in (
                "simple", "간이", "light")
        signals = schema.bdd_signals(req)
        if decision is None:
            if kind_by_id.get(req_id) == "development" \
                    and signals and not req_simple:
                _finding(
                    findings, "P1", "bdd-decision-missing",
                    f"{req_id} BDD 신호({', '.join(signals[:3])})가 있는데 "
                    "BDD 판정(bdd)이 없습니다",
                    "bdd: {decision: required|recommended|"
                    "not_applicable, rationale: 한 줄 근거}를 기록하세요. "
                    "신호 없는 REQ는 무기록이 기본값이고, 간이 기획 "
                    "경로(interview.planning_path: simple)도 기본값 "
                    "처리합니다", req_id)
            continue
        if decision["decision"] not in schema.BDD_DECISIONS:
            _finding(
                findings, "P1", "bdd-decision-invalid",
                f"{req_id} bdd.decision 값이 올바르지 않습니다: "
                f"{decision['decision']!r}",
                "required|recommended|not_applicable 중 하나로 "
                "적으세요", req_id)
            continue
        if not decision["rationale"]:
            _finding(
                findings, "P1", "bdd-rationale-missing",
                f"{req_id} BDD 판정({decision['decision']}) 근거"
                "(bdd.rationale)가 없습니다",
                "틀리면 비싼 지점이 어디인지 한 줄 근거로 적으세요. "
                "근거 없는 판정은 Grill Me 반박 대상입니다", req_id)
        else:
            weak = _weak_text_severity(decision["rationale"])
            if weak:
                _finding(
                    findings, weak, "bdd-rationale-weak",
                    f"{req_id} BDD 판정({decision['decision']}) 근거가 "
                    f"채우기 문구이거나 너무 짧습니다: "
                    f"{decision['rationale']!r}",
                    "틀리면 비싼 지점이 어디인지 실질 근거로 적으세요. "
                    "반복·순서 나열·'해당 없음' 반복은 근거로 세지 "
                    "않습니다", req_id)
        # 해당 없음 이유가 채우기 문구면 범주를 덮은 것으로 세지 않는다.
        na = {}
        for category, reason in decision["not_applicable"].items():
            weak = _weak_text_severity(reason)
            if weak:
                _finding(
                    findings, weak, "bdd-not-applicable-reason-weak",
                    f"{req_id} BDD {category} 범주 해당 없음 이유가 "
                    f"채우기 문구이거나 너무 짧습니다: {reason!r}",
                    "그 범주가 왜 해당 없는지 실질 이유를 적으세요 "
                    "(예: '상태 전이가 없는 읽기 전용이다')", req_id)
            if reason and weak != "P1":
                na[category] = reason
        if kind_by_id.get(req_id) != "development" \
                or decision["decision"] != "required":
            continue
        covered = {ac["scenario_type"] for ac in acs
                   if ac.get("format") == "scenario"
                   and ac.get("scenario_type")}
        missing = [c for c in schema.REQUIRED_CATEGORIES
                   if c not in covered and not na.get(c)]
        if missing:
            labels = ", ".join(
                f"{schema.SCENARIO_TYPE_LABELS[c]}({c})" for c in missing)
            _finding(
                findings, "P1", "bdd-category-missing",
                f"{req_id} BDD required인데 시나리오 범주가 비어 "
                f"있습니다: {labels}",
                "범주마다 Given-When-Then 시나리오를 추가하거나, "
                "bdd.not_applicable_categories에 {category, reason}으로 "
                "해당 없음과 이유를 기록하세요", req_id)
        if "alternative" not in covered and not na.get("alternative"):
            _finding(
                findings, "P2", "bdd-alternative-missing",
                f"{req_id} BDD required인데 대안(alternative) 범주 "
                "검토 기록이 없습니다",
                "대안 흐름 시나리오를 추가하거나 해당 없음+이유를 "
                "기록하세요 (권고 수준)", req_id)
        for ac in acs:
            if not ac.get("legacy") and not ac.get("verification"):
                _finding(
                    findings, "P1", "acceptance-verification-missing",
                    f"{req_id} {ac.get('id') or 'AC-?'} BDD required "
                    "수용 기준에 verification(테스트 ID) 연결이 없습니다",
                    "실행 테스트를 tests에 {id: TEST-001, path: ...}로 "
                    "선언하고 verification에 연결하세요. 연결 없는 "
                    "required는 문서 형식 요구로 전락합니다", req_id)
    return findings


def _srs_success_findings(seed, req_by_id, kind_by_id):
    """SRS마다 성공 목표·기준 검사.

    covers로 RFP에 연결된 SRS와 SRS- 번호 SRS는 누락·측정 불가·
    검증 방법 없음이 P1이다. 연결 없는 구형 REQ- seed만 P2 안내다.
    제안(origin: proposed) 기준은 todo면 P2, 구현 중
    (in-progress/in-review/done)이면 P1로 막는다.
    """
    findings = []
    # RFP 성공 지표의 제안 표기도 확정 아님을 알린다.
    for req_id in sorted(req_by_id):
        if kind_by_id.get(req_id) != "planning":
            continue
        req = req_by_id[req_id]
        items = schema.normalize_id_items(
            req.get("success_metrics") or req.get("success_metric")
            or req.get("kpi"), "MET", req_id)
        proposed = [i["id"] for i in items if i.get("proposed")]
        if proposed:
            _finding(
                findings, "P2", "planning-success-metrics-proposed",
                f"{req_id} RFP 성공 지표가 제안 상태입니다: "
                f"{', '.join(proposed)}",
                "사용자 확인을 받아 origin: user로 바꾸거나, 제안인 "
                "채로는 확정 기준으로 쓰지 마세요", req_id)
    for req_id in sorted(req_by_id):
        if kind_by_id.get(req_id) != "development":
            continue
        req = req_by_id[req_id]
        refs, _invalid = _source_requirement_refs(req, set(req_by_id))
        connected = bool(refs)
        sev = "P1" if connected or req_id.startswith("SRS-") else "P2"
        goal = schema.success_goal_of(req)
        if not goal:
            _finding(
                findings, sev, "srs-success-goal-missing",
                f"{req_id} SRS에 성공 목표(success_goal)가 없습니다",
                "이 SRS가 무엇을 달성하면 성공인지 한 문장으로 "
                "success_goal에 기록하세요. 없으면 인터뷰에서 묻거나 "
                "제안해 제안임을 표기하세요", req_id)
        elif _weak_text_severity(goal):
            weak = _weak_text_severity(goal)
            _finding(
                findings, sev if weak == "P1" else "P2",
                "srs-success-goal-weak",
                f"{req_id} SRS 성공 목표가 채우기 문구이거나 너무 "
                f"짧습니다: {goal!r}",
                "누구의 어떤 문제를 줄이는지 한 문장으로 확정하세요",
                req_id)
        criteria = schema.normalize_success_criteria(req)
        if not criteria:
            _finding(
                findings, sev, "srs-success-criteria-missing",
                f"{req_id} SRS에 성공 기준(success_criteria)이 없습니다",
                "측정 가능한 기준을 success_criteria에 "
                "[{id: SC-001, text, verification: [TEST-001 또는 "
                "측정 방법], origin: user|proposed}]로 기록하세요. "
                "없으면 묻거나 제안하고 제안은 origin: proposed로 "
                "표기하세요", req_id)
            continue
        test_ids = schema.declared_test_ids(req)
        proposed = []
        for item in criteria:
            label = item.get("id") or "SC-?"
            if item.get("proposed"):
                proposed.append(label)
            if item.get("origin") and item["origin"] not in (
                    "user", "proposed", "proposal", "제안", "confirmed"):
                _finding(
                    findings, "P2", "srs-success-criteria-origin-invalid",
                    f"{req_id} {label} origin이 올바르지 않습니다: "
                    f"{item['origin']!r}",
                    "origin은 user(사용자 확정) 또는 proposed(제안)로 "
                    "적으세요", req_id)
            text = item.get("text") or ""
            verification = item.get("verification") or []
            if not text or _is_filler_text(text):
                _finding(
                    findings, sev, "srs-success-criteria-unmeasurable",
                    f"{req_id} {label} 성공 기준 문장이 비었거나 "
                    f"채우기 문구입니다: {text!r}",
                    "숫자·비율·기한·판정 조건으로 측정 가능한 문장으로 "
                    "바꾸세요", req_id)
            elif not MEASURABLE_RE.search(text) and not any(
                    v.startswith("TEST-") for v in verification):
                # 자유 텍스트 verification("대충 확인")으로는 측정
                # 불가 문장을 우회할 수 없다. 숫자·판정 조건이 없는
                # 이진 기준은 TEST- 연결로만 인정한다.
                _finding(
                    findings, sev, "srs-success-criteria-unmeasurable",
                    f"{req_id} {label} 성공 기준에 측정 기준이 "
                    f"없습니다: {text}",
                    "숫자·비율·기한·판정 조건을 문장에 넣으세요. "
                    "이진 기준이면 verification에 TEST- ID를 연결하세요",
                    req_id)
            if not verification:
                _finding(
                    findings, sev,
                    "srs-success-criteria-verification-missing",
                    f"{req_id} {label} 성공 기준에 검증 방법"
                    "(verification)이 없습니다",
                    "verification에 TEST- ID 또는 측정 방법(예: 로그 "
                    "집계)을 적으세요", req_id)
            dangling = [v for v in verification
                        if v.startswith("TEST-") and v not in test_ids]
            if dangling:
                _finding(
                    findings, "P1",
                    "srs-success-criteria-verification-dangling",
                    f"{req_id} {label} verification이 선언되지 않은 "
                    f"테스트를 참조합니다: {', '.join(dangling)}",
                    "tests에 선언된 TEST- ID로 고치거나 테스트를 먼저 "
                    "선언하세요", req_id)
        if proposed:
            implementing = str(req.get("status") or "").strip().lower() \
                in ("in-progress", "in-review", "done")
            _finding(
                findings, "P1" if implementing else "P2",
                "srs-success-criteria-proposed",
                f"{req_id} SRS 성공 기준이 제안 상태입니다: "
                f"{', '.join(proposed)}"
                + (" (구현 중이라 확정 전에는 진행할 수 없습니다)"
                   if implementing else ""),
                "사용자 확인을 받아 origin: user로 바꾸세요. 제안인 "
                "채로는 확정 기준으로 쓰지 않고, 구현 시작 전에 "
                "확정해야 합니다", req_id)
    return findings


def _interface_findings(seed, req_by_id, kind_by_id):
    """인터페이스 계약(interfaces) 검사. 계약이 없으면 침묵한다.

    계약 형식·ID 중복·SRS 참조 끊김·AC interfaces 끊김은 P1,
    계약을 검증하는 BDD 시나리오가 없으면 P2다. BDD 시나리오는
    계약을 검증할 뿐 계약 정의 자체가 아니다.
    """
    findings = []
    interfaces = schema.normalize_interfaces(seed)
    # modules 형식 검사 (계약 유무와 무관, 필드가 있을 때만)
    for req_id in sorted(req_by_id):
        req = req_by_id[req_id]
        for field in ("modules", "module"):
            raw = req.get(field)
            if raw is None:
                continue
            values = [raw] if isinstance(raw, str) else raw
            if not isinstance(values, list) or not values or any(
                    not isinstance(v, str) or not v.strip()
                    for v in values):
                _finding(
                    findings, "P1", "modules-format",
                    f"{req_id} {field} 형식이 올바르지 않습니다: {raw!r}",
                    "modules는 담당 모듈 이름 문자열 목록으로 적으세요 "
                    "(예: modules: [order])", req_id)
    if not interfaces:
        # AC가 없는 계약을 가리키면 계약 목록이 없어도 끊긴 참조다.
        for req_id in sorted(req_by_id):
            for ac in schema.normalize_acceptance(
                    req_by_id[req_id].get("acceptance"), req_id):
                if ac.get("interfaces"):
                    _finding(
                        findings, "P1", "acceptance-interface-dangling",
                        f"{req_id} {ac.get('id') or 'AC-?'} interfaces가 "
                        f"존재하지 않는 계약을 참조합니다: "
                        f"{', '.join(ac['interfaces'])}",
                        "최상위 interfaces에 계약을 먼저 등록하거나 "
                        "실제 IF- ID로 고치세요", req_id)
        return findings
    seen = {}
    known = set()
    for item in interfaces:
        if_id = item.get("id")
        if not schema.valid_id("IF", if_id):
            _finding(
                findings, "P1", "interface-format",
                f"인터페이스 계약 ID가 없거나 형식이 올바르지 않습니다: "
                f"{if_id!r}",
                "IF-001처럼 IF- 접두 ID를 부여하세요")
            continue
        if if_id in seen:
            _finding(
                findings, "P1", "interface-id-duplicate",
                f"인터페이스 계약 ID 중복: {if_id}",
                "한쪽에 새 IF- ID를 부여하고 AC interfaces 연결을 "
                "함께 고치세요")
        seen[if_id] = item
        known.add(if_id)
        problems = []
        if not item["title"]:
            problems.append("title")
        if not item["provider_module"]:
            problems.append("provider_module(제공 모듈)")
        if not item["consumer_modules"]:
            problems.append("consumer_modules(사용 모듈)")
        if item["provider_module"] and item["provider_module"] in \
                item["consumer_modules"]:
            problems.append("제공 모듈과 사용 모듈이 같음")
        if not item["operations"]:
            problems.append("operations(연산·이벤트)")
        for op in item["operations"]:
            if not op["name"]:
                problems.append("연산·이벤트 name")
            if op["kind"] not in schema.INTERFACE_KINDS:
                problems.append(f"{op['name'] or '?'} kind"
                                "(operation|event)")
            for field, label in (("request", "요청"),
                                 ("response", "응답")):
                if not op[field]:
                    problems.append(f"{op['name'] or '?'} {label}"
                                    f"({field})")
            if not op["errors"]:
                problems.append(f"{op['name'] or '?'} 오류(errors)")
        if schema.code_path_problems(item.get("code_paths_raw")):
            problems.append("code_paths 형식")
        if problems:
            _finding(
                findings, "P1", "interface-format",
                f"{if_id} 인터페이스 계약이 불완전합니다: "
                f"{', '.join(problems)}",
                "제공 모듈→계약→사용 모듈과 연산·이벤트별 "
                "요청·응답·오류를 모두 적으세요. BDD 시나리오는 "
                "이 계약을 검증할 뿐 계약 정의를 대신하지 않습니다")
        for field in ("provider_srs", "consumer_srs"):
            dangling = [r for r in item[field]
                        if r not in req_by_id
                        or kind_by_id.get(r) != "development"]
            if dangling:
                _finding(
                    findings, "P1", "interface-srs-dangling",
                    f"{if_id} {field}가 존재하지 않는 SRS 서브 태스크를 "
                    f"참조합니다: {', '.join(dangling)}",
                    "실제 SRS ID로 고치세요")
    linked = set()
    for req_id in sorted(req_by_id):
        for ac in schema.normalize_acceptance(
                req_by_id[req_id].get("acceptance"), req_id):
            refs = ac.get("interfaces") or []
            dangling = [r for r in refs if r not in known]
            if dangling:
                _finding(
                    findings, "P1", "acceptance-interface-dangling",
                    f"{req_id} {ac.get('id') or 'AC-?'} interfaces가 "
                    f"존재하지 않는 계약을 참조합니다: "
                    f"{', '.join(dangling)}",
                    "최상위 interfaces에 계약을 먼저 등록하거나 "
                    "실제 IF- ID로 고치세요", req_id)
            if refs and ac.get("format") != "scenario":
                _finding(
                    findings, "P1", "acceptance-interface-format",
                    f"{req_id} {ac.get('id') or 'AC-?'} 계약 검증은 "
                    "BDD 시나리오(format: scenario)여야 합니다",
                    "Given-When-Then 시나리오로 계약 흐름을 검증하세요",
                    req_id)
            if ac.get("format") == "scenario":
                linked.update(r for r in refs if r in known)
    for if_id in sorted(known - linked):
        _finding(
            findings, "P2", "interface-bdd-missing",
            f"{if_id} 인터페이스 계약을 검증하는 BDD 시나리오가 없습니다",
            "SRS 수용 기준에 format: scenario 시나리오를 추가하고 "
            f"interfaces: [{if_id}]로 연결하세요")
    return findings



DATABASE_SIGNALS = ("데이터베이스", "테이블", "db ", "database",
                    "스키마", "마이그레이션", "보관 기간", "보존 기간",
                    "저장한다")


def database_findings(seed, req_by_id, kind_by_id, snapshot_seed=None,
                      project_dir=None):
    """데이터베이스 설계(database) 검사.

    데이터 없는 프로젝트는 decision: not_applicable+사유로 생략한다.
    테이블이 있으면 형식·ID/이름/컬럼 중복·FK/인덱스/SRS 끊긴 참조·
    마이그레이션·코드 경로 누락은 P1이다. 스냅샷 대비 스키마가
    바뀌었는데 새 마이그레이션이 없으면 P1이다. 데이터 신호만 있고
    설계 기록이 없으면 P2 안내다 (구형 seed 차단 방지).
    """
    findings = []
    db = schema.normalize_database(seed)
    tables = db["tables"]
    # SRS 역연결 끊김은 database 유무와 무관하게 검사한다.
    known_ids = {t["id"] for t in tables if t.get("id")}
    for req_id in sorted(req_by_id):
        for ref in schema.database_tables_of(req_by_id[req_id]):
            if ref not in known_ids:
                _finding(
                    findings, "P1", "database-table-dangling",
                    f"{req_id} database_tables가 존재하지 않는 "
                    f"테이블을 참조합니다: {ref}",
                    "최상위 database.tables에 DB- ID로 먼저 등록하거나 "
                    "실제 DB- ID로 고치세요", req_id)
    if not db["present"]:
        corpus = _corpus(seed).lower()
        if any(sig in corpus for sig in DATABASE_SIGNALS):
            _finding(
                findings, "P2", "database-design-missing",
                "데이터 신호가 있는데 데이터베이스 설계(database) "
                "기록이 없습니다",
                "테이블·컬럼·키·인덱스·마이그레이션·보관 기간을 "
                "database.tables(DB-)로 기록하고 SRS와 연결하세요. "
                "데이터를 저장하지 않으면 decision: not_applicable과 "
                "사유를 남기세요")
        return findings
    if db.get("raw") is not None or (
            db["decision_raw"] is not None and db["decision"] is None):
        _finding(
            findings, "P1", "database-decision-format",
            f"database.decision 형식이 올바르지 않습니다: "
            f"{db['decision_raw']!r}",
            "decision은 required 또는 not_applicable로 적으세요")
        return findings
    if db["decision"] is None and not tables:
        _finding(
            findings, "P1", "database-decision-format",
            "database 기록이 있는데 decision이 없습니다",
            "decision을 required(테이블 등록) 또는 "
            "not_applicable+사유로 적으세요")
        return findings
    if db["decision"] == "not_applicable":
        if not db["reason"]:
            _finding(
                findings, "P1", "database-decision-format",
                "database.decision이 not_applicable인데 사유(reason)가 "
                "없습니다",
                "데이터를 저장하지 않는 이유를 한 줄로 남기세요")
        if tables:
            _finding(
                findings, "P1", "database-decision-format",
                "database.decision이 not_applicable인데 tables가 "
                "있습니다",
                "테이블이 있으면 decision: required로 바꾸세요")
        return findings
    if db["decision"] == "required" and not tables:
        _finding(
            findings, "P1", "database-design-missing",
            "database.decision이 required인데 tables가 없습니다",
            "테이블을 DB- ID로 등록하거나, 저장하지 않으면 "
            "not_applicable과 사유로 바꾸세요")
        return findings
    seen_ids, seen_names, seen_migrations = {}, {}, {}
    by_name = {}
    for table in tables:
        if table.get("name"):
            by_name.setdefault(table["name"].lower(), table)
        if table.get("id"):
            by_name.setdefault(table["id"].lower(), table)
    for table in tables:
        db_id = table.get("id")
        if not schema.valid_id("DB", db_id):
            _finding(
                findings, "P1", "database-format",
                f"테이블 ID가 없거나 형식이 올바르지 않습니다: "
                f"{db_id!r}",
                "DB-001처럼 DB- 접두 ID를 부여하세요")
            continue
        if db_id in seen_ids:
            _finding(
                findings, "P1", "database-table-duplicate",
                f"테이블 ID 중복: {db_id}",
                "한쪽에 새 DB- ID를 부여하고 SRS database_tables "
                "연결을 함께 고치세요")
        seen_ids[db_id] = table
        name_key = (table["name"] or "").lower()
        if name_key and name_key in seen_names:
            _finding(
                findings, "P1", "database-table-duplicate",
                f"테이블 이름 중복: {table['name']}",
                "같은 테이블을 두 번 등록하지 마세요")
        if name_key:
            seen_names[name_key] = table
        problems = []
        if not table["name"]:
            problems.append("name(테이블 이름)")
        if not (table["purpose"] or table["title"]):
            problems.append("purpose(용도)")
        if not table["owner_module"]:
            problems.append("owner_module(소유 모듈)")
        if not table["columns"]:
            problems.append("columns(컬럼)")
        if not table["primary_key"]:
            problems.append("primary_key(기본 키)")
        if not table["retention"]:
            problems.append("retention(보관 기간)")
        if schema.code_path_problems(table.get("code_paths_raw")):
            problems.append("code_paths 형식")
        col_names = [c["name"] for c in table["columns"] if c["name"]]
        for col in table["columns"]:
            if not col["name"] or not col["type"]:
                problems.append(
                    f"컬럼 {col['name'] or '?'} name/type")
        for pk in table["primary_key"]:
            if pk not in col_names:
                problems.append(f"primary_key {pk} 컬럼 없음")
        if problems:
            _finding(
                findings, "P1", "database-format",
                f"{db_id} {table['name'] or ''} 테이블 설계가 "
                f"불완전합니다: {', '.join(problems)}",
                "테이블 이름·용도·소유 모듈·컬럼(name/type)·기본 키·"
                "보관 기간을 모두 적으세요")
        dup_cols = [n for n, cnt in Counter(col_names).items()
                    if cnt > 1]
        if dup_cols:
            _finding(
                findings, "P1", "database-column-duplicate",
                f"{db_id} 컬럼 이름 중복: {', '.join(dup_cols)}",
                "컬럼을 한 번만 정의하세요")
        for col in table["columns"]:
            ref = col.get("references") or ""
            if not ref:
                continue
            target_table, _, target_col = ref.partition(".")
            target = by_name.get(target_table.strip().lower())
            if target is None or not target_col.strip() or \
                    target_col.strip() not in [
                        c["name"] for c in target["columns"]]:
                _finding(
                    findings, "P1", "database-reference-dangling",
                    f"{db_id}.{col['name']} references가 존재하지 "
                    f"않는 대상을 가리킵니다: {ref}",
                    "참조 테이블을 database.tables에 등록하고 "
                    "테이블.컬럼 형식으로 적으세요")
        for index in table["indexes"]:
            dangling = [c for c in index["columns"]
                        if c not in col_names]
            if not index["name"] or not index["columns"] or dangling:
                _finding(
                    findings, "P1", "database-index-dangling",
                    f"{db_id} 인덱스 {index['name'] or '?'}가 "
                    f"존재하지 않는 컬럼을 가리킵니다: "
                    f"{', '.join(dangling) or '(컬럼 없음)'}",
                    "인덱스 이름과 실제 컬럼 목록을 적으세요")
        dangling_srs = [r for r in table["srs"]
                        if r not in req_by_id
                        or kind_by_id.get(r) != "development"]
        if dangling_srs:
            _finding(
                findings, "P1", "database-srs-dangling",
                f"{db_id} srs가 존재하지 않는 SRS 서브 태스크를 "
                f"참조합니다: {', '.join(dangling_srs)}",
                "실제 SRS ID로 고치세요")
        linked_srs = set(table["srs"]) | {
            rid for rid, req in req_by_id.items()
            if db_id in schema.database_tables_of(req)}
        if not linked_srs:
            _finding(
                findings, "P1", "database-srs-missing",
                f"{db_id} {table['name']} 테이블에 연결된 SRS가 "
                "없습니다",
                "테이블 srs 또는 SRS database_tables로 연결하세요")
        if not table["migrations"]:
            _finding(
                findings, "P1", "database-migration-missing",
                f"{db_id} {table['name']} 테이블에 마이그레이션이 "
                "없습니다",
                "migrations에 MIG- ID·파일 경로·설명·롤백 방법을 "
                "적으세요. 스키마 변경은 마이그레이션 없이 하지 "
                "않습니다")
        for mig in table["migrations"]:
            mig_problems = []
            if not schema.valid_id("MIG", mig.get("id")):
                mig_problems.append("MIG- ID")
            if not mig["path"] or mig["path"].startswith("/") or \
                    ".." in mig["path"].split("/"):
                mig_problems.append("path(프로젝트 상대 경로)")
            if not mig["description"]:
                mig_problems.append("description")
            if not mig["rollback"]:
                mig_problems.append("rollback(되돌리는 방법)")
            if mig_problems:
                _finding(
                    findings, "P1", "database-migration-format",
                    f"{db_id} 마이그레이션 {mig.get('id') or '?'}가 "
                    f"불완전합니다: {', '.join(mig_problems)}",
                    "MIG-001처럼 ID를 부여하고 파일 경로·설명·롤백을 "
                    "적으세요")
            mig_id = mig.get("id")
            if mig_id and mig_id in seen_migrations:
                _finding(
                    findings, "P1", "database-migration-duplicate",
                    f"마이그레이션 ID 중복: {mig_id}",
                    "마이그레이션마다 새 MIG- ID를 부여하세요")
            if mig_id:
                seen_migrations[mig_id] = mig
        code_paths = list(table["code_paths"]) + [
            m["path"] for m in table["migrations"] if m["path"]]
        if not table["code_paths"]:
            _finding(
                findings, "P1", "database-code-paths-missing",
                f"{db_id} {table['name']} 테이블의 code_paths가 "
                "없습니다",
                "모델·마이그레이션 파일 경로를 code_paths에 적어 "
                "코드 변경 영향 추적과 연결하세요")
        if project_dir:
            for path in code_paths:
                if path.endswith("/"):
                    exists = os.path.isdir(
                        os.path.join(project_dir, path))
                else:
                    exists = os.path.exists(
                        os.path.join(project_dir, path))
                if not exists:
                    _finding(
                        findings, "P2", "database-code-path-missing",
                        f"{db_id} 코드 경로가 프로젝트에 없습니다: "
                        f"{path}",
                        "아직 만들지 않은 파일이면 구현 SRS에서 "
                        "만들고, 경로가 바뀌었으면 스펙을 고치세요")
    # 스냅샷 대비 스키마 변경: 새 마이그레이션 없이 바뀌면 P1.
    if snapshot_seed is not None:
        old_tables = {t["id"]: t for t in
                      schema.normalize_database(
                          snapshot_seed)["tables"] if t.get("id")}
        for table in tables:
            old = old_tables.get(table.get("id") or "")
            if old is None:
                continue
            if schema.table_schema_fingerprint(table) == \
                    schema.table_schema_fingerprint(old):
                continue
            old_migs = {m["id"] for m in old["migrations"]
                        if m.get("id")} | {
                            m["path"] for m in old["migrations"]
                            if m.get("path")}
            new_migs = [m for m in table["migrations"]
                        if m.get("id") not in old_migs
                        and m.get("path") not in old_migs]
            if not new_migs:
                _finding(
                    findings, "P1",
                    "database-schema-change-without-migration",
                    f"{table['id']} {table['name']} 스키마가 "
                    "스냅샷 대비 바뀌었는데 새 마이그레이션이 "
                    "없습니다",
                    "변경 마이그레이션을 migrations에 새 MIG- ID와 "
                    "파일 경로·롤백으로 추가하세요")
    return findings


HIGH_RISK_LEVELS = {"high", "regulated", "sensitive-data"}


def _project_risk(seed, harness_seed=None):
    """project.risk (harness-seed 우선, spec-seed project 맵 폴백)."""
    for source in (harness_seed, seed):
        if isinstance(source, dict):
            project = source.get("project")
            if isinstance(project, dict) and project.get("risk"):
                return str(project["risk"]).strip().lower()
    return None


def _done_evidence_missing(req, records=None, fingerprint=None):
    """done인데 구조화된 완료 증거가 없는지 (하위호환 래퍼)."""
    if str(req.get("status") or "").strip().lower() != "done":
        return False
    return schema.done_evidence_state(req, records, fingerprint) != "ok"


def _path_exists_inside(project_dir, rel_path):
    """프로젝트 안 상대 경로 실재 여부. 탈출·절대 경로는 False."""
    text = str(rel_path).strip().replace("\\", "/")
    while text.startswith("./"):
        text = text[2:]
    if not text or text.startswith("/") or ".." in text.split("/") or \
            re.match(r"^[A-Za-z]:", text):
        return False
    root = os.path.realpath(project_dir)
    dest = os.path.realpath(os.path.join(root, text.rstrip("/")))
    if dest != root and not dest.startswith(root + os.sep):
        return False
    return os.path.exists(dest)


def _path_existence_findings(req_by_id, project_dir):
    """AC verification이 가리키는 tests[].path와 code_paths 실재 (P2).

    선언만 있고 파일이 없으면 검증 탭·영향 목록이 거짓 안심을 준다.
    차단이 아닌 경고라 아직 만들지 않은 테스트를 먼저 선언하는
    흐름(TDD)은 막지 않는다.
    """
    findings = []
    for req_id in sorted(req_by_id):
        req = req_by_id[req_id]
        referenced = set()
        for ac in schema.normalize_acceptance(
                req.get("acceptance"), req_id):
            referenced.update(ac.get("verification") or [])
        for field in ("tests", "test_cases"):
            value = req.get(field)
            if isinstance(value, (str, dict)):
                value = [value]
            if not isinstance(value, (list, tuple)):
                continue
            for item in value:
                if isinstance(item, dict):
                    test_id = str(item.get("id") or "").strip()
                    path = str(item.get("path") or "").strip()
                    if not path or (test_id not in referenced
                                    and path not in referenced):
                        continue
                elif str(item).strip() in referenced:
                    test_id, path = "", str(item).strip()
                else:
                    continue
                if not _path_exists_inside(project_dir, path):
                    label = f"{test_id} " if test_id else ""
                    _finding(
                        findings, "P2", "test-path-missing",
                        f"{req_id} AC verification이 가리키는 테스트 "
                        f"{label}경로가 프로젝트에 없습니다: {path}",
                        "테스트 파일을 만들거나 tests[].path를 실제 "
                        "경로로 고치세요. 선언만으로는 연결된 것이 "
                        "아닙니다 (경고라 차단은 아닙니다)", req_id)
        for path in schema.normalize_code_paths(req.get("code_paths")):
            if not _path_exists_inside(project_dir, path):
                _finding(
                    findings, "P2", "code-path-missing",
                    f"{req_id} code_paths 경로가 프로젝트에 없습니다: "
                    f"{path}",
                    "실제 파일·디렉터리 경로로 고치거나, 아직 만들지 "
                    "않은 경로면 구현 후 다시 확인하세요 (경고라 "
                    "차단은 아닙니다)", req_id)
    return findings


UX_TOPIC_KEYWORDS = {
    "화면 흐름": ("화면 흐름", "사용자 흐름", "흐름", "여정", "이동",
                 "navigation", "flow", "journey"),
    "기기 대응": ("기기", "반응형", "모바일", "데스크톱", "화면 크기",
                 "viewport", "responsive", "device"),
    "접근성": ("접근성", "키보드", "스크린리더", "명도 대비",
              "accessibility", "a11y"),
}
UX_STATE_KEYWORDS = {
    "빈 화면": ("빈 화면", "빈 상태", "empty"),
    "오류": ("오류", "에러", "error"),
    "로딩": ("로딩", "loading"),
    "권한 없음": ("권한 없음", "권한없음", "permission"),
}


def _ux_coverage_missing(item, req_by_id, depth):
    """UX 답변 내용이 실제로 있는지 검사해 빠진 주제 목록 반환.

    design 기록 ux_answers({flow, states, device, accessibility})와
    연결 요구사항 본문을 합쳐 본다. 상태 화면은 빈 화면·오류·로딩·
    권한 없음 중 최소 2종이 언급돼야 한다. 상세 UX는 접근성까지.
    """
    answers = item.get("ux_answers") or {}
    corpus = " ".join(answers.values())
    for req_id in item.get("requirements") or []:
        req = req_by_id.get(req_id)
        if isinstance(req, dict):
            corpus += " " + _corpus(req)
    corpus = corpus.lower()
    missing = []
    for topic in ("화면 흐름", "기기 대응"):
        if not any(kw in corpus for kw in UX_TOPIC_KEYWORDS[topic]):
            missing.append(topic)
    states = [name for name, kws in UX_STATE_KEYWORDS.items()
              if any(kw in corpus for kw in kws)]
    if len(states) < 2:
        missing.append("상태 화면(빈 화면·오류·로딩·권한 없음 중 2종 이상)")
    if depth == "detailed" and not any(
            kw in corpus for kw in UX_TOPIC_KEYWORDS["접근성"]):
        missing.append("접근성")
    return missing

def _perspective_decision_findings(seed, req_by_id, force_audit=False):
    """다관점 기록 검사 (v0.10.0 안에서 반영).

    - 조건부 관점(디자인/감리/데이터/운영) 신호가 있는데
      perspective_reviews 기록이 없으면 P1. 핵심 여섯 관점은 기존
      건너뛰기+이유 기록 방식을 유지하고 기록을 강제하지 않는다.
    - perspective_reviews 최소형 형식·not_applicable 이유·reviewer
      금지·중복·REQ 참조를 P1로 검사한다.
    - decisions 결정 로그 형식·중복을 P1로 검사한다. 로그 자체는
      강제하지 않는다 (충돌·고비용 결정만 남기는 규칙).
    """
    findings = []
    reviews = schema.normalize_perspective_reviews(
        seed.get("perspective_reviews"))
    recorded = set()
    for idx, item in enumerate(reviews):
        if item["perspective"] is None or \
                item["status"] not in schema.REVIEW_STATUSES:
            _finding(
                findings, "P1", "perspective-review-format",
                f"perspective_reviews[{idx}] perspective/status가 "
                f"올바르지 않습니다 (perspective="
                f"{item.get('perspective_raw')!r}, "
                f"status={item['status']!r})",
                "perspective는 기획/개발자/설계자/인프라/품질/보안/"
                "디자인/감리/데이터/운영, status는 "
                "reviewed|not_applicable로 적으세요")
            continue
        label = schema.PERSPECTIVE_LABELS[item["perspective"]]
        if item["extra_keys"]:
            _finding(
                findings, "P1", "perspective-review-format",
                f"perspective_reviews[{idx}] {label} 관점에 허용되지 "
                f"않는 필드가 있습니다: {', '.join(item['extra_keys'])}",
                "최소형 {perspective, status, reason, requirements}만 "
                "허용합니다. reviewer는 금지입니다 — AI 검토 기록이 "
                "실제 승인으로 읽히면 안 되고, 실제 승인은 "
                "approver/approval_evidence가 맡습니다")
        if item["perspective"] in recorded:
            _finding(
                findings, "P1", "perspective-review-duplicate",
                f"{label}({item['perspective']}) 관점 기록이 "
                "중복됩니다",
                "관점마다 기록은 하나로 합치세요")
        recorded.add(item["perspective"])
        if item["perspective"] == "design":
            chosen = schema.normalize_ux_depth(seed)
            form = schema.normalize_product_direction(
                seed.get("product_direction")
                if isinstance(seed, dict) else None)["form"]
            if item.get("depth_raw") is not None and \
                    item.get("depth") not in ("simple", "detailed",
                                              "not_applicable"):
                _finding(
                    findings, "P1", "ux-depth-invalid",
                    f"design 기록 depth가 올바르지 않습니다: "
                    f"{item.get('depth_raw')!r}",
                    "depth는 simple(간단 UX)|detailed(상세 UX)로 적으세요")
            if chosen in ("simple", "detailed") and \
                    item["status"] == "not_applicable":
                _finding(
                    findings, "P1", "ux-depth-mismatch",
                    f"간단/상세 UX 인터뷰({chosen})를 골랐는데 design "
                    "기록이 not_applicable입니다",
                    "고른 깊이로 UX 인터뷰를 진행해 reviewed+depth로 "
                    "기록하거나, 화면 없는 형태로 바뀌었으면 "
                    "interview.ux_depth를 not_applicable로 바꾸고 "
                    "사유를 남기세요")
            elif chosen in ("simple", "detailed") and \
                    item.get("depth") not in (None, chosen):
                _finding(
                    findings, "P1", "ux-depth-mismatch",
                    f"선택한 UX 깊이({chosen})와 design 기록 "
                    f"depth({item.get('depth')})가 다릅니다",
                    "실제로 진행한 깊이로 기록을 맞추세요")
            elif item["status"] == "not_applicable" and \
                    form in schema.SCREEN_FORMS:
                # 화면 있는 형태는 ux_depth 미기록(unset)·
                # not_applicable이어도 design not_applicable로
                # 건너뛸 수 없다 — 간단/상세 선택 시 위 분기가 이미
                # 같은 코드로 보고하므로 여기서는 중복 보고하지 않는다.
                # 화면 없는 형태(api 등)의 not_applicable+사유는 허용.
                _finding(
                    findings, "P1", "ux-depth-mismatch",
                    f"화면 있는 형태({form})인데 design 기록이 "
                    f"not_applicable입니다 (ux_depth={chosen})",
                    "간단 UX(simple, 선권고) 또는 상세 UX(detailed) 중 "
                    "골라 interview.ux_depth에 기록하고, UX 인터뷰를 "
                    "진행해 design을 reviewed+depth로 남기세요. 실제로 "
                    "화면 없는 형태면 product_direction.form을 그 "
                    "형태로 고치고 not_applicable 사유를 남기세요")
            skill_choice = schema.normalize_ux_design_skill(seed)
            record_skill = item.get("skill")
            if item.get("skill_raw") is not None and not (
                    isinstance(record_skill, str) and record_skill
                    and schema.UX_DESIGN_SKILL_NAME_RE.match(
                        record_skill)):
                _finding(
                    findings, "P1", "ux-design-skill-invalid",
                    f"design 기록 skill이 올바르지 않습니다: "
                    f"{item.get('skill_raw')!r}",
                    "skill은 실제로 참고한 설치된 UX 설계 스킬 이름만 "
                    "적으세요 (경로·URL 금지). 스킬이 없어 내장 질문으로 "
                    "폴백했으면 skill을 비우세요 — 폴백은 차단 사유가 "
                    "아닙니다")
            elif record_skill and skill_choice["mode"] != "auto":
                _finding(
                    findings, "P1", "ux-design-skill-mismatch",
                    f"UX 설계 스킬 참고를 고르지 않았는데"
                    f"({skill_choice['mode']}) design 기록에 참고 스킬 "
                    f"{record_skill!r}이 있습니다",
                    "참고했다면 interview.ux_design_skill: auto와 "
                    "ux_design_skill_name에 이름을 기록하고, 내장 "
                    "질문만 썼으면 design 기록 skill을 비우세요")
            elif record_skill and skill_choice["name"] and \
                    record_skill != skill_choice["name"]:
                _finding(
                    findings, "P1", "ux-design-skill-mismatch",
                    f"선택 기록의 UX 설계 스킬"
                    f"({skill_choice['name']})과 design 기록 "
                    f"skill({record_skill})이 다릅니다",
                    "실제로 참고한 스킬 이름으로 두 기록을 맞추세요")
            elif item["status"] == "reviewed" and \
                    skill_choice["name"] and not record_skill:
                _finding(
                    findings, "P2", "ux-design-skill-record-missing",
                    f"UX 설계 스킬 {skill_choice['name']} 참고 기록이 "
                    "design 항목에 없습니다",
                    "design 기록에 skill: "
                    f"{skill_choice['name']}을 남기세요. 실제로는 "
                    "스킬이 없어 폴백했다면 ux_design_skill_name을 "
                    "비우세요")
            if item["status"] == "reviewed" and not item.get("depth"):
                _finding(
                    findings, "P2", "ux-depth-missing",
                    "design reviewed 기록에 UX 깊이(depth)가 없습니다",
                    "간단 UX(simple)인지 상세 UX(detailed)인지 "
                    "depth로 남기세요. 간단이어도 화면 흐름·빈 화면/"
                    "오류/로딩·기기 대응 최소 질문은 거쳤어야 합니다")
            answers_raw = item.get("ux_answers_raw")
            if answers_raw is not None and (
                    not isinstance(answers_raw, dict) or any(
                        k not in ("flow", "states", "device",
                                  "accessibility")
                        or not isinstance(v, str)
                        for k, v in answers_raw.items())):
                _finding(
                    findings, "P1", "ux-answers-format",
                    "design 기록 ux_answers 형식이 올바르지 않습니다: "
                    f"{answers_raw!r}",
                    "ux_answers는 {flow, states, device, "
                    "accessibility} 문자열 항목만 적으세요")
            effective_depth = chosen if chosen in ("simple", "detailed") \
                else item.get("depth")
            if item["status"] == "reviewed" and \
                    effective_depth in ("simple", "detailed"):
                missing = _ux_coverage_missing(
                    item, req_by_id, effective_depth)
                if missing:
                    _finding(
                        findings, "P1", "ux-coverage-missing",
                        "UX 인터뷰를 했다는 기록은 있지만 답변 내용이 "
                        f"스펙에 없습니다: {', '.join(missing)}",
                        "답변을 design 기록 ux_answers({flow, states, "
                        "device"
                        + (", accessibility" if effective_depth ==
                           "detailed" else "")
                        + "})에 적거나, 해당 주제를 담은 파생 요구사항을 "
                        "만들어 design requirements에 연결하세요. "
                        "기록만으로는 게이트를 통과할 수 없습니다")
        if item["status"] == "not_applicable" and (
                not item["reason"]
                or item["reason"].lower() in schema._NONE_ONLY_REASONS):
            _finding(
                findings, "P1", "perspective-review-reason-missing",
                f"{label} 관점이 not_applicable인데 이유(reason)가 "
                "없거나 '해당 없음' 단독입니다",
                "검토하지 않은 것과 해당 없는 것을 구분할 이유를 "
                "적으세요 (예: '기존 디자인 시스템 재사용, 신규 흐름 "
                "없음')")
        elif item["status"] == "not_applicable":
            weak = _weak_text_severity(item["reason"])
            if weak:
                _finding(
                    findings, weak, "perspective-review-reason-weak",
                    f"{label} 관점 not_applicable 이유가 채우기 "
                    f"문구이거나 너무 짧습니다: {item['reason']!r}",
                    "검토하지 않은 것과 해당 없는 것을 구분할 실질 "
                    "이유를 적으세요 (예: 'API 전용 변경이라 신규 화면 "
                    "흐름이 없다'). '해당 없음' 반복은 이유로 세지 "
                    "않습니다")
        dangling = [r for r in item["requirements"]
                    if r not in req_by_id]
        if dangling:
            _finding(
                findings, "P1",
                "perspective-review-requirements-dangling",
                f"{label} 관점 기록 requirements가 존재하지 않는 REQ를 "
                f"참조합니다: {', '.join(dangling)}",
                "이 관점에서 나온 실제 REQ ID로 고치거나 참조를 "
                "제거하세요")
    signal_map = dict(schema.conditional_perspective_signals(seed))
    if force_audit and "audit" not in signal_map:
        # 고위험 프로젝트는 감리 신호 키워드가 없어도 기록을 강제한다
        # (risk 차등 게이트). not_applicable+이유 기록도 인정한다.
        signal_map["audit"] = ["고위험 project.risk"]
    for perspective, keywords in sorted(signal_map.items()):
        if perspective not in recorded:
            label = schema.PERSPECTIVE_LABELS[perspective]
            ux_note = ("화면 있는 형태·화면 신호가 있으면 간단 UX"
                       "(선권고, 화면 흐름·빈 화면/오류/로딩·기기 대응 "
                       "대표 질문 2~3개) 또는 상세 UX(접근성·디자인 "
                       "시스템 재사용·형태별 질문까지) 중 골라 진행하고 "
                       "interview.ux_depth와 design 기록 depth에 "
                       "남기세요. "
                       if perspective == "design" else "")
            _finding(
                findings, "P1", "perspective-review-missing",
                f"{label} 관점 신호({', '.join(keywords[:3])})가 있는데 "
                "perspective_reviews 기록이 없습니다",
                ux_note +
                f"{label} 관점 대표 질문 1~2개를 선권고로 묻고 "
                f"perspective_reviews에 {{perspective: {perspective}, "
                "status: reviewed|not_applicable, reason, "
                "requirements}로 기록하세요. 신호 없는 관점은 묻지 "
                "않고, 핵심 여섯 관점은 기록을 강제하지 않습니다. "
                "단 고위험(project.risk high/regulated/sensitive-data)"
                "이면 감리 기록은 신호와 무관하게 필수입니다")
    seen_decisions = set()
    for idx, item in enumerate(
            schema.normalize_decisions(seed.get("decisions"))):
        if not item.get("id") or not re.match(
                r"^DEC-[A-Za-z0-9][\w-]*$", item["id"]):
            _finding(
                findings, "P1", "decision-log-format",
                f"decisions[{idx}] id가 DEC- 접두 형식이 아닙니다: "
                f"{item.get('id')!r}",
                "결정 로그 항목은 {id: DEC-001, topic, options, "
                "decision, rationale, decided_by, dissent}로 적으세요")
            continue
        if item["id"] in seen_decisions:
            _finding(
                findings, "P1", "decision-log-duplicate",
                f"결정 ID {item['id']}가 중복됩니다",
                "한쪽에 새 DEC- ID를 부여하세요")
        seen_decisions.add(item["id"])
        missing = [f for f in ("topic", "decision", "rationale",
                               "decided_by") if not item.get(f)]
        if missing:
            _finding(
                findings, "P1", "decision-log-format",
                f"{item['id']} 결정 로그에 {', '.join(missing)}가 "
                "없습니다",
                "충돌 결정은 선택지(options)·결정(decision)·"
                "근거(rationale)·결정권자(decided_by)를 함께 남기고, "
                "진 쪽 의견은 dissent에 기록하세요")
        elif _weak_text_severity(item.get("rationale")):
            _finding(
                findings, _weak_text_severity(item.get("rationale")),
                "decision-rationale-weak",
                f"{item['id']} 결정 근거(rationale)가 채우기 문구이거나 "
                f"너무 짧습니다: {item.get('rationale')!r}",
                "왜 이 결정을 했는지 실질 근거로 적으세요. 길이만 채운 "
                "rationale(반복·순서 나열)은 근거로 세지 않습니다")
        for d in item["dissent"]:
            if (d["perspective_raw"] is not None
                    and d["perspective"] is None) or not d["note"]:
                _finding(
                    findings, "P1", "decision-log-format",
                    f"{item['id']} dissent 형식이 올바르지 않습니다: "
                    f"{d!r}",
                    "dissent는 [{perspective: 관점, note: 반대 의견}]"
                    "으로 적으세요")
    return findings


def check(seed, pm_mode, project_dir=None, harness_seed=None):
    findings = []
    if not isinstance(seed, dict):
        _finding(findings, "P0", "seed-format",
                 "spec-seed 최상위가 매핑이 아닙니다",
                 "spec-seed.yaml 형식을 확인하세요")
        return findings

    for field, label in (("problem", "문제(problem)"),
                         ("users", "사용자(users)"),
                         ("scope_in", "범위(scope_in)")):
        if not seed.get(field):
            _finding(findings, "P1", f"{field}-missing",
                     f"{label}가 비어 있습니다",
                     "Interview Me로 문제·사용자·범위를 먼저 확정하세요")

    interview = seed.get("interview") or {}
    if isinstance(interview, dict) and interview.get("clarity"):
        evidence = interview.get("clarity_evidence") or {}
        missing = [d for d in ("problem", "scope")
                   if not str((evidence.get(d) if isinstance(evidence, dict)
                               else "") or "").strip()]
        if missing:
            _finding(findings, "P2", "clarity-evidence-missing",
                     "clarity 근거 인용 없음: " + ", ".join(missing),
                     "problem·scope 두 곳만 사용자 원문 1줄 또는 기존 "
                     "문서·스캔 근거 인용을 interview.clarity_evidence에 "
                     "남기세요 (비밀·개인정보는 가리고 인용)")

    reqs = seed.get("requirements") or []
    if not isinstance(reqs, list):
        _finding(findings, "P0", "requirements-format",
                 "requirements가 리스트가 아닙니다",
                 "requirements를 RFP/SRS 목록으로 고치세요")
        reqs = []

    seen_ids = {}
    titles = []
    for idx, req in enumerate(reqs):
        if not isinstance(req, dict) or not req.get("id") \
                or not req.get("title"):
            _finding(findings, "P0", "req-format",
                     f"requirements[{idx}]에 id/title이 없습니다",
                     "항목마다 id와 title을 채우세요")
            continue
        rid = str(req["id"])
        title = str(req["title"])
        if rid in seen_ids:
            _finding(findings, "P0", "duplicate-id",
                     f"ID 중복: {rid}가 {seen_ids[rid] + 1}번째와 "
                     f"{idx + 1}번째 항목에 모두 있습니다",
                     "한쪽에 새 REQ ID를 부여하고 traceability/tasks를 "
                     "함께 고치세요", rid)
        else:
            seen_ids[rid] = idx
        titles.append((rid, title))

        # 번호 체계: RFP 요구사항은 RFP-, SRS 서브 태스크는 SRS-.
        # 구형 REQ-는 읽되 마이그레이션 안내(P2), 접두사와 종류가
        # 어긋나면 P1이다.
        kind = schema.requirement_kind_of(req)
        prefix = schema.id_prefix_of(rid)
        expected = schema.ID_KIND_PREFIXES.get(kind)
        if prefix == "REQ" and expected:
            target = schema.migrated_id(rid, kind)
            _finding(findings, "P2", "legacy-req-id",
                     f"{rid}는 구형 REQ 번호입니다",
                     f"{target}로 바꾸고 covers·depends_on·계약·"
                     "traceability/tasks 참조를 함께 고치세요. "
                     "바꾸기 전에도 그대로 읽힙니다", rid)
        elif expected and prefix in ("RFP", "SRS") \
                and prefix != expected:
            _finding(findings, "P1", "id-prefix-kind-mismatch",
                     f"{rid} 번호 접두사와 종류({kind})가 어긋납니다",
                     f"{expected}- 번호로 바꾸거나 requirement_kind를 "
                     "고치세요", rid)

        acs = schema.normalize_acceptance(req.get("acceptance"), rid)
        if not acs or not _acceptance_body(req).strip():
            _finding(findings, "P1", "acceptance-missing",
                     f"{rid} 수용 기준 없음",
                     "측정 가능한 수용 기준(수치·상태 코드·조건)을 "
                     "Interview Me로 확정하세요", rid)
        else:
            text = _acceptance_body(req)
            vague = [w for w in VAGUE_WORDS if w in text]
            tokens = _tokens(text)
            if tokens and all(t.isdigit() for t in tokens):
                _finding(findings, "P2", "acceptance-numeric-only",
                         f"{rid} 수용 기준이 숫자 토큰만으로 이뤄져 판정 "
                         f"기준이 불명확합니다: {text}",
                         "수치가 무엇을 뜻하는지(단위·비교·상태)를 함께 "
                         "적으세요", rid)
            # 단위·비교 없는 맨숫자는 측정 기준으로 세지 않는다
            strong_measurable = re.search(
                r"%|이내|이하|이상|미만|초과|p95|p99|ms\b|초|분|시간|건|회|"
                r"명|원|단계|개|반환|응답|상태", text)
            if vague and not strong_measurable:
                _finding(findings, "P2", "acceptance-vague",
                         f"{rid} 수용 기준에 측정 불가 표현"
                         f"({', '.join(vague)})만 있습니다: {text}",
                         "수치·기한·상태처럼 판정 가능한 기준으로 "
                         "바꾸세요", rid)

        priority = str(req.get("priority", "")).lower()
        if not priority:
            _finding(findings, "P2", "priority-missing",
                     f"{rid} priority가 없습니다",
                     "must/should/could 중 하나로 우선순위를 정하고, "
                     "근거는 priority_rationale에 남기세요", rid)
        if priority and priority not in VALID_PRIORITY:
            _finding(findings, "P2", "priority-invalid",
                     f"{rid} priority 값이 올바르지 않습니다: {priority}",
                     "must/should/could 중 하나로 고치세요", rid)
        status = str(req.get("status", "")).lower()
        if status and status not in VALID_STATUS:
            _finding(findings, "P1", "status-invalid",
                     f"{rid} status 값이 올바르지 않습니다: {status}",
                     "todo/in-progress/in-review/done/blocked 중 하나로 "
                     "고치세요", rid)
        due = req.get("due")
        if due and (not DUE_RE.match(str(due))
                    or not _valid_date(str(due))):
            _finding(findings, "P1", "due-format",
                     f"{rid} due 형식이 YYYY-MM-DD가 아닙니다: {due}",
                     "기한을 YYYY-MM-DD로 고치세요", rid)

        derived = req.get("derived_from")
        if derived is not None:
            ok = (isinstance(derived, str) and derived.strip()) or (
                isinstance(derived, list) and derived and all(
                    isinstance(x, str) and x.strip() for x in derived))
            if not ok:
                _finding(findings, "P1", "derived-from-format",
                         f"{rid} derived_from 형식이 올바르지 않습니다: "
                         f"{derived!r}",
                         "derived_from은 비어 있지 않은 문자열 또는 "
                         "문자열 목록으로 출처를 적으세요", rid)

        # 담당·기한·마일스톤은 SRS 서브 태스크 단위다.
        # RFP에는 강제하지 않는다.
        if pm_mode in ("basic", "full") and priority == "must" \
                and schema.requirement_kind_of(req) != "planning":
            missing = [f for f in ("owner", "due", "milestone")
                       if not req.get(f)]
            if missing:
                _finding(findings, "P1", "pm-field-missing",
                         f"{rid} must SRS에 PM 필드 누락: "
                         f"{', '.join(missing)} "
                         "(owner/due/milestone 중 빠진 항목)",
                         "담당·기한·마일스톤을 확정해 기록하세요", rid)

    # 기획/개발 구분과 연결 누락 검사. 구분 필드가 없고 기획 신호도
    # 없는 기존 REQ는 개발 요구사항으로 취급해 소음을 만들지 않는다.
    # 단 기획 신호(purpose·journey·approver·REQ 수준 지표·정책 제목)가
    # 있는데 kind가 없으면 더 엄격한 기획 검사를 적용하고 P1로 막는다
    # — kind를 빼서 기획 검사를 통째로 피하는 우회 방지.
    valid_reqs = [r for r in reqs if isinstance(r, dict)
                  and r.get("id") and r.get("title")]
    req_by_id = {}
    kind_by_id = {}
    for req in valid_reqs:
        req_id = str(req["id"])
        if req_id not in req_by_id:
            req_by_id[req_id] = req
            kind, raw_kind = _requirement_kind(req)
            if raw_kind is None or str(raw_kind).strip() == "":
                signals = _planning_signals(req)
                if signals:
                    kind = "planning"
                    _finding(
                        findings, "P1", "requirement-kind-missing",
                        f"{req_id} requirement_kind가 없는데 기획 "
                        f"신호({', '.join(signals[:3])})가 있어 기획 "
                        "요구사항으로 검사합니다",
                        "기획 요구사항이면 requirement_kind: planning을 "
                        "명시하고 목적·성공 지표·제외 범위를 확정하세요. "
                        "개발 요구사항이면 development로 명시하세요. "
                        "kind를 빼서 기획 검사를 피할 수 없습니다",
                        req_id)
            kind_by_id[req_id] = kind
            if kind is None:
                _finding(
                    findings, "P1", "requirement-kind-invalid",
                    f"{req_id} requirement_kind 값이 올바르지 않습니다: "
                    f"{raw_kind!r}",
                    "기획 요구사항은 planning, 개발 요구사항은 development로 "
                    "적으세요. 필드가 없고 기획 신호도 없으면 "
                    "development로 취급합니다",
                    req_id)
    planning_ids = {rid for rid, kind in kind_by_id.items()
                    if kind == "planning"}
    development_ids = {rid for rid, kind in kind_by_id.items()
                       if kind == "development"}
    linked_planning_ids = set()
    for req_id in sorted(development_ids):
        req = req_by_id[req_id]
        refs, invalid_format = _source_requirement_refs(
            req, set(req_by_id))
        invalid_refs = [ref for ref in refs
                        if ref == req_id or ref not in planning_ids]
        valid_refs = [ref for ref in refs if ref in planning_ids
                      and ref != req_id]
        linked_planning_ids.update(valid_refs)
        if invalid_format or invalid_refs:
            detail = ", ".join(invalid_refs) if invalid_refs else "형식 오류"
            _finding(
                findings, "P1", "source-requirements-invalid",
                f"{req_id} source_requirements 연결이 올바르지 않습니다: "
                f"{detail}",
                "covers(또는 source_requirements)에는 근거가 되는 "
                "RFP ID만 "
                "문자열 목록으로 적으세요", req_id)
        if planning_ids and not valid_refs:
            _finding(
                findings, "P2", "development-without-planning-basis",
                f"{req_id} SRS에 연결된 RFP 요구사항 근거가 없습니다",
                "기획 인터뷰 결과에서 도출했다면 source_requirements에 "
                "RFP 요구사항 ID를 기록하고, 기술 제약만으로 필요한 항목이면 "
                "그 근거를 Grill Me에서 확인하세요", req_id)
    for req_id in sorted(development_ids):
        req = req_by_id[req_id]
        if not _field_text(req, ("scope_out", "exclusions",
                                 "out_of_scope")):
            _finding(
                findings, "P2", "development-scope-out-missing",
                f"{req_id} SRS에 제외 범위(scope_out)가 없습니다",
                "기획 제외 범위와 예외/오류 조건을 확인해 이 REQ에서 "
                "하지 않는 것을 scope_out에 기록하세요", req_id)
        # 필수 2: 예외/오류 조건은 필드로 남긴다. 없으면 게이트 P1,
        # "해당 없음 + 이유"는 값으로 인정하고 단독 "없음"은 P2.
        if not _field_text(req, ("exceptions", "exception",
                                 "error_conditions")):
            _finding(
                findings, "P1", "development-exceptions-missing",
                f"{req_id} SRS에 예외/오류 조건(exceptions)이 없습니다",
                "실패·중복·권한 없음·동시 수정 등 예외 조건을 exceptions "
                "목록으로 기록하세요. 정말 없으면 '해당 없음 + 이유'로 "
                "적으세요", req_id)
        elif _none_only(req, ("exceptions", "exception",
                              "error_conditions")):
            _finding(
                findings, "P2", "exceptions-none-without-reason",
                f"{req_id} exceptions가 '없음' 단독입니다",
                "예외가 정말 없는 이유를 '해당 없음 — 이유' 형식으로 "
                "적으세요", req_id)
    # 필수 3: 제외 범위 "없음" 단독은 이유를 요구한다 (P2).
    for req_id in sorted(req_by_id):
        if _none_only(req_by_id[req_id],
                      ("scope_out", "exclusions", "out_of_scope")):
            _finding(
                findings, "P2", "scope-out-none-without-reason",
                f"{req_id} 제외 범위(scope_out)가 '없음' 단독입니다",
                "제외할 것이 정말 없는 이유를 적거나, 명시적으로 하지 "
                "않는 것을 scope_out에 기록하세요", req_id)
    # 모호 표현 탐지(P2): 목적·성공 지표·제외 범위·수용 기준 대상.
    for req_id in sorted(req_by_id):
        req = req_by_id[req_id]
        for label, names in (
                ("목적", ("purpose", "why", "rationale")),
                ("성공 지표", ("success_metrics", "success_metric", "kpi")),
                ("제외 범위", ("scope_out", "exclusions", "out_of_scope")),
                ("수용 기준", ("acceptance",))):
            text = _acceptance_body(req) if names == ("acceptance",) \
                else _field_text(req, names)
            vague = [w for w in PLANNING_VAGUE_WORDS if w in text]
            if vague:
                _finding(
                    findings, "P2", "vague-expression",
                    f"{req_id} {label}에 모호 표현"
                    f"({', '.join(vague)})이 남아 있습니다: {text}",
                    "구체 문장(대상·숫자·판정 기준)으로 바꾸거나 대표 "
                    "질문으로 되물어 확정하세요. 가정으로 넘기지 마세요",
                    req_id)
    for req_id in sorted(planning_ids):
        req = req_by_id[req_id]
        refs, invalid_format = _source_requirement_refs(
            req, set(req_by_id))
        if invalid_format or refs:
            _finding(
                findings, "P1", "source-requirements-invalid",
                f"{req_id} RFP 요구사항에는 source_requirements를 적지 않습니다",
                "연결은 SRS의 source_requirements에 RFP 요구사항 ID를 "
                "적어 기록하세요", req_id)
        # 기획 명확성 게이트(v0.9.8): 목적·성공 지표·제외 범위가
        # 필수 필드다. 없으면 RFP 요구사항으로 확정하지 않는다.
        purpose_text = _field_text(req, ("purpose", "why", "rationale"))
        if not purpose_text:
            _finding(
                findings, "P1", "planning-purpose-missing",
                f"{req_id} RFP 요구사항에 목적(purpose, 왜 만드는지)이 없습니다",
                "목적을 한 문장으로 확정해 purpose에 기록하세요. "
                "답이 없으면 가정으로 넘기지 말고 대표 질문으로 되물으세요",
                req_id)
        elif _weak_text_severity(purpose_text):
            _finding(
                findings, _weak_text_severity(purpose_text),
                "planning-purpose-weak",
                f"{req_id} RFP 요구사항 목적이 채우기 문구이거나 너무 "
                f"짧습니다: {purpose_text!r}",
                "누구의 어떤 비용·문제를 줄이는지 한 문장으로 "
                "확정하세요. 한 글자·반복·순서 나열·'추후 작성'은 "
                "목적으로 세지 않습니다", req_id)
        if not _field_text(req, ("success_metrics", "success_metric",
                                 "kpi")):
            _finding(
                findings, "P1", "planning-success-metrics-missing",
                f"{req_id} RFP 요구사항에 성공 지표(success_metrics)가 없습니다",
                "숫자 또는 판정 기준으로 측정 가능한 성공 지표를 "
                "success_metrics에 기록하세요", req_id)
        metrics_text = _field_text(
            req, ("success_metrics", "success_metric", "kpi"))
        if metrics_text and not MEASURABLE_RE.search(metrics_text):
            _finding(
                findings, "P1", "planning-success-metrics-unmeasurable",
                f"{req_id} RFP 요구사항 성공 지표에 측정 기준이 없습니다: "
                f"{metrics_text}",
                "숫자·비율·기한·판정 조건처럼 측정 가능한 지표로 "
                "바꾸세요 (예: '문의율 월 10% 이하'). '만족도 향상' "
                "같은 방향 표현만으로는 확정하지 않습니다", req_id)
        # 무의미한 수치 지표: 성공률 1% 이상처럼 자명한 임계나
        # 기준선보다 훨씬 나쁜 목표는 측정 가능해도 성공 판정이 아니다.
        metric_items = schema.normalize_id_items(
            req.get("success_metrics") or req.get("success_metric")
            or req.get("kpi"), "MET", req_id)
        for item in metric_items:
            trivial = _trivial_metric_severity(
                item.get("text"), item.get("baseline"))
            if trivial:
                _finding(
                    findings, trivial, "planning-success-metrics-trivial",
                    f"{req_id} RFP 요구사항 성공 지표 임계가 자명하거나 "
                    f"기준선보다 훨씬 나쁩니다: {item.get('text')!r}"
                    + (f" (baseline: {item.get('baseline')!r})"
                       if item.get("baseline") else ""),
                    "실패해도 통과하는 임계(성공률 1% 이상, 오류율 "
                    "99% 이하 등)가 아니라 현재 기준선에서 개선을 "
                    "판정할 수 있는 수치로 바꾸세요", req_id)
        # 목표 관찰 가능성: 기준선·측정 계획이 없으면 개선 폭과
        # 달성 여부를 판정할 수 없다. 선택 필드라 P2 경고만 한다.
        if metric_items:
            if any(not i.get("baseline") for i in metric_items):
                _finding(
                    findings, "P2", "planning-metric-baseline-missing",
                    f"{req_id} RFP 요구사항 성공 지표에 기준선(baseline, "
                    "현재 값)이 없습니다",
                    "지표 항목에 baseline으로 현재 값을 기록하세요 "
                    "(예: {id: MET-101, text: '문의율 월 10% 이하', "
                    "baseline: '현재 월 18%'}). 출발점이 없으면 개선 "
                    "폭을 판정할 수 없습니다", req_id)
            if any(not all((i.get("measure") or {}).get(k)
                           for k in ("owner", "when", "source"))
                   for i in metric_items):
                _finding(
                    findings, "P2", "planning-metric-measure-missing",
                    f"{req_id} RFP 요구사항 성공 지표에 측정 계획"
                    "(measure 담당·시점·관찰 방법)이 없습니다",
                    "지표 항목에 measure: {owner, when, source}로 "
                    "누가 언제 어떤 데이터로 재는지 기록하세요",
                    req_id)
        if not _field_text(req, ("approver",)):
            _finding(
                findings, "P2", "planning-approver-missing",
                f"{req_id} RFP 요구사항에 승인자(approver)가 없습니다",
                "최종 승인자를 approver에 기록하세요. PM full 모드의 "
                "승인 기록·외부 증거 강제는 그대로 유지됩니다", req_id)
        policy_corpus = " ".join(
            [_field_text(req, (f,)) for f in ("title", "purpose")]
            + [_acceptance_body(req)])
        if any(sig in policy_corpus for sig in POLICY_SIGNALS) and \
                not _field_text(req, ("policy_rules", "policy")):
            _finding(
                findings, "P2", "planning-policy-rules-missing",
                f"{req_id} RFP 요구사항에 정책·권한 신호가 있는데 "
                "policy_rules가 없습니다",
                "권한·상태 전이·금액/기간 규칙을 policy_rules에 "
                "기록하세요", req_id)
        if not _field_text(req, ("scope_out", "exclusions",
                                 "out_of_scope")):
            _finding(
                findings, "P1", "planning-scope-out-missing",
                f"{req_id} RFP 요구사항에 제외 범위(scope_out)가 없습니다",
                "이번에 명시적으로 하지 않는 것을 scope_out에 "
                "기록하세요", req_id)
        if req_id not in linked_planning_ids:
            _finding(
                findings, "P1", "planning-without-development",
                f"{req_id} RFP 요구사항에 대응하는 SRS가 없습니다",
                "기획 항목마다 SRS 후보를 제안해 승인받아 등록하고, "
                "SRS의 source_requirements에 이 ID를 연결하세요",
                req_id)

    # 최상위 성공 지표도 같은 자명 임계 검사를 받는다.
    for item in schema.normalize_id_items(
            seed.get("success_metrics"), "MET", "REQ-000"):
        trivial = _trivial_metric_severity(
            item.get("text"), item.get("baseline"))
        if trivial:
            _finding(
                findings, trivial, "planning-success-metrics-trivial",
                f"최상위 성공 지표 임계가 자명하거나 기준선보다 훨씬 "
                f"나쁩니다: {item.get('text')!r}"
                + (f" (baseline: {item.get('baseline')!r})"
                   if item.get("baseline") else ""),
                "실패해도 통과하는 임계가 아니라 기준선에서 개선을 "
                "판정할 수 있는 수치로 바꾸세요")
    # priority_rationale 채우기 문구는 근거로 세지 않는다 (길이만으로는
    # 짧은 정상 근거와 구분하지 않으므로 채우기 탐지만 P1로 본다).
    for req_id in sorted(req_by_id):
        rationale = req_by_id[req_id].get("priority_rationale")
        if rationale and _is_filler_text(rationale):
            _finding(
                findings, "P1", "priority-rationale-weak",
                f"{req_id} priority_rationale가 채우기 문구입니다: "
                f"{rationale!r}",
                "우선순위를 정한 실질 근거를 적으세요", req_id)
    # clarity 자기 채점 대조: 전 차원 만점(≥0.99)은 실질 결정 근거와
    # 본문이 있을 때만 인정한다. 점수 자체의 진실은 판정하지 못하므로
    # 만점+채우기 rationale 조합만 P1로 막는다.
    interview = seed.get("interview") \
        if isinstance(seed.get("interview"), dict) else {}
    clarity = interview.get("clarity") \
        if isinstance(interview.get("clarity"), dict) else {}
    clarity_values = [v for v in clarity.values()
                      if isinstance(v, (int, float))
                      and not isinstance(v, bool)]
    if len(clarity_values) >= 2 \
            and all(v >= 0.99 for v in clarity_values):
        rationales = [d.get("rationale") for d in
                      schema.normalize_decisions(seed.get("decisions"))]
        direction_rationale = schema.normalize_product_direction(
            seed.get("product_direction")).get("rationale")
        if direction_rationale:
            rationales.append(direction_rationale)
        has_evidence = any(
            r and not _is_filler_text(r)
            and len(_substantive_text(r)) >= 20 for r in rationales)
        problem_weak = len(_substantive_text(seed.get("problem"))) < 10
        if not has_evidence or problem_weak or not req_by_id:
            _finding(
                findings, "P1", "clarity-self-score-unsubstantiated",
                "interview.clarity가 전 차원 만점(≥0.99)인데 이를 "
                "뒷받침할 실질 결정 근거·본문이 없습니다",
                "clarity는 자기 채점입니다. 만점으로 두려면 결정 "
                "근거(rationale)를 실질 문장으로 남기고 문제·요구사항 "
                "본문을 확정하세요. 길이만 채운 rationale은 근거로 "
                "세지 않습니다")

    findings += _ac_bdd_findings(seed, req_by_id, kind_by_id)
    findings += _srs_success_findings(seed, req_by_id, kind_by_id)
    findings += _interface_findings(seed, req_by_id, kind_by_id)
    snapshot_seed = None
    if project_dir:
        snap_path = os.path.join(project_dir, ".harness",
                                 "spec-snapshot.yaml")
        if os.path.isfile(snap_path):
            try:
                snapshot_seed = _load_yaml(snap_path)
            except Exception:
                snapshot_seed = None
    findings += database_findings(
        seed, req_by_id, kind_by_id, snapshot_seed=snapshot_seed,
        project_dir=project_dir)
    findings += _perspective_decision_findings(
        seed, req_by_id,
        force_audit=_project_risk(seed, harness_seed)
        in HIGH_RISK_LEVELS)

    # 필수 5: 열린 질문이 남아 있으면 스펙 확정 게이트를 통과하지 못한다.
    top_open = _open_questions(seed.get("open_questions"))
    if top_open:
        _finding(
            findings, "P1", "open-questions-remaining",
            f"open_questions에 미결 질문 {len(top_open)}건이 남아 "
            f"있습니다: {'; '.join(top_open[:3])}",
            "질문을 확정해 해당 REQ 필드에 반영하거나, 범위 밖으로 "
            "결정해 scope_out·결정 기록으로 옮기세요. 미결인 채 "
            "구현을 시작하지 않습니다")
    for req_id in sorted(req_by_id):
        req_open = _open_questions(req_by_id[req_id].get("open_questions"))
        if req_open:
            _finding(
                findings, "P1", "open-questions-remaining",
                f"{req_id} open_questions에 미결 질문 "
                f"{len(req_open)}건이 남아 있습니다: "
                f"{'; '.join(req_open[:3])}",
                "질문을 확정해 REQ 필드에 반영하거나 범위 밖 결정으로 "
                "옮기세요", req_id)

    # done 증거 게이트(P2): 완료 선언만으로 완료율이 부풀지 않게,
    # 지문이 현재 작업 트리와 같은 pass 증거 레코드
    # (reports/evidence.jsonl, verify.sh가 기록)나 CI 결과와 연결된
    # PR이 없으면 증거 없음으로 알린다. verify 자유 문자열과 CI 없는
    # PR 링크는 구조화되지 않은 증거라 P2를 유지한다.
    evidence_records = schema.load_evidence_records(project_dir)
    evidence_fingerprint = (
        schema.tree_fingerprint(project_dir)
        if evidence_records else None)
    for req_id in sorted(req_by_id):
        req = req_by_id[req_id]
        if str(req.get("status") or "").strip().lower() != "done":
            continue
        state = schema.done_evidence_state(
            req, evidence_records, evidence_fingerprint)
        if state == "ok":
            continue
        detail = ("verify 기록·PR 링크는 있으나 구조화된 증거가 "
                  "아닙니다" if state == "unstructured"
                  else "완료 증거가 없습니다")
        _finding(
            findings, "P2", "done-evidence-missing",
            f"{req_id} status가 done인데 {detail} "
            "(지문 일치 pass 증거 레코드·CI 연결 PR 없음)",
            "./verify.sh를 실행해 reports/evidence.jsonl에 증거를 "
            "남기거나(HARNESS_EVIDENCE_SRS에 요구사항 ID 지정), "
            "CI 결과와 연결된 PR(links.pr+links.ci)을 남기세요. "
            "증거 없는 done은 대시보드 검증 탭에도 '증거 없음'으로 "
            "표시됩니다", req_id)

    # 경로 실재(P2): 프로젝트 폴더를 알 때만 검사한다. 모르면
    # 선언 ID 대조까지만 하고 거짓 경고를 만들지 않는다.
    if project_dir:
        findings += _path_existence_findings(req_by_id, project_dir)

    # code_paths: 영향 추적용 선택 필드라 경로 형식만 P2로 본다.
    # 비어 있는 것 자체는 발견 항목이 아니다 (impact_check 한계로 고지).
    for req_id in sorted(req_by_id):
        for problem in schema.code_path_problems(
                req_by_id[req_id].get("code_paths")):
            _finding(
                findings, "P2", "code-paths-invalid",
                f"{req_id} {problem}",
                "code_paths는 프로젝트 상대 경로 목록으로 적으세요 "
                "(디렉터리 접두사는 끝 슬래시, 예: src/order/)", req_id)

    # 권고 8: depends_on 참조 무결성·순환 검사.
    dep_graph = {}
    for req_id in sorted(req_by_id):
        raw = req_by_id[req_id].get("depends_on")
        if raw is None:
            raw = req_by_id[req_id].get("dependencies")
        if raw is None:
            continue
        values = [raw] if isinstance(raw, str) else raw
        if not isinstance(values, list) or not all(
                isinstance(v, str) and v.strip() for v in values):
            _finding(
                findings, "P1", "depends-on-invalid",
                f"{req_id} depends_on 형식이 올바르지 않습니다: {raw!r}",
                "depends_on은 REQ ID 문자열 목록으로 적으세요", req_id)
            continue
        refs = [v.strip() for v in values]
        bad = [r for r in refs if r == req_id or r not in req_by_id]
        if bad:
            _finding(
                findings, "P1", "depends-on-invalid",
                f"{req_id} depends_on이 존재하지 않는 REQ를 참조합니다: "
                f"{', '.join(bad)}",
                "실제 REQ ID로 고치거나 참조를 제거하세요", req_id)
        dep_graph[req_id] = [r for r in refs
                             if r in req_by_id and r != req_id]
    visiting, visited = set(), set()

    def _has_cycle(node, path):
        if node in visiting:
            return path[path.index(node):] + [node]
        if node in visited:
            return None
        visiting.add(node)
        for nxt in dep_graph.get(node, []):
            cycle = _has_cycle(nxt, path + [node])
            if cycle:
                return cycle
        visiting.discard(node)
        visited.add(node)
        return None

    for req_id in sorted(dep_graph):
        cycle = _has_cycle(req_id, [])
        if cycle:
            _finding(
                findings, "P1", "depends-on-cycle",
                f"depends_on 순환 의존: {' → '.join(cycle)}",
                "순환을 끊어 구현 순서를 정할 수 있게 고치세요", req_id)
            break

    for i in range(len(titles)):
        for j in range(i + 1, len(titles)):
            a_id, a_title = titles[i]
            b_id, b_title = titles[j]
            a_tok, b_tok = _norm_tokens(a_title), _norm_tokens(b_title)
            if not a_tok or not b_tok:
                continue
            jaccard = len(a_tok & b_tok) / len(a_tok | b_tok)
            containment = len(a_tok & b_tok) / min(len(a_tok), len(b_tok))
            # 높은 유사도만 P1, 부분 겹침은 오탐을 줄여 P2로 알린다
            if jaccard >= 0.85:
                severity = "P1"
            elif jaccard >= 0.6 or (containment >= 1.0
                                    and len(a_tok & b_tok) >= 2):
                severity = "P2"
            else:
                continue
            _finding(findings, severity, "similar-title",
                     f"제목 유사 중복 의심: {a_id} '{a_title}' vs "
                     f"{b_id} '{b_title}' (유사도 {jaccard:.2f})",
                     "같은 요구사항이면 하나로 합치고, 다르면 차이를 "
                     "제목과 수용 기준에 명시하세요", b_id)

    scope_out = seed.get("scope_out") or []
    if isinstance(scope_out, (str, dict)):
        scope_out = [scope_out]
    for item in scope_out:
        item_tokens = _norm_tokens(item)
        if len(item_tokens) < 2:
            continue
        for rid, title in titles:
            title_tokens = _norm_tokens(title)
            shared = item_tokens & title_tokens
            if len(shared) < 2:
                continue
            # scope_out 항목이 제목에 완전히 포함되면 P1, 부분 겹침은 P2
            if item_tokens <= title_tokens:
                severity = "P1"
            elif len(shared) / min(len(item_tokens),
                                   len(title_tokens) or 1) >= 0.5:
                severity = "P2"
            else:
                continue
            _finding(findings, severity, "scope-out-overlap",
                     f"{rid} '{title}'가 scope_out '{item}'와 겹칩니다",
                     "범위 밖 결정이 바뀌었으면 scope_in으로 옮기고 "
                     "결정 기록을 남기거나, REQ를 제거하세요", rid)

    # 제품 방향: 기획 인터뷰 앞단 결정. 비어 있어도 차단하지 않고
    # 경고만 한다 — 이미 정해진 프로젝트는 기록만 하면 된다.
    direction = schema.normalize_product_direction(
        seed.get("product_direction"))
    if direction.get("rationale") and _weak_text_severity(
            direction["rationale"]):
        _finding(findings, "P2", "product-direction-rationale-weak",
                 "제품 방향 근거(rationale)가 채우기 문구이거나 너무 "
                 f"짧습니다: {direction['rationale']!r}",
                 "형태·구조를 고른 실질 이유를 적으세요 "
                 "(예: '단일 팀, 화면 중심이라 모듈러 모놀리식으로 시작')")
    if not direction["form"] or not direction["architecture"]:
        _finding(findings, "P2", "product-direction-missing",
                 "제품 방향(product_direction 형태·구조)이 비어 있습니다",
                 "기획 인터뷰 앞단에서 형태(웹/앱/API/배치 등)와 구조"
                 "(모놀리식/모듈러 모놀리식/MSA)를 신호 기반으로 "
                 "선권고해 정하고 product_direction과 decisions 로그에 "
                 "기록하세요. 이미 정해진 프로젝트면 그 값을 기록만 "
                 "하면 됩니다")
    elif direction["form"] not in schema.PRODUCT_FORMS or \
            direction["architecture"] not in schema.PRODUCT_ARCHITECTURES or \
            (direction["deployment"]["environment"] is not None and
             direction["deployment"]["environment"]
             not in schema.DEPLOYMENT_ENVIRONMENTS) or \
            (direction["deployment"]["runtime"] is not None and
             direction["deployment"]["runtime"]
             not in schema.DEPLOYMENT_RUNTIMES):
        _finding(findings, "P2", "product-direction-invalid",
                 f"제품 방향 값이 열거값이 아닙니다: "
                 f"form={direction['form_raw']!r}, "
                 f"architecture={direction['architecture_raw']!r}",
                 "form은 web|mobile-app|api|batch|cli|library|desktop|"
                 "embedded|other, architecture는 monolith|"
                 "modular-monolith|msa|serverless|other, "
                 "deployment.environment는 on-premise|cloud|hybrid|other, "
                 "deployment.runtime은 vm|container|serverless|managed|"
                 "other 중 하나로 적으세요 (한국어 값도 읽을 때 "
                 "정규화됩니다)")
    else:
        deployment = direction["deployment"]
        if not deployment["environment"] or not deployment["runtime"]:
            _finding(findings, "P2",
                     "product-direction-deployment-missing",
                     "제품 방향에 배포 환경(deployment)이 비어 있습니다",
                     "온프레미스/클라우드, VM/컨테이너/서버리스/기존 "
                     "관리형 서비스 활용 여부, 기존 시스템 연동 여부를 "
                     "대표 질문으로 묶어 묻고 product_direction."
                     "deployment {environment, runtime, "
                     "managed_services, existing_integration}와 "
                     "decisions 로그에 기록하세요. 이미 정해진 "
                     "프로젝트면 기록만 하면 됩니다")
        decisions = schema.normalize_decisions(seed.get("decisions"))
        if not any("제품 방향" in (d.get("topic") or "")
                   or "product_direction" in (d.get("topic") or "")
                   for d in decisions):
            _finding(findings, "P2", "product-direction-decision-missing",
                     "제품 방향 결정이 decisions 로그에 없습니다",
                     "형태·구조 선택지, 결정, 근거, 결정권자를 decisions "
                     "로그에 남기세요 (topic에 '제품 방향' 포함)")

        # 제품 방향 구조와 harness-seed 토폴로지 대조 (P2 경고만 —
        # 단일 레포 MSA처럼 항상 오류는 아니다)
        topology = (harness_seed or {}).get("topology") \
            if isinstance(harness_seed, dict) else None
        topo_kind = topology.get("kind") \
            if isinstance(topology, dict) else None
        arch = direction["architecture"]
        if topo_kind and ((arch == "msa" and topo_kind != "multi-repo-msa")
                          or (arch in ("monolith", "modular-monolith")
                              and topo_kind == "multi-repo-msa")):
            _finding(findings, "P2",
                     "product-direction-topology-mismatch",
                     f"제품 방향 구조({arch})와 harness-seed "
                     f"topology.kind({topo_kind})가 어긋납니다",
                     "단일 레포 MSA처럼 의도된 구성이면 결정 로그에 "
                     "이유를 남기고, 아니면 제품 방향이나 토폴로지 "
                     "중 하나를 실제 구성에 맞게 고치세요")

    corpus = _corpus(seed).lower()
    if not seed.get("nonfunctional"):
        _finding(findings, "P2", "nonfunctional-missing",
                 "비기능 요구사항(nonfunctional)이 비어 있습니다",
                 "성능·보안·가용성·규제 중 해당 항목을 확정하세요")
    else:
        nf_items = schema.normalize_nonfunctional(seed.get("nonfunctional"))
        nf_text = " ".join(schema.nonfunctional_texts(
            seed.get("nonfunctional"))).lower()
        has_budget = any(
            re.search(r"\d", i.get("budget", "") + i.get("tolerance", ""))
            or (i.get("legacy") and MEASURABLE_RE.search(i["text"]))
            for i in nf_items)
        if any(sig in nf_text for sig in PERFORMANCE_SIGNALS) \
                and not has_budget:
            _finding(
                findings, "P2", "nonfunctional-regression-budget-missing",
                "성능 신호가 있는데 비기능에 수치 상한"
                "(허용 가능한 회귀 범위)이 없습니다",
                "nonfunctional 항목을 {metric, budget, tolerance}로 "
                "기록하세요 (예: {metric: '응답 시간 p95', budget: "
                "'300ms 이하', tolerance: '이전 측정 대비 +10%까지'}). "
                "상한을 넘는 저하는 verify·reviewer 판정에서 "
                "차단하거나 사람 승인을 받아야 합니다")
    if not any(k in corpus for k in SECURITY_KEYWORDS):
        _finding(findings, "P2", "security-signal-missing",
                 "보안 관련 신호(인증·권한·암호화·개인정보 등)가 없습니다",
                 "보안 요구가 정말 없는지 Grill Me로 확인하고, 있으면 "
                 "REQ나 비기능 항목으로 추가하세요")
    if not any(k in corpus for k in DATA_KEYWORDS):
        _finding(findings, "P2", "data-signal-missing",
                 "데이터 관련 신호(소유·저장·보존·마이그레이션 등)가 "
                 "없습니다",
                 "데이터 소유·보존·삭제·마이그레이션 요구를 확인하세요")
    if pm_mode in ("basic", "full") and not any(
            k in corpus for k in KPI_KEYWORDS):
        _finding(findings, "P2", "kpi-signal-missing",
                 "성공 지표(KPI/success_metrics) 신호가 없습니다",
                 "이 요구사항이 성공했는지 어떤 수치로 판정할지 "
                 "Interview Me로 확정하세요")

    # 여섯 관점 커버리지: 신호 부재는 경고(P2) 수준으로만 알린다.
    # 신호가 있다고 요구가 충분한 것은 아니다 (휴리스틱 한계).
    for key, (label, keywords) in PERSPECTIVE_SIGNALS.items():
        if key == "quality":
            has_acceptance = any(
                isinstance(r, dict)
                and schema.normalize_acceptance(r.get("acceptance"),
                                                r.get("id"))
                for r in reqs)
            if has_acceptance or any(k in corpus for k in keywords):
                continue
        elif any(k in corpus for k in keywords):
            continue
        _finding(findings, "P2", f"perspective-{key}-missing",
                 f"{label} 관점 신호가 없습니다 "
                 f"({', '.join(keywords[:4])} 등)",
                 f"{label} 관점 대표 질문으로 확인하고, 필요하면 확장 "
                 "제안으로 파생 요구사항을 승인받아 추가하세요 "
                 "(references/perspective-expansion.md)")

    rejected = seed.get("rejected_suggestions")
    if rejected is not None:
        if not isinstance(rejected, list):
            _finding(findings, "P1", "rejected-suggestions-format",
                     "rejected_suggestions가 리스트가 아닙니다",
                     "거절한 제안을 {title, perspective, reason} 목록으로 "
                     "적으세요")
        else:
            for idx, item in enumerate(rejected):
                ok = isinstance(item, dict) \
                    and isinstance(item.get("title"), str) \
                    and item["title"].strip() \
                    and isinstance(item.get("reason"), str) \
                    and item["reason"].strip() \
                    and (item.get("perspective") is None
                         or str(item["perspective"]) in VALID_PERSPECTIVES)
                if not ok:
                    _finding(findings, "P1", "rejected-suggestions-format",
                             f"rejected_suggestions[{idx}] 형식이 올바르지 "
                             f"않습니다: {item!r}",
                             "{title, perspective(기획/개발자/설계자/인프라/품질/"
                             "보안/디자인/감리/데이터/운영), reason}으로 적으세요")
    return findings


def _load_yaml(path):
    # _yaml_guard 상한(크기 1MiB/깊이 64/항목 100,000/문자열 100,000자,
    # 앵커 폭주 포함) 적용 — 초과 시 한국어 오류로 exit 2가 된다.
    return load_yaml_file(path)


def _load_harness_seed(harness_seed_path, spec_path, project_dir=None):
    """harness-seed 탐색·로드. 없거나 깨졌으면 None (경고는 doctor 몫)."""
    candidates = []
    if harness_seed_path:
        candidates.append(harness_seed_path)
    if project_dir:
        candidates.append(os.path.join(project_dir, "harness-seed.yaml"))
    candidates.append(os.path.join(
        os.path.dirname(os.path.abspath(spec_path)), "harness-seed.yaml"))
    for path in candidates:
        if os.path.isfile(path):
            try:
                harness = _load_yaml(path)
            except Exception:
                continue
            if isinstance(harness, dict):
                return harness
    return None


def _pm_mode(seed, override, harness_seed_path, spec_path):
    if override:
        return override
    pm = seed.get("pm") if isinstance(seed, dict) else None
    if isinstance(pm, dict) and pm.get("mode"):
        return str(pm["mode"])
    candidates = []
    if harness_seed_path:
        candidates.append(harness_seed_path)
    candidates.append(os.path.join(
        os.path.dirname(os.path.abspath(spec_path)), "harness-seed.yaml"))
    for path in candidates:
        if os.path.isfile(path):
            try:
                harness = _load_yaml(path)
            except Exception:
                continue
            pm = harness.get("pm") if isinstance(harness, dict) else None
            if isinstance(pm, dict) and pm.get("mode"):
                return str(pm["mode"])
    return "none"


def traceability_findings(seed, spec_path):
    """같은 폴더 traceability.yaml이 있으면 REQ 행 불일치를 P2로 알린다.

    원장은 사람이 행을 채우는 구조라 render가 새 REQ 행을 자동 등록하지
    않는다. 파일이 없으면(traceability 꺼짐 등) 검사하지 않는다.
    """
    findings = []
    ledger_path = os.path.join(
        os.path.dirname(os.path.abspath(spec_path)), "traceability.yaml")
    if not os.path.isfile(ledger_path):
        return findings
    try:
        ledger = _load_yaml(ledger_path) or {}
    except Exception:
        return findings  # 파싱 실패는 doctor가 FAIL로 보고한다
    spec_ids = [str(r["id"]) for r in seed.get("requirements") or []
                if isinstance(r, dict) and r.get("id")] \
        if isinstance(seed, dict) else []
    ledger_ids = [str(r["id"]) for r in ledger.get("requirements") or []
                  if isinstance(r, dict) and r.get("id")] \
        if isinstance(ledger, dict) else []
    for req_id in spec_ids:
        if req_id not in ledger_ids:
            _finding(findings, "P2", "traceability-missing-row",
                     f"{req_id} 행이 traceability.yaml 원장에 없습니다",
                     "원장은 사람이 행을 채우는 구조라 자동 등록되지 "
                     "않습니다. design/code/tests 연결 행을 직접 추가하세요",
                     req_id)
    for req_id in ledger_ids:
        if req_id not in spec_ids:
            _finding(findings, "P2", "traceability-stale-row",
                     f"traceability.yaml의 {req_id} 행이 spec-seed에 없습니다",
                     "삭제된 REQ의 잔존 행이면 원장에서 정리하세요", req_id)
    return findings

def main(argv=None):
    parser = KoreanArgumentParser(
        prog="req_check.py",
        description="spec-seed 요구사항 적합성 휴리스틱 점검 "
                    "(Grill Me 보조). " + HEURISTIC_LIMIT)
    parser.add_argument("spec_seed", nargs="?", default="spec-seed.yaml",
                        help="spec-seed.yaml 경로 (기본 spec-seed.yaml)")
    parser.add_argument("--json", action="store_true", help="JSON으로 출력")
    parser.add_argument("--pm-mode", choices=["none", "basic", "full"],
                        help="PM 모드 강제 지정 (기본: spec-seed pm.mode > "
                             "harness-seed pm.mode > none)")
    parser.add_argument("--harness-seed", help="harness-seed.yaml 경로")
    parser.add_argument(
        "--project-dir",
        help="프로젝트 폴더. 주면 AC verification이 가리키는 "
             "tests[].path와 code_paths의 파일 실재를 P2로 검사하고, "
             "그 폴더의 harness-seed.yaml에서 project.risk를 읽어 "
             "고위험이면 감리 기록을 강제한다")
    args = parser.parse_args(argv)

    if not os.path.isfile(args.spec_seed):
        print(f"오류: spec-seed 파일이 없습니다: {args.spec_seed}",
              file=sys.stderr)
        return 2
    try:
        seed = _load_yaml(args.spec_seed)
    except Exception as e:
        print(f"오류: spec-seed를 읽을 수 없습니다: {args.spec_seed} ({e})",
              file=sys.stderr)
        return 2
    if seed is None:
        seed = {}
    pm_mode = _pm_mode(seed, args.pm_mode, args.harness_seed, args.spec_seed)
    if pm_mode not in ("none", "basic", "full"):
        print(f"오류: pm.mode 값이 올바르지 않습니다: {pm_mode}",
              file=sys.stderr)
        return 2

    if args.project_dir and not os.path.isdir(args.project_dir):
        print(f"오류: 프로젝트 폴더가 없습니다: {args.project_dir}",
              file=sys.stderr)
        return 2
    harness_seed = _load_harness_seed(
        args.harness_seed, args.spec_seed, args.project_dir)
    findings = check(seed, pm_mode, project_dir=args.project_dir,
                     harness_seed=harness_seed) + \
        traceability_findings(seed, args.spec_seed)
    reqs = seed.get("requirements") if isinstance(seed, dict) else []
    summary = {"req_count": len(reqs) if isinstance(reqs, list) else 0,
               "pm_mode": pm_mode,
               "by_severity": dict(Counter(f["severity"]
                                           for f in findings))}
    if args.json:
        print(json.dumps({"findings": findings, "summary": summary,
                          "heuristic_limit": HEURISTIC_LIMIT},
                         ensure_ascii=False, indent=2))
    else:
        print(f"# 요구사항 적합성 점검 (RFP/SRS {summary['req_count']}건, "
              f"pm.mode={pm_mode})")
        print(f"\n{HEURISTIC_LIMIT}\n")
        if not findings:
            print("발견 항목 없음 — 휴리스틱 검사에서는 걸린 것이 없습니다. "
                  "적합성 자체는 Grill Me로 확인하세요.")
        else:
            for severity in ("P0", "P1", "P2"):
                group = [f for f in findings if f["severity"] == severity]
                if not group:
                    continue
                print(f"## {severity} ({len(group)}건)")
                for f in group:
                    print(f"- [{f['code']}] {f['message']}")
                    print(f"  권고: {f['recommendation']}")
                print()
            print("추가 항목 목록은 위 권고를 Grill Me에서 확정해 "
                  "Interview Me 절차로 반영하세요. 점검만으로 문서를 "
                  "고치지 않습니다.")
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
