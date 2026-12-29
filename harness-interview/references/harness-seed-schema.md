# harness-seed.yaml 스키마

인터뷰 결과의 결정화 파일. 생성기는 이 파일만 입력으로 받는다.
`version: 1`은 seed 스키마 버전으로, 패키지 버전(0.9.7)과 별개다.
seed를 포함한 모든 YAML 입력에는 상한이 적용된다: 크기 1MiB, 중첩
깊이 64, 항목 수(앵커/별칭 확장 후) 100,000개, 문자열 100,000자.
앵커/별칭 폭주와 자기 참조 앵커는 한국어 오류로 거부된다 (1.5.0).

```yaml
version: 1
targets: [claude-code, codex]   # 대상 호스트. claude-code|codex|opencode 조합 목록, both=[claude-code, codex] (선권고 both)
                                # 없으면 구버전 seed로 보고 [claude-code]로 간주. 빈 배열/알 수 없는 값/중복은 거부
presets: [spring, private-aks]   # 복수 가능 (구 preset 단수도 하위호환)
project:
  name: my-project
  type: new            # new | existing
  goal: "한 줄 목적"
  risk: normal         # normal | high | regulated | sensitive-data (high 이상이면 approval_evidence·감리 기록 필수, interviewer=approver면 직무 분리 경고)

topology:
  kind: single         # single | monorepo | multi-repo-msa
  services: []         # MSA일 때: [{name, owner, path}]
  contract_dir: contracts   # 계약 관리 위치 (없으면 null)
  inherit_common: true      # 상위 공통 정책 상속 + 서비스 override

stack:
  languages: [java]
  frameworks: [spring-boot]
  build_cmd: "./gradlew build"
  test_cmd: "./gradlew test"
  lint_cmd: "./gradlew check"

autonomy:
  level: gated         # ask | gated | auto
  bypass_permissions: forbidden   # forbidden | disposable-only

permission:
  sandbox: true
  sandbox_auto_allow: false
  deny_paths: [".env", "~/.ssh/**"]
  deny_commands: ["rm -rf", "curl"]
  network: ask         # allow | ask | deny

verification:
  verify_script: true          # verify.sh 단일 진입점 생성. false면 verify.sh 없음 + Stop 훅 미배선
  ci_gate: true                # true면 .github/workflows/harness-verify.yml 생성 (verify.sh 호출)
  review_lenses: [correctness, security]
  reviewer: true               # 검증 리뷰어 기본 포함 (false면 에이전트·완료 규칙 모두 제외)
  stop_hook_timeout_sec: 120
  tdd: recommended       # 기본값(미확정) — 스펙 확정 후 첫 구현 착수 전에 선택 확정
  tdd_confirmed: false   # 선택 확정 시 true. 구버전 seed에 tdd만 있으면 확정으로 간주

implementation:
  mode: interactive      # 기본값(선권고, 미확정) — 스펙 확정 게이트에서 TDD와 함께 선택. interactive | ralph (랄프는 토큰 소모가 훨씬 크다)
  mode_confirmed: false  # 선택 확정 시 true. 기존 seed에 mode만 있으면 확정으로 간주
  ralph_report_interval: 0  # 랄프 보고 주기 (--report-every 값: 0=종료·중단 시에만, 1=매 반복, N=N회마다)
  # ralph_max_iterations: 5  # 비용 상한(반복 횟수). CLI 값이 커도 이 상한까지만 실행. 초보자 프리셋은 5 이하 필수
  # ralph_max_attempts: 2  # 비용 상한(항목당 시도). 초보자 프리셋은 2 이하 필수
  cross_review: codex  # 기본값(선권고, 미확정) — 게이트에서 선택. codex | off
  cross_review_confirmed: false
  orchestration: sequential  # 기본값(선권고, 미확정) — 게이트에서 선택. sequential | external | off (병렬·외부 연동은 토큰 소모가 크다)
  orchestration_confirmed: false

traceability:
  enabled: true
  ledger: traceability.yaml
  adr_dir: docs/adr
  req_id_required: true

team:
  size: 5
  sharing: project     # personal | project | managed
  managed_settings: false   # true면 .harness/managed-settings.json + 배포 안내 README 생성

cost:
  model_policy: inherit   # inherit(선권고: 현재 사용자가 쓰는 모델 상속) | tiered(티어 구분) | single(구버전 표기, 현재 모델 하나로 상속)
  verification_model_tier: inherit   # inherit | standard | deep. reviewer와 verification: true 역할만 상향
  # model_upgrade_approval: {approved: true, scope: verification, approver: "팀장", approved_at: "2026-12-21", reason: "낮은 현재 모델의 검증 품질 보완 승인"}
  # 상위 모델 사용은 위 승인 기록이 있을 때만 적용한다. 승인 없으면 tiered/검증 상향은 model: inherit로 되돌아간다.
  max_turns: 50  # 초보자 프리셋은 30 이하 필수
  # require_cost_confirmation: true  # 랄프 실행 전 --confirm-cost 확인 강제. 초보자 프리셋은 true 필수
  context_policy: compact-at-milestone

mcp:
  allowlist: []          # 서버 이름(알려진 것만) 또는 {name, command, args}/{name, url}. 빈 {} 생성 금지
  approval: per-server
  registry: "https://npm-mirror.example.com/"   # 선택: 사내 npm 미러(https만, 자격증명/쿼리 금지). npx MCP에 --registry 반영. 없으면 npx 자동 설치·무결성 미검증 경고

memory:
  enabled: true
  max_lines: 150

platform:                # 연계 플랫폼 (선택, 인터뷰에서 고름). 없으면 github(구버전 호환)
  provider: github       # github(gh PR·Actions) | gitlab(glab MR·.gitlab-ci.yml) | none(연계 없음: PR/MR·PM full·CI 게이트와 함께 쓰면 거부). 계정은 사용자 CLI 로그인, 토큰 미저장

pr:                      # PR/MR 자동화 (선택). 섹션 자체가 없으면 automation: none과 동일 (기존 동작)
  automation: draft      # none(0, 기본) | draft(1) | ready(2) | auto-merge(3). 단계 표는 아래 규칙 참고
  base_branch: main      # PR 대상 브랜치 (기본 main). 이 브랜치에서는 create_pr.py 실행 거부
  branch_prefix: feature/  # 작업 브랜치 접두사 (기본 feature/)
  labels: []             # 2·3단계에서 PR에 붙일 라벨
  reviewers: []          # 2·3단계 리뷰어. 비우면 CODEOWNERS에 맡김
  merge_method: squash   # squash | merge | rebase (기본 squash). 3단계 자동 머지에서 사용

deployment:
  target: none  # none|staging|staging+production (CD 기록. 운영은 위험 수용·승인자·승인 증거 필수)
  tool: manual  # manual|github-actions-environment|gitlab-environments|external (배포 도구는 만들지 않고 기록·연결만)
  tool_name: ""  # external일 때 도구 이름(예: ArgoCD)
  rollback: ""  # 롤백 방법 한 줄 (target이 none이 아니면 필수)
  measure: ""  # 배포 후 성공 지표 측정 담당·시점 (target이 none이 아니면 필수)

pm:                      # 요구사항 PM (선택). 섹션 자체가 없으면 mode: none과 동일 (기존 동작)
  mode: basic            # none(기본) | basic(선권고) | full. 모드 표는 아래 규칙 참고
  report_path: docs/pm-report.md   # pm_report --write 저장 위치 (프로젝트 안 상대경로)
  overdue_warn_days: 3   # 기한 임박 표시 기준 일수 (0~365)
  dashboard_server: auto  # auto(기본)|off — basic/full에서 세션 시작 시 로컬 서버 자동 실행+주소 출력(브라우저는 열지 않음, 중복 실행 없음). 구버전 seed에 없으면 auto
  nag_on_start: summary  # off|summary(선권고)|detail — 세션 시작 잔소리. 구버전 seed에 없으면 summary

agents: []               # 전문가 에이전트 [{name, role, model_tier, verification}] — 기본 model: inherit(현재 모델 상속). tiered/검증 상향은 승인 기록 있을 때만 fast=haiku|standard=sonnet|deep=opus, Codex: AGENTS.md 역할 기술만
skills: []               # 생성할 프로젝트 스킬 [{name, purpose}]

interview:
  interviewer: "인터뷰 진행자 이름 또는 역할"
  approver: "승인자 이름 또는 역할"          # Phase 3 승인 후 기록 (비어 있으면 거부)
  approval_evidence: {type: pr, ref: "https://github.com/org/repo/pull/123"}   # 승인 외부 증거. type: git-commit|pr|codeowners, ref는 공백 없는 참조(URL이면 https만). auto-merge/pm full/고위험(risk high 이상)이면 필수, 그 외 없으면 WARN
  approved_at: "2026-12-15T15:00:00+09:00"  # 승인 시각, ISO 8601 + 시간대 (따옴표 필수)
  ambiguity: 0.139
  clarity:
    goal: 0.9
    topology: 0.9
    stack: 0.95
    autonomy: 0.85
    permission: 0.9
    verification: 0.9
    traceability: 0.8
    team: 0.8
    cost: 0.7
    mcp_memory: 0.7
  decisions:             # 결정 + 근거 + 기각 대안. 비어 있으면 거부.
    - dimension: permission    # 필수: permission 근거 없으면 게이트 거부
      decision: "sandbox on, autoAllow off, .env·~/.ssh/** 차단"
      rationale: "비밀값 보호가 게이트 차원이라 기본 차단이 필요"
      rejected: ["sandbox off — 격리 없이 자율 실행하면 사고 범위 큼"]
    - dimension: verification  # 필수: verification 근거 없으면 게이트 거부
      decision: "verify.sh 단일 진입점 + CI 게이트 + reviewer 기본 포함"
      rationale: "완료 판정을 사람 기억이 아니라 실행 가능한 검사로 고정"
      rejected: ["수동 확인만 — 누락을 막을 수 없음"]
    - dimension: autonomy
      decision: "gated + PR 자동화 draft"
      rationale: "팀 공유 레포라 위험 작업 승인이 필요하고, PR은 Draft까지만 자동화한다"
      rejected: ["auto — 검증 게이트가 아직 없음", "auto-merge — 사람 확인 없는 머지는 아직 이르다"]
  risk_acceptance: []    # 구조화 위험 수용 기록만 인정 (v1.2.0, 구버전 문자열 거부).
                         # sandbox off면 target: sandbox-off, deny 비움이면
                         # target: deny-empty(또는 deny-paths-empty/deny-commands-empty),
                         # auto-merge면 target: auto-merge 항목이 필수다.
                         # 예: [{target: sandbox-off, accepted: true, reason: "사내 VM이라 승인 게이트로 통제"}]
                         # accepted: false는 수용으로 세지 않는다. reason은 10자 이상.
                         # auto-merge는 interview.approver도 있어야 하며 --force 우회 불가.
  assumptions: []        # 기본값 채택 항목
  open_questions: []     # 강제 진행 시 미결 차원 — "차원명: 내용" 형식으로 약한 차원 전부 명시
```

