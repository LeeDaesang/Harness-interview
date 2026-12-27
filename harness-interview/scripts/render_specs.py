#!/usr/bin/env python3
"""spec-seed.yaml → 스펙 문서 결정적 렌더.

생성: docs/requirements.md, docs/srs.md, docs/architecture.md
옵션: --tasks 로 SRS를 랄프 루프 작업 원장(tasks.yaml)으로 변환.
      --dry-run 은 만들 파일 목록만 출력하고 아무것도 쓰지 않는다 (게이트 검사는 수행).
      --diff 는 충돌 파일의 unified diff를 출력한다.
기존 파일은 덮어쓰지 않고 .new로 제안하며, 원본은 .harness-backup/<시각>/에 백업한다.
게이트: clarity로 재계산한 ambiguity ≤ 0.20, problem/scope clarity ≥ 0.80
(미달 시 거부, 선언값은 믿지 않음). 추가로 req_check P0/P1을 재검사해
차단한다 (PM 필드 누락은 기존 경고 수위 유지).

요구사항 PM (0.8.0): requirements에 owner/due(YYYY-MM-DD)/milestone/
estimate/status(todo|in-progress|in-review|done|blocked)를 적을 수 있다
(레거시 pending은 todo로 매핑, 필드 없으면 기존 동작).
PM 모드 결정 순서: spec-seed pm.mode > harness-seed pm.mode
(--harness-seed 또는 <project-dir>/harness-seed.yaml) > none.
report_path/overdue_warn_days는 spec-seed pm 값이 있으면 우선한다.
basic/full에서 must SRS의 owner/due/milestone 누락은 경고만 하고 렌더는
진행한다. full 모드는 spec-seed approval(approver/approved_at) 기록과 승인 외부
증거(spec approval.evidence 또는 harness-seed interview.approval_evidence
중 하나)가 없으면 렌더를 거부한다. YAML 입력은 _yaml_guard 상한(크기
1MiB/깊이 64/항목 100,000/문자열 100,000자, 앵커 폭주 포함)을 거친다. pm.mode != none이면 scripts/pm_report.py를, full이면
scripts/sync_issues.py도 함께 생성한다. 선택 연동 훅
.claude/hooks/execution_event.py는 기본 생성하지 않으며 구버전
생성본 잔존은 자동 삭제 없이 WARN만 한다.
렌더할 때마다 .harness/spec-snapshot.yaml에 요구사항 스냅샷을 저장한다
(이전 스냅샷은 spec-snapshot.prev.yaml로 밀어 둠 — pm_report --changes 기준).
모든 쓰기 경로(생성물·.new·백업·스냅샷)는 실경로 기준 프로젝트 안이어야
하며, 밖을 가리키는 symlink면 아무것도 쓰지 않고 거부한다.
"""
import argparse
import difflib
import json
import os
import shutil
import sys
import os as _os
sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
from _pyversion import ensure_python_version  # noqa: E402
ensure_python_version()
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _yaml_guard import load_yaml_file  # noqa: E402
import _spec_schema as schema  # noqa: E402
import req_check  # noqa: E402
from pathlib import Path
from _gate import (SPEC_DIM_MIN, SPEC_WEIGHTS, check_write_path, due_date_text,
                   evaluate,
                   normalize_pm, normalize_status, render_pm_script,
                   validate_approval, validate_approval_evidence,
                   validate_decisions, validate_perspective_reviews,
                   validate_pm_section,
                   validate_rejected_suggestions,
                   validate_requirements_pm)


class KoreanArgumentParser(argparse.ArgumentParser):
    def error(self, message):
        print(f"오류: 잘못된 인자입니다 ({message})", file=sys.stderr)
        self.print_usage(sys.stderr)
        sys.exit(2)


def yaml_str(value):
    """문자열을 YAML 이중따옴표 스칼라로 안전하게 인용한다 (따옴표/콜론 포함)."""
    return json.dumps(str(value), ensure_ascii=False)


def bullets(items):
    items = items or []
    if isinstance(items, (str, dict)):
        items = [items]
    return "\n".join(f"- {i['id']}: {i.get('text', '')}" if isinstance(i, dict) and i.get("id") else f"- {i}" for i in items) if items else "- (없음)"


def _requirements(seed):
    reqs = seed.get("requirements") or []
    if not isinstance(reqs, list):
        raise ValueError("spec-seed의 requirements는 리스트여야 합니다")
    for idx, req in enumerate(reqs, 1):
        if not isinstance(req, dict) or not req.get("id") or not req.get("title"):
            raise ValueError(f"spec-seed requirements[{idx}]에 id/title이 필요합니다")
    return reqs


def _requirement_kind(req):
    # 종류 정규화는 _spec_schema 단일 기준 (product=기획 등).
    return schema.requirement_kind_of(req)


def _source_requirements(req):
    # covers(SRS가 덮는 RFP)와 구 source_requirements 합집합.
    return schema.covers_of(req)


def _interface_lines(s):
    """인터페이스 계약 문서 줄. 계약이 없으면 빈 문자열."""
    interfaces = schema.normalize_interfaces(s)
    if not interfaces:
        return ""
    scenarios = {}
    for sc in schema.bdd_scenarios_of(s):
        for if_id in sc["interfaces"]:
            scenarios.setdefault(if_id, []).append(sc)
    sections = []
    for item in interfaces:
        flow = " → ".join(
            [item["provider_module"] or "(제공 모듈 미정)",
             item["id"] or "IF-?"]
            + (item["consumer_modules"] or ["(사용 모듈 미정)"]))
        lines = [f"### {item['id']} {item['title']}",
                 f"- 흐름: {flow}"]
        if item["provider_srs"]:
            lines.append("- 제공 SRS: " + ", ".join(item["provider_srs"]))
        if item["consumer_srs"]:
            lines.append("- 사용 SRS: " + ", ".join(item["consumer_srs"]))
        if item["code_paths"]:
            lines.append("- 관련 코드: " + ", ".join(item["code_paths"]))
        lines.append("- 연산·이벤트:")
        for op in item["operations"]:
            kind = "이벤트" if op["kind"] == "event" else "연산"
            lines.append(f"  - {op['name']} ({kind})")
            lines.append(f"    - 요청: {op['request']}")
            lines.append(f"    - 응답: {op['response']}")
            lines.append("    - 오류: " + "; ".join(op["errors"]))
        linked = scenarios.get(item["id"]) or []
        lines.append("- BDD 시나리오 (계약 검증):")
        if linked:
            for sc in linked:
                lines.append(
                    f"  - {sc['id']} ({sc['req_id']}): "
                    f"Given {sc['given']} / When {sc['when']} / "
                    f"Then {sc['then']}")
        else:
            lines.append("  - (연결된 BDD 시나리오 없음)")
        sections.append("\n".join(lines))
    return ("\n## 인터페이스 계약\n"
            "제공 모듈→계약→사용 모듈 흐름과 연산·이벤트별 "
            "요청·응답·오류다. BDD 시나리오는 이 계약을 검증할 뿐 "
            "계약 정의 자체가 아니다.\n\n"
            + "\n\n".join(sections) + "\n")


