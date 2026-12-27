#!/usr/bin/env python3
"""인터뷰 시작용 harness-seed.yaml + .harness/interview-state.yaml 초기화.

기존 파일은 덮어쓰지 않는다. clarity는 전부 0에서 시작해 인터뷰로 채운다.
scan_repo.py가 같은 디렉터리에 있으면 Phase 0 스캔 결과를 seed 초안에
반영한다 (presets/stack/서비스 후보 — 인터뷰에서 확인할 후보값이며,
clarity는 그대로 0이라 게이트를 우회하지 않는다).
프로젝트 이름 등에 :, #, 따옴표가 있어도 깨지지 않게 YAML 인용으로 출력한다.
대시보드 브라우저는 세션 시작 시 자동으로 열리지 않는다 (v0.9.7 자동
열기 제거). 로컬 서버는 pm.dashboard_server=auto(기본)인 basic/full에서
세션 시작 훅이 자동 실행해 주소만 출력한다.
usage: init_seed.py [--multi] [project-dir] [project-name]
--multi: 루트 아래 멀티 프로젝트를 프로젝트별로 개별로 초기화한다
(각 프로젝트 폴더에 자기 seed/state, 루트 seed는 만들지 않음).
프로젝트별로 작성된 게 있으면 그 폴더 스캔을 읽어서 구성하고,
아무것도 없으면 의도 파악부터 스펙 정의까지 인터뷰로 진행한다.
"""
import json
import os
import sys
import os as _os
sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
from _pyversion import ensure_python_version  # noqa: E402
ensure_python_version()

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def yaml_str(value):
    """문자열을 YAML 이중따옴표 스칼라로 안전하게 인용한다."""
    return json.dumps(str(value), ensure_ascii=False)


def yaml_list(values):
    return "[" + ", ".join(yaml_str(v) for v in values) + "]"


def run_scan(project_dir):
    """scan_repo.scan() 결과. 모듈이 없거나 실패하면 None (빈 초안으로 진행)."""
    try:
        import scan_repo
    except ImportError:
        return None
    try:
        return scan_repo.scan(project_dir)
    except OSError:
        return None


def unique_names(paths):
    """경로 목록에서 겹치지 않는 표시 이름을 만든다.

    basename이 겹치면 상위 폴더를 한 단계씩 더 붙여 유일해질 때까지
    늘린다(apps/foo·packages/foo -> apps-foo·packages-foo,
    a/x/foo·b/x/foo -> a-x-foo·b-x-foo)."""
    parts = {p: [seg for seg in p.replace("\\", "/").split("/") if seg]
             for p in paths}
    names = {}
    for p in paths:
        segs = parts[p] or [p]
        depth = 1
        while True:
            cand = "-".join(segs[-depth:])
            clash = any(q != p and "-".join((parts[q] or [q])[-depth:]) == cand
                        for q in paths)
            if not clash or depth >= len(segs):
                names[p] = cand
                break
            depth += 1
    return names

