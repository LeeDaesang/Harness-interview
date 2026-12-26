# 인터뷰 차원 — 하네스 결정용

각 차원은 clarity 0.0–1.0으로 채점한다. Ambiguity = 1 − Σ(clarity × weight).
게이트: Ambiguity ≤ 0.20, 그리고 권한(permission)·검증(verification) clarity ≥ 0.80.
validate_seed/render_harness가 clarity로 ambiguity를 재계산하고,
`interview.decisions`에 permission/verification 결정 근거가 있는지까지 검사한다
(근거가 없으면 거부). 강제 진행 시 약한 차원은 open_questions에 "차원명: 내용"으로
전부 명시해야 하고, 권한·검증 최소 점수는 open_questions로도 우회할 수 없다.
단, clarity는 인터뷰 진행자의 자기채점이다. 게이트는 재계산과 기록 존재를
강제할 뿐 점수가 실제 이해도를 반영하는지 보증하지 않으므로, 근거 없이
점수만 높게 매기지 않는다.
clarity 측정 지표: 차원마다 필수 결정 항목 확정 여부와 근거 evidence(사용자 답변·기존 문서·스캔 결과)를 decisions에 기록하고, 파일럿에서 점수와 재질문·수정 횟수를 대조한다.

| 차원 | 가중치 | 무엇을 확정하나 |
|---|---|---|
| goal | 0.14 | 프로젝트 목적, 유형(신규/기존), 성공 기준 |
| topology | 0.14 | 단일/모노레포/다중 레포 MSA, 서비스 소유권, 계약 경계 |
| stack | 0.08 | 언어/프레임워크, 빌드·테스트 명령 (profiler가 대부분 답함) |
| autonomy | 0.10 | 에이전트 자율성 수준 (ask / gated / auto), PR 자동화 단계, 요구사항 PM 모드 (team 라운드와 함께) |
| permission | 0.14 | permission/sandbox 정책, deny baseline, 비밀값·네트워크 |
| verification | 0.14 | 검증 강도, verify.sh 구성, CI 게이트, 리뷰 방식 |
| traceability | 0.08 | RFP/SRS/ADR/traceability 연결 여부와 방식 |
| team | 0.06 | 팀 규모, 공유 범위 (managed/project/local), PR 자동화 단계, 요구사항 PM 모드 (autonomy 라운드와 함께) |
| cost | 0.06 | 모델 티어, effort, 컨텍스트 예산 정책 |
| mcp_memory | 0.06 | MCP allowlist와 승인 방식, 메모리·지식 축적 정책 |

## 차원별 질문 뱅크 (심층 인터뷰 방식: 게이트 차원은 한 질문씩, 독립 차원은 frontier 라운드)

아래 질문은 백지로 그대로 던지지 않는다. 스캔 결과·기존 답변·일반 관행을 근거로
"권고: X — 이유는 ..."를 먼저 제시하고 사용자가 승인/수정/기각하게 한다(선권고).
권고를 그대로 승인하면 clarity를 높게 잡되, 근거가 가정인 경우 0.7 상한을 적용한다.

쉬운 모드·초보자 프리셋에서는 아래 쉬운 질문 문안을 쓴다(원본은
references/easy-mode.md "쉬운 질문 문안" 절). 전문가 문안을 즉석 번역하지 않는다.
초보자 프리셋에서는 기획 질문(goal·성공 기준·제외 범위)만 묻고,
개발 결정은 안전 기본값 묶음을 한 번 보여줘 추천안 승인으로 확정한다.
추천안 승인 인정 조건과 용어표는 references/easy-mode.md가 원본이다.