def _database_lines(s):
    """데이터베이스 설계 문서 줄. 설계가 없으면 빈 문자열."""
    db = schema.normalize_database(s)
    if not db["present"]:
        return ""
    if db["decision"] == "not_applicable":
        return ("\n## 데이터베이스 설계\n"
                f"- 해당 없음: {db['reason']}\n")
    if not db["tables"]:
        return ""
    sections = []
    for t in db["tables"]:
        lines = [f"### {t['id']} {t['name']} {t['title']}".rstrip(),
                 f"- 용도: {t['purpose']}",
                 f"- 소유 모듈: {t['owner_module']}",
                 "- 연결 SRS: " + (", ".join(t["srs"]) or "(없음)"),
                 f"- 기본 키: {', '.join(t['primary_key'])}",
                 f"- 보관 기간: {t['retention']}",
                 "- 컬럼:"]
        for c in t["columns"]:
            bits = [c["type"]]
            if c["primary_key"]:
                bits.append("PK")
            if c["unique"]:
                bits.append("unique")
            bits.append("nullable" if c["nullable"] else "not null")
            if c["references"]:
                bits.append(f"→ {c['references']}")
            lines.append(f"  - {c['name']} ({', '.join(bits)})")
        if t["indexes"]:
            lines.append("- 인덱스:")
            for i in t["indexes"]:
                lines.append(
                    f"  - {i['name']} ({', '.join(i['columns'])})"
                    + (" unique" if i["unique"] else ""))
        if t["code_paths"]:
            lines.append("- 관련 코드: " + ", ".join(t["code_paths"]))
        lines.append("- 마이그레이션:")
        for m in t["migrations"]:
            lines.append(f"  - {m['id']} {m['path']}: "
                         f"{m['description']} (롤백: {m['rollback']})")
        sections.append("\n".join(lines))
    return ("\n## 데이터베이스 설계\n"
            "테이블·컬럼·키·인덱스·보관 기간과 마이그레이션·코드 "
            "경로 연결이다. 스키마 변경은 새 마이그레이션 없이 "
            "하지 않는다.\n\n" + "\n\n".join(sections) + "\n")


def _pm_meta(req):
    """요구사항 PM 필드 한 줄 요약 (있는 것만)."""
    bits = []
    if req.get("owner"):
        bits.append(f"담당: {req['owner']}")
    if req.get("due"):
        bits.append(f"기한: {due_date_text(req['due'])}")
    if req.get("milestone"):
        bits.append(f"마일스톤: {req['milestone']}")
    if req.get("estimate") is not None:
        bits.append(f"추정: {req['estimate']}")
    if req.get("status"):
        bits.append(f"상태: {normalize_status(req['status'])}")
    return bits


def _perspective_decision_lines(s):
    """관점 검토 기록·결정 로그를 문서 줄로 (없으면 빈 문자열)."""
    parts = []
    reviews = schema.normalize_perspective_reviews(
        s.get("perspective_reviews"))
    if reviews:
        lines = []
        for item in reviews:
            label = schema.PERSPECTIVE_LABELS.get(
                item["perspective"], item.get("perspective_raw"))
            line = f"- {label}({item['perspective']}): {item['status']}"
            if item["reason"]:
                line += f" — {item['reason']}"
            if item["requirements"]:
                line += (" (requirements: "
                         + ", ".join(item["requirements"]) + ")")
            lines.append(line)
            for key, label_ko in (("flow", "화면 흐름"),
                                  ("states", "상태 화면"),
                                  ("device", "기기 대응"),
                                  ("accessibility", "접근성")):
                answer = (item.get("ux_answers") or {}).get(key)
                if answer:
                    lines.append(f"  - UX {label_ko}: {answer}")
        parts.append("## 관점 검토 기록 (perspective_reviews)\n"
                     + "\n".join(lines)
                     + "\n\n검토 기록은 실제 담당자 승인이 아니다. "
                       "승인은 approver/approval_evidence가 맡는다.")
    decisions = schema.normalize_decisions(s.get("decisions"))
    if decisions:
        lines = []
        for item in decisions:
            line = (f"- **{item['id']}** {item['topic']}: "
                    f"{item['decision']} (결정권자: {item['decided_by']})")
            if item["options"]:
                line += f"\n  - 선택지: {'; '.join(item['options'])}"
            if item["rationale"]:
                line += f"\n  - 근거: {item['rationale']}"
            for d in item["dissent"]:
                label = schema.PERSPECTIVE_LABELS.get(
                    d["perspective"], d.get("perspective_raw") or "반대")
                line += f"\n  - 반대 의견({label}): {d['note']}"
            lines.append(line)
        parts.append("## 결정 로그 (decisions)\n" + "\n".join(lines))
    return ("\n\n" + "\n\n".join(parts)) if parts else ""