## 규칙

- `verification.tdd`는 TDD 모드다: `off`(문구 미생성) /
  `recommended`(선권고: 가드레일·reviewer 점검 항목, 위반 시 경고) /
  `required`(필수 규칙, 테스트 선행 증거 없으면 reviewer FAIL, 랄프 프롬프트
  단계 강제). 허용값 외에는 거부한다. 따옴표 없는 `off`도 인정한다.
  테스트 선행 여부는 사후 기계 검증이 완전하지 않아 기록·reviewer 판정으로 보완한다.
- TDD 선택 시점(v0.9.8): 구성 인터뷰에서 묻지 않고 기본값 `recommended` +
  `verification.tdd_confirmed: false`로 둔다. 요구사항·스펙 확정 후 첫 구현
  착수 전에 물어 확정하고 `tdd_confirmed: true`로 재렌더한다. 구버전 seed에
  `tdd` 값만 있고 `tdd_confirmed`가 없으면 확정된 값으로 보고 다시 묻지
  않는다. `tdd` 자체가 없으면 미확정으로 보고 구현 착수 전 확인 안내를
  생성한다 (모드 문구는 off로 간주).
- `implementation.mode`는 구현 방식이다: `interactive`(일반 구현, 선권고) /
  `ralph`(랄프 루프 자율 개발). 허용값 외에는 거부한다. 선택 시점은 TDD와
  같은 스펙 확정 게이트이며, 구성 인터뷰에서는 묻지 않고 기본값
  `interactive` + `implementation.mode_confirmed: false`로 둔다. 랄프는
  토큰 소모가 훨씬 크다는 경고를 선택지 설명에 표시하고, 고르면 보고
  주기(`ralph_report_interval`, --report-every 값: 0=종료·중단 시에만,
  1=매 반복, N=N회마다)도 그 자리에서 물어 기록한 뒤 시작 전 예상 소모·
  보고 주기·중단 방법을 안내해 한 번 더 확인한다. 기존 seed에 `mode` 값만
  있고 `mode_confirmed`가 없으면 확정된 값으로 보고 다시 묻지 않는다.
  `mode` 자체가 없으면 미확정으로 보고 구현 착수 전 확인 안내를 생성한다.