def build_seed(name, scan):
    scan = scan or {}
    presets = scan.get("presets") or []
    languages = scan.get("languages") or []
    frameworks = scan.get("frameworks") or []
    services = scan.get("services") or []
    projects = scan.get("projects") or []
    paths = list(services)
    for p in projects:
        pp = p.get("path", "")
        if pp and pp not in paths:
            paths.append(pp)
    multi = scan.get("topology_hint") in ("multi-service", "multi-project") and len(paths) >= 2
    # 한 레포 안에 서비스가 여럿이면 monorepo 후보 (multi-repo-msa는 인터뷰 확인)
    kind = "monorepo" if multi else "single"
    project_type = "existing" if scan.get("evidence") else "new"
    contract_dir = "contracts" if "contracts/" in (scan.get("evidence") or []) else None
    if multi:
        svc_names = unique_names(paths)
        service_lines = "\n".join(
            f"    - {{name: {yaml_str(svc_names[s])}, path: {yaml_str(s)}}}"
            for s in paths)
        services_block = "  services:  # scan 후보 — owner는 인터뷰에서 확정\n" + service_lines
    else:
        services_block = "  services: []"
    scan_note = ("# scan_repo 반영: presets/stack/서비스는 후보값이다. "
                 "인터뷰에서 확인하기 전에는 확정으로 보지 않는다.\n") if scan else ""
    return f"""{scan_note}version: 1
targets: [claude-code, codex]   # 대상 호스트: claude-code|codex|opencode 조합, both=[claude-code, codex] 인터뷰에서 선택, 선권고 both
presets: {yaml_list(presets)}   # private-aks | spring | python | vm-onprem | blank-pm (복수 가능)
project:
  name: {yaml_str(name)}
  type: {project_type}
  goal: ""
  risk: normal
topology:
  kind: {kind}   # single | monorepo | multi-repo-msa (scan 후보, 인터뷰 확인)
{services_block}
  contract_dir: {yaml_str(contract_dir) if contract_dir else "null"}
  inherit_common: true
stack:
  languages: {yaml_list(languages)}
  frameworks: {yaml_list(frameworks)}
  build_cmd: {yaml_str(scan.get("build_cmd") or "")}
  test_cmd: {yaml_str(scan.get("test_cmd") or "")}
  lint_cmd: ""
autonomy:
  level: gated
  bypass_permissions: forbidden
permission:
  sandbox: true
  sandbox_auto_allow: false
  deny_paths: [".env", "~/.ssh/**"]
  deny_commands: ["rm -rf", "curl"]
  network: ask
verification:
  verify_script: true
  ci_gate: true
  review_lenses: [correctness, security]
  stop_hook_timeout_sec: 120
  tdd: recommended   # 기본값. 구성 인터뷰에서 묻지 않고 스펙 확정 후 첫 구현 착수 전에 선택 확정
  tdd_confirmed: false  # 구현 착수 전 선택하면 true로 바꾸고 재렌더
implementation:
  mode: interactive   # 기본값(선권고). 구성 인터뷰에서 묻지 않고 스펙 확정 게이트에서 TDD와 함께 선택 (interactive|ralph). 랄프는 토큰 소모가 훨씬 크다
  mode_confirmed: false  # 게이트에서 선택하면 true로 바꾸고 재렌더
  ralph_report_interval: 0  # 랄프 선택 시 보고 주기 (--report-every 값: 0=종료·중단 시에만, 1=매 반복, N=N회마다)
  # ralph_max_iterations: 5  # 비용 상한(반복 횟수). 초보자 프리셋은 5 이하 필수, CLI 값이 커도 이 상한까지만 실행
  # ralph_max_attempts: 2  # 비용 상한(항목당 시도). 초보자 프리셋은 2 이하 필수
  cross_review: codex  # 기본값(선권고: codex 있으면 사용). 게이트 구현 방식 선택에서 함께 묻는다 (codex|off). 다른 모델 읽기 전용 교차 리뷰, 토큰 추가 소모
  cross_review_confirmed: false  # 게이트에서 선택하면 true로 바꾸고 재렌더
  orchestration: sequential  # 기본값(선권고: 순차 랄프). 게이트 구현 방식 선택에서 함께 묻는다 (sequential|external|off). 병렬·외부 연동은 토큰 소모가 크다
  orchestration_confirmed: false  # 게이트에서 선택하면 true로 바꾸고 재렌더
traceability:
  enabled: true
  ledger: traceability.yaml
  adr_dir: docs/adr
  req_id_required: true
team:
  size: 1
  sharing: project
  managed_settings: false
cost:
  model_policy: inherit   # inherit(선권고: 현재 사용자가 쓰는 모델 상속) | tiered(티어 구분, 상위 모델 승인 필요) | single(구버전 표기, 현재 모델 하나로 상속)
  verification_model_tier: inherit   # inherit | standard | deep. reviewer 등 검증 역할만 상향할 때 선택하며 명시 승인 필요
  # model_upgrade_approval:   # 상위 모델 사용 승인 기록. 없으면 tiered/검증 상향은 inherit로 되돌아간다
  #   approved: true
  #   scope: verification   # tiered | verification | all
  #   approver: "승인자"
  #   approved_at: "YYYY-MM-DD"
  #   reason: "상향 승인 사유 10자 이상"
  max_turns: 50  # 초보자 프리셋은 30 이하로 낮춘다
  # require_cost_confirmation: true  # 랄프 실제 실행 전 --confirm-cost 확인 강제. 초보자 프리셋은 true 필수
  context_policy: compact-at-milestone
mcp:
  allowlist: []
  approval: per-server
  # registry: "https://npm-mirror.example.com/"   # 사내 npm 미러(https만). 지정하면 npx MCP에 --registry 반영, 없으면 npx 자동 설치·무결성 미검증 경고
memory:
  enabled: true
  max_lines: 150
pm:
  mode: none   # none|basic|full (인터뷰에서 모드 선택, 선권고 basic)
  report_path: docs/pm-report.md
  overdue_warn_days: 3
  dashboard_server: auto  # auto|off. basic/full에서 세션 시작 시 대시보드 로컬 서버(127.0.0.1) 자동 실행+주소 출력(기본 auto, 브라우저는 열지 않음, 중복 실행 없음). off면 수동 --serve만
  nag_on_start: summary  # off|summary|detail. 세션 시작 잔소리(기한 초과·장기 차단·담당 미정·기한 임박 텍스트 요약, 선권고 summary). 항목 없으면 무출력
platform:
  provider: github  # github|gitlab|none (인터뷰에서 고름). GitHub=gh PR·Actions, GitLab=glab MR·.gitlab-ci.yml, none=연계 없음. 계정은 사용자 CLI 로그인, 토큰 미저장
pr:
  automation: none   # none|draft|ready|auto-merge (인터뷰에서 단계 선택, 선권고 draft)
  base_branch: main
  branch_prefix: feature/
  labels: []
  reviewers: []
  merge_method: squash
deployment:
  target: none  # none|staging|staging+production (CD 기록. 운영은 위험 수용·승인자·승인 증거 필수)
  tool: manual  # manual|github-actions-environment|gitlab-environments|external (배포 도구는 만들지 않고 기록·연결만)
  tool_name: ""  # external일 때 도구 이름(예: ArgoCD)
  rollback: ""  # 롤백 방법 한 줄 (target이 none이 아니면 필수)
  measure: ""  # 배포 후 성공 지표 측정 담당·시점 (target이 none이 아니면 필수)
agents: []
skills: []
interview:
  mode: easy   # easy(쉬운 모드, 기본 권고: 쉬운 말·묶음 질문·권고안 기본값) | expert(전문가 모드: 전문 용어·디테일 설정). 인터뷰 시작 때 선택해 기록하고 중간 변경 가능. 판정 기준은 모드와 무관하게 동일
  stage: interview   # interview(인터뷰)|spec(스펙 확정)|implementation(구현)|verification(검증)|done(완료). 단계가 바뀔 때 seed와 state에 함께 기록, 대시보드 상단 표시용
  preset: none   # none | beginner(초보자 프리셋: 쉬운 모드+안전 기본값 고정+기획 중심 질문 축소+비용 상한 강제). beginner면 안전값·상한 위반 시 렌더 거부
  ux_depth: unset   # unset(아직 안 고름) | simple(간단 UX, 선권고) | detailed(상세 UX) | not_applicable(화면 없는 형태). 화면 있는 형태·화면 신호면 구성 단계에서 간단/상세 중 골라 기록
  ux_design_skill: unset   # unset | auto(선권고: 설치된 UX 설계 스킬이 있으면 참고, 없으면 내장 질문 폴백) | none(내장 질문만). 간단/상세 UX 선택 때 함께 고름. 스킬은 동봉하지 않음
  ux_design_skill_name: ""   # 실제로 참고한 UX 설계 스킬 이름(예: ui-ux-pro-max). 폴백했으면 빈 값
  frontend_design_skill: unset   # unset | auto(선권고: 구현 때 설치된 화면 구성 스킬이 있으면 참고, 없으면 내장 규칙 폴백) | none(참고 안 함). 스킬은 동봉하지 않음
  frontend_design_skill_name: ""   # 실제로 참고한 화면 구성 스킬 이름(예: frontend-design). 폴백했으면 빈 값
  code_map_tool: none   # unset|none(기본 꺼짐)|builtin(내장 코드 지도 수동 생성, 조언 전용)|spannercg(설치된 외부 SpannerCG 조언 전용 참고 — 용도: 호출 경로·영향 범위·다중 저장소 조회, 큰 브라운필드에 적합. 동봉·자동 설치 안 함, 선택하면 다운로드·설치 안내 제시 후 사용자 직접 설치, 없으면 내장 폴백, 게이트 증거 아님). 초보자 프리셋에서는 묻지 않고 none 고정
  code_map_tool_name: ""   # 실제로 참고한 이름. spannercg를 설치 확인 후 참고했을 때만 spannercg, 폴백·미참고면 빈 값
  product_kind: unset   # unset | game(게임) | data-management(정보 관리) | commerce(쇼핑/결제) | content(콘텐츠/미디어) | work-tool(업무 도구) | community(커뮤니티/소셜) | education(교육) | custom(직접 입력). 형태 다음 단계에서 고름
  product_kind_detail: ""   # 종류별 세부(게임 장르, 관리 대상 데이터 등). custom이면 직접 입력한 종류
  ambiguity: 1.0
  clarity:
    goal: 0.0
    topology: 0.0
    stack: 0.0
    autonomy: 0.0
    permission: 0.0
    verification: 0.0
    traceability: 0.0
    team: 0.0
    cost: 0.0
    mcp_memory: 0.0
  interviewer: ""
  approver: ""       # 필수: 게이트 차원 결정 승인자 (비어 있으면 렌더 거부)
  # approval_evidence: {{type: pr, ref: "https://github.com/org/repo/pull/123"}}   # 승인 외부 증거(git-commit|pr|codeowners). auto-merge/pm full이면 필수, 그 외 없으면 WARN
  approved_at: ""    # 필수: YYYY-MM-DD (미래 날짜 거부)
  decisions: []      # permission/verification 결정 + rationale 10자 이상 필수
  risk_acceptance: []  # 구조화: [{{target: auto-merge|sandbox-off|deny-empty, accepted: true, reason: "10자 이상"}}]
  assumptions: []
  open_questions: []
"""


