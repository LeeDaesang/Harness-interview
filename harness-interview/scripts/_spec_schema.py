#!/usr/bin/env python3
"""spec-seed 구조화 스키마 정규화 (v0.10.0 AC 세대 교체).

v0.10.0부터 수용 기준(acceptance)은 구조화 목록이 기본형이다:

    acceptance:
      - id: AC-001
        format: scenario          # scenario | checklist
        scenario_type: permission # normal|exception|permission|boundary|state|alternative
        given: "본인 주문이 존재한다"
        when: "타인 주문 조회를 요청한다"
        then: "404를 반환한다"
        verifies: [POL-001]       # 정책(POL)·지표(MET)·예외(EXC) ID
        verification: [TEST-001]  # 테스트 ID (tests에 {id, path}로 선언)

체크리스트형은 given/when/then 대신 checklist: ["...", ...]를 쓴다.
정책·지표·예외도 {id, text} 항목으로 ID를 부여한다
(policy_rules: POL-, success_metrics: MET-, exceptions: EXC-).

호환: 구형 문자열 acceptance와 문자열 목록 policy_rules/success_metrics/
exceptions는 읽을 때 이 모듈로 정규화한다. 정규화된 구형 항목에는
legacy=True가 붙고, ID는 REQ 번호에서 결정적으로 만든다. req_check는
구형 acceptance에 마이그레이션 안내(P2)를 내지만 차단하지 않는다.

BDD 판정은 SRS의 bdd: {decision, rationale}에 기록한다.
decision은 required|recommended|not_applicable이며, required면
not_applicable_categories: [{category, reason}]로 범주 제외를 남길 수 있다.
신호 점수 임계값이나 methodology.sdd 같은 중복 기록은 두지 않는다.

제품 방향: 기획 인터뷰 앞단에서 형태(form), 구조(architecture),
배포 환경(deployment: environment 온프레미스/클라우드/하이브리드,
runtime VM/컨테이너/서버리스/관리형, managed_services 기존 관리형
서비스 활용, existing_integration 기존 시스템 연동 여부)을 항목마다
묻지 않고 대표 질문으로 묶어 신호 기반으로 선권고해 정하고 spec-seed
최상위 product_direction과 decisions 로그에 기록한다. 이미 정해진 프로젝트는 다시 묻지 않으며,
비어 있으면 req_check P2 경고 수준이다(차단 아님). MSA로 정하면
하네스 인터뷰 Round 0 토폴로지 확정(서비스 인벤토리·소유권·계약
경계)으로 이어진다.

번호: RFP 요구사항은 RFP-001, SRS 서브 태스크는 SRS-001식으로
분리한다. 구형 REQ- 번호는 그대로 읽되 req_check가 마이그레이션
안내(P2)를 낸다. 종류 필드가 없으면 RFP-/SRS- 접두사로 판정한다.

성공 목표·기준: RFP는 purpose+success_metrics(MET-),
SRS 서브 태스크는 각자 success_goal(한 문장)+
success_criteria([{id: SC-, text: 측정 가능 문장,
verification: [TEST- 또는 측정 방법], origin: user|proposed}])를
가진다. 없으면 인터뷰에서 묻거나 제안하고 제안은 origin: proposed로
표기한다([제안] 표시, 확정 아님). covers로 RFP에 연결된 SRS의
누락·측정 불가·검증 방법 없음은 req_check P1, 연결 없는 구형
seed는 P2 안내다. AC verifies는 SC- ID도 참조할 수 있다.

목표·회귀 범위: 성공 지표 항목은 선택 필드 baseline(기준선, 현재 값)과
measure({owner, when, source} 측정 담당·시점·관찰 방법)를 가질 수 있다.
RFP 요구사항에서 비어 있으면 req_check가 P2로 경고한다(차단 아님).
비기능(nonfunctional) 항목은 문자열 또는 {metric, budget, tolerance}
구조를 허용한다. budget은 목표 상한(예: "p95 300ms 이하"), tolerance는
허용 가능한 회귀 범위(예: "이전 측정 대비 +10%까지")다. 성능 신호가
있는데 수치 상한이 없으면 req_check P2다. 구형 문자열 비기능에 수치가
있으면 상한 기록으로 인정한다.

데이터베이스 설계: 데이터 신호가 있는 프로젝트는 최상위 database에
decision(required|not_applicable+reason)과 tables를 기록한다.
테이블(DB-)마다 name·purpose·owner_module·srs 연결·columns
(name/type/nullable/primary_key/unique/references)·indexes·
retention(보관 기간)·code_paths(모델·마이그레이션 파일)·
migrations(MIG-, path/description/rollback)를 적는다.
SRS는 database_tables: [DB-]로 역연결한다. 데이터 없는 프로젝트는
decision: not_applicable과 사유로 생략한다. 스냅샷 대비 스키마가
바뀌면 새 마이그레이션이 있어야 한다(req_check P1).

영향 추적: REQ 선택 필드 code_paths에 관련 파일 경로(프로젝트 상대
경로, 디렉터리 접두사는 끝 슬래시)를 기록하면 impact_check.py가
git diff 변경 파일에서 영향 REQ를 역추적한다. 없으면 그 REQ는
영향 목록에 잡히지 않는다 — 간접 의존은 테스트가 잡는 영역이다.
"""
import hashlib
import json
import os
import re
import subprocess
import sys
import os as _os
sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
from _pyversion import ensure_python_version  # noqa: E402
ensure_python_version()

SCENARIO_TYPES = ("normal", "exception", "permission", "boundary",
                  "state", "alternative")
SCENARIO_TYPE_LABELS = {"normal": "정상", "exception": "예외",
                        "permission": "권한", "boundary": "경계",
                        "state": "상태", "alternative": "대안"}
# required REQ가 시나리오 또는 해당 없음+이유로 덮어야 하는 범주.
# 대안(alternative)은 권고 수준이라 필수 범주에서 뺀다.
REQUIRED_CATEGORIES = ("normal", "exception", "permission", "boundary",
                       "state")
_CATEGORY_ALIASES = {label: key for key, label in
                     SCENARIO_TYPE_LABELS.items()}
_CATEGORY_ALIASES.update({"error": "exception", "auth": "permission",
                          "edge": "boundary", "transition": "state",
                          "alt": "alternative"})
BDD_DECISIONS = ("required", "recommended", "not_applicable")
# BDD 판정 기록을 요구하는 신호. 신호가 없는 SRS는 무기록을
# not_applicable로 본다. 점수화하지 않는다 — 선권고 근거는
# "틀리면 비싼 지점"을 문장으로 적는 것이 원칙이다.
BDD_SIGNALS = ("권한", "인가", "역할", "본인", "타인", "운영자", "관리자",
               "상태 전이", "상태 변경", "승인", "반려", "결제", "금액",
               "환불", "과금", "정책", "업무 규칙", "사용자 흐름", "여정",
               "취소", "멱등", "동시 수정", "permission", "state transition",
               "workflow", "approval", "payment",
               # 상태별 화면은 BDD 시나리오 신호다 (UX 인터뷰 파생 REQ)
               "빈 상태", "로딩 상태", "권한 없음", "오류 상태",
               "화면 상태")
ID_PREFIXES = {"AC": "acceptance", "POL": "policy", "MET": "metric",
               "EXC": "exception", "TEST": "test", "IF": "interface",
               "SC": "success_criterion", "DB": "database_table",
               "MIG": "migration"}
_ID_RE = {prefix: re.compile(r"^" + prefix + r"-[A-Za-z0-9][\w-]*$")
          for prefix in ID_PREFIXES}
_TEXT_KEYS = ("text", "rule", "metric", "description", "title", "name")

# 요구사항 종류 정규화의 단일 기준. 모듈마다 표를 따로 두면
# req_check는 product를 기획으로 보는데 render·랄프는 개발로 보는
# 식의 불일치가 생겨 RFP 요구사항이 구현 대상이 된다. 새 별칭은
# 여기에만 추가한다. (pm_report_template은 프로젝트에 복사되는
# 단독 파일이라 같은 표의 사본을 두며, 테스트가 일치를 검사한다.)
REQUIREMENT_KINDS = {
    "planning": "planning", "기획": "planning", "product": "planning",
    "development": "development", "개발": "development",
    "engineering": "development",
}


def normalize_requirement_kind(value):
    """종류 값을 planning/development로 정규화. 모르면 None."""
    if value is None:
        return None
    return REQUIREMENT_KINDS.get(str(value).strip().lower())