def render_requirements(s):
    lines = []
    for r in _requirements(s):
        meta = [f"종류: {_requirement_kind(r)}",
                f"우선순위: {r.get('priority', '-')}"] + _pm_meta(r)
        sources = _source_requirements(r)
        if sources:
            meta.append("covers(source_requirements): " + ", ".join(sources))
        if schema.modules_of(r):
            meta.append("modules: " + ", ".join(schema.modules_of(r)))
        lines.append(f"- **{r['id']}** {r['title']} ({', '.join(meta)})")
    reqs = "\n".join(lines)
    rfp_lines = ""
    progress = schema.rfp_progress(s)
    if progress:
        rows = []
        for item in progress:
            rows.append(
                f"- **{item['id']}** {item['title']} — 공정율 "
                f"{item['rate'] * 100:.1f}% (SRS 완료 {item['done']}/"
                f"{item['total']}"
                + (f": {', '.join(item['subtasks'])}"
                   if item["subtasks"] else ": 연결된 SRS 없음")
                + ")")
        rfp_lines = ("\n## RFP-SRS 구조\n"
                     "RFP 요구사항이 RFP(왜·무엇을 만족해야 하는지), "
                     "SRS가 SRS 서브 태스크(담당·모듈·공정율)다. "
                     "SRS의 covers가 RFP를 N:M으로 덮고, 공정율은 "
                     "SRS estimate 가중이다.\n"
                     + "\n".join(rows) + "\n")
    direction = schema.normalize_product_direction(
        s.get("product_direction"))
    direction_lines = ""
    if direction["form"] or direction["architecture"]:
        dep = direction["deployment"]
        direction_lines = (
            f"\n## 제품 방향\n- 형태(form): {direction['form'] or '(미정)'}"
            f"\n- 구조(architecture): "
            f"{direction['architecture'] or '(미정)'}"
            f"\n- 배포 환경: {dep['environment'] or '(미정)'} / "
            f"{dep['runtime'] or '(미정)'}"
            + (f"\n- 관리형 서비스: {', '.join(dep['managed_services'])}"
               if dep["managed_services"] else "")
            + (f"\n- 기존 시스템 연동: {dep['existing_integration']}"
               if dep["existing_integration"] else "")
            + (f"\n- 근거: {direction['rationale']}"
               if direction["rationale"] else "") + "\n")
    return f"""# 요구사항 — {s.get('project', '')}{direction_lines}

## 문제
{s.get('problem', '')}

## 사용자
{bullets(s.get('users', []))}

## 범위
### 포함
{bullets(s.get('scope_in', []))}
### 범위 밖 (명시적 제외)
{bullets(s.get('scope_out', []))}

## 요구사항 목록
{reqs}
{rfp_lines}
## 가정
{bullets(s.get('assumptions', []))}

## 열린 질문
{bullets(s.get('open_questions', []))}{_perspective_decision_lines(s)}
"""


def render_srs(s):
    sections = []
    for r in _requirements(s):
        pm_lines = "".join(f"\n- {bit}" for bit in _pm_meta(r))
        source_line = ""
        sources = _source_requirements(r)
        if sources:
            source_line = ("\n- covers(source_requirements): " + ", ".join(sources))
        if schema.modules_of(r):
            source_line += ("\n- modules: "
                            + ", ".join(schema.modules_of(r)))
        clarity_lines = ""
        for label, field in (("목적", "purpose"),
                             ("성공 목표", "success_goal"),
                             ("성공 기준", "success_criteria"),
                             ("성공 지표", "success_metrics"),
                             ("제외 범위", "scope_out"),
                             ("여정", "journey"),
                             ("정책 규칙", "policy_rules"),
                             ("승인자", "approver"),
                             ("예외/오류 조건", "exceptions"),
                             ("기획 대응", "planning_trace"),
                             ("관련 코드", "code_paths"),
                             ("우선순위 근거", "priority_rationale"),
                             ("가정", "assumptions"),
                             ("열린 질문", "open_questions")):
            value = r.get(field)
            if value:
                prefix = {"success_metrics": "MET", "policy_rules": "POL",
                          "exceptions": "EXC"}.get(field)
                if field == "success_criteria":
                    text = "; ".join(schema.success_criteria_texts(r))
                elif prefix:
                    text = "; ".join(schema.id_item_texts(
                        value, prefix, r.get("id")))
                elif isinstance(value, list):
                    text = ", ".join(str(v) for v in value)
                else:
                    text = str(value)
                clarity_lines += f"\n- {label}: {text}"
        acs = schema.normalize_acceptance(r.get("acceptance"), r.get("id"))
        ac_lines = "\n".join(f"  - {schema.ac_text(ac)}" for ac in acs) \
            or "  - (미정)"
        bdd = schema.bdd_decision(r)
        bdd_line = ""
        if bdd:
            bdd_line = (f"\n- BDD 판정: {bdd['decision']}"
                        + (f" — {bdd['rationale']}" if bdd["rationale"]
                           else ""))
            if bdd["not_applicable"]:
                na = "; ".join(
                    f"{schema.SCENARIO_TYPE_LABELS.get(c, c)} 해당 없음"
                    + (f" ({reason})" if reason else "")
                    for c, reason in sorted(bdd["not_applicable"].items()))
                bdd_line += f"\n- BDD 범주 제외: {na}"
        sections.append(f"""### {r['id']} {r['title']}
- requirement_kind: {_requirement_kind(r)}
- 우선순위: {r.get('priority', '-')}{pm_lines}{source_line}{clarity_lines}{bdd_line}
- 수용 기준:
{ac_lines}""")
    return f"""# SRS — {s.get('project', '')}

RFP 요구사항(RFP)를 구현 단위로 쪼갠 SRS 서브 태스크 목록이다.
각 SRS는 covers로 RFP를 덮고 modules·담당·상태·추정으로
공정율을 낸다. SRS마다 성공 목표(success_goal)·성공 기준
(success_criteria, 제안은 [제안])을 가진다.
{_interface_lines(s)}{_database_lines(s)}
## SRS 서브 태스크
{chr(10).join(sections)}

## 비기능 요구사항
{bullets(schema.nonfunctional_texts(s.get('nonfunctional', [])))}
"""