| 차원 | 쉬운 질문 문안 |
|---|---|
| goal | "이걸로 무엇을 만들고 싶으세요? 누가 주로 쓰나요? 잘 됐다는 걸 어떤 숫자로 확인하면 좋을까요?" |
| topology | "프로그램이 한 덩어리인가요, 여러 개로 나뉘어 있나요? 잘 모르겠으면 제가 살펴보고 추천안을 드릴게요." |
| stack | "지금 쓰는 도구와 검사 방법이 이게 맞나요? 잘 모르겠으면 살펴본 결과로 갈게요." |
| autonomy | "제가 어디까지 먼저 해도 될까요? 위험한 일은 꼭 물어보고 할게요." |
| permission | "격리된 공간에서만 실행하게 할까요(샌드박스)? 비밀번호 파일처럼 건드리면 안 되는 곳은 기본 목록으로 막아 둘게요. 인터넷 사용은 매번 물어보고 할까요?" |
| verification | "완료 검사를 한 번에 실행하는 파일(verify.sh)을 만들까요? 다 됐다고 말하기 전에 이 검사를 통과해야 합니다." |
| traceability | "요구사항과 만든 결과를 연결해 기록해 둘까요? 나중에 왜 이렇게 만들었는지 찾을 수 있습니다." |
| team | "혼자 쓰나요, 여럿이 함께 쓰나요?" |
| cost | "반복 실행은 비용이 커질 수 있어 최대 5회로 막아 둘게요. 상한에 닿으면 멈추고 보고합니다." |
| mcp_memory | "꼭 연결해야 하는 외부 도구가 있나요? 없으면 최소로 시작할게요." |

### goal
- 이 프로젝트로 최종적으로 무엇을 만들려고 하나요? 성공했다고 말할 수 있는 기준은요?
- 신규 프로젝트인가요, 기존 프로젝트에 하네스를 얹는 건가요?
- 규제/보안/데이터 민감도가 높은 영역인가요? (금융, 의료, 개인정보 등)

### topology (MSA 감지 시 Round 0에서 먼저)
- 서비스가 몇 개이고, 각 서비스의 소유 팀/담당자는 누구인가요?
- 서비스 간 계약(API/이벤트)은 어디서 관리하나요? 계약 변경 승인 절차가 있나요?
- 공통 규칙은 상위에서 한 번 정하고 서비스별로 override하는 구조를 원하나요?

### stack
- (profiler 결과 확인) 감지된 스택이 맞나요? 빌드/테스트 명령은 이게 맞나요?
- 팀 표준으로 강제할 lint/format 도구가 있나요?
- 출발점 프리셋이 필요한가요? 앱 스택(Spring/Python)과 배포 환경(Private AKS/VM·온프레미스)은
  복수 선택할 수 있어요. 백지에서 기획부터 시작하면 blank-pm을 고르세요. (seed의 presets에 기록)

### autonomy
- 에이전트가 어디까지 스스로 해도 되나요?
  - ask: 모든 변경 전 확인 (안전, 느림)
  - gated: 일반 작업은 자율, 위험 작업(삭제/배포/계약 변경)만 승인 (권장 기본값)
  - auto: 자율 실행 + 사후 검증 (빠름, 검증 게이트 필수)
- `--dangerously-skip-permissions` 같은 확인 우회를 허용할 건가요? (기본: 금지, 일회용 컨테이너에서만)
- 대상 호스트는 어디인가요? (새 차원이 아니라 autonomy/team frontier 라운드에서
  함께 묻는다. seed `targets`에 목록으로 기록한다.)
  - `both`(선권고, `[claude-code, codex]`): 공통 파일은 한 벌만 생기고 호스트별
    파일(CLAUDE.md/AGENTS.md, settings/config, 훅 배선)만 갈라진다. 나중에
    다른 호스트를 추가하는 비용보다 처음부터 만드는 비용이 작다.
  - `claude-code`만 / `codex`만 / `opencode` 포함 조합: 쓰는 호스트만
    고른다. Codex는 프로젝트 신뢰와 `/hooks` 훅 신뢰 승인이 있어야 훅이
    동작하고, 에이전트/규칙 파일은 AGENTS.md 본문 기술로 대체됨을
    고지한다. OpenCode는 AGENTS.md/opencode.json/.opencode/skills·
    agents·plugins가 생기지만 샌드박스 격리가 permission으로 강제되지
    않고 플러그인 로드(V1/V2)가 실세션 미검증임을 고지한다.