# 번호 체계: RFP 요구사항 RFP-, SRS 서브 태스크 SRS-.
# 구형 REQ-는 하위호환으로 읽는다.
ID_KIND_PREFIXES = {"planning": "RFP", "development": "SRS"}


def id_prefix_of(req_id):
    match = re.match(r"^([A-Za-z]+)-", str(req_id or "").strip())
    return match.group(1).upper() if match else ""


def migrated_id(req_id, kind):
    """구형 REQ-001의 마이그레이션 제안 ID (번호 유지)."""
    prefix = ID_KIND_PREFIXES.get(kind)
    suffix = re.search(r"(\d+)\s*$", str(req_id or ""))
    if not prefix or not suffix:
        return None
    return f"{prefix}-{suffix.group(1)}"


def requirement_kind_of(item, default="development"):
    """요구사항 dict의 종류. 필드 없음·빈 값은 ID 접두사
    (RFP-=기획, SRS-=개발)로 판정하고, 구형 REQ-는 default다.
    모르는 종류 값은 원문 그대로 돌려준다."""
    if not isinstance(item, dict):
        return default
    raw = item.get("requirement_kind")
    if raw is None or str(raw).strip() == "":
        raw = item.get("kind")
    if raw is None or str(raw).strip() == "":
        prefix = id_prefix_of(item.get("id"))
        for kind, wanted in ID_KIND_PREFIXES.items():
            if prefix == wanted:
                return kind
        return default
    return normalize_requirement_kind(raw) or str(raw).strip().lower()


def valid_id(prefix, value):
    return isinstance(value, str) and bool(_ID_RE[prefix].match(value.strip()))


def _req_suffix(req_id):
    match = re.search(r"(\d+)\s*$", str(req_id or ""))
    return match.group(1) if match else str(req_id or "000")


def _legacy_id(prefix, req_id, index):
    return f"{prefix}-{_req_suffix(req_id)}-{index:02d}"


def _str_list(value):
    if value is None:
        return []
    if isinstance(value, str):
        return [value.strip()] if value.strip() else []
    if isinstance(value, (list, tuple)):
        return [str(v).strip() for v in value if str(v).strip()]
    return [str(value).strip()] if str(value).strip() else []


def normalize_category(value):
    if value is None:
        return None
    text = str(value).strip().lower()
    if text in SCENARIO_TYPES:
        return text
    return _CATEGORY_ALIASES.get(text) or _CATEGORY_ALIASES.get(
        str(value).strip())


def normalize_acceptance(value, req_id="REQ-000"):
    """acceptance 값을 구조화 AC 목록으로 정규화한다.

    구형 문자열/문자열 목록은 checklist형 legacy 항목이 된다.
    형식이 깨진 항목도 버리지 않고 legacy=False인 채로 돌려줘
    req_check가 acceptance-format으로 지적할 수 있게 한다.
    """
    if value is None or value == "" or value == []:
        return []
    if isinstance(value, (str, int, float)):
        text = str(value).strip()
        if not text:
            return []
        return [{"id": _legacy_id("AC", req_id, 1), "format": "checklist",
                 "scenario_type": None, "checklist": [text],
                 "verifies": [], "verification": [], "legacy": True}]
    if isinstance(value, dict):
        value = [value]
    if not isinstance(value, (list, tuple)):
        return [{"id": None, "format": None, "scenario_type": None,
                 "checklist": [], "verifies": [], "verification": [],
                 "interfaces": [], "legacy": False, "raw": value}]
    out = []
    for idx, item in enumerate(value, 1):
        if isinstance(item, (str, int, float)):
            text = str(item).strip()
            if not text:
                continue
            out.append({"id": _legacy_id("AC", req_id, idx),
                        "format": "checklist", "scenario_type": None,
                        "checklist": [text], "verifies": [],
                        "verification": [], "interfaces": [],
                        "legacy": True})
            continue
        if not isinstance(item, dict):
            out.append({"id": None, "format": None, "scenario_type": None,
                        "checklist": [], "verifies": [],
                        "verification": [], "interfaces": [],
                        "legacy": False, "raw": item})
            continue
        fmt = str(item.get("format") or "").strip().lower() or None
        if fmt is None:
            fmt = "scenario" if any(item.get(k) for k in
                                    ("given", "when", "then")) \
                else "checklist"
        checklist = _str_list(item.get("checklist") or item.get("items")
                              or item.get("text")
                              or item.get("description"))
        out.append({
            "id": str(item["id"]).strip() if item.get("id") else None,
            "format": fmt,
            "scenario_type": normalize_category(
                item.get("scenario_type") or item.get("category")),
            "scenario_type_raw": item.get("scenario_type")
            or item.get("category"),
            "given": str(item["given"]).strip() if item.get("given") else "",
            "when": str(item["when"]).strip() if item.get("when") else "",
            "then": str(item["then"]).strip() if item.get("then") else "",
            "checklist": checklist,
            "verifies": _str_list(item.get("verifies")),
            "verification": _str_list(item.get("verification")),
            "interfaces": _str_list(item.get("interfaces")
                                    or item.get("interface")),
            "legacy": False,
        })
    return out


def normalize_id_items(value, prefix, req_id="REQ-000"):
    """policy_rules/success_metrics/exceptions를 {id, text} 목록으로."""
    if value is None or value == "" or value == []:
        return []
    if isinstance(value, (str, int, float, dict)):
        value = [value]
    if not isinstance(value, (list, tuple)):
        return [{"id": None, "text": str(value), "legacy": False}]
    out = []
    for idx, item in enumerate(value, 1):
        if isinstance(item, dict):
            text = ""
            for key in _TEXT_KEYS:
                if item.get(key):
                    text = str(item[key]).strip()
                    break
            entry = {
                "id": str(item["id"]).strip() if item.get("id") else None,
                "text": text, "legacy": False,
                "origin": str(item.get("origin") or "").strip().lower(),
                "proposed": bool(item.get("proposed")) or str(
                    item.get("origin") or "").strip().lower()
                in ("proposed", "proposal", "제안")}
            if prefix == "MET":
                entry["baseline"] = str(item["baseline"]).strip() \
                    if item.get("baseline") not in (None, "") else ""
                measure = item.get("measure")
                if isinstance(measure, dict):
                    entry["measure"] = {
                        k: str(measure[k]).strip()
                        if measure.get(k) not in (None, "") else ""
                        for k in ("owner", "when", "source")}
                elif measure:
                    entry["measure"] = {"owner": "", "when": "",
                                        "source": str(measure).strip()}
                else:
                    entry["measure"] = {"owner": "", "when": "",
                                        "source": ""}
            out.append(entry)
        else:
            text = str(item).strip()
            if not text:
                continue
            entry = {"id": _legacy_id(prefix, req_id, idx),
                     "text": text, "legacy": True,
                     "origin": "", "proposed": False}
            if prefix == "MET":
                entry["baseline"] = ""
                entry["measure"] = {"owner": "", "when": "", "source": ""}
            out.append(entry)
    return out


def id_item_texts(value, prefix, req_id="REQ-000"):
    """표시용 'ID: 본문' 문자열 목록. 지표는 기준선·측정 계획 포함."""
    out = []
    for i in normalize_id_items(value, prefix, req_id):
        if not i.get("text"):
            continue
        text = f"{i['id']}: {i['text']}" if i.get("id") else i["text"]
        if i.get("proposed"):
            text += " [제안]"
        if prefix == "MET":
            bits = []
            if i.get("baseline"):
                bits.append(f"기준선 {i['baseline']}")
            measure = i.get("measure") or {}
            mparts = [f"{label} {measure[key]}" for key, label in
                      (("owner", "담당"), ("when", "시점"),
                       ("source", "관찰")) if measure.get(key)]
            if mparts:
                bits.append("측정 " + ", ".join(mparts))
            if bits:
                text += " (" + "; ".join(bits) + ")"
        out.append(text)
    return out


def success_goal_of(req):
    """SRS 성공 목표 한 문장. success_goal이 기준, 구 purpose도 인정."""
    if not isinstance(req, dict):
        return ""
    for field in ("success_goal", "goal", "purpose"):
        value = req.get(field)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return ""