- `implementation.cross_review`는 Codex 교차 리뷰 사용 여부다:
  `codex`(사용, 선권고 — 로컬에 codex CLI가 있으면 사용) / `off`
  (사용 안 함, 따옴표 없는 off도 인정). 허용값 외에는 거부한다.
  선택 시점은 구현 방식과 같은 스펙 확정 게이트이며, 구성 인터뷰에서는
  묻지 않고 기본값 `codex` + `implementation.cross_review_confirmed:
  false`로 둔다. 토큰 추가 소모와 실세션 미검증을 고지한다. 기존 seed에
  `cross_review` 값만 있고 확정 플래그가 없으면 확정된 값으로 보고
  다시 묻지 않는다. 값이 없으면 미확정으로 보고 구현 착수 전 확인
  안내를 생성한다. 절차는 최대 2라운드 수정-재리뷰 규칙(메인 세션
  절차, 랄프 자동 실행은 1회)을 포함한다.
- `implementation.orchestration`은 오케스트레이션 방식이다:
  `sequential`(순차 랄프, 선권고) / `external`(외부 오케스트레이터
  연동) / `off`(사용 안 함, 따옴표 없는 off도 인정). 허용값 외에는
  거부한다. 선택 시점은 구현 방식과 같은 스펙 확정 게이트이며, 구성
  인터뷰에서는 묻지 않고 기본값 `sequential` +
  `implementation.orchestration_confirmed: false`로 둔다. 병렬 실행과
  외부 연동은 토큰 소모가 순차보다 훨씬 크다는 경고를 선택지 설명에
  표시한다. 기존 seed에 `orchestration` 값만 있고 확정 플래그가
  없으면 확정된 값으로 보고 다시 묻지 않는다. 값이 없으면 미확정으로
  보고 구현 착수 전 확인 안내를 생성한다. 작업 패킷·병렬 판정·lane
  manifest·fan-in·외부 연동 계약은 `references/orchestration.md`
  참고. 원본은 spec-seed·tasks.yaml이며 외부 도구가 이중 원본을
  만들지 않는다.