def render_architecture(s):
    a = s.get("architecture") or {}
    infra_data = s.get("infrastructure") or {}
    if not isinstance(a, dict) or not isinstance(infra_data, dict):
        raise ValueError("spec-seed의 architecture/infrastructure는 맵이어야 합니다")
    labels = [("environment", "배포 환경"), ("network", "네트워크"), ("iac", "IaC"),
              ("cicd", "CI/CD"), ("observability", "관측성"), ("backup", "백업·재해복구"),
              ("cost", "비용 상한")]
    infra = "\n".join(f"- {label}: {infra_data.get(key, '(미정)')}" for key, label in labels)
    direction = schema.normalize_product_direction(
        s.get("product_direction"))
    direction_line = ""
    if direction["form"] or direction["architecture"]:
        dep = direction["deployment"]
        direction_line = (
            f"\n## 제품 방향\n- 형태(form): {direction['form'] or '(미정)'}"
            f"\n- 구조(architecture): "
            f"{direction['architecture'] or '(미정)'}"
            f"\n- 배포 환경: {dep['environment'] or '(미정)'} / "
            f"{dep['runtime'] or '(미정)'}"
            + (f"\n- 관리형 서비스: {', '.join(dep['managed_services'])}"
               if dep["managed_services"] else "")
            + (f"\n- 기존 시스템 연동: {dep['existing_integration']}"
               if dep["existing_integration"] else "")
            + (f"\n- 근거: {direction['rationale']}"
               if direction["rationale"] else "") + "\n")
    return f"""# 아키텍처 — {s.get('project', '')}{direction_line}

## 시스템 경계
{a.get('boundary', '')}

## 외부 연동
{bullets(a.get('integrations', []))}

## 데이터 소유권
{a.get('data', '')}

## 결정과 대안 (ADR 후보)
{bullets(a.get('decisions', []))}

## 인프라
{infra}
{_interface_lines(s)}{_database_lines(s)}"""


def render_tasks(s):
    lines = ["# 랄프 루프 작업 원장 — spec-seed SRS에서 생성",
             "# RFP 요구사항(requirement_kind: planning)는 구현 대상이 아니라",
             "# 원장에 넣지 않는다. 생애주기: 기획 승인 → SRS 파생",
             "# (source_requirements 연결) → SRS만 원장에서 실행.",
             "# status: todo | in-progress | in-review | done | blocked "
             "(구버전 pending은 읽을 때 todo로 매핑)",
             "tasks:"]
    for r in _requirements(s):
        if _requirement_kind(r) == "planning":
            continue
        lines.append(f"  - id: {yaml_str(r['id'])}")
        lines.append(f"    title: {yaml_str(r['title'])}")
        lines.append(f"    status: {normalize_status(r.get('status'))}")
        for field in ("owner", "milestone", "priority"):
            if r.get(field):
                lines.append(f"    {field}: {yaml_str(r[field])}")
        if r.get("due"):
            lines.append(f"    due: {yaml_str(due_date_text(r['due']))}")
        if r.get("estimate") is not None:
            estimate = r["estimate"]
            lines.append(f"    estimate: {estimate if isinstance(estimate, (int, float)) else yaml_str(estimate)}")
        lines.append("    attempts: 0")
        if r.get("acceptance"):
            lines += _yaml_value_lines("acceptance", r["acceptance"])
        depends = r.get("depends_on") or r.get("dependencies")
        if depends:
            if isinstance(depends, (str,)):
                depends = [depends]
            lines.append("    depends_on: [" +
                         ", ".join(yaml_str(d) for d in depends) + "]")
        for field in DASHBOARD_FIELDS:
            # depends_on은 위에서 dependencies 별칭까지 합쳐 한 번
            # 썼으므로 여기서 다시 쓰지 않는다 (중복 키 방지).
            # 스냅샷은 별도 기록이 없어 DASHBOARD_FIELDS로 남긴다.
            if field == "depends_on":
                continue
            if r.get(field) not in (None, "", [], {}):
                # 종류는 정규화해서 쓴다 (engineering→development).
                # 별칭 원문이 원장에 남으면 읽는 쪽마다 해석이 갈린다.
                value = _requirement_kind(r) \
                    if field == "requirement_kind" else r[field]
                lines += _yaml_value_lines(field, value)
    for field in ("perspective_reviews", "decisions", "interfaces",
                  "database"):
        if s.get(field):
            lines += _yaml_value_lines(field, s[field], indent="")
    return "\n".join(lines) + "\n"


SNAPSHOT_FIELDS = ("title", "priority", "owner", "due", "milestone",
                   "estimate", "status", "acceptance")
# 대시보드 표시 필드: render 산출물(tasks/snapshot)에도 전파해야
# 실제 흐름에서 그래프 파생 연결·PR 링크·차단 기간이 사라지지 않는다.
DASHBOARD_FIELDS = ("requirement_kind", "source_requirements",
                    "covers", "modules",
                    "purpose", "success_goal", "success_criteria",
                    "success_metrics", "scope_out",
                    "journey", "policy_rules", "approver", "exceptions",
                    "planning_trace", "priority_rationale", "bdd",
                    "code_paths", "database_tables",
                    "assumptions", "open_questions",
                    "links", "doc_url", "pr_url", "blocked_since",
                    "blocked_reason", "tests", "verify", "tdd_evidence",
                    "derived_from", "depends_on")


def _yaml_scalar(value):
    if isinstance(value, bool):
        return str(value).lower()
    if isinstance(value, (int, float)):
        return str(value)
    return yaml_str(value)


def _yaml_block_lines(value, indent):
    """값 블록을 YAML 줄로. indent는 이 블록의 들여쓰기 칸 수."""
    pad = " " * indent
    if isinstance(value, dict):
        if not value:
            return [pad + "{}"]
        lines = []
        for k, v in value.items():
            if isinstance(v, (dict, list, tuple)) and v:
                lines.append(f"{pad}{k}:")
                lines += _yaml_block_lines(v, indent + 2)
            elif isinstance(v, (list, tuple)):
                lines.append(f"{pad}{k}: []")
            elif isinstance(v, dict):
                lines.append(f"{pad}{k}: {{}}")
            else:
                lines.append(f"{pad}{k}: {_yaml_scalar(v)}")
        return lines
    if isinstance(value, (list, tuple)):
        if not value:
            return [pad + "[]"]
        lines = []
        for item in value:
            if isinstance(item, (dict, list, tuple)):
                sub = _yaml_block_lines(item, indent + 2)
                lines.append(pad + "- " + sub[0][indent + 2:])
                lines += sub[1:]
            else:
                lines.append(f"{pad}- {_yaml_scalar(item)}")
        return lines
    return [pad + _yaml_scalar(value)]