def normalize_success_criteria(req):
    """SRS success_criteria 정규화.

    항목: {id: SC-, text, verification: [TEST- ID 또는 측정 방법],
    origin: user|proposed, proposed: bool, legacy: bool}.
    구형 문자열은 legacy 항목으로 읽는다.
    """
    if not isinstance(req, dict):
        return []
    value = req.get("success_criteria")
    if value is None:
        value = req.get("success_criterion")
    if value is None or value == "" or value == []:
        return []
    if isinstance(value, (str, int, float, dict)):
        value = [value]
    if not isinstance(value, (list, tuple)):
        return [{"id": None, "text": str(value), "verification": [],
                 "origin": "", "proposed": False, "legacy": False}]
    out = []
    for idx, item in enumerate(value, 1):
        if isinstance(item, dict):
            text = ""
            for key in _TEXT_KEYS:
                if item.get(key):
                    text = str(item[key]).strip()
                    break
            origin = str(item.get("origin") or "").strip().lower()
            verification = _str_list(
                item.get("verification") or item.get("verify")
                or item.get("measure") or item.get("method"))
            out.append({
                "id": str(item["id"]).strip() if item.get("id") else None,
                "text": text, "verification": verification,
                "origin": origin,
                "proposed": bool(item.get("proposed")) or origin
                in ("proposed", "proposal", "제안"),
                "legacy": False})
        else:
            text = str(item).strip()
            if text:
                out.append({
                    "id": _legacy_id("SC", req.get("id"), idx),
                    "text": text, "verification": [], "origin": "",
                    "proposed": False, "legacy": True})
    return out


def success_criteria_texts(req):
    """표시용 'SC-ID: 기준 [제안] (검증 ...)' 문자열 목록."""
    out = []
    for i in normalize_success_criteria(req):
        if not i.get("text"):
            continue
        text = f"{i['id']}: {i['text']}" if i.get("id") else i["text"]
        if i.get("proposed"):
            text += " [제안]"
        if i.get("verification"):
            text += " (검증 " + ", ".join(i["verification"]) + ")"
        out.append(text)
    return out


def normalize_nonfunctional(value):
    """nonfunctional 정규화: 문자열 또는 {metric, budget, tolerance}.

    budget은 목표 상한, tolerance는 허용 가능한 회귀 범위다.
    구형 문자열은 legacy=True로 남긴다.
    """
    if value is None or value == "" or value == []:
        return []
    if isinstance(value, (str, dict)):
        value = [value]
    if not isinstance(value, (list, tuple)):
        return [{"text": str(value), "metric": "", "budget": "",
                 "tolerance": "", "legacy": False}]
    out = []
    for item in value:
        if isinstance(item, dict):
            text = ""
            for key in _TEXT_KEYS:
                if item.get(key):
                    text = str(item[key]).strip()
                    break
            metric = str(item["metric"]).strip() if item.get("metric") \
                else ""
            out.append({
                "text": text or metric, "metric": metric,
                "budget": str(item["budget"]).strip()
                if item.get("budget") not in (None, "") else "",
                "tolerance": str(item["tolerance"]).strip()
                if item.get("tolerance") not in (None, "") else "",
                "legacy": False})
        else:
            text = str(item).strip()
            if text:
                out.append({"text": text, "metric": "", "budget": "",
                            "tolerance": "", "legacy": True})
    return out


def nonfunctional_texts(value):
    """표시용 비기능 문자열 목록. 구조 항목은 상한·허용 회귀 포함."""
    out = []
    for i in normalize_nonfunctional(value):
        if not i.get("text") and not i.get("metric"):
            continue
        text = i["text"] or i["metric"]
        bits = []
        if i.get("budget"):
            bits.append(f"상한 {i['budget']}")
        if i.get("tolerance"):
            bits.append(f"허용 회귀 {i['tolerance']}")
        if bits:
            text += " (" + "; ".join(bits) + ")"
        out.append(text)
    return out


def ac_text(ac):
    """AC 한 건의 사람이 읽는 한 줄 표현."""
    label = ac.get("id") or "AC-?"
    stype = ac.get("scenario_type")
    head = f"{label}({SCENARIO_TYPE_LABELS.get(stype, stype)})" \
        if stype else label
    if ac.get("format") == "scenario":
        body = (f"Given {ac.get('given', '')} / When {ac.get('when', '')} "
                f"/ Then {ac.get('then', '')}")
    else:
        body = "; ".join(ac.get("checklist") or [])
    links = []
    if ac.get("verifies"):
        links.append("verifies " + ", ".join(ac["verifies"]))
    if ac.get("verification"):
        links.append("verification " + ", ".join(ac["verification"]))
    if ac.get("interfaces"):
        links.append("interfaces " + ", ".join(ac["interfaces"]))
    return head + ": " + body + (f" [{'; '.join(links)}]" if links else "")


def acceptance_text(req):
    """REQ 수용 기준 전체 텍스트 (측정 가능성·모호 표현 검사용)."""
    acs = normalize_acceptance(req.get("acceptance"), req.get("id"))
    return " ".join(ac_text(ac) for ac in acs)


def declared_test_ids(req):
    """tests/test_cases에 선언된 테스트 ID 집합.

    tests는 {id: TEST-001, path: ...} 구조화가 기본형이고, 구형
    경로 문자열도 verification이 경로로 직접 가리키면 인정한다.
    """
    ids = set()
    for field in ("tests", "test_cases"):
        value = req.get(field)
        if isinstance(value, (str, dict)):
            value = [value]
        if not isinstance(value, (list, tuple)):
            continue
        for item in value:
            if isinstance(item, dict):
                if item.get("id"):
                    ids.add(str(item["id"]).strip())
                if item.get("path"):
                    ids.add(str(item["path"]).strip())
            elif str(item).strip():
                ids.add(str(item).strip())
    return ids


def bdd_decision(req):
    """bdd 판정 정규화: {decision, rationale, not_applicable} 또는 None."""
    raw = req.get("bdd")
    if raw is None or raw == "" or raw == {}:
        return None
    if isinstance(raw, str):
        return {"decision": raw.strip().lower(), "rationale": "",
                "not_applicable": {}}
    if not isinstance(raw, dict):
        return {"decision": None, "rationale": "", "not_applicable": {}}
    na = {}
    for item in raw.get("not_applicable_categories") or []:
        if isinstance(item, dict):
            category = normalize_category(
                item.get("category") or item.get("scenario_type"))
            reason = str(item.get("reason") or "").strip()
            if category:
                na[category] = reason
        elif isinstance(item, str):
            category = normalize_category(item)
            if category:
                na[category] = ""
    return {"decision": str(raw.get("decision") or "").strip().lower()
            or None,
            "rationale": str(raw.get("rationale") or "").strip(),
            "not_applicable": na}


# 관점: 핵심 여섯(기획/개발자/설계자/인프라/품질/보안)은 기존
# 건너뛰기+이유 기록 방식을 유지하고 기록을 강제하지 않는다.
# 조건부 네 관점(디자인/감리/데이터/운영)은 신호가 있을 때만
# 대표 질문을 돌리고 perspective_reviews 최소형 기록을 요구한다.
PERSPECTIVE_LABELS = {
    "planning": "기획", "developer": "개발자", "architect": "설계자",
    "infrastructure": "인프라", "quality": "품질", "security": "보안",
    "design": "디자인", "audit": "감리", "data": "데이터",
    "operations": "운영",
}
_PERSPECTIVE_ALIASES = {label: key for key, label in
                        PERSPECTIVE_LABELS.items()}
_PERSPECTIVE_ALIASES.update({
    "ux": "design", "디자인·ux": "design", "compliance": "audit",
    "감사": "audit", "감리·컴플라이언스": "audit", "ops": "operations",
    "운영·cs": "operations", "cs": "operations",
    "pm": "planning", "qa": "quality",
})
# 기계 검사용 신호 키워드. 인터뷰 신호 표(화면·개인정보·지표·수동 처리
# 등)보다 좁게 잡아 거짓 P1을 줄인다 — 키워드가 없다고 신호가 없는
# 것은 아니며, 진행자 판단이 우선한다. 화면·페이지는 단일 단어만으로
# 잡지 않는다 ("화면 없음"·"페이지당" 같은 부정·단위 문구의 거짓 신호
# 방지) — 구체 화면·페이지 이름이나 전환 같은 복합 문구만 신호다.
CONDITIONAL_SIGNALS = {
    "design": ("접근성", "오류 문구", "빈 상태", "디자인 시스템",
               "입력 폼", "화면 상태", "상태별 화면", "사용자 흐름",
               "반응형", "로딩 상태", "권한 없음 화면", "디자인 토큰",
               "관리자 화면", "어드민", "백오피스", "admin console",
               "로그인 페이지", "회원가입 페이지", "대시보드 화면",
               "화면 전환", "페이지 전환", "로그인 화면",
               "회원가입 화면", "대시보드 페이지", "메인 페이지",
               "메인 화면", "홈 화면", "상세 페이지", "상세 화면",
               "목록 페이지", "목록 화면", "설정 페이지", "설정 화면",
               "login page", "signup page", "sign-up page",
               "dashboard screen", "screen transition",
               "page transition", "home screen", "main page",
               "settings page", "detail page", "list page",
               "ux", "accessibility"),
    "audit": ("규제", "감사", "증적", "컴플라이언스", "법무",
              "직무 분리", "개인정보 보존", "개인정보 파기",
              "동의 철회", "compliance", "audit trail"),
    "data": ("지표 정의", "이벤트 스키마", "로그 분석", "데이터 품질",
             "분석 이벤트", "추천 모델", "ml 모델"),
    "operations": ("수동 처리", "고객 문의 대응", "장애 커뮤니케이션",
                   "운영 절차", "공지 기준", "수동 복구"),
}
REVIEW_STATUSES = ("reviewed", "not_applicable")
_NONE_ONLY_REASONS = {"없음", "해당 없음", "해당없음", "none", "n/a",
                      "na", "-"}