STATE = """# 인터뷰 상태 — 재개/재인터뷰 시 이 파일과 harness-seed.yaml을 읽는다
mode: easy   # easy(쉬운 모드)|expert(전문가 모드). seed interview.mode와 동기화, 다음 세션 유지
stage: interview   # interview|spec(스펙 확정)|implementation(구현)|verification(검증)|done(완료). seed interview.stage와 동기화, 대시보드 상단 표시용
preset: none   # none|beginner(초보자 프리셋). seed interview.preset과 동기화, 다음 세션 유지
ux_depth: unset   # unset|simple(간단 UX)|detailed(상세 UX)|not_applicable. seed interview.ux_depth와 동기화, 다음 세션 유지
ux_design_skill: unset   # unset|auto(설치돼 있으면 참고, 없으면 내장 질문 폴백)|none. seed interview.ux_design_skill와 동기화
ux_design_skill_name: ""   # 참고한 UX 설계 스킬 이름. 폴백이면 빈 값
frontend_design_skill: unset   # unset|auto(구현 때 설치돼 있으면 참고, 없으면 폴백)|none. seed interview.frontend_design_skill와 동기화
frontend_design_skill_name: ""   # 참고한 화면 구성 스킬 이름. 폴백이면 빈 값
code_map_tool: none   # unset|none(기본 꺼짐)|builtin(내장 코드 지도 수동 생성, 조언 전용)|spannercg(설치된 외부 도구 조언 전용 참고). seed interview.code_map_tool과 동기화
code_map_tool_name: ""   # 실제로 참고한 이름. spannercg를 설치 확인 후 참고했을 때만 spannercg, 폴백·미참고면 빈 값
product_kind: unset   # unset|game|data-management|commerce|content|work-tool|community|education|custom. seed interview.product_kind와 동기화
product_kind_detail: ""   # 종류별 세부. custom이면 직접 입력한 종류
ambiguity: 1.0
clarity:
  goal: 0.0
  topology: 0.0
  stack: 0.0
  autonomy: 0.0
  permission: 0.0
  verification: 0.0
  traceability: 0.0
  team: 0.0
  cost: 0.0
  mcp_memory: 0.0
open_questions: []
"""