def _yaml_value_lines(field, value, indent="    "):
    """필드 값을 YAML 줄 목록으로 (맵/리스트/스칼라, 중첩 포함)."""
    base = len(indent)
    if isinstance(value, (dict, list, tuple)) and value:
        return [f"{indent}{field}:"] + _yaml_block_lines(value, base + 2)
    if isinstance(value, (list, tuple)):
        return [f"{indent}{field}: []"]
    if isinstance(value, dict):
        return [f"{indent}{field}: {{}}"]
    return [f"{indent}{field}: {_yaml_scalar(value)}"]

def render_snapshot(s, pm):
    """직전 스냅샷 YAML (결정적 — 같은 spec이면 같은 내용)."""
    lines = ["# harness-interview spec 스냅샷 — render_specs 실행 시점의 요구사항 기준선",
             "# pm_report.py --changes가 현재 spec-seed와 비교한다. 직접 편집하지 마세요.",
             f"project: {yaml_str(s.get('project', ''))}",
             f"pm_mode: {pm['mode']}",
             "requirements:"]
    for r in _requirements(s):
        lines.append(f"  - id: {yaml_str(r['id'])}")
        for field in SNAPSHOT_FIELDS:
            value = r.get(field)
            if value is None or value == "":
                continue
            if field == "status":
                value = normalize_status(value)
            elif field == "due":
                value = due_date_text(value)
            if field == "acceptance" and isinstance(
                    value, (list, dict)):
                lines += _yaml_value_lines(field, value)
            elif isinstance(value, (int, float)) and not isinstance(value, bool):
                lines.append(f"    {field}: {value}")
            else:
                lines.append(f"    {field}: {yaml_str(value)}")
        if not r.get("status"):
            lines.append("    status: todo")
        for field in DASHBOARD_FIELDS:
            if r.get(field) not in (None, "", [], {}):
                value = _requirement_kind(r) \
                    if field == "requirement_kind" else r[field]
                lines += _yaml_value_lines(field, value)
    for field in ("perspective_reviews", "decisions", "interfaces",
                  "database"):
        if s.get(field):
            lines += _yaml_value_lines(field, s[field], indent="")
    return "\n".join(lines) + "\n"


def save_snapshot(project_dir, content):
    """스냅샷 저장. 내용이 바뀌면 이전 스냅샷을 .prev로 밀어 둔다."""
    for rel in (".harness/spec-snapshot.yaml",
                ".harness/spec-snapshot.prev.yaml"):
        problem = check_write_path(project_dir, rel, "스냅샷 경로")
        if problem:
            raise ValueError(problem)
    snap_dir = os.path.join(project_dir, ".harness")
    snap_path = os.path.join(snap_dir, "spec-snapshot.yaml")
    prev_path = os.path.join(snap_dir, "spec-snapshot.prev.yaml")
    os.makedirs(snap_dir, exist_ok=True)
    if os.path.exists(snap_path):
        with open(snap_path, encoding="utf-8", errors="ignore") as f:
            old = f.read()
        if old == content:
            print(f"{'KEEP (동일)':14s} .harness/spec-snapshot.yaml")
            return
        with open(prev_path, "w", encoding="utf-8", newline="\n") as f:
            f.write(old)
        print(f"{'SNAPSHOT':14s} .harness/spec-snapshot.prev.yaml (이전 기준선 보관)")
    with open(snap_path, "w", encoding="utf-8", newline="\n") as f:
        f.write(content)
    print(f"{'SNAPSHOT':14s} .harness/spec-snapshot.yaml (요구사항 기준선 갱신)")


def resolve_pm(seed, project_dir, harness_seed_arg):
    """PM 모드 결정: spec-seed pm.mode > harness-seed pm.mode > none.

    (pm dict, warnings) 반환. harness-seed 자동 탐색 실패는 경고 후 무시하고,
    --harness-seed로 명시한 파일이 없거나 깨졌으면 ValueError.
    """
    warnings = []
    spec_pm = seed.get("pm") if isinstance(seed.get("pm"), dict) else {}
    harness_pm = {}
    harness_evidence = None
    harness_path = harness_seed_arg or os.path.join(project_dir, "harness-seed.yaml")
    if harness_seed_arg and not os.path.exists(harness_path):
        raise ValueError(f"harness-seed 파일이 없습니다: {harness_path}")
    if os.path.exists(harness_path):
        try:
            harness_seed = load_yaml_file(harness_path)
            if isinstance(harness_seed, dict):
                if isinstance(harness_seed.get("pm"), dict):
                    harness_pm = harness_seed["pm"]
                interview = harness_seed.get("interview")
                if isinstance(interview, dict):
                    harness_evidence = interview.get("approval_evidence")
        except Exception as e:
            if harness_seed_arg:
                raise ValueError(f"harness-seed YAML 파싱 오류: {harness_path} ({e})")
            warnings.append(f"{harness_path}를 읽지 못해 PM 모드 폴백을 건너뜁니다 ({e})")
    merged = dict(harness_pm)
    merged.update({k: v for k, v in spec_pm.items() if v is not None})
    if "mode" not in spec_pm and "mode" in harness_pm:
        merged["mode"] = harness_pm["mode"]
    return normalize_pm(merged), warnings, merged, harness_evidence