- 연계 플랫폼은 어디인가요? `platform.provider: github|gitlab|none` 중 고르게 한다(원격·CI 파일로 추정되면 선권고 제시). GitHub=`gh` PR·Actions, GitLab=`glab` MR·`.gitlab-ci.yml`, none=PR/MR·이슈·CI 게이트 없음. 계정 연결은 사용자 CLI 로그인이며 토큰은 저장하지 않는다.
- PR/MR 자동화는 어느 단계까지 맡길 건가요? (새 차원이 아니라 autonomy/team frontier
  라운드에서 함께 묻는다. 선권고는 `draft`.)
  - `none`(0, 기본): 자동화 없음, 기존 동작. `scripts/create_pr.py`를 만들지 않는다.
  - `draft`(1, 선권고): push + Draft PR 생성까지만. Ready 전환·리뷰 요청·머지는
    사람이 하고, 리뷰어 지정·체크 대기·머지는 절대 하지 않는다.
  - `ready`(2): 일반 PR + 리뷰어(CODEOWNERS 또는 seed `pr.reviewers`)·라벨 지정 +
    CI 체크 대기 후 결과 보고. 머지는 사람이 한다.
  - `auto-merge`(3): 2단계에 더해 체크 통과 시 `gh pr merge --auto`로 자동 머지.
    사람 확인 없이 머지까지 가므로 위험을 명시하고, seed의
    `interview.risk_acceptance`에 `target: auto-merge` 구조화 항목과 `interview.approver`,
    승인 외부 증거 `interview.approval_evidence`가 모두 있어야
    validate/render를 통과한다 (`--force` 우회 불가).
  - 질문 시점에 전제를 고지한다: GitHub(`gh`)/GitLab(`glab`) 중 `platform.provider`로 고르고 사용자 CLI 로그인을 쓰며 토큰은 저장하지 않는다. 전제가 맞지 않으면 `none`을 권고한다.
  - 단계를 정하면 후속으로 base 브랜치(기본 `main`)·브랜치 접두사(기본 `feature/`)를
    확인하고, 2·3단계면 라벨/리뷰어, 3단계면 머지 방식(squash/merge/rebase,
    기본 squash)과 위험 수용·승인자를 확정해 seed `pr` 섹션에 기록한다.
- 요구사항 PM은 어느 모드로 운영할 건가요? (새 차원이 아니라 autonomy/team
  frontier 라운드에서 함께 묻는다. 선권고는 `basic`.)
  - `none`(기본): PM 없음, 기존 동작. PM 스크립트를 만들지 않는다.
  - `basic`(선권고): 담당·기한·마일스톤·상태 기록 + `scripts/pm_report.py`
    진행현황 보고와 단일 파일 HTML 대시보드(`--html` →
    `docs/pm-dashboard.html`, 생성 시점 기준·실시간 아님) 포함.
  - `full`: basic + 승인 게이트(spec-seed approval 기록과 승인 외부 증거
    `approval_evidence` 없으면 스펙 렌더 거부) + GitHub/GitLab Issues 연동(`scripts/sync_issues.py`, 기본 dry-run).
  - 질문 시점에 한계를 고지한다: 파일 기반이라 원장을 고친 뒤 보고를 다시
    실행해야 최신이고, full의 이슈 연동은 `platform.provider`의 GitHub(`gh`)/GitLab(`glab`) 전제이며 Jira는 지원하지 않고 토큰은 저장하지 않는다.
  - 모드를 정하면 후속으로 report_path(기본 `docs/pm-report.md`)와 기한
    임박 기준 overdue_warn_days(기본 3)를 확인해 seed `pm` 섹션에 기록한다.
  - basic/full이면 대시보드 로컬 서버 자동 실행도 함께 묻는다
    (선권고 `auto`): 세션 시작 시 127.0.0.1 서버를 자동 실행해 주소만
    출력하고 브라우저는 열지 않으며, 이미 떠 있으면 중복 실행하지
    않는다. `off`면 자동 실행하지 않고 수동 `--serve`만 쓴다. 세션
    시작 자동 최신화/브라우저 열기는 없으며(v0.9.7 제거), 정적 파일은
    필요할 때 `pm_report.py --html`로 수동 생성한다고 고지한다.
    결정은 seed `pm.dashboard_server`에 기록한다.
  - basic/full이면 세션 시작 잔소리도 함께 묻는다 (선권고 `summary`):
    `summary`는 기한 초과·장기 차단(3일 이상)·담당 미정·기한 임박의
    건수와 가장 오래된 항목, 다음 행동 한 줄만 출력하고, `detail`은
    항목 목록까지, `off`는 끈다. 항목이 없으면 아무것도 출력하지 않는다. 텍스트 출력만이라
    동의 게이트가 필요 없고, 구버전 seed에 없으면 summary가 기본이다.
    결정은 seed `pm.nag_on_start`에 기록한다.