def normalize_perspective(value):
    if value is None:
        return None
    text = str(value).strip().lower()
    if text in PERSPECTIVE_LABELS:
        return text
    return _PERSPECTIVE_ALIASES.get(text) or _PERSPECTIVE_ALIASES.get(
        str(value).strip())


UX_DEPTH_ALIASES = {
    "simple": "simple", "간단": "simple", "간단 ux": "simple",
    "detailed": "detailed", "상세": "detailed", "상세 ux": "detailed",
    "not_applicable": "not_applicable", "해당 없음": "not_applicable",
    "해당없음": "not_applicable", "none": "not_applicable",
    "unset": "unset", "미정": "unset",
}


def _normalize_ux_depth_value(value):
    if isinstance(value, str):
        return UX_DEPTH_ALIASES.get(value.strip().lower())
    return None


_PRESET_BEGINNER_ALIASES = {"beginner", "초보자", "초보자 프리셋"}


def _is_beginner_preset(seed):
    interview = seed.get("interview") if isinstance(seed, dict) else None
    preset = interview.get("preset") if isinstance(interview, dict) else None
    return isinstance(preset, str) and \
        preset.strip().lower() in _PRESET_BEGINNER_ALIASES


def normalize_ux_depth(seed):
    """seed interview.ux_depth 정규화. 미지정은 unset.

    초보자 프리셋에서는 깊이를 묻지 않고 간단 UX(simple)로 접는다
    (_gate와 동일). 화면 없는 형태는 not_applicable을 명시한다.
    """
    interview = seed.get("interview") if isinstance(seed, dict) else None
    depth = interview.get("ux_depth") if isinstance(interview, dict) else None
    value = _normalize_ux_depth_value(depth) or "unset"
    if value == "unset" and _is_beginner_preset(seed):
        return "simple"
    return value