def load_seed(path):
    if not os.path.exists(path):
        raise ValueError(f"spec-seed 파일이 없습니다: {path}")
    if not os.path.isfile(path):
        raise ValueError(f"spec-seed 경로가 파일이 아닙니다: {path}")
    try:
        seed = load_yaml_file(path)
    except OSError as e:
        raise ValueError(f"spec-seed를 읽을 수 없습니다: {path} ({e.strerror or e})")
    except Exception as e:  # PyYAML/_yaml_lite 파싱 오류 모두 한국어로 감싼다
        raise ValueError(f"spec-seed YAML 파싱 오류: {path} ({e})")
    if seed is None:
        seed = {}
    if not isinstance(seed, dict):
        raise ValueError("spec-seed 최상위는 맵이어야 합니다")
    return seed


def main(argv=None):
    ap = KoreanArgumentParser(
        description="spec-seed → 스펙 문서 렌더 "
                    "(기존 파일은 .new 제안 + .harness-backup 백업)")
    ap.add_argument("seed", help="spec-seed.yaml 경로")
    ap.add_argument("--project-dir", default=".", help="생성 대상 프로젝트 디렉터리")
    ap.add_argument("--tasks", action="store_true", help="tasks.yaml 작업 원장도 생성")
    ap.add_argument("--dry-run", action="store_true",
                    help="만들 파일 목록만 출력 (게이트 검사는 그대로 수행, 쓰기/백업 없음)")
    ap.add_argument("--diff", action="store_true",
                    help="충돌 파일의 unified diff 출력")
    ap.add_argument("--harness-seed",
                    help="PM 모드 폴백용 harness-seed 경로 "
                         "(기본: <project-dir>/harness-seed.yaml이 있으면 읽음)")
    args = ap.parse_args(argv)

    try:
        seed = load_seed(args.seed)
        if os.path.exists(args.project_dir) and not os.path.isdir(args.project_dir):
            raise ValueError(f"프로젝트 경로가 디렉터리가 아닙니다: {args.project_dir}")
        interview = seed.get("interview") or {}
        if not isinstance(interview, dict):
            raise ValueError("spec-seed의 interview는 맵이어야 합니다")
        # interview.mode 원본은 harness-seed지만 spec-seed에 적힌
        # 경우에도 잘못된 값은 조용히 통과시키지 않는다 (R-3).
        if "mode" in interview:
            from _gate import _INTERVIEW_MODE_ALIASES
            mode_value = interview.get("mode")
            if not isinstance(mode_value, str) or \
                    mode_value.strip().lower() not in \
                    _INTERVIEW_MODE_ALIASES:
                raise ValueError(
                    "spec-seed interview.mode 값이 올바르지 않습니다: "
                    f"{mode_value!r} (easy|expert 또는 쉬운/전문가만 "
                    "허용. 모드 원본은 harness-seed interview.mode입니다)")
        if "ux_depth" in interview:
            from _gate import _UX_DEPTH_ALIASES
            ux_value = interview.get("ux_depth")
            if not isinstance(ux_value, str) or \
                    ux_value.strip().lower() not in _UX_DEPTH_ALIASES:
                raise ValueError(
                    "spec-seed interview.ux_depth 값이 올바르지 않습니다: "
                    f"{ux_value!r} (simple(간단 UX)|detailed(상세 UX)|"
                    "not_applicable만 허용)")
        for _key in ("ux_design_skill", "frontend_design_skill"):
            if _key in interview or (_key + "_name") in interview:
                from _gate import ux_design_skill_problems
                _problems = [p for p in ux_design_skill_problems(interview)
                             if _key in p]
                if _problems:
                    raise ValueError(
                        "spec-seed " + "; ".join(_problems))
        if "code_map_tool" in interview or \
                "code_map_tool_name" in interview:
            from _gate import code_map_tool_problems
            _problems = code_map_tool_problems(interview)
            if _problems:
                raise ValueError("spec-seed " + "; ".join(_problems))
        if "product_kind" in interview or \
                "product_kind_detail" in interview:
            from _gate import product_kind_problems
            _problems = product_kind_problems(interview)
            if _problems:
                raise ValueError("spec-seed " + "; ".join(_problems))
        # 선언 ambiguity를 믿지 않고 clarity×weight로 재계산해 판정한다.
        open_q = seed.get("open_questions") or interview.get("open_questions")
        ambiguity, gate_errors, gate_warnings = evaluate(
            interview.get("clarity"), SPEC_WEIGHTS, SPEC_DIM_MIN, open_q)
        for w in gate_warnings:
            print("WARN:", w)
        if gate_errors:
            for e in gate_errors:
                print("ERROR:", e)
            print("오류: 게이트 미달 — 스펙 인터뷰를 계속하세요. "
                  "(선언 ambiguity가 아니라 재계산값 기준)", file=sys.stderr)
            return 1
        declared = interview.get("ambiguity")
        if declared is not None and ambiguity is not None and \
                isinstance(declared, (int, float)) and abs(declared - ambiguity) > 0.02:
            print(f"WARN: 선언 ambiguity({declared})와 재계산값({ambiguity:.2f}) "
                  "불일치 — 재계산값이 기준입니다")
        print(f"ambiguity = {ambiguity:.2f} (gate ≤ 0.20, 재계산) — 게이트 통과")

        # --- 요구사항 PM 검증 ---
        pm, pm_resolve_warnings, pm_raw, harness_evidence = resolve_pm(
            seed, args.project_dir, args.harness_seed)
        for w in pm_resolve_warnings:
            print("WARN:", w)
        pm_errors = []
        section = seed.get("pm")
        if section is not None and not isinstance(section, dict):
            pm_errors.append("타입 오류: pm은(는) 맵이어야 합니다")
        # 결정된 pm 값(spec 우선, harness 폴백) 전체를 검증한다
        section_errors, section_warnings = validate_pm_section(pm_raw)
        for w in section_warnings:
            print("WARN:", w)
        pm_errors += section_errors
        pm_errors = list(dict.fromkeys(pm_errors))
        req_errors, req_warnings = validate_requirements_pm(
            _requirements(seed), pm["mode"])
        pm_errors += req_errors
        pm_errors += validate_rejected_suggestions(
            seed.get("rejected_suggestions"))
        pm_errors += validate_perspective_reviews(
            seed.get("perspective_reviews"),
            {str(r["id"]) for r in _requirements(seed)})
        pm_errors += validate_decisions(seed.get("decisions"))
        for w in req_warnings:
            print("WARN:", w)
        if pm_errors:
            for e in pm_errors:
                print("ERROR:", e)
            print("오류: PM 필드 검증 실패 — 위 항목을 고친 뒤 다시 실행하세요.",
                  file=sys.stderr)
            return 2
        approval = seed.get("approval")
        if approval is not None:
            approval_problems = validate_approval(approval)
            if approval_problems and pm["mode"] != "full":
                for p in approval_problems:
                    print(f"WARN: approval 기록 확인 필요: {p}")
        if pm["mode"] == "full":
            # 승인 게이트: full 모드는 승인 기록+외부 증거 없이는 거부한다.
            # 증거는 spec approval.evidence 또는 harness-seed
            # interview.approval_evidence 중 한 곳이면 된다.
            approval_problems = validate_approval(approval)
            spec_evidence = approval.get("evidence") if isinstance(
                approval, dict) else None
            evidence_ok = (
                spec_evidence is not None
                and not validate_approval_evidence(
                    spec_evidence, "approval.evidence")) or (
                harness_evidence is not None
                and not validate_approval_evidence(harness_evidence))
            if not evidence_ok and not any(
                    "evidence" in p for p in approval_problems):
                approval_problems.append(
                    "승인 외부 증거(approval_evidence)가 없습니다 — "
                    "spec-seed approval.evidence 또는 harness-seed "
                    "interview.approval_evidence에 {type: pr, ref: ...}를 "
                    "기록하세요 (seed 안 승인 기록만으로는 부족합니다)")
            if approval_problems:
                for p in approval_problems:
                    print(f"ERROR: 승인 게이트 (pm.mode=full): {p}")
                print("오류: full 모드는 spec-seed approval "
                      "{approver, approved_at, scope} 기록과 승인 외부 증거"
                      "(approval_evidence)가 있어야 렌더할 수 있습니다. "
                      "승인 후 기록하거나 pm.mode를 basic으로 낮추세요.",
                      file=sys.stderr)
                return 1
            print(f"승인 게이트 통과: approver={approval.get('approver')} "
                  f"approved_at={approval.get('approved_at')}")
        print(f"pm.mode = {pm['mode']} "
              f"(report_path={pm['report_path']}, "
              f"overdue_warn_days={pm['overdue_warn_days']})")

        # 스펙 확정 게이트 재검사: req_check P0/P1이 있으면 렌더하지
        # 않는다. clarity 자기채점만으로 본문 없는 스펙이 문서가 되는
        # 경로를 막는다 (P2는 기존대로 경고 수준이라 차단하지 않음).
        # pm-field-missing은 기존 정책대로 경고만 한다 (must SRS PM
        # 필드 누락은 렌더 거부 사유가 아니라는 수위 유지).
        # 프로젝트 폴더를 아는 호출 경로라 경로 실재(P2)와 고위험
        # 감리 기록 강제(P1)까지 자동으로 검사한다.
        harness_seed = req_check._load_harness_seed(
            args.harness_seed, args.seed, args.project_dir)
        recheck = req_check.check(
            seed, pm["mode"], project_dir=args.project_dir,
            harness_seed=harness_seed)
        for f in recheck:
            if f["severity"] == "P2" and f["code"] in (
                    "test-path-missing", "code-path-missing",
                    "done-evidence-missing", "clarity-evidence-missing",
                    "acceptance-legacy-format"):
                print(f"WARN: req_check P2 [{f['code']}] {f['message']}")
        blocking = [f for f in recheck
                    if f["severity"] in ("P0", "P1")
                    and f["code"] != "pm-field-missing"]
        if blocking:
            for f in blocking:
                print(f"ERROR: req_check {f['severity']} [{f['code']}] "
                      f"{f['message']}")
                print(f"  권고: {f['recommendation']}")
            print("오류: req_check P1 재검사 실패 — 스펙 확정 게이트를 "
                  "통과하지 못해 렌더를 거부합니다. 위 항목을 고친 뒤 "
                  "다시 실행하세요.", file=sys.stderr)
            return 1

        files = {
            "docs/requirements.md": render_requirements(seed),
            "docs/srs.md": render_srs(seed),
            "docs/architecture.md": render_architecture(seed),
        }
        if args.tasks:
            files["tasks.yaml"] = render_tasks(seed)
        if pm["mode"] != "none":
            files["scripts/pm_report.py"] = render_pm_script(
                "pm_report_template.py", pm)
            if pm["nag_on_start"] != "off":
                files["scripts/nag_on_start.py"] = render_pm_script(
                    "nag_on_start_template.py", pm)
        if pm["mode"] == "full":
            files["scripts/sync_issues.py"] = render_pm_script(
                "sync_issues_template.py", pm)
        for rel, marker, needed in (
                ("scripts/pm_report.py",
                 "harness-interview가 프로젝트 scripts/pm_report.py로 생성",
                 pm["mode"] != "none"),
                ("scripts/sync_issues.py",
                 "harness-interview가 프로젝트 scripts/sync_issues.py로 생성",
                 pm["mode"] == "full"),
                ("scripts/dashboard_on_start.py",
                 "harness-interview가 프로젝트 scripts/dashboard_on_start.py로 생성",
                 False),  # v0.9.7 자동 열기 제거 — 잔존 감지 전용
                ("scripts/nag_on_start.py",
                 "harness-interview가 프로젝트 scripts/nag_on_start.py로 생성",
                 pm["mode"] != "none" and pm["nag_on_start"] != "off"),
                (".claude/hooks/execution_event.py",
                 "harness-interview가 .claude/hooks/execution_event.py로 생성",
                 False)):  # 기본 생성 중단 — 잔존 감지 전용
            stale = os.path.join(args.project_dir, rel)
            if not needed and os.path.exists(stale) and marker in Path(stale).read_text(encoding="utf-8", errors="ignore"):
                if rel == "scripts/dashboard_on_start.py":
                    print("WARN: 대시보드 세션 시작 자동 열기 잔존 감지: "
                          "기존 scripts/dashboard_on_start.py가 남아 "
                          "있습니다 — v0.9.7부터 자동 최신화/열기를 하지 "
                          "않습니다. 자동 삭제하지 않으니 직접 지우고, "
                          "SessionStart 훅 배선이 있으면 함께 제거하세요 "
                          "(doctor가 잔존을 FAIL로 표시합니다).")
                elif rel == ".claude/hooks/execution_event.py":
                    print("WARN: 기존 .claude/hooks/execution_event.py가 "
                          "남아 있습니다 — 이제 기본 생성하지 않는 선택 "
                          "연동 훅입니다. 자동 삭제하지 않으니 쓰지 "
                          "않으면 직접 지우세요 (doctor는 잔존을 WARN으로만 "
                          "표시합니다).")
                else:
                    print(f"WARN: pm.mode={pm['mode']}인데 기존 {rel}가 남아 있습니다. "
                          "자동 삭제하지 않으니 필요 없으면 직접 지우세요 "
                          "(doctor가 불일치로 표시합니다).")

        # 쓰기 전 전체 경로 실경로 검사 (하나라도 밖 symlink면 무쓰기 거부)
        write_targets = []
        for rel in files:
            write_targets += [(rel, "생성 파일 경로"),
                              (rel + ".new", ".new 제안 경로")]
        write_targets += [(".harness-backup", "백업 디렉터리 경로"),
                          (".harness/spec-snapshot.yaml", "스냅샷 경로"),
                          (".harness/spec-snapshot.prev.yaml", "스냅샷 경로")]
        path_problems = [check_write_path(args.project_dir, rel, label)
                         for rel, label in write_targets]
        path_problems = [x for x in path_problems if x]
        if path_problems:
            for problem in dict.fromkeys(path_problems):
                print(f"ERROR: {problem}", file=sys.stderr)
            return 2
        backup_stamp = time.strftime("%Y%m%d-%H%M%S")
        proposed_new = []
        for rel, content in files.items():
            dest = os.path.join(args.project_dir, rel)
            action = "NEW"
            original = dest
            if os.path.exists(dest):
                with open(dest, encoding="utf-8", errors="ignore") as f:
                    old = f.read()
                if old == content:
                    action = "KEEP (동일)"
                elif rel in ("scripts/pm_report.py", "scripts/sync_issues.py",
                             "scripts/nag_on_start.py") \
                        and (f"harness-interview가 프로젝트 {rel}로 생성" in old
                             or f"harness-interview가 {rel}로 생성" in old):
                    # 생성 스크립트는 PM 모드/설정 변경 시 직접 갱신한다
                    # (사용자가 쓴 파일이면 마커가 없어 .new 제안으로 간다).
                    action = "UPDATE"
                    if not args.dry_run:
                        backup_dir = os.path.join(args.project_dir,
                                                  ".harness-backup", backup_stamp)
                        backup_dest = os.path.join(backup_dir, rel)
                        problem = check_write_path(
                            args.project_dir, backup_dest, "백업 경로")
                        if problem:
                            raise ValueError(problem)
                        os.makedirs(os.path.dirname(backup_dest) or ".",
                                    exist_ok=True)
                        if not os.path.exists(backup_dest):
                            shutil.copy2(original, backup_dest)
                else:
                    action, dest = "PROPOSE .new", dest + ".new"
                    proposed_new.append(rel)
                    if args.diff:
                        print("".join(difflib.unified_diff(
                            old.splitlines(keepends=True),
                            content.splitlines(keepends=True),
                            fromfile=rel, tofile=rel + ".new")), end="")
                    if not args.dry_run:
                        backup_dir = os.path.join(args.project_dir,
                                                  ".harness-backup", backup_stamp)
                        backup_dest = os.path.join(backup_dir, rel)
                        counter = 1
                        while os.path.exists(backup_dest):
                            backup_dest = os.path.join(
                                backup_dir, f"{rel}.{counter}")
                            counter += 1
                        os.makedirs(os.path.dirname(backup_dest) or ".",
                                    exist_ok=True)
                        shutil.copy2(original, backup_dest)
                        print(f"{'BACKUP':14s} "
                              f"{os.path.relpath(backup_dest, args.project_dir)}")
            print(f"{action:14s} {rel}")
            if args.dry_run:
                continue
            if action.startswith("KEEP"):
                if rel in ("scripts/pm_report.py", "scripts/sync_issues.py",
                           "scripts/nag_on_start.py") \
                        and not os.access(dest, os.X_OK):
                    os.chmod(dest, 0o755)
                continue
            os.makedirs(os.path.dirname(dest) or ".", exist_ok=True)
            with open(dest, "w", encoding="utf-8", newline="\n") as f:
                f.write(content)
            if rel in ("scripts/pm_report.py", "scripts/sync_issues.py",
                       "scripts/nag_on_start.py") \
                    and dest.endswith(".py"):
                os.chmod(dest, 0o755)
        if args.dry_run:
            print(f"{'SNAPSHOT':14s} .harness/spec-snapshot.yaml (dry-run이라 저장 안 함)")
        elif proposed_new:
            # .new 제안이 아직 적용되지 않았는데 스냅샷 기준선을 먼저
            # 이동하면 변경 이력이 틀어진다. 적용 후 재렌더에서 갱신한다.
            print(f"{'SNAPSHOT 보류':14s} .harness/spec-snapshot.yaml "
                  f"(.new 미적용: {', '.join(proposed_new)} — 적용 후 "
                  "재렌더하면 기준선이 갱신됩니다)")
        else:
            save_snapshot(args.project_dir, render_snapshot(seed, pm))
    except ValueError as e:
        print(f"오류: {e}", file=sys.stderr)
        return 2
    except OSError as e:
        print(f"오류: 파일을 쓸 수 없습니다: {e.filename or args.project_dir} "
              f"({e.strerror or e})", file=sys.stderr)
        return 2
    print("dry-run 완료 — 적용하려면 --dry-run 없이 다시 실행하세요."
          if args.dry_run else "스펙 문서 생성 완료.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