### permission
- 절대 건드리면 안 되는 경로/파일이 있나요? (.env, 자격증명, 운영 설정 등)
- 샌드박스를 켤 건가요? (권장: 켜되 autoAllow는 명시적으로 끄기)
- 네트워크 접근(외부 API, 패키지 설치)을 에이전트에게 허용하나요?
- 샌드박스를 끄거나 deny_paths/deny_commands 중 하나라도 비우려면, 그 위험을 누가 어떤 사유로 수용하는지
  확인해 seed의 `interview.risk_acceptance`에 기록한다 (기록 없으면 렌더 거부).
  결정 근거는 `interview.decisions`의 permission 항목에 남긴다.

### verification
- "완료"의 기준은 무엇인가요? 어떤 검사가 통과해야 머지할 수 있나요?
- verify.sh 단일 진입점으로 테스트+lint+계약 검사를 묶을까요?
  (`verify_script: false`면 verify.sh와 Stop 훅이 없고, `ci_gate: true`면
  `.github/workflows/harness-verify.yml`이 생긴다. CI 게이트는 verify.sh를
  호출하므로 둘을 함께 켜는 것을 권장한다.)
- 코드 리뷰는 사람만 하나요, 에이전트 리뷰 렌즈를 몇 개 붙일까요?
  결정 근거는 `interview.decisions`의 verification 항목에 남긴다 (없으면 렌더 거부).
- TDD 모드는 구성 인터뷰에서 묻지 않는다. 기본값 `recommended` +
  `verification.tdd_confirmed: false`로 두고, 요구사항·스펙 확정 후 첫
  구현 착수 전에 off / recommended(선권고) / required 중 선택해 확정한다
  (절차는 SKILL.md의 TDD 절, 생성 문서의 구현 착수 전 확인 안내 참고).
  기존 seed에 `verification.tdd`가 이미 있으면 다시 묻지 않는다.
- 구현 방식(일반 구현/랄프 루프)도 구성 인터뷰에서 묻지 않는다. 기본값
  `interactive` + `implementation.mode_confirmed: false`로 두고, 스펙
  확정 게이트에서 TDD 모드 선택과 함께 일반 구현(선권고) / 랄프 루프
  자율 개발 중 선택해 확정한다. 랄프는 토큰 소모가 훨씬 크다는 경고를
  선택지 설명에 표시하고, 고르면 보고 주기도 그 자리에서 물어 시작 전
  한 번 더 확인한다 (절차는 SKILL.md의 구현 방식 절 참고). 기존 seed에
  `implementation.mode`가 이미 있으면 다시 묻지 않는다.

### traceability
- 요구사항(RFP/SRS)에서 코드·테스트까지 추적이 필요한가요?
- 설계 결정은 ADR로 남길까요? traceability.yaml을 원장으로 쓸까요?