- `targets`는 대상 호스트 목록이다. 인터뷰에서 claude-code / codex /
  opencode 조합 중 고르고(선권고 both=[claude-code, codex]) seed에는
  `[claude-code, codex]`처럼 목록으로 기록한다
  (`both`라는 값 자체는 허용하지 않는다). 빈 배열, 알 수 없는 값, 중복,
  문자열 하나는 validate/render가 거부한다. `targets`가 없는 구버전 seed는
  `[claude-code]`로 간주해 기존 동작 그대로다. 호스트별 생성물과 매핑은
  `generation-rules.md`의 호스트 절 참고.
- `interview.ambiguity`는 clarity와 가중치로 계산한 값과 일치해야 한다.
  validate_seed.py/render_harness.py는 선언값을 믿지 않고 재계산해 게이트를 판정한다.
  단, clarity는 인터뷰 진행자의 자기채점이다. 게이트는 재계산·최소 점수·근거 기록의
  존재를 검사할 뿐 점수의 타당성까지 보증하지 않는다.
- 권한·검증 clarity < 0.80이면 생성 금지. open_questions로도 우회할 수 없다.
- `interview.decisions`가 비어 있거나 permission/verification 차원 결정의
  rationale이 없거나 10자 미만이면 거부한다. `interview.approver`가 비어
  있어도 거부하고, `approved_at`은 날짜 형식 검증과 미래 날짜 거부를 받는다.
- `permission.sandbox: false`이거나 `deny_paths`/`deny_commands` 중 하나라도
  비어 있는 구성은 `interview.risk_acceptance`에 해당 target의 구조화 수용
  항목(`{target, accepted: true, reason}`)이 있어야 한다. 구버전 문자열
  리스트는 부정문 오통과 위험 때문에 마이그레이션 안내와 함께 거부한다.
  사유 없이 약한 권한 설정을 기본값처럼 통과시키지 않는다.
- `pr` 섹션은 선택이다. 없거나 `automation: none`이면 기존 동작 그대로이며
  `scripts/create_pr.py`를 만들지 않는다. 단계는 다음과 같다.

  | 단계 | `pr.automation` | 자동 수행 | 사람이 하는 것 |
  |---|---|---|---|
  | 0 | `none` (기본) | 없음 (기존 동작) | push·PR·리뷰 요청·머지 전부 |
  | 1 | `draft` | push + Draft PR 생성 | Ready 전환·리뷰 요청·머지 (리뷰어 지정·체크 대기·머지는 자동화하지 않음) |
  | 2 | `ready` | 일반 PR + 리뷰어(CODEOWNERS 또는 `pr.reviewers`)·라벨 + CI 체크 대기 보고 | 머지 |
  | 3 | `auto-merge` | 2단계 + 체크 통과 시 `gh pr merge --auto` (`merge_method` 적용) | — |

  기본값은 `base_branch: main`, `branch_prefix: feature/`, `labels: []`,
  `reviewers: []`, `merge_method: squash`다. `automation`과 `merge_method`는
  위 허용값만 받는다. PR/MR 자동화는 `platform.provider`(github=`gh` PR, gitlab=`glab` MR, none=연계 없음) 전제이며 계정 연결은 사용자 CLI 로그인, 토큰 미저장이다.
- `pr.automation: auto-merge`는 `interview.risk_acceptance`에 `target: auto-merge` 구조화 항목과
  `interview.approver`, 승인 외부 증거 `interview.approval_evidence`가 모두 있어야 한다.
  하나라도 없으면 validate_seed.py와 render_harness.py가 거부하며,
  `--force`로도 우회할 수 없다. 구버전 seed도 같은 정책이다.
  승인자는 Phase 3 승인 후 기록되므로, 그 전에는 3단계 seed가 검증을 통과하지 못한다.
- `interview.approval_evidence`는 `{type: git-commit|pr|codeowners, ref}` 맵이다.
  ref는 비어 있지 않고 공백이 없어야 하며 URL이면 https만 허용한다.
  `pm.mode: full`에서도 필수이며, 그 외 구성에서는 없으면 WARN이다.
  검사는 참조 형식에 더해 오프라인 실존 확인(git 커밋·CODEOWNERS 파일)을 한다 — PR 실존과 승인 여부는 사람이 대조한다.
- `mcp.registry`는 사내 미러 https URL이다. http, 자격증명(user:pass@),
  쿼리/프래그먼트, 공백이 있으면 거부한다. 지정하면 npx MCP 설정
  (.mcp.json/config.toml)에 `--registry=<url>`이 반영되고 policy.json에
  기록되며 doctor가 대조한다. 없으면 npx 자동 설치·무결성 미검증 경고다.