USAGE = """usage: init_seed.py [--multi] [project-dir] [project-name]
--multi: 루트 아래 멀티 프로젝트를 프로젝트별로 개별로 초기화한다
(각 프로젝트 폴더에 자기 seed/state, 루트 seed는 만들지 않음).
프로젝트별로 작성된 게 있으면 그 폴더 스캔을 읽어서 구성하고,
아무것도 없으면 의도 파악부터 스펙 정의까지 인터뷰로 진행한다.
harness-seed.yaml과 .harness/interview-state.yaml을 초기화합니다 (기존 파일은 덮어쓰지 않음).
scan_repo.py가 있으면 스캔 결과(presets/stack/서비스 후보)를 seed 초안에 반영합니다.
clarity는 전부 0에서 시작하므로, 인터뷰로 게이트를 통과하기 전에는 렌더가 거부됩니다.
project-dir가 없으면 새로 만듭니다."""


def write_new(path, content, project_dir="."):
    try:
        from _gate import check_write_path
        problem = check_write_path(project_dir, path, "초기화 쓰기 경로")
    except Exception:
        problem = None
    if problem:
        raise OSError(problem)
    if os.path.exists(path):
        print(f"KEEP (이미 있음) {path}")
        return
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(content)
    print(f"NEW {path}")


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if any(a in ("-h", "--help") for a in argv):
        print(USAGE)
        return 0
    multi_mode = "--multi" in argv
    argv = [a for a in argv if a != "--multi"]
    if len(argv) > 2 or (multi_mode and len(argv) > 1):
        print("오류: 인자가 너무 많습니다. [--multi] [project-dir] [project-name]까지만 지정하세요.",
              file=sys.stderr)
        print(USAGE, file=sys.stderr)
        return 2
    if argv and argv[0].startswith("-"):
        print(f"오류: 알 수 없는 옵션입니다: {argv[0]}", file=sys.stderr)
        print(USAGE, file=sys.stderr)
        return 2
    project_dir = argv[0] if argv else "."
    name = argv[1] if len(argv) > 1 else os.path.basename(os.path.abspath(project_dir))
    if os.path.exists(project_dir) and not os.path.isdir(project_dir):
        print(f"오류: 디렉터리가 아닙니다: {project_dir}", file=sys.stderr)
        return 2
    try:
        os.makedirs(project_dir, exist_ok=True)
        scan = run_scan(project_dir)
        if multi_mode:
            projects = (scan or {}).get("projects") or []
            if len(projects) < 2:
                print("오류: 멀티 프로젝트 후보가 2개 미만입니다. "
                      "루트 바로 아래 또는 services/apps/packages/modules "
                      "아래 프로젝트 폴더를 확인하세요.", file=sys.stderr)
                return 2
            proj_names = unique_names([p["path"] for p in projects])
            for proj in projects:
                sub_dir = os.path.join(project_dir, proj["path"])
                sub_scan = run_scan(sub_dir)
                write_new(os.path.join(sub_dir, "harness-seed.yaml"),
                          build_seed(proj_names[proj["path"]], sub_scan),
                          sub_dir)
                write_new(os.path.join(sub_dir, ".harness/interview-state.yaml"),
                          STATE, sub_dir)
                print(f"프로젝트별 구성: {proj['path']} "
                      f"route={proj['route']} "
                      f"languages={proj['languages'] or []} "
                      f"test_cmd={proj['test_cmd'] or '-'}")
            print("루트 seed는 만들지 않았습니다. 프로젝트마다 인터뷰·렌더를 "
                  "개별로 진행하세요.")
            return 0
        write_new(os.path.join(project_dir, "harness-seed.yaml"),
                  build_seed(name, scan), project_dir)
        write_new(os.path.join(project_dir, ".harness/interview-state.yaml"),
                  STATE, project_dir)
    except OSError as e:
        print(f"오류: 파일을 만들 수 없습니다: {e.filename or project_dir} "
              f"({e.strerror or e})", file=sys.stderr)
        return 2
    if scan and scan.get("multi_project"):
        print("멀티 프로젝트 후보 %d개: %s — 프로젝트별 개별 구성이면 "
              "init_seed.py --multi 로 다시 실행하세요 (루트 공통 구성이면 "
              "인터뷰에서 확정)." % (len(scan["projects"]),
              ", ".join(p["path"] for p in scan["projects"])))
    if scan and (scan.get("presets") or scan.get("languages") or scan.get("services")):
        print(f"scan 반영: presets={scan.get('presets') or []} "
              f"languages={scan.get('languages') or []} "
              f"frameworks={scan.get('frameworks') or []} "
              f"services={scan.get('services') or []} (후보값, 인터뷰 확인 필요)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