### team
- 몇 명이 이 하네스를 공유하나요? 개인용인가요, 팀 표준인가요?
- PR 자동화 단계와 요구사항 PM 모드는 autonomy 라운드 질문과 함께 확정한다 (위 autonomy 절 참고).
  팀 리뷰 관행(CODEOWNERS 유무, 필수 리뷰어, 라벨 규칙)이 2·3단계의
  리뷰어/라벨 기본값을 정하므로, 스캔에서 CODEOWNERS가 보이면 근거로 인용한다.
- 조직 강제 정책(managed settings)이 필요한가요, 프로젝트 설정으로 충분한가요?
  (필요하면 `team.managed_settings: true`로 `.harness/managed-settings.json`과
  배포 안내를 생성하되, 실제 배포는 수동 작업임을 알린다.)

### cost
- 서브에이전트 모델 정책을 정한다. 선권고는 **현재 모델 상속**
  (`cost.model_policy: inherit`)이다. 서브에이전트와 reviewer가 사용자가
  현재 쓰는 모델로 실행되며, Claude 에이전트 파일에는 `model: inherit`로
  적힌다. 대안은 **티어 구분**(`tiered`: fast=haiku / standard=sonnet /
  deep=opus)이지만, 사용자가 지정한 모델보다 상위 모델을 쓸 수 있으므로
  인터뷰에서 명시 승인받은 경우에만 고르고 승인 기록을 seed
  `cost.model_upgrade_approval`에 남긴다.
- 현재 모델이 낮은 모델이면 상속 시 reviewer 같은 검증 품질이
  떨어질 수 있음을 경고로 명시한다. 그 경우 전체 티어 구분으로 바꾸지
  않고 **검증 역할만 티어 상향**(`cost.verification_model_tier:
  standard|deep`)을 고를 수 있다. 적용 대상은 내장 reviewer와
  `verification: true`로 표시한 에이전트뿐이며, 나머지 역할은 현재 모델을
  상속한다. 이 상향도 명시 승인이 필요하고 승인 기록의 scope는
  `verification` 또는 `all`이어야 한다.
- 승인 기록은 `{approved: true, scope: tiered|verification|all, approver,
  approved_at, reason}` 형식으로 seed에 남긴다. 승인 없으면 tiered와 검증
  상향 요청은 적용하지 않고 현재 모델 상속으로 돌아간다. 구버전
  `model_policy: single`은 현재 모델 하나로 상속한다는 뜻으로 읽으며
  sonnet으로 고정하지 않는다. 기존 seed에 model_policy가 명시돼 있어도
  상위 모델 사용은 승인 기록이 있을 때만 적용한다.
- 컨텍스트/비용 상한(maxTurns, 예산)을 걸까요?

### mcp_memory
- 꼭 필요한 MCP 서버가 있나요? (없으면 최소로 시작 권장)
- npx MCP 서버를 쓴다면 사내 npm 미러가 있나요? 있으면 `mcp.registry`에
  https URL을 기록해 `--registry`로 고정하고, 없으면 실행 시점 자동
  설치·무결성 미검증임을 고지한다 (버전 핀만으로 공급망 무결성이
  보장되지 않는다). registry URL에 자격증명/토큰을 넣지 않는다.
- 세션 간 기억은 파일 기반으로 남길까요? 무엇을 남기고 무엇을 남기지 않을까요?

## 채점 가이드

- 0.0–0.3: 거의 모름. 질문을 계속 파고든다.
- 0.4–0.6: 방향은 있으나 구체 결정이 없음. 선택지+트레이드오프를 제시한다.
- 0.7–0.8: 결정됨. 근거와 기각 대안이 기록되면 0.8.
- 0.9–1.0: 결정+근거+예외 상황까지 확정.
- "기본값 채택"은 최대 0.7까지만 인정하고 assumption으로 기록한다.

## 기록 규칙

- 인터뷰 진행자는 seed의 `interview.interviewer`, 승인자는 `interview.approver`,
  승인 시각은 `interview.approved_at`(ISO 8601 + 시간대, 따옴표 포함)에 남긴다.