- 구버전 `pm.dashboard_on_start`·`pm.dashboard_on_start_consent`는
  v0.9.7에서 대시보드 자동 열기가 제거돼 더 이상 쓰지 않는다. 남아 있으면
  값과 무관하게 읽되 무시하고 WARN으로 정리를 안내한다 (오류 아님,
  policy에 다시 기록하지 않음).
- `pm` 섹션은 선택이다. 없거나 `mode: none`이면 기존 동작 그대로이며 PM
  스크립트를 만들지 않는다. 모드는 다음과 같다.

  | 모드 | `pm.mode` | 자동 수행 | 사람이 하는 것 |
  |---|---|---|---|
  | 사용 안 함 | `none` (기본) | 없음 (기존 동작) | 담당·기한 추적 전부 |
  | 기본 PM | `basic` (선권고) | `scripts/pm_report.py` 생성, 진행현황 보고 + HTML 대시보드 | 원장 파일 갱신 |
  | 전체 PM | `full` | basic + 승인 게이트 + `scripts/sync_issues.py` 생성 | 이슈 실제 생성은 `--execute` 명시 시에만 |

  기본값은 `report_path: docs/pm-report.md`, `overdue_warn_days: 3`,
  `dashboard_server: auto`다. basic/full에서 auto면 SessionStart 훅이
  로컬 서버(127.0.0.1)를 자동 실행해 주소만 출력하고 브라우저는 열지
  않으며, 이미 떠 있으면 중복 실행하지 않는다. `off`면 자동 실행하지
  않고 수동 `--serve`만 쓴다. pm.mode=none이면 서버도 없다. 정적
  대시보드는 `pm_report.py --html`로 수동 생성한다.
  `nag_on_start`(off/summary/detail, 선권고 summary)는
  세션 시작 잔소리다. 구버전 seed에 없으면 summary가 기본이며,
  텍스트 출력만이라 동의 게이트가 필요 없다.
  기한 초과·장기 차단(3일 이상)·담당 미정·기한 임박이 없으면
  아무것도 출력하지 않는다. PM 모드 결정 순서: spec-seed `pm.mode` > harness-seed
  `pm.mode` > `none`. 파일 기반 보고이며 대시보드는 생성 시점 기준·
  실시간이 아니다. GitHub Issues 연동은
  `platform.provider`의 GitHub(`gh`)/GitLab(`glab`) 전제이며 Jira는 지원하지 않고 토큰은 저장하지 않는다.
- spec-seed 요구사항 PM 필드: `owner`, `due`(YYYY-MM-DD), `milestone`,
  `estimate`(선택), `status`(`todo|in-progress|in-review|done|blocked`),
  대시보드 표시 필드(1.6.0, 선택): `links: {doc, pr}`(또는 `doc_url`/`pr_url`;
  `links.ci`/`ci_url`은 대시보드 표시가 아니라 req_check 완료 증거 전용),
  `blocked_since`(차단 시작일), `tests`/`verify`(연결 기록),
  `tdd_evidence`(TDD 증거 기록), `derived_from`(파생 출처). 이 필드는
  render 산출물(tasks.yaml·스냅샷)에도 전파된다 (1.7.1).
  구버전 `pending`은 todo로 매핑). 날짜·상태·타입 오류는 거부하고,
  basic/full에서 must REQ의 owner/due/milestone 누락은 경고만 한다.
  full 모드는 spec-seed `approval: {approver, approved_at, scope}` 기록과
  승인 외부 증거(spec `approval.evidence` 또는 harness-seed
  `interview.approval_evidence` 중 하나)가 없으면 render_specs가 거부한다.
- spec-seed 확장 제안 필드 (1.3.0, 선택): REQ `derived_from`(문자열 또는
  문자열 목록, 확장 제안 출처)과 최상위 `rejected_suggestions`
  (`{title, perspective, reason}` 목록, perspective는 기획/개발자/설계자/인프라/
  품질/보안/디자인/감리/데이터/운영). 없으면 기존 동작 그대로이며, 형식 오류는
  req_check와 render_specs가 거부한다. 방식은
  `references/perspective-expansion.md` 참고.
- spec-seed 다관점 기록 필드 (0.10.0, 선택): 최상위 `perspective_reviews`
  최소형(`{perspective, status: reviewed|not_applicable, reason,
  requirements}` 목록, reviewer 등 그 외 필드 금지)과 `decisions` 결정
  로그(`{id: DEC-001, topic, options, decision, rationale, decided_by,
  dissent}` 목록). 조건부 관점(디자인/감리/데이터/운영) 신호가 있는데
  기록이 없으면 req_check P1이고, 핵심 여섯 관점 기록은 강제하지 않는다.
- `interview.interviewer`/`approver`/`approved_at`에 진행자·승인자·승인 시각을 남긴다.
  approver/approved_at 누락은 거부하고, interviewer 누락만 경고다.
  `approved_at`은 시간대 포함 ISO 8601 문자열로 따옴표를 붙인다
  (따옴표가 없으면 YAML 파서에 따라 날짜 객체로 해석될 수 있다).
- ambiguity > 0.20인 강제 진행은 약한 차원(clarity < 0.80)이 전부
  open_questions에 "차원명: 내용" 형식으로 명시된 경우에만 허용된다.