UX_DESIGN_SKILL_ALIASES = {
    "auto": "auto", "참고": "auto", "설치돼 있으면 참고": "auto",
    "none": "none", "내장": "none", "내장 질문": "none",
    "사용 안 함": "none", "사용안함": "none",
    "unset": "unset", "미정": "unset",
}
UX_DESIGN_SKILL_NAME_RE = re.compile(
    r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")


def _normalize_skill_ref(seed, key):
    interview = seed.get("interview") if isinstance(seed, dict) else None
    if not isinstance(interview, dict):
        return {"mode": "unset", "name": ""}
    mode = interview.get(key)
    mode = (UX_DESIGN_SKILL_ALIASES.get(mode.strip().lower(), "unset")
            if isinstance(mode, str) else "unset")
    if mode == "unset" and _is_beginner_preset(seed):
        mode = "auto"  # 프리셋에서는 묻지 않고 auto로 접는다 (_gate 동일)
    name = interview.get(key + "_name")
    name = name.strip() if isinstance(name, str) else ""
    if mode != "auto":
        name = ""
    return {"mode": mode, "name": name}


def normalize_ux_design_skill(seed):
    """seed interview.ux_design_skill(_name) 정규화 (_gate와 동일)."""
    return _normalize_skill_ref(seed, "ux_design_skill")


def normalize_frontend_design_skill(seed):
    """seed interview.frontend_design_skill(_name) 정규화."""
    return _normalize_skill_ref(seed, "frontend_design_skill")


CODE_MAP_TOOL_ALIASES = {
    "unset": "unset", "미정": "unset",
    "none": "none", "꺼짐": "none", "사용 안 함": "none",
    "사용안함": "none",
    "builtin": "builtin", "내장": "builtin", "내장 코드 지도": "builtin",
    "spannercg": "spannercg", "spanner-cg": "spannercg",
    "spannercg 조언": "spannercg",
}


def normalize_code_map_tool(seed):
    """seed interview.code_map_tool(_name) 정규화 (_gate와 동일).

    unset(기본 꺼짐)|none|builtin|spannercg(조언 전용, 없으면 내장
    폴백). name은 실제로 참고했을 때만 "spannercg".
    """
    interview = seed.get("interview") if isinstance(seed, dict) else None
    if not isinstance(interview, dict):
        return {"mode": "unset", "name": ""}
    mode = interview.get("code_map_tool")
    mode = (CODE_MAP_TOOL_ALIASES.get(mode.strip().lower(), "unset")
            if isinstance(mode, str) else "unset")
    name = interview.get("code_map_tool_name")
    name = name.strip().lower() if isinstance(name, str) else ""
    if mode != "spannercg" or name != "spannercg":
        name = ""
    return {"mode": mode, "name": name}


PRODUCT_KIND_ALIASES = {
    "game": "game", "게임": "game",
    "data-management": "data-management", "정보 관리": "data-management",
    "정보관리": "data-management", "데이터 관리": "data-management",
    "commerce": "commerce", "쇼핑/결제": "commerce",
    "쇼핑·결제": "commerce", "쇼핑": "commerce", "결제": "commerce",
    "content": "content", "콘텐츠/미디어": "content",
    "콘텐츠·미디어": "content", "콘텐츠": "content",
    "미디어": "content",
    "work-tool": "work-tool", "업무 도구": "work-tool",
    "업무도구": "work-tool",
    "community": "community", "커뮤니티": "community",
    "커뮤니티/소셜": "community", "소셜": "community",
    "education": "education", "교육": "education",
    "custom": "custom", "직접 입력": "custom", "직접입력": "custom",
    "기타": "custom",
    "unset": "unset", "미정": "unset",
}
PRODUCT_KIND_LABELS = {
    "game": "게임", "data-management": "정보 관리",
    "commerce": "쇼핑/결제", "content": "콘텐츠/미디어",
    "work-tool": "업무 도구", "community": "커뮤니티/소셜",
    "education": "교육", "custom": "직접 입력", "unset": "미정",
}


def normalize_product_kind(seed):
    """seed interview.product_kind(_detail) 정규화 (_gate와 동일)."""
    interview = seed.get("interview") if isinstance(seed, dict) else None
    if not isinstance(interview, dict):
        return {"kind": "unset", "detail": ""}
    kind = interview.get("product_kind")
    kind = (PRODUCT_KIND_ALIASES.get(kind.strip().lower(), "unset")
            if isinstance(kind, str) else "unset")
    detail = interview.get("product_kind_detail")
    detail = detail.strip() if isinstance(detail, str) else ""
    return {"kind": kind, "detail": detail}


def normalize_perspective_reviews(value):
    """perspective_reviews 최소형 정규화.

    항목은 {perspective, status, reason, requirements}만 허용하고,
    design 항목은 UX 깊이 depth(simple|detailed), 참고한 UX 설계
    스킬 skill(이름), UX 답변 ux_answers({flow, states, device,
    accessibility})를 함께 적을 수 있다.
    reviewer 등 그 외 필드는 raw에 남겨 검사가 거부하게 한다 —
    AI가 관점을 연기한 기록이 실제 승인으로 읽히면 안 된다.
    """
    if value is None:
        return []
    if not isinstance(value, (list, tuple)):
        return [{"perspective": None, "status": None, "reason": "",
                 "requirements": [], "extra_keys": [], "ux_answers": {},
                 "ux_answers_raw": None, "raw": value}]
    out = []
    for item in value:
        if not isinstance(item, dict):
            out.append({"perspective": None, "status": None, "reason": "",
                        "requirements": [], "extra_keys": [], "ux_answers": {},
                        "ux_answers_raw": None, "raw": item})
            continue
        perspective = normalize_perspective(item.get("perspective"))
        answers_raw = item.get("ux_answers")
        answers = {}
        if isinstance(answers_raw, dict):
            for key in ("flow", "states", "device", "accessibility"):
                value = answers_raw.get(key)
                if isinstance(value, str) and value.strip():
                    answers[key] = value.strip()
        allowed = {"perspective", "status", "reason", "requirements",
                   "depth", "skill"}
        if perspective == "design":
            allowed.add("ux_answers")
        out.append({
            "perspective": perspective,
            "perspective_raw": item.get("perspective"),
            "status": str(item.get("status") or "").strip().lower()
            or None,
            "reason": str(item.get("reason") or "").strip(),
            "requirements": _str_list(item.get("requirements")),
            "depth": _normalize_ux_depth_value(item.get("depth")),
            "depth_raw": item.get("depth"),
            "skill": (item.get("skill").strip()
                      if isinstance(item.get("skill"), str) else None),
            "skill_raw": item.get("skill"),
            "ux_answers": answers,
            "ux_answers_raw": answers_raw,
            "extra_keys": sorted(k for k in item if k not in allowed),
        })
    return out


def _signal_corpus(value):
    """신호 코퍼스: scope_out·기록 필드 자체는 신호로 세지 않는다."""
    parts = []
    if isinstance(value, dict):
        for k, v in value.items():
            if k in ("scope_out", "exclusions", "out_of_scope",
                     "perspective_reviews", "decisions",
                     "rejected_suggestions"):
                continue
            parts.append(_signal_corpus(v))
    elif isinstance(value, (list, tuple)):
        parts.extend(_signal_corpus(v) for v in value)
    elif value is not None:
        parts.append(str(value))
    return " ".join(parts)


def conditional_perspective_signals(seed):
    """조건부 관점 신호: {perspective: [걸린 키워드]}.

    디자인 관점은 키워드 외에 제품 방향 형태가 화면 있는 형태
    (SCREEN_FORMS: web/mobile-app/desktop)여도 신호다 — UX 인터뷰를
    진행하고 perspective_reviews에 design 기록을 남겨야 한다.
    화면 없는 형태(api/batch/cli/library)는 형태만으로 신호가 되지
    않으며, 건너뛴 사유는 not_applicable 기록으로 남길 수 있다.
    """
    corpus = _signal_corpus(seed).lower()
    out = {}
    for perspective, keywords in CONDITIONAL_SIGNALS.items():
        hit = [kw for kw in keywords if kw.lower() in corpus]
        if hit:
            out[perspective] = hit
    if isinstance(seed, dict):
        form = normalize_product_direction(
            seed.get("product_direction"))["form"]
        if form in SCREEN_FORMS:
            out.setdefault("design", []).append(
                f"제품 방향 형태 {form} (화면 있는 형태)")
        # 구성 단계에서 간단/상세 UX를 골랐으면 형태 기록이 없어도
        # 디자인 기록이 있어야 한다 (선택만 하고 질문을 건너뛰는 경로 차단).
        if normalize_ux_depth(seed) in ("simple", "detailed"):
            out.setdefault("design", []).append(
                f"선택한 UX 인터뷰 깊이 {normalize_ux_depth(seed)}")
    return out


def normalize_decisions(value):
    """decisions 결정 로그 정규화 (충돌·고비용 결정만 기록)."""
    if value is None:
        return []
    if not isinstance(value, (list, tuple)):
        return [{"id": None, "raw": value}]
    out = []
    for item in value:
        if not isinstance(item, dict):
            out.append({"id": None, "raw": item})
            continue
        dissent = []
        raw_dissent = item.get("dissent") or []
        if isinstance(raw_dissent, (str, dict)):
            raw_dissent = [raw_dissent]
        if isinstance(raw_dissent, (list, tuple)):
            for d in raw_dissent:
                if isinstance(d, dict):
                    dissent.append({
                        "perspective": normalize_perspective(
                            d.get("perspective")),
                        "perspective_raw": d.get("perspective"),
                        "note": str(d.get("note") or "").strip()})
                else:
                    dissent.append({"perspective": None,
                                    "perspective_raw": None,
                                    "note": str(d).strip()})
        out.append({
            "id": str(item["id"]).strip() if item.get("id") else None,
            "topic": str(item.get("topic") or "").strip(),
            "options": _str_list(item.get("options")),
            "decision": str(item.get("decision") or "").strip(),
            "rationale": str(item.get("rationale") or "").strip(),
            "decided_by": str(item.get("decided_by") or "").strip(),
            "dissent": dissent,
            "dissent_raw": item.get("dissent"),
        })
    return out


def bdd_signals(req):
    """이 REQ에 BDD 판정 기록이 필요한 신호 목록.

    제목·목적·여정·정책 규칙에서만 찾는다. exceptions/acceptance는
    모든 SRS에 있어 신호로 세면 전부 판정 대상이 되므로 제외한다.
    """
    parts = [str(req.get("title") or ""), str(req.get("purpose") or ""),
             str(req.get("journey") or "")]
    parts += [i["text"] for i in normalize_id_items(
        req.get("policy_rules"), "POL", req.get("id"))]
    corpus = " ".join(parts).lower()
    return [sig for sig in BDD_SIGNALS if sig.lower() in corpus]


_DRIVE_RE = re.compile(r"^[A-Za-z]:")


def _code_path_items(value):
    """code_paths 원본 항목 목록. 형식이 틀리면 None."""
    if value is None:
        return []
    if isinstance(value, str):
        return [value] if value.strip() else None
    if isinstance(value, (list, tuple)):
        return list(value)
    return None


def _normalize_code_path(item):
    text = str(item).strip().replace("\\", "/")
    while text.startswith("./"):
        text = text[2:]
    return text


def code_path_problems(value):
    """code_paths 형식 문제 목록. 없거나 올바르면 빈 목록.

    프로젝트 상대 경로만 허용한다. 절대 경로·상위 폴더 탈출(..)·
    빈 항목·문자열이 아닌 항목은 문제로 본다. 디렉터리 접두사는
    끝 슬래시로 적는다 (예: src/order/).
    """
    items = _code_path_items(value)
    if items is None:
        return [f"code_paths 형식이 올바르지 않습니다: {value!r}"]
    problems = []
    for item in items:
        if not isinstance(item, str) or not item.strip():
            problems.append(
                f"code_paths 항목이 빈 문자열이거나 문자열이 아닙니다: "
                f"{item!r}")
            continue
        text = _normalize_code_path(item)
        if text.startswith("/") or _DRIVE_RE.match(text):
            problems.append(
                f"code_paths에 절대 경로가 있습니다: {item!r} "
                "(프로젝트 상대 경로로 적으세요)")
        elif ".." in text.split("/"):
            problems.append(
                f"code_paths에 상위 폴더 탈출(..)이 있습니다: {item!r}")
    return problems


def normalize_code_paths(value):
    """code_paths 정규화: 상대 경로 목록 (중복 제거, 순서 유지).

    형식이 틀린 항목은 빼고 돌려준다. 문제 자체는
    code_path_problems로 따로 확인한다 (req_check P2).
    """
    items = _code_path_items(value)
    if not items:
        return []
    out = []
    for item in items:
        if not isinstance(item, str) or not item.strip():
            continue
        text = _normalize_code_path(item)
        if text.startswith("/") or _DRIVE_RE.match(text) \
                or ".." in text.split("/"):
            continue
        if text not in out:
            out.append(text)
    return out


def code_path_matches(code_path, changed_file):
    """code_paths 항목이 변경 파일에 걸리는지.

    파일 경로면 정확히 일치, 디렉터리 접두사(끝 슬래시 또는
    슬래시 없는 디렉터리명)면 그 아래 파일 전체에 걸린다.
    """
    entry = _normalize_code_path(code_path)
    changed = _normalize_code_path(changed_file)
    if changed == entry.rstrip("/"):
        return True
    return changed.startswith(entry.rstrip("/") + "/")


# RFP-SRS-인터페이스 계약-BDD 구조.
# RFP(planning, RFP-)가 왜·무엇을 만족해야 하는지의 단위,
# SRS(development, SRS-)가 서브 태스크 단위다. 구형 REQ-도 읽는다. SRS는 covers로
# RFP를 N:M으로 덮고(구 source_requirements와 합쳐 읽는다),
# modules로 담당 모듈을, owner/status/estimate로 담당·공정율을 갖는다.
# 최상위 interfaces가 서브 태스크 간 인터페이스 계약이다:
# 제공 모듈 -> 계약(IF-) -> 사용 모듈, 연산·이벤트마다
# 요청·응답·오류를 적는다. BDD 시나리오(AC format: scenario)는
# interfaces: [IF-...]로 계약을 검증할 뿐, BDD 자체가
# 인터페이스 정의는 아니다. interfaces/covers/modules가 없는
# 기존 seed는 그대로 동작한다 (하위호환).
INTERFACE_KINDS = ("operation", "event")


def covers_of(req):
    """SRS가 덮는 RFP ID 목록. covers+source_requirements 합집합."""
    out = []
    if not isinstance(req, dict):
        return out
    for field in ("source_requirements", "covers"):
        for ref in _str_list(req.get(field)):
            if ref not in out:
                out.append(ref)
    return out


def modules_of(req):
    """SRS 담당 모듈 목록 (modules 목록 또는 module 단수)."""
    if not isinstance(req, dict):
        return []
    out = []
    for field in ("modules", "module"):
        for name in _str_list(req.get(field)):
            if name not in out:
                out.append(name)
    return out


def _operation_list(value):
    if value is None:
        return []
    if isinstance(value, dict):
        value = [value]
    if not isinstance(value, (list, tuple)):
        return [{"name": "", "kind": None, "request": "",
                 "response": "", "errors": [], "raw": value}]
    out = []
    for item in value:
        if not isinstance(item, dict):
            out.append({"name": str(item).strip(), "kind": None,
                        "request": "", "response": "", "errors": [],
                        "raw": item})
            continue
        kind = str(item.get("kind") or item.get("type")
                   or "operation").strip().lower()
        kind = {"연산": "operation", "이벤트": "event"}.get(kind, kind)
        out.append({
            "name": str(item.get("name") or "").strip(),
            "kind": kind,
            "request": str(item.get("request") or "").strip(),
            "response": str(item.get("response") or "").strip(),
            "errors": _str_list(item.get("errors")
                                or item.get("error")),
        })
    return out


def normalize_interfaces(seed):
    """최상위 interfaces(인터페이스 계약) 정규화. 없으면 빈 목록."""
    value = seed.get("interfaces") if isinstance(seed, dict) else None
    if value is None:
        return []
    if isinstance(value, dict):
        value = [value]
    if not isinstance(value, (list, tuple)):
        return [{"id": None, "title": "", "provider_module": "",
                 "consumer_modules": [], "provider_srs": [],
                 "consumer_srs": [], "operations": [],
                 "code_paths": [], "raw": value}]
    out = []
    for item in value:
        if not isinstance(item, dict):
            out.append({"id": None, "title": str(item).strip(),
                        "provider_module": "", "consumer_modules": [],
                        "provider_srs": [], "consumer_srs": [],
                        "operations": [], "code_paths": [],
                        "raw": item})
            continue
        out.append({
            "id": str(item["id"]).strip() if item.get("id") else None,
            "title": str(item.get("title") or item.get("name")
                         or "").strip(),
            "provider_module": str(
                item.get("provider_module") or item.get("provider")
                or "").strip(),
            "consumer_modules": _str_list(
                item.get("consumer_modules")
                or item.get("consumer_module")
                or item.get("consumers")),
            "provider_srs": _str_list(item.get("provider_srs")),
            "consumer_srs": _str_list(item.get("consumer_srs")),
            "operations": _operation_list(item.get("operations")
                                          or item.get("operation")),
            "code_paths": normalize_code_paths(item.get("code_paths")),
            "code_paths_raw": item.get("code_paths"),
        })
    return out


def _requirements_of(seed):
    reqs = seed.get("requirements") if isinstance(seed, dict) else None
    if not isinstance(reqs, list):
        reqs = seed.get("tasks") if isinstance(seed, dict) else None
    if not isinstance(reqs, list):
        return []
    return [r for r in reqs if isinstance(r, dict) and r.get("id")]


def _estimate_weight(req):
    value = req.get("estimate")
    if isinstance(value, (int, float)) and not isinstance(value, bool) \
            and value > 0:
        return float(value)
    return 1.0


def rfp_progress(seed):
    """RFP별 공정율: 덮는 SRS 서브 태스크 estimate 가중.

    estimate가 숫자면 그 값, 아니면 1로 센다. SRS가 없으면
    total 0·rate 0.0이며, 없는 공정율을 추정하지 않는다.
    """
    reqs = _requirements_of(seed)
    subtasks = {}
    for req in reqs:
        if requirement_kind_of(req) != "development":
            continue
        for rfp_id in covers_of(req):
            subtasks.setdefault(rfp_id, []).append(req)
    out = []
    for req in reqs:
        if requirement_kind_of(req) != "planning":
            continue
        rid = str(req["id"])
        subs = subtasks.get(rid, [])
        total_weight = sum(_estimate_weight(r) for r in subs)
        done_weight = sum(_estimate_weight(r) for r in subs
                          if str(r.get("status") or "").strip().lower()
                          == "done")
        out.append({
            "id": rid, "title": str(req.get("title") or ""),
            "subtasks": [str(r["id"]) for r in subs],
            "done": sum(1 for r in subs
                        if str(r.get("status") or "").strip().lower()
                        == "done"),
            "total": len(subs),
            "rate": round(done_weight / total_weight, 4)
            if total_weight else 0.0,
        })
    return out


def bdd_scenarios_of(seed, interface_ids=None):
    """BDD 시나리오(AC scenario) 목록. interface_ids면 그 계약 연결만."""
    wanted = set(interface_ids) if interface_ids else None
    out = []
    for req in _requirements_of(seed):
        for ac in normalize_acceptance(req.get("acceptance"),
                                       req.get("id")):
            if ac.get("format") != "scenario":
                continue
            if wanted is not None and not (
                    wanted & set(ac.get("interfaces") or [])):
                continue
            out.append({"id": ac.get("id"), "req_id": str(req["id"]),
                        "scenario_type": ac.get("scenario_type"),
                        "given": ac.get("given", ""),
                        "when": ac.get("when", ""),
                        "then": ac.get("then", ""),
                        "interfaces": list(ac.get("interfaces") or []),
                        "verification": list(
                            ac.get("verification") or [])})
    return out


def contract_impact(seed, interface_ids):
    """계약 변경 영향: 영향 SRS·RFP·연결 BDD 시나리오 추적.

    영향 SRS는 provider_srs/consumer_srs, 제공·사용 모듈을 담당하는
    SRS(modules 일치), 그 계약을 검증하는 BDD 시나리오를 가진 SRS다.
    """
    wanted = [str(v).strip() for v in (interface_ids or [])
              if str(v).strip()]
    interfaces = {i["id"]: i for i in normalize_interfaces(seed)
                  if i.get("id")}
    reqs = _requirements_of(seed)
    by_id = {str(r["id"]): r for r in reqs}
    scenarios = bdd_scenarios_of(seed, wanted)
    srs_ids = []
    for if_id in wanted:
        item = interfaces.get(if_id)
        if not item:
            continue
        candidates = list(item["provider_srs"]) + list(
            item["consumer_srs"])
        modules = {item["provider_module"]} | set(
            item["consumer_modules"])
        modules.discard("")
        for req in reqs:
            if requirement_kind_of(req) == "development" and \
                    modules & set(modules_of(req)):
                candidates.append(str(req["id"]))
        candidates += [s["req_id"] for s in scenarios
                       if if_id in s["interfaces"]]
        for rid in candidates:
            if rid in by_id and rid not in srs_ids and \
                    requirement_kind_of(by_id[rid]) == "development":
                srs_ids.append(rid)
    srs_ids.sort()
    rfp_ids = []
    for rid in srs_ids:
        for ref in covers_of(by_id[rid]):
            if ref in by_id and ref not in rfp_ids:
                rfp_ids.append(ref)
    return {"interfaces": wanted, "srs": srs_ids,
            "rfp": sorted(rfp_ids), "bdd_scenarios": scenarios}



# 데이터베이스 설계. 최상위 database: {decision, reason, tables}.
# decision required면 tables 필수, not_applicable이면 reason 필수·
# tables 없음. decision이 없고 tables만 있으면 required로 본다.
# 테이블은 SRS(srs 필드)와 코드(code_paths·migrations path) 양쪽에
# 연결된다. SRS database_tables가 역연결이다.
DATABASE_DECISIONS = ("required", "not_applicable")
_DATABASE_DECISION_ALIASES = {
    "required": "required", "필요": "required",
    "not_applicable": "not_applicable", "해당 없음": "not_applicable",
    "해당없음": "not_applicable", "none": "not_applicable",
}


def _bool_value(value):
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.strip().lower() in ("true", "yes", "1", "예")
    return bool(value)


def _column_list(value):
    if value is None:
        return []
    if isinstance(value, dict):
        value = [value]
    if not isinstance(value, (list, tuple)):
        return [{"name": "", "type": "", "raw": value}]
    out = []
    for item in value:
        if not isinstance(item, dict):
            out.append({"name": str(item).strip(), "type": "",
                        "nullable": None, "primary_key": False,
                        "unique": False, "references": "",
                        "description": "", "raw": item})
            continue
        nullable = item.get("nullable")
        if nullable is None and item.get("not_null") is not None:
            nullable = not _bool_value(item.get("not_null"))
        out.append({
            "name": str(item.get("name") or "").strip(),
            "type": str(item.get("type") or "").strip(),
            "nullable": _bool_value(nullable)
            if nullable is not None else None,
            "primary_key": _bool_value(
                item.get("primary_key") or item.get("pk")),
            "unique": _bool_value(item.get("unique")),
            "references": str(item.get("references")
                              or item.get("foreign_key")
                              or item.get("fk") or "").strip(),
            "description": str(item.get("description")
                               or item.get("comment") or "").strip(),
        })
    return out


def _index_list(value):
    if value is None:
        return []
    if isinstance(value, dict):
        value = [value]
    if not isinstance(value, (list, tuple)):
        return [{"name": "", "columns": [], "unique": False,
                 "raw": value}]
    out = []
    for item in value:
        if not isinstance(item, dict):
            out.append({"name": str(item).strip(), "columns": [],
                        "unique": False, "raw": item})
            continue
        out.append({
            "name": str(item.get("name") or "").strip(),
            "columns": _str_list(item.get("columns")
                                 or item.get("column")),
            "unique": _bool_value(item.get("unique")),
        })
    return out


def _migration_list(value):
    if value is None:
        return []
    if isinstance(value, dict):
        value = [value]
    if not isinstance(value, (list, tuple)):
        return [{"id": None, "path": "", "description": "",
                 "rollback": "", "raw": value}]
    out = []
    for item in value:
        if not isinstance(item, dict):
            out.append({"id": None, "path": str(item).strip(),
                        "description": "", "rollback": "",
                        "raw": item})
            continue
        out.append({
            "id": str(item["id"]).strip() if item.get("id") else None,
            "path": str(item.get("path") or item.get("file")
                        or "").strip().replace("\\", "/"),
            "description": str(item.get("description")
                               or item.get("title") or "").strip(),
            "rollback": str(item.get("rollback") or "").strip(),
        })
    return out


def _retention_text(value):
    if isinstance(value, dict):
        bits = [str(value.get(k) or "").strip()
                for k in ("period", "duration", "action", "reason")]
        return " ".join(b for b in bits if b)
    return str(value or "").strip()


def normalize_database(seed):
    """최상위 database 정규화. 없으면 decision None·tables 빈 목록."""
    empty = {"decision": None, "decision_raw": None, "reason": "",
             "tables": [], "present": False, "raw": None}
    if not isinstance(seed, dict) or seed.get("database") is None:
        return empty
    value = seed.get("database")
    if isinstance(value, (list, tuple)):
        value = {"tables": list(value)}
    if not isinstance(value, dict):
        return {**empty, "present": True, "raw": value}
    tables_raw = value.get("tables")
    if tables_raw is None:
        tables_raw = value.get("table")
    if isinstance(tables_raw, dict):
        tables_raw = [tables_raw]
    tables = []
    if isinstance(tables_raw, (list, tuple)):
        for item in tables_raw:
            if not isinstance(item, dict):
                tables.append({
                    "id": None, "name": str(item).strip(), "title": "",
                    "purpose": "", "owner_module": "", "modules": [],
                    "srs": [], "columns": [], "primary_key": [],
                    "indexes": [], "retention": "", "code_paths": [],
                    "code_paths_raw": None, "migrations": [],
                    "raw": item})
                continue
            columns = _column_list(item.get("columns")
                                   or item.get("column"))
            primary_key = _str_list(item.get("primary_key")
                                    or item.get("pk"))
            for col in columns:
                if col.get("primary_key") \
                        and col["name"] not in primary_key:
                    primary_key.append(col["name"])
            modules = _str_list(item.get("modules")
                                or item.get("module"))
            owner_module = str(item.get("owner_module")
                               or item.get("owner") or "").strip()
            if owner_module and owner_module not in modules:
                modules.insert(0, owner_module)
            tables.append({
                "id": str(item["id"]).strip() if item.get("id") else None,
                "name": str(item.get("name") or item.get("table")
                            or "").strip(),
                "title": str(item.get("title") or "").strip(),
                "purpose": str(item.get("purpose")
                               or item.get("description") or "").strip(),
                "owner_module": owner_module or (modules[0]
                                                 if modules else ""),
                "modules": modules,
                "srs": _str_list(item.get("srs")
                                 or item.get("requirements")),
                "columns": columns,
                "primary_key": primary_key,
                "indexes": _index_list(item.get("indexes")
                                       or item.get("index")),
                "retention": _retention_text(
                    item.get("retention")
                    or item.get("retention_period")),
                "code_paths": normalize_code_paths(
                    item.get("code_paths")),
                "code_paths_raw": item.get("code_paths"),
                "migrations": _migration_list(item.get("migrations")
                                              or item.get("migration")),
            })
    decision_raw = value.get("decision")
    decision = _DATABASE_DECISION_ALIASES.get(
        str(decision_raw or "").strip().lower())
    if decision is None and tables:
        decision = "required"
    return {"decision": decision, "decision_raw": decision_raw,
            "reason": str(value.get("reason") or "").strip(),
            "tables": tables, "present": True,
            "tables_raw": tables_raw}


def database_tables_of(req):
    """SRS가 연결한 DB 테이블 ID 목록 (database_tables)."""
    if not isinstance(req, dict):
        return []
    return _str_list(req.get("database_tables")
                     or req.get("database_table"))


def table_schema_fingerprint(table):
    """스키마 변경 비교용 지문: 컬럼·키·인덱스·보관 기간."""
    cols = tuple(sorted(
        (c["name"], c["type"], c["nullable"], c["primary_key"],
         c["unique"], c["references"])
        for c in table.get("columns") or []))
    idx = tuple(sorted(
        (i["name"], tuple(i["columns"]), i["unique"])
        for i in table.get("indexes") or []))
    return (table.get("name") or "", cols,
            tuple(table.get("primary_key") or []), idx,
            table.get("retention") or "")


def database_impact(seed, table_ids):
    """DB 테이블 변경 영향: 영향 SRS·RFP 추적.

    영향 SRS는 테이블 srs, SRS database_tables 역연결, 소유 모듈을
    담당하는 SRS(modules 일치)다.
    """
    wanted = [str(v).strip() for v in (table_ids or [])
              if str(v).strip()]
    tables = {t["id"]: t for t in normalize_database(seed)["tables"]
              if t.get("id")}
    reqs = _requirements_of(seed)
    by_id = {str(r["id"]): r for r in reqs}
    srs_ids = []
    for db_id in wanted:
        table = tables.get(db_id)
        if not table:
            continue
        candidates = list(table["srs"])
        modules = set(table["modules"])
        for req in reqs:
            if requirement_kind_of(req) != "development":
                continue
            if db_id in database_tables_of(req) or \
                    modules & set(modules_of(req)):
                candidates.append(str(req["id"]))
        for rid in candidates:
            if rid in by_id and rid not in srs_ids and \
                    requirement_kind_of(by_id[rid]) == "development":
                srs_ids.append(rid)
    srs_ids.sort()
    rfp_ids = []
    for rid in srs_ids:
        for ref in covers_of(by_id[rid]):
            if ref in by_id and ref not in rfp_ids:
                rfp_ids.append(ref)
    return {"tables": wanted, "srs": srs_ids,
            "rfp": sorted(rfp_ids)}


def main(argv=None):
    """모듈 설명 출력 (라이브러리 모듈이라 --help만 지원)."""
    print("spec-seed 구조화 스키마 정규화 모듈 (v0.10.0).")
    print("acceptance 구조화 AC·POL/MET/EXC/TEST ID·BDD 판정 정규화를")
    print("req_check/render_specs/ralph_loop가 가져다 쓴다. 직접 실행할")
    print("작업은 없으며, 검사는 req_check.py를 실행하세요.")
    return 0


if __name__ == "__main__":
    sys.exit(main())


PRODUCT_FORMS = ("web", "mobile-app", "api", "batch", "cli", "library",
                 "desktop", "embedded", "other")
# 화면 있는 형태: UX 디자인 담당 인터뷰 대상. embedded는 화면 유무가
# 갈려 형태만으로는 신호로 보지 않는다 (키워드 신호·진행자 판단).
SCREEN_FORMS = ("web", "mobile-app", "desktop")
PRODUCT_ARCHITECTURES = ("monolith", "modular-monolith", "msa",
                         "serverless", "other")
_FORM_ALIASES = {"웹": "web", "앱": "mobile-app", "모바일 앱": "mobile-app",
                 "모바일앱": "mobile-app", "배치": "batch",
                 "라이브러리": "library", "데스크톱": "desktop",
                 "임베디드": "embedded", "기타": "other"}
_ARCH_ALIASES = {"모놀리식": "monolith", "모놀리스": "monolith",
                 "모듈러 모놀리식": "modular-monolith",
                 "모듈러모놀리식": "modular-monolith",
                 "마이크로서비스": "msa", "서버리스": "serverless",
                 "기타": "other"}
DEPLOYMENT_ENVIRONMENTS = ("on-premise", "cloud", "hybrid", "other")
DEPLOYMENT_RUNTIMES = ("vm", "container", "serverless", "managed",
                       "other")
_ENV_ALIASES = {"온프레미스": "on-premise", "온프렘": "on-premise",
                "onpremise": "on-premise", "on-prem": "on-premise",
                "클라우드": "cloud", "하이브리드": "hybrid",
                "기타": "other"}
_RUNTIME_ALIASES = {"컨테이너": "container", "서버리스": "serverless",
                    "관리형": "managed", "관리형 서비스": "managed",
                    "기타": "other"}


def normalize_product_direction(value):
    """product_direction 정규화: {form, architecture, rationale}.

    한국어 값도 읽을 때 영문 열거값으로 바꾼다. 알 수 없는 값은
    원문 그대로 남겨 req_check가 invalid로 경고하게 한다.
    """
    if not isinstance(value, dict):
        return {"form": None, "architecture": None, "rationale": "",
                "deployment": {"environment": None, "runtime": None,
                               "managed_services": [],
                               "existing_integration": ""},
                "raw": value}
    form = str(value.get("form") or "").strip()
    arch = str(value.get("architecture") or value.get("structure")
               or "").strip()
    return {
        "form": _FORM_ALIASES.get(form, form.lower()) or None,
        "form_raw": value.get("form"),
        "architecture": _ARCH_ALIASES.get(arch, arch.lower()) or None,
        "architecture_raw": value.get("architecture")
        or value.get("structure"),
        "rationale": str(value.get("rationale") or "").strip(),
        "deployment": _normalize_deployment(value.get("deployment")),
    }


def _normalize_deployment(value):
    if not isinstance(value, dict):
        return {"environment": None, "environment_raw": value,
                "runtime": None, "runtime_raw": None,
                "managed_services": [], "existing_integration": ""}
    env = str(value.get("environment") or "").strip()
    runtime = str(value.get("runtime") or "").strip()
    return {
        "environment": _ENV_ALIASES.get(env, env.lower()) or None,
        "environment_raw": value.get("environment"),
        "runtime": _RUNTIME_ALIASES.get(runtime, runtime.lower()) or None,
        "runtime_raw": value.get("runtime"),
        "managed_services": _str_list(value.get("managed_services")),
        "existing_integration": str(
            value.get("existing_integration") or "").strip(),
    }


# --- 검증 증거 레코드 (0.12.22 MVP) ---
# verify.sh 실행 자체가 reports/evidence.jsonl에 append하고, req_check가
# done 판정에 대조한다. 지문은 HEAD가 아니라 작업 트리 파일 내용 해시다:
# 검증 통과 -> 그대로 커밋해도 지문이 같고, 검증 후 파일을 고치면 달라진다.
# 증거 파일 자신과 .harness 기록은 지문에서 제외한다(기록이 지문을 바꾸면
# 자기참조로 항상 불일치한다).
EVIDENCE_REL_PATH = "reports/evidence.jsonl"
# 증거 파일 자신과 스펙/추적 메타는 지문에서 뺀다 (.harness/ 아래는
# tree_fingerprint의 startswith 검사가 따로 뺀다) — status를 done으로
# 표시하는 편집 자체가 pass 레코드를 낡게 만들면 "verify 후 done 표시"
# 순서가 항상 P2가 된다. 이 목록이 단일 원본이다: 생성 verify.sh의
# 임베드 지문 코드도 render_harness가 이 값을 그대로 주입하므로,
# 목록을 바꿀 때는 여기 한 곳만 고친다.
EVIDENCE_EXCLUDED = ("reports/evidence.jsonl", "spec-seed.yaml",
                     "tasks.yaml", "traceability.yaml")


def tree_fingerprint(project_dir):
    """작업 트리 지문(sha256:...) 또는 git 저장소가 아니면 None."""
    if not project_dir or not os.path.isdir(project_dir):
        return None
    try:
        out = subprocess.run(
            ["git", "-C", project_dir, "ls-files", "-co",
             "--exclude-standard", "-z"],
            capture_output=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return None
    if out.returncode != 0:
        return None
    paths = sorted(
        p.decode("utf-8", "surrogateescape")
        for p in out.stdout.split(b"\0") if p)
    digest = hashlib.sha256()
    for rel in paths:
        if rel in EVIDENCE_EXCLUDED or rel.startswith(".harness/"):
            continue
        full = os.path.join(project_dir, rel)
        digest.update(rel.encode("utf-8", "surrogateescape"))
        digest.update(b"\0")
        try:
            if os.path.islink(full):
                digest.update(b"link:")
                digest.update(os.readlink(full).encode(
                    "utf-8", "surrogateescape"))
            elif os.path.isfile(full):
                if os.access(full, os.X_OK):
                    digest.update(b"x")
                with open(full, "rb") as fh:
                    for chunk in iter(lambda: fh.read(65536), b""):
                        digest.update(chunk)
            else:
                digest.update(b"missing")
        except OSError:
            digest.update(b"unreadable")
        digest.update(b"\0")
    return "sha256:" + digest.hexdigest()


def load_evidence_records(project_dir):
    """reports/evidence.jsonl 레코드 목록. 없거나 깨진 줄은 건너뛴다."""
    if not project_dir:
        return []
    path = os.path.join(project_dir, EVIDENCE_REL_PATH)
    if os.path.islink(path) or not os.path.isfile(path):
        return []
    records = []
    try:
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    rec = json.loads(line)
                except ValueError:
                    continue
                if isinstance(rec, dict):
                    records.append(rec)
    except OSError:
        return []
    return records


def _evidence_id_set(rec, key):
    value = rec.get(key)
    if isinstance(value, list):
        return {str(v).strip() for v in value if str(v).strip()}
    if isinstance(value, str) and value.strip():
        return {value.strip()}
    return set()


def evidence_record_matches(req, rec):
    """레코드가 이 요구사항(SRS/SC/TEST 연결)을 가리키는지."""
    req_id = str(req.get("id") or "")
    if req_id and req_id in _evidence_id_set(rec, "srs"):
        return True
    sc_ids = {str(c.get("id")) for c in normalize_success_criteria(req)
              if isinstance(c, dict) and c.get("id")}
    if sc_ids & _evidence_id_set(rec, "sc"):
        return True
    if declared_test_ids(req) & _evidence_id_set(rec, "tests"):
        return True
    return False


def done_evidence_state(req, records, fingerprint):
    """done 증거 상태: ok | stale | unstructured | missing.

    ok: 지문이 현재 작업 트리와 같은 pass 레코드, 또는 CI 결과와
    연결된 PR(links.pr + links.ci). stale: 맞는 pass 레코드는 있으나
    지문이 달라 낡은 경우. unstructured: verify 자유 문자열
    또는 CI 없는 PR 링크만 있는 경우(구조화되지 않은 증거, P2).
    fingerprint가 None(git 없음)이면 지문 대조를 건너뛰고 pass
    레코드 존재만으로 ok로 본다(거짓 경고 금지).
    """
    links = req.get("links") if isinstance(req.get("links"), dict) else {}
    pr = str(links.get("pr") or req.get("pr_url") or "").strip()
    ci = str(links.get("ci") or req.get("ci_url") or "").strip()
    if pr and ci:
        return "ok"
    stale = False
    for rec in records or []:
        if str(rec.get("result") or "").strip().lower() != "pass":
            continue
        exit_code = rec.get("exit_code")
        if not ((type(exit_code) is int and exit_code == 0)
                or exit_code == "0"):
            continue
        if not evidence_record_matches(req, rec):
            continue
        rec_fp = str(rec.get("tree_fingerprint") or "").strip()
        if fingerprint is None or (rec_fp and rec_fp == fingerprint):
            return "ok"
        if rec_fp:
            stale = True
    if stale:
        return "stale"
    verify = str(req.get("verify") or "").strip()
    if pr or verify:
        return "unstructured"
    return "missing"