- permission/verification 결정은 근거(rationale)와 기각 대안을
  `interview.decisions`에 반드시 남긴다. 근거 없는 게이트 차원 결정은 렌더가 거부된다.
- PR 자동화 단계 결정은 autonomy 또는 team 차원 결정으로 근거·기각 대안과 함께
  남기고, 단계 값 자체는 seed `pr` 섹션에 기록한다. `auto-merge`면
  `interview.risk_acceptance`에 `{target: auto-merge, accepted: true, reason}` 항목을 적고
  승인자(`interview.approver`)와 승인 외부 증거
  (`interview.approval_evidence`: git-commit/pr/codeowners 참조)를 기록해야 한다.
  하나라도 없으면 validate/render가 거부하며 `--force`로도 우회할 수 없다.
- 요구사항 PM 모드 결정도 autonomy 또는 team 차원 결정으로 근거·기각 대안과
  함께 남기고, 모드 값 자체는 seed `pm` 섹션에 기록한다. `full`이면 승인
  게이트와 GitHub Issues 연동 전제를 결정 근거에 명시하고, 승인 외부 증거를
  spec `approval.evidence` 또는 harness-seed `interview.approval_evidence`에
  남긴다. MCP 사내 미러는 `mcp.registry`로 기록한다.

## 인터뷰 수준 모드 (쉬운 모드 / 전문가 모드)

시작 때 수준을 한 번 묻고 seed `interview.mode`(`easy` 기본 권고 |
`expert`)에 기록해 다음 세션에도 유지한다. 모드 전환 안내는 단계가 바뀔 때마다 한 줄로 안내한다: "모드를 바꾸려면 '전문가 모드로 바꿔줘'
또는 '쉬운 모드로 바꿔줘'라고 말하세요." 매 질문마다는 아니며
단계 전환 시점에만 붙인다. 사용자가 그렇게 말하면 그 시점부터
질문 방식이 바뀌고 선택이 기록돼 다음 세션에도 유지되며, 한 번
확인한 뒤 기록을 갱신한다. 판정 기준과
필수 결정 항목은 모드와 무관하게 동일하다.

- 초보자 프리셋(`interview.preset: beginner`): 쉬운 모드+안전 기본값
  고정+기획 중심 질문 축소+비용 상한 강제. 안전값·상한 위반 seed는
  렌더가 거부한다. 자세한 표와 추천안 승인 인정 조건은 SKILL.md 참고.
- 쉬운 모드: 쉬운 말·예시·결과 설명으로, 항목마다 묻지 않고 묶음
  질문+권고안 기본값("이렇게 할게요: X. 그대로 갈까요, 바꿀까요?")으로
  질문 수를 줄인다. 전문 용어는 첫 등장만 괄호 병기하고 내부 개념
  (clarity·frontier·차원)은 노출하지 않는다. 예: "누가 주로 쓰나요?
  잘 됐다는 걸 어떤 숫자로 확인하면 좋을까요?", "이번에는 안 만들
  것은요? 예: 결제 취소는 다음 버전으로".
- 전문가 모드: 전문 용어로 디테일하게 묻는다. "전문가가 알아서 해"처럼
  묶어서 위임하면 권고안으로 일괄 진행하고 위임 범위·채택안·근거를
  결정 기록에 남긴다. 권한·검증 게이트와 위험 수용·승인 기록은 위임으로
  생략할 수 없다.
- 기록 단계에서는 전문 용어를 병기해 req_check 키워드 검사 경고가
  늘지 않게 한다. seed 필드명·enum 값은 그대로다.

### 쉬운 모드 용어 첫 병기 표

용어표 원본은 references/easy-mode.md "쉬운 모드 용어표" 절이다. 이 문서에 표를
복제하지 않는다 — 복제본이 어긋나는 일을 막기 위해서다. 쉬운 모드에서
전문 용어가 처음 나올 때는 references/easy-mode.md 표의 "쉬운 말(전문 용어)"로 한 번만
병기하고, 이후에는 쉬운 말만 쓴다. 기록 단계에서는 전문 용어를 병기한다.