- agents/skills는 인터뷰에서 필요성이 확정된 것만 넣는다. 카탈로그 복사 금지, 과잉 생성 금지.
- 파일명이 되는 이름(agents/skills의 name, topology.services의 name 등)은
  `^[a-z0-9][a-z0-9-]*$` 형식을 따라야 한다. 대문자·언더스코어·공백은 거부된다.
- 경로 필드(services.path, contract_dir, traceability.ledger/adr_dir 등)가
  프로젝트 루트 밖을 가리키면(경로 탈출) 렌더를 거부한다. 상대경로로 적는다.

## 결정 → 산출물 반영 표

seed 결정이 어떤 파일로 반영되는지 한눈에 보는 표다. 표에 없는 산출물은 만들지 않는다.

| seed 결정 | 산출물 |
|---|---|
| `targets` | 호스트별 생성물 선택 (아래 표의 Claude/Codex/OpenCode 행) + `.harness/policy.json`의 targets·codex/opencode 매핑 기록 |
| `project`, `autonomy`, `stack` 명령 | `CLAUDE.md`/`AGENTS.md` 공통 본문 (목적·명령·자율성·가드레일·프리셋 규칙·에이전트 역할·PM/PR 요약) + 호스트 절 |
| `permission.sandbox`/`sandbox_auto_allow`/`deny_paths`/`deny_commands`/`network` | Claude: `.claude/settings.json`의 sandbox·permissions.deny (deep merge). Codex: `.codex/config.toml`의 sandbox_mode·network_access. OpenCode: `opencode.json` permission 패턴 규칙(sandbox 격리는 강제 안 됨). 공통: `.claude/hooks/protect_paths.py` (Claude file_path + Codex apply_patch/Bash + OpenCode 플러그인 변환 입력 검사) |
| `verification.verify_script: true` | `verify.sh` + Stop 훅 배선 (`false`면 둘 다 없음) |
| `verification.ci_gate: true` | `.github/workflows/harness-verify.yml` |
| `verification.reviewer: true` (기본) | Claude: `.claude/agents/reviewer.md`. Codex: AGENTS.md 에이전트 역할 절의 reviewer 기술. OpenCode: `.opencode/agents/reviewer.md`. 공통: 가드레일의 완료 전 판정 규칙 (`false`면 제외) |
| `verification.review_lenses` | reviewer 에이전트의 검토 렌즈 |
| `verification.tdd: recommended`/`required` | CLAUDE.md/AGENTS.md 가드레일·검증 절 + `.claude/rules/guardrails.md` TDD 문구, reviewer TDD 점검 항목 (required면 증거 없을 때 FAIL 지시), 랄프 프롬프트 단계 |
| `presets` | Claude: `.claude/rules/` 프리셋 규칙 (`paths:` 스코프). Codex: AGENTS.md 프리셋 규칙 절. AKS/VM이면 정책 체커 복사본 |
| `cost.model_policy`/`verification_model_tier`/`model_upgrade_approval`, `agents[]` | Claude: `.claude/agents/<name>.md`와 reviewer에 기본 `model: inherit`(현재 사용자가 쓰는 모델 상속). tiered 구분과 reviewer·`verification: true` 역할의 standard/deep 상향은 `model_upgrade_approval` 명시 승인이 있을 때만 fast=haiku/standard=sonnet/deep=opus로 반영하고, 승인 없으면 inherit로 되돌린다. Codex: AGENTS.md에 현재 모델 사용과 승인 규칙을 기술한다 |
| `skills[]` | Claude: `.claude/skills/<name>/SKILL.md`, Codex: `.agents/skills/<name>/SKILL.md`, OpenCode: `.opencode/skills/<name>/SKILL.md` (같은 내용, description에 "Use when ...") |
| `mcp.allowlist` (비어 있지 않을 때만) | Claude: `.mcp.json` additive 병합. Codex: `.codex/config.toml` `[mcp_servers.<name>]` command/args (url 방식은 변환 안 하고 주석). OpenCode: `opencode.json` `mcp` local command 배열/remote url |
| `mcp.registry` | 모든 호스트 npx MCP args에 `--registry=<url>` 반영 + `.harness/policy.json`의 mcp.registry 기록 (doctor 대조) |
| `interview.approval_evidence` | `.harness/policy.json` 기록 + auto-merge/full/고위험 게이트 (형식+오프라인 실존 검사, PR·승인 여부는 사람 대조) |
| `traceability.enabled: true` | `traceability.yaml`, `docs/adr/` |
| `topology.kind: multi-repo-msa` | 서비스별 override — Claude: `CLAUDE.md` + `.claude/settings.json`, Codex/OpenCode: `AGENTS.md` |
| `team.managed_settings: true` 또는 `team.sharing: managed` | `.harness/managed-settings.json` + `.harness/managed-settings.README.md` (Claude 전용, 배포는 수동. codex만이면 경고 후 미생성) |
| `pr.automation: draft`/`ready`/`auto-merge` | `scripts/create_pr.py` (pr 설정 내장, 단계 표기. 단계 변경 재렌더 시 갱신, `none` 전환 시 자동 삭제 없이 경고 + doctor FAIL) |
| `pr` 결정 (렌더마다) | `.harness/policy.json`의 pr 결정 기록 (doctor가 seed·생성 스크립트와 대조) |
| `pm.mode: basic`/`full` | `scripts/pm_report.py` (pm 설정 내장, 모드 표기. `--html`로 `docs/pm-dashboard.html` 생성. 모드 변경 재렌더 시 갱신, 하향 전환 시 자동 삭제 없이 경고 + doctor FAIL) |
| 구버전 `pm.dashboard_on_start`/`dashboard_on_start_consent` | 무시 + WARN (v0.9.7 자동 열기 제거. 기존 `scripts/dashboard_on_start.py`·SessionStart 배선 잔존은 재렌더/doctor 감지, 자동 삭제 없음) |
| `pm.dashboard_server: auto` (basic/full, 기본) | SessionStart 훅이 `pm_report.py --ensure-server`로 로컬 서버 자동 실행+주소 출력 (브라우저 자동 열기 없음, 중복 실행 없음). `off`/`none`이면 미배선 |
| `pm.nag_on_start: summary`/`detail` (basic/full) | `scripts/nag_on_start.py` + SessionStart 훅 배선 (`off`/`none`이면 미배선, 구버전 seed 기본 summary) |
| `pm.mode: full` | `scripts/sync_issues.py` (GitHub Issues 연동, 기본 dry-run) |
| `pm` 결정 (렌더마다) | `.harness/policy.json`의 pm 결정 기록 (doctor가 seed·생성 스크립트와 대조) |
| (항상) | `.harness/interview-state.yaml`, `.harness/manifest.yaml` (seed 해시·파일 해시·미적용 제안), `.gitignore` 병합, `reports/.gitkeep` |
| (거부 기록 시) | `.harness/rejected.yaml` (경로+제안 해시) |


## spec-seed 요구사항 종류 필드 (0.9.6)

- `requirement_kind`: `planning`(기획 요구사항) 또는
  `development`(개발 요구사항). 없으면 기존 파일 호환을 위해
  `development`로 취급한다. 한국어 `기획`/`개발`도 읽을 수 있지만
  새 파일에는 영문 값을 쓴다.
- `source_requirements`: SRS의 근거 RFP 요구사항 ID 목록.
  예: `covers: ["RFP-001"]`. `derived_from`에도 같은 ID를
  기록해 그래프와 문서에서 추적한다.
- `interview.mode`: `easy`(쉬운 모드, 기본 권고) | `expert`(전문가 모드).
  인터뷰 시작 때 선택해 기록하고 다음 세션에도 유지한다. 중간에
  "전문가 모드로 바꿔줘"/"쉬운 모드로 바꿔줘"라고 말하면 그 시점부터
  질문 방식이 바뀌고 기록이 갱신돼 다음 세션에도 유지된다. 전환
  안내는 단계가 바뀔 때마다 한 줄로 안내하고 매 질문마다는 아니며,
  실제로 전환하면 한 번 확인한다. 한글 표기(쉬운/전문가)는 읽을 때만 인정하고 기록은
  easy/expert로 한다. 없으면 쉬운 모드로 본다. 모드는 질문 언어·묶음
  방식만 바꾸고 판정 기준·필수 결정 항목은 바꾸지 않는다. policy.json에
  `interview_mode`로 기록된다.
- `interview.preset`: `none`(기본) | `beginner`(초보자 프리셋).
  beginner면 쉬운 모드, gated, 샌드박스 켜기·autoAllow 끄기, 네트워크
  ask/deny, deny 비우지 않기, PR none/draft, PM none/basic, 모델 상속,
  `cost.max_turns` 30 이하, `cost.require_cost_confirmation: true`,
  `implementation.ralph_max_iterations` 5 이하,
  `ralph_max_attempts` 2 이하, 오케스트레이션 sequential/off를
  validate/render가 강제한다(위반 시 거부). policy.json에
  `interview_preset`로, interview-state에 `preset`으로 기록된다.
  프리셋은 질문 축소와 안전 상한일 뿐 게이트 기준·권한 승인·위험
  수용 기록을 낮추거나 대신하지 않는다. 디자인 선택은 형태·종류만
  묻고 종류 세부·UX 깊이(간단 UX 고정, 화면 없으면
  not_applicable)·디자인 스킬 참고(auto 고정)는 묻지 않으며,
  벗어난 값(detailed·none·세부 값)은 거부한다.
- `interview.stage`: `interview`(인터뷰) | `spec`(스펙 확정) |
  `implementation`(구현) | `verification`(검증) | `done`(완료).
  현재 진행 단계이며 단계가 바뀔 때 seed와 interview-state `stage`에
  함께 기록한다. 대시보드 상단은 state 기록만 읽고, 없거나 알 수 없는
  값이면 원장 상태로 추정하지 않고 "기록 없음"으로 표시한다.
- `interview.ux_depth`: `unset`(아직 안 고름) | `simple`(간단 UX,
  선권고) | `detailed`(상세 UX) | `not_applicable`(화면 없는 형태).
  화면 있는 형태(web/mobile-app/desktop)이거나 화면 신호가 있으면
  구성 단계에서 간단/상세 중 골라 기록한다. 간단 UX는 화면 흐름·
  빈 화면/오류/로딩·기기 대응 대표 질문 2~3개(최소 질문 필수),
  상세 UX는 접근성·디자인 시스템 재사용·형태별 질문까지 묻는다.
  policy.json에 `ux_depth`로, interview-state에 `ux_depth`로
  기록되고, design 기록의 `depth`와 맞지 않거나 기록이 없으면
  req_check가 P1로 잡는다. 화면 있는 형태에서는 `ux_depth`가
  미기록이거나 `not_applicable`이어도 design `not_applicable`
  기록이면 P1이다(화면 없는 형태의 `not_applicable`+사유는 허용).
  로그인 페이지·대시보드 화면·화면 전환 같은 화면·페이지 복합
  키워드도 디자인 신호다.
- `interview.ux_design_skill`: `unset` | `auto`(선권고) | `none`.
  인터뷰 단계에서 설치된 외부 UX 설계 스킬(예: ui-ux-pro-max)을
  참고할지 고른다. auto면 스타일·팔레트·폰트·UX 규칙을 근거로
  상세 UX 파생 후보를 제안하고 간단 UX 답변을 대조하며, 스킬이
  없으면 내장 질문으로 폴백해 인터뷰를 막지 않는다. none이면
  내장 질문만 쓴다. 실제로 참고한 이름은
  `interview.ux_design_skill_name`(설치된 스킬 이름만, 경로·URL
  금지)과 design 기록 `skill`에 남기고 폴백이면 비운다. 스킬은
  동봉·복사하지 않는다. policy·state에 같은 이름으로 기록된다.
- `interview.frontend_design_skill`: `unset` | `auto`(선권고) |
  `none`. 구현 단계에서 설치된 외부 화면 구성 스킬(예:
  frontend-design)을 참고해 화면을 만들지 고른다. auto면 생성
  하네스 규칙(CLAUDE.md/AGENTS.md 공통 본문)에 참고 지시를
  명시하고, 없으면 내장 규칙으로 폴백해 구현을 막지 않는다.
  참고한 이름은 `interview.frontend_design_skill_name`에 남긴다.
  스킬은 동봉·복사하지 않는다. policy·state에 같은 이름으로
  기록된다.
- `interview.code_map_tool`: `unset`(아직 안 고름, 기본 꺼짐) |
  `none`(꺼짐 확정, 선권고) | `builtin`(내장 코드 지도 수동 생성) |
  `spannercg`(외부 SpannerCG 조언 전용 참고). 용도는 심볼·호출
  경로·영향 범위 조회와 다중 저장소 조회이며, 큰 브라운필드
  저장소에서 영향 범위를 물을 때 적합하고 작은 저장소에서는 이득이
  없을 수 있다. 전문가 모드·팀 프로젝트에서만 묻고, 쉬운 모드·
  초보자 프리셋에서는 묻지 않고 `none`으로 기록한다(프리셋에서
  벗어난 값은 거부). SpannerCG는 동봉·자동 설치하지 않는다.
  선택하면 다운로드(npm `@google-cloud/spannercg`, 버전 핀, Node.js
  22.16+)·설치 안내를 제시해 사용자가 직접 설치하고, 설치 확인
  후에만 참고한다. 팀 공용은 Spanner Enterprise 인스턴스(과금·
  gcloud 인증·CI 동기화), 로컬 단독은 Docker Spanner Omni(자원
  부담·Windows 공식 지원 없음)가 필요하다. 없으면 내장 코드
  지도로 폴백한다. 실제로 참고한 이름은
  `interview.code_map_tool_name`에 `spannercg`로 남기고, 폴백·
  미참고면 비운다. 조언 전용이라 게이트·완료 판정 근거로 쓰지
  않으며, 낡은 그래프는 수정 전 원본 확인으로 보완하고,
  `--store-source` 기본 끔과 비밀 파일 제외 확인 전 민감 저장소
  연결 금지를 지킨다. policy·state에 같은 이름으로 기록된다.
- `interview.product_kind`: `unset` | `game`(게임) |
  `data-management`(정보 관리) | `commerce`(쇼핑/결제) |
  `content`(콘텐츠/미디어) | `work-tool`(업무 도구) |
  `community`(커뮤니티/소셜) | `education`(교육) | `custom`(직접
  입력). 형태 다음 단계에서 고르고, 종류별 세부(게임 장르, 관리
  대상 데이터 등)는 `interview.product_kind_detail`(한 줄 100자
  이하)에 적는다. custom이면 detail 필수다. 형태·종류·세부는
  단계별로 좁혀 묻고 각 단계 선권고·예시를 붙이며, 모르겠으면
  추천으로 진행해 가정으로 기록한다. 종류에 따라 UX 인터뷰
  질문과 파생 후보가 달라진다. policy·state에 같은 이름으로
  기록된다.
