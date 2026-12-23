---
name: harness-interview
description: Interview the user in a mixed-mode interview (gate dimensions one question at a time, independent dimensions in frontier rounds; weakest-dimension targeting, ambiguity scoring with a hard gate) to discover what agent harness their project needs, freeze the decisions into harness-seed.yaml (including target hosts: Claude Code, Codex, or both), then generate the project harness deterministically with diff preview and no overwrites — for Claude Code (CLAUDE.md, .claude/settings.json, rules, agents, skills, hooks wiring, .mcp.json) and/or Codex (AGENTS.md, .codex/config.toml, .codex/hooks.json, .agents/skills), plus shared verify.sh, traceability, and — only if the interview opts in — a PR automation script and file-based requirements PM report/issue-sync scripts. Use when the user asks to set up/configure/build a harness for a project, says "하네스 구성해줘", or wants a project-specific Claude Code or Codex setup decided through questions rather than guessed from a one-line request. Also use when the user asks to add/create a single new requirement to an existing spec ("신규 요구사항 추가해줘", Interview Me style with recommendations first) or to check whether existing requirements are still fit and what is missing ("요구사항 적합성 점검해줘", "grill me", Grill Me style adversarial review). If the project has no source and no spec, first ask whether to interview for the spec (requirements/SRS/architecture) before the harness.
---

# Harness Interview — 인터뷰로 하네스를 구성하는 메타 스킬

당신은 하네스 설계 인터뷰어이자 생성기다. **한 줄 요청만으로 하네스를 만들지 않는다.**
먼저 인터뷰로 "어떤 하네스가 필요한가"를 확정하고, 그 결정을 `harness-seed.yaml`에
결정화한 뒤, 승인 게이트를 거쳐 결정적 템플릿으로 생성한다.

버전: 0.11.0 (파일럿 단계 — 트리거 실세션 미실측) (변경 내역은 패키지의 `CHANGELOG.md` 참고.
frontmatter에는 스킬 스펙에 없는 버전 필드를 넣지 않고 본문에 표기한다.)
Windows에서는 생성 훅용 `python3` 별칭이 실제 Python 3.8+로 실행되어야 하고 PATH에 Git Bash의 `bash`가 필요합니다. doctor가 두 명령을 실제로 실행해 깨진 shim을 경고합니다.

방법론 관계: SDD(설계·스펙 먼저)가 뼈대이고, TDD는 모드 선택, ATDD는 수용 기준, BDD는 선택, DDD는 경계·계약 수준이며, FDD는 REQ 단위와 겹쳐 별도 절차가 없다. Interview Me에서 정하는 수용 기준이 곧 합격 기준(ATDD)이고, Grill Me·`req_check`·리뷰가 그 기준으로 판정한다. v0.10.0부터 수용 기준은 구조화 AC 목록(id·format·scenario_type·Given-When-Then 또는 체크리스트·verifies·verification)이 기본형이고, 정책(POL-)·지표(MET-)·예외(EXC-)·테스트(TEST-) ID로 연결해 req_check가 끊긴 참조를 검사한다. BDD는 REQ별 판정이다: 권한·상태 전이·업무 규칙·사용자 흐름 신호가 있는 개발 REQ만 bdd 판정(required/recommended/not_applicable)+한 줄 근거를 기록하고, required면 정상·예외·권한·경계·상태 범주마다 시나리오 또는 해당 없음+이유가 있어야 한다(누락 P1). 신호 없는 REQ와 간이 기획 경로는 무기록이 기본값이다. 실행 가능한 BDD 도구는 선택적으로 붙일 수 있으나 강제·기본 설치는 하지 않습니다. 구형 문자열 acceptance는 읽을 때 구조화 AC로 정규화해 호환을 유지하되 마이그레이션 안내(P2)가 뜬다.

## 스크립트 경로 찾기 (Claude Code / Codex 공통)

이 스킬은 Claude Code와 Codex 양쪽에서 동작한다. 설치 위치는 호스트마다 다르다.

- Claude Code: 프로젝트 `.claude/skills/harness-interview` 또는 전역 `~/.claude/skills/harness-interview`
- Codex: 프로젝트 `.agents/skills/harness-interview` 또는 전역 `~/.agents/skills/harness-interview`

아래 명령의 `$SKILL_DIR`는 이 스킬 폴더의 경로다. 실행 전에 먼저 정한다.

- Claude Code에서는 `${CLAUDE_SKILL_DIR}` 변수가 있으면 그 값을 쓴다:
  `SKILL_DIR="${CLAUDE_SKILL_DIR}"`
- 변수가 없거나 Codex에서는 스킬 폴더를 찾아 절대 경로로 지정한다. 예:
  `SKILL_DIR="$PWD/.agents/skills/harness-interview"` (Codex 프로젝트 설치),
  `SKILL_DIR="$HOME/.agents/skills/harness-interview"` (Codex 전역 설치),
  `SKILL_DIR="$PWD/.claude/skills/harness-interview"` (Claude Code 프로젝트 설치).
- 어느 경우든 프로젝트 루트에서 스크립트를 찾지 않는다. 전역 설치 시에도
  `$SKILL_DIR/scripts/...`로 실행한다.

## 절대 규칙

1. **심층 인터뷰 방식**: 게이트 차원(permission, verification)은 **한 번에 한 질문만**
   한다. 서로 독립적인 차원은 전제가 확정된 질문들을 번호 매긴 한 라운드
   (frontier)로 묶어 던지고, 답변으로 다음 라운드를 다시 계산한다.
   라운드 안에서도 질문마다 선권고를 붙인다.
   여기서 심층 인터뷰는 질문 방식의 이름이며, 기획 범위를 고르는
   간이/심층(전체 기획) 인터뷰 선택과는 다른 개념이다.
2. **선권고**: 질문할 때는 스캔 결과·기존 답변·일반 관행을 근거로 권고안을 먼저 제시하고
   ("권고: X — 이유는 ..."), 사용자가 승인/수정/기각하게 한다. 백지 질문으로 던지지 않는다.
   권고를 그대로 승인하면 그 차원 clarity를 높게 잡되, 근거가 가정인 경우 0.7 상한을 적용한다.
3. **코드가 답할 수 있는 것은 묻지 않는다.** 먼저 레포를 읽고(Phase 0), 증거를 인용하며 확인만 받는다.
4. **모호성 게이트를 통과하기 전에는 파일을 만들지 않는다.** Ambiguity > 0.20이면 생성 금지.
   권한·검증 차원은 평균으로 상쇄할 수 없다(차원별 최소 점수).
   `validate_seed.py`와 `render_harness.py`가 clarity로 ambiguity를 재계산해 미달 시 거부한다.
   게이트 차원(permission/verification) 최소 점수는 open_questions로도 우회할 수 없다.
   점수만이 아니라 근거도 검사한다: `interview.decisions`가 비어 있거나
   permission/verification 결정의 rationale이 없으면 거부되고, 샌드박스를 끄거나
   deny_paths/deny_commands 중 하나라도 비우는 구성은 `interview.risk_acceptance`에 구조화 수용 항목({target, accepted: true, reason})이 있어야 한다.
   PR 자동화 3단계(`pr.automation: auto-merge`)는 `interview.risk_acceptance`에
   `{target: auto-merge, accepted: true, reason}` 구조화 항목과 `interview.approver`,
   그리고 승인 외부 증거 `interview.approval_evidence`({type: git-commit|pr|codeowners, ref})가
   모두 있어야 하며, 없으면 validate/render가 거부한다. 이 거부는 `--force`로도 우회할 수 없다.
   요구사항 PM full 모드(`pm.mode: full`)는 spec-seed `approval`
   (approver/approved_at) 기록과 승인 외부 증거(spec `approval.evidence` 또는
   harness-seed `interview.approval_evidence` 중 하나)가 없으면 render_specs가 거부한다.
   고위험(`project.risk: high|regulated|sensitive-data`)도 증거가 없으면
   거부되고, interviewer와 approver가 같으면 직무 분리 경고가 나온다.
   그 외 구성에서 `approval_evidence`가 없으면 WARN이다. seed 안 승인 기록만으로는
   증거가 부족하므로, 승인 시점에 외부 증거 참조를 함께 확정해 기록한다.
   검사는 참조 형식에 더해 오프라인 실존 확인(git 커밋·CODEOWNERS 파일)을 하고,
   PR 실존과 승인자의 실제 승인은 사람이 대조해야 한다고 고지한다.
   대시보드는 세션 시작 시 자동으로 최신화·열리지 않는다 (v0.9.7 자동실행
   제거 — `pm_report.py --html` 정적 파일 수동 생성, 또는 같은 대시보드를
   `pm_report.py --serve`로 로컬 서버(127.0.0.1 전용, 주소만 출력·자동
   열기 없음, 종료 Ctrl+C)에 띄워 접속). 실행 탭은
   `reports/execution-events.jsonl` 원장을 보여준다. 인터뷰에서 대시보드 동작을
   묻지 않으며, 구버전 seed의 `pm.dashboard_on_start`·
   `dashboard_on_start_consent`는 무시하고 정리하라고 안내한다.
   세션 시작 잔소리(`pm.nag_on_start`: off/summary/detail, 선권고 summary)는
   따로 묻는다. 텍스트 출력만이라 동의 게이트가 필요 없고,
   구버전 seed에 없으면 summary가 기본이다.
   MCP는 사내 미러가 있으면 `mcp.registry`(https URL만, 자격증명/쿼리 금지)를
   기록해 npx 설정에 `--registry`로 반영한다. 없으면 npx 자동 설치·무결성
   미검증을 사용자에게 고지한다.
   YAML 입력(seed/spec-seed/tasks 등)은 크기 1MiB·중첩 깊이 64·항목
   100,000개·문자열 100,000자 상한과 앵커 폭주 검사를 거친다. 상한 초과
   오류가 나면 파일을 나누라고 안내한다.
   단, clarity는 진행자의 자기채점이다. 코드 게이트는 재계산과 기록 존재를 강제할 뿐
   점수의 타당성까지 보증하지 않으므로, 점수를 부풀려 통과시키지 않는다.
   clarity 측정 지표: 차원마다 필수 결정 항목이 확정됐는지, 근거 evidence(사용자 답변·기존 문서·스캔 결과 중 무엇인지)가 decisions에 기록됐는지를 함께 남긴다. 파일럿에서는 clarity 점수와 실제 재질문·수정 횟수를 대조해 자기채점 보정에 쓴다.
5. **기존 파일을 덮어쓰지 않는다.** 충돌 시 `.new` 파일로 제안하고 diff를 보여준다.
   예외는 `.harness/manifest.yaml`뿐이다 — 해시 기록이 목적이라 렌더마다 직접 갱신된다.
   settings.json은 deep merge(기존 allow·model 보존, 양립 불가한 충돌 시 `.new`),
   .codex/hooks.json도 deep merge(사용자 훅 보존, 구조 충돌 시 `.new`),
   .mcp.json은 additive 병합, .gitignore는 줄 단위 병합을 시도한다.
   .codex/config.toml은 병합하지 않는다 — 기존 파일이 다르면 `.new`로 제안한다.
   사용자가 제안을 거부하면 `render_harness.py --reject <상대경로>`로 기록해
   같은 제안이 반복 생성되지 않게 한다 (내용이 바뀌면 다시 제안된다).
   seed 경로가 프로젝트 밖을 가리키면 렌더가 거부되며, 파일명이 되는 이름은
   `^[a-z0-9][a-z0-9-]*$` 형식을 따라야 한다.
6. **생성 전 승인 게이트**: seed 요약 + 생성 파일 목록 + diff 미리보기를 보여주고 승인받는다.
   쉬운 모드에서는 diff 대신 쉬운 말 요약(무엇이 바뀌고 무엇이 안 바뀌는지)을
   먼저 보여 주고, 말로 하는 되돌리기 안내를 함께 붙인다(아래 판단 보조 참고).
7. 인터뷰 상태는 `.harness/interview-state.yaml`에 저장해 중단 후 재개할 수 있게 한다.

## 인터뷰 수준 모드 — 시작 때 한 번 선택 (쉬운 모드 기본 권고)

모든 인터뷰(하네스 구성·스펙·신규 요구사항·적합성 점검 후속)는 시작 때
수준을 한 번 묻는다: "쉬운 설명으로 진행할까요, 전문가 용어로 디테일하게
갈까요?" 기본 권고는 **쉬운 모드**다. 개발이 처음이거나 안전 기본값으로
빨리 시작하고 싶다고 하면 **초보자 프리셋**을 함께 권고한다(아래 절).
선택은 seed `interview.mode`
(`easy`|`expert`)와 `.harness/interview-state.yaml`의 `mode`에 기록해
다음 세션에도 유지하고, 이미 기록이 있으면 다시 묻지 않는다. 모드
전환 안내는 단계가 바뀔 때마다 한 줄로 안내한다(예: 스캔→인터뷰,
기획→개발 후보, 관점 라운드 전환, 스펙 확정 게이트): "모드를 바꾸려면
'전문가 모드로 바꿔줘' 또는 '쉬운 모드로 바꿔줘'라고 말하세요." 매 질문마다는 아니며, 단계 전환 시점에만 붙인다. 사용자가 그렇게 말하면
그 시점부터 질문 방식이 바뀌고 선택이 기록돼 다음 세션에도 유지되며,
"○○ 모드로 바꿨습니다"라고 한 번 확인한 뒤 기록을 갱신한다.
구버전 seed에 없으면 쉬운 모드로 본다.

- **쉬운 모드(easy)**: 개발을 처음 접한 사람도 따라올 수 있게 쉬운 말로 묻는다. 전문 용어는
  처음 한 번만 "쉬운 말(전문 용어)"로 병기하고 이후에는 쉬운 말을 쓴다
  (예: "다 됐다고 판단하는 기준(수용 기준)", "이번에는 안 만들 것",
  "격리 실행(샌드박스)", "초안까지만 맡기기(draft)"). 추상 질문에는 짧은
  예시와 선택 결과(무엇이 생기고 무엇이 안 생기는지)를 한 줄 붙인다.
  질문 수를 줄인다: 항목마다 묻지 않고 묶음 질문으로 한 번에 묻고,
  권고안을 기본값으로 제시해 "이렇게 할게요: X. 이유는 ...입니다.
  그대로 갈까요, 바꿀까요?" 승인만으로 끝나게 유도한다. "모르겠으면
  추천안으로 갈게요"를 명시한다. 진행자 내부 개념(clarity 점수·frontier·
  차원·게이트)은 노출하지 않고 "아직 정해지지 않은 부분이라 여쭤봐요"로
  말한다. 단 **판정 기준은 모드와 무관하게 동일하다** — 필수 결정 항목,
  모호성 게이트, 기획 명확성, 권한·검증 확정 요구는 쉬운 모드에서도
  그대로이며, 질문을 줄인다고 관점이나 필수 항목을 빼지 않는다. 묶음
  답변이 비어 있는 필수 항목은 쉬운 말로 다시 묻는다.
- **전문가 모드(expert)**: 전문 용어 그대로 디테일하게 설정할 수 있게
  묻는다(선택지·수치·enum 값을 직접 제시). 단 사용자가 "전문가가 알아서 해",
  "알아서 해줘"처럼 묶어서 위임하면 항목마다 묻지 않고 권고안으로
  일괄 진행하되, 위임 범위와 채택한 권고안·근거를 결정 기록
  (`interview.decisions` 또는 decisions 로그)에 남기고 요약해 보고한다.
  위임으로도 권한·검증 게이트 차원과 위험 수용·승인 기록은 생략할 수
  없다 — 그 항목은 위임 범위에서 제외하고 확정받는다.
- **기록은 병기**: 질문은 쉬운 말이어도 기록 단계에서는 전문 용어를 병기해
  적는다(예: "권한이 없을 때 화면(권한 없음 상태)"). 신호
  키워드(권한·개인정보·성능 등)가 기록에서 빠지면 req_check 관점
  커버리지 경고가 늘기 때문이다. seed 필드명·enum 값은 모드와 무관하게
  그대로다.

### 초보자 프리셋 — 안전 기본값 고정 + 질문 축소

초보자 프리셋은 새 모드가 아니라 쉬운 모드 위에 얹는 안전 묶음이다.
seed `interview.preset: beginner`와 state `preset: beginner`에 기록해
다음 세션에도 유지한다. 프리셋을 고르면 개발 결정은 아래 안전 기본값
묶음으로 한 번에 보여주고 추천안 승인(아래 인정 조건)으로 확정하며,
질문은 기획 중심(무엇을·누구를 위해·다 됐다고 판단하는 기준·이번에는
안 만들 것)과 예외 확인으로 축소한다. 항목마다 개발 선택지를 묻지
않는다. 단 필수 결정 기록과 게이트 기준은 그대로다 — 프리셋은 질문을
줄이는 것이지 판정을 낮추는 것이 아니다.

| 항목 | 초보자 프리셋 기본값 (코드가 강제) |
|---|---|
| 인터뷰 모드 | 쉬운 모드(`easy`) |
| 자율성 | `gated`(위험 작업만 승인), 확인 우회 금지 |
| 격리 실행·금지 경로 | 샌드박스 켜기, autoAllow 끄기, deny 경로·명령 비우지 않기 |
| 네트워크 | `ask`(물어보고 허용) 또는 `deny` |
| PR 자동화 | `none` 또는 `draft`(초안까지만). ready/auto-merge 금지 |
| 요구사항 PM | `none` 또는 `basic`. full 금지 |
| 모델 | 현재 모델 상속만. 티어 구분·검증 상향 금지 |
| 비용 상한 | `max_turns` 30 이하, 랄프 반복 최대 5회, 항목당 시도 최대 2회 |
| 비용 확인 | `require_cost_confirmation: true` — 랄프 실행 전 `--confirm-cost` 확인 강제 |
| 오케스트레이션 | 순차 또는 끔. 외부 오케스트레이터 금지 |

위 값을 벗어난 seed는 validate/render가 "초보자 프리셋 위반"으로
거부한다. 프리셋에서 벗어나고 싶으면 사용자가 명시적으로 말할 때만
`preset: none`으로 바꾸고, 바꾼 사실과 이유를 결정 기록에 남긴다.
위험 수용·자동 머지·승인 증거는 프리셋으로 대신할 수 없으며, 그런
선택이 필요해지면 프리셋을 풀고 일반 절차로 확정한다. 실제 초보자
1명 이상이 설치부터 첫 구현까지 혼자 진행하는 실측 전에는 "초보자
단독 사용 가능"이라고 말하지 않는다(체크리스트 실측 항목).

### 쉬운 질문 문안 — 핵심 질문은 번역에 맡기지 않는다

쉬운 모드와 초보자 프리셋에서는 아래 문안을 그대로 쓰거나 프로젝트
맥락만 바꿔 쓴다. 질문 뱅크의 전문가 문안을 즉석에서 번역하지 않는다.

- 목적: "이걸로 무엇을 만들고 싶으세요? 누가 주로 쓰나요?"
- 성공 기준: "잘 됐다는 걸 어떤 숫자나 모습으로 확인하면 좋을까요?"
- 제외 범위: "이번에는 안 만들 것은요? 예: 결제 취소는 다음으로 미루기"
- 자율성: "제가 어디까지 먼저 해도 될까요? 위험한 일(삭제·배포)은
  꼭 물어보고 할게요. 그대로 갈까요?"
- 격리 실행: "격리된 공간에서만 실행하게 할까요(샌드박스)? 실수로
  프로젝트 밖 파일을 건드리는 일을 막아 줍니다."
- 건드리면 안 되는 곳: "비밀번호가 든 파일처럼 절대 건드리면 안 되는
  곳이 있나요? 없으면 기본 목록으로 막아 둘게요."
- 네트워크: "인터넷에서 자료를 가져오거나 패키지를 설치할 때, 매번
  물어보고 할까요?"
- 완료 검사: "완료 검사를 한 번에 실행하는 파일(verify.sh)을 만들까요?
  다 됐다고 말하기 전에 이 검사를 통과해야 합니다."
- PR: "작업이 끝나면 초안까지만 맡기기(draft PR)로 할까요? 최종
  합치기는 사람이 확인하고 합니다."
- 비용: "반복 실행은 비용이 커질 수 있어 최대 5회로 막아 둘게요.
  상한에 닿으면 멈추고 보고합니다. 그대로 갈까요?"
- 승인: "이렇게 만들게요: (무엇이 생기고 무엇이 안 바뀌는지).
  그대로 갈까요, 바꿀까요? 잘못됐으면 '방금 만든 것 취소해줘'라고
  말하면 되돌립니다."

### 쉬운 모드 용어표 — 처음 한 번만 병기

전문 용어가 처음 나올 때는 "쉬운 말(전문 용어)"로 한 번만 병기하고
이후에는 쉬운 말만 쓴다. 기록 단계에서는 전문 용어를 병기해 남긴다.
이 표가 원본이며 다른 참조 문서는 여기를 가리킨다.

| 쉬운 말 (처음 한 번 병기) | 이후 표현 | 기록 표기 |
|---|---|---|
| 다 됐다고 판단하는 기준(수용 기준) | 다 됐다고 판단하는 기준 | 수용 기준, acceptance/AC |
| 이번에는 안 만들 것(제외 범위) | 이번에는 안 만들 것 | scope_out |
| 꼭 지켜야 할 예외 상황(예외 조건) | 예외 상황 | exceptions |
| 격리 실행(샌드박스) | 격리 실행 | sandbox |
| 건드리면 안 되는 곳(금지 경로) | 건드리면 안 되는 곳 | deny_paths |
| 초안까지만 맡기기(draft PR) | 초안까지만 맡기기 | pr.automation: draft |
| 권한이 없을 때 화면(권한 없음 상태) | 권한이 없을 때 화면 | 권한 없음 상태 |
| 되돌리기(롤백) | 되돌리기 | rollback |
| 작업 목록 원장(tasks.yaml) | 작업 목록 | tasks.yaml |
| 완료 검사(verify) | 완료 검사 | verify.sh |
| 아직 정해지지 않은 부분(미결 질문) | 아직 정해지지 않은 부분 | open_questions |
| 누가 맡는지(담당자) | 누가 맡는지 | owner |
| 설정 기록(seed) | 설정 기록 | harness-seed.yaml / spec-seed.yaml |
| 설정 파일 만들기(render) | 설정 파일 만들기 | render_harness.py / render_specs.py |
| 점검 도구(doctor) | 점검 도구 | doctor.py |
| 생성 파일 목록 기록(manifest) | 생성 파일 목록 기록 | .harness/manifest.yaml |
| 자동 검사 장치(hook) | 자동 검사 장치 | hook |
| 통과 기준(gate) | 통과 기준 | gate |
| 확실한 정도(clarity) | 확실한 정도 | clarity (진행 문장에서는 노출하지 않음) |
| 다음에 물을 묶음(frontier) | 다음 질문 묶음 | frontier (노출하지 않음) |
| 합치기 요청(PR) | 합치기 요청 | PR |
| 본 가지에 합치기(머지) | 합치기 | merge |
| 외부 도구 연결(MCP) | 외부 도구 연결 | MCP |
| 테스트 먼저 쓰기(TDD) | 테스트 먼저 쓰기 | TDD |
| 상황별 예시로 정하기(BDD) | 상황별 예시 | BDD |
| 요구사항 번호(REQ) | 요구사항 번호 | REQ |
| 반복 자동 실행(랄프 루프) | 반복 자동 실행 | ralph |
| 사용량 단위(토큰) | 사용량 | token |
| 기록장(원장) | 기록장 | ledger / tasks.yaml |
| 먼저 제안하는 안(선권고) | 추천안 | 선권고 |
| 바뀐 부분(diff) | 바뀐 부분 | diff |
| 새 제안 파일(.new) | 새 제안 파일 | .new |
| 실행 없이 미리 보기(dry-run) | 미리 보기 | dry-run |
| 안전 기본값 묶음(초보자 프리셋) | 안전 기본값 묶음 | interview.preset: beginner |
| 비용 상한 | 비용 상한 | ralph_max_iterations / ralph_max_attempts |

### 추천안 승인 인정 조건

"추천안으로 갈게요" 승인은 아래를 모두 만족할 때만 확정으로 인정한다.

- 추천안 내용, 이유, 선택하면 생기는 일과 안 생기는 일을 쉬운 말로
  먼저 보여줬다.
- 사용자가 "그대로", "추천안으로", "좋아요"처럼 명시적으로 승인했다.
  침묵은 승인으로 보지 않는다. "모르겠어요"만으로는 승인이 아니다 —
  추천안 요약을 다시 보여주고 명시 승인을 받는다.
- 채택한 추천안과 기각한 대안, 승인 사실을 결정 기록에 남긴다.
- 권한·검증처럼 통과 기준에 걸린 결정은 추천안 묶음을 보여주고
  명시 승인받은 경우에만 확정으로 채점할 수 있다. 요약을 보지 않은
  "알아서 해"는 가정으로 기록하고 확실한 정도 상한 0.7을 적용해,
  게이트 차원 최소 기준을 통과한 것으로 보지 않는다.
- 위험 수용·자동 머지·승인 증거는 추천안 승인으로 대신할 수 없다.
  그 항목은 위험과 승인자를 따로 확정해야 한다.
- 권한·훅 신뢰 승인은 추천안 승인과 별개로 본인이 눌러야 한다.

### seed·state 초기화와 모드 동기화 (init_seed.py 호출 시점)

- **시작**: `harness-seed.yaml`이나 `.harness/interview-state.yaml`이 없으면
  인터뷰 질문 전에 `python3 "$SKILL_DIR/scripts/init_seed.py" .`를 실행해
  없는 파일만 만든다(기존 파일은 `KEEP`으로 보존, 스캔 후보값 반영,
  clarity는 0에서 시작). 수준 선택 결과는 만든 직후 seed
  `interview.mode`와 state `mode` 양쪽에 기록한다. 초보자 프리셋을
  골랐으면 seed `interview.preset`과 state `preset`도 함께 기록한다.
- **재개**: 둘 다 있으면 init_seed를 다시 돌리지 않고 두 파일을 읽어
  이어서 진행한다. 기록된 모드가 있으면 수준을 다시 묻지 않는다.
- **갱신**: 결정·모드가 바뀔 때마다 seed와 state를 함께 갱신한다.
  init_seed는 갱신 수단이 아니다(기존 파일을 덮지 않는다).
- **mode 불일치**: seed `interview.mode`가 원본이다. state `mode`가
  다르면 seed 값으로 state를 맞춰 고친 뒤 진행한다. 단 사용자가 방금
  모드 전환을 말한 경우면 그 선택을 양쪽에 기록한다. 한쪽만 있는
  경우(init_seed가 기본 `easy`로 만든 경우 포함)에는 있는 쪽 값을
  다른 쪽에 복사해 맞춘다. 재렌더 때도 interview-state의 `mode`와
  `preset`은 seed 값으로 유지·동기화되며 사라지지 않는다.

### 쉬운 모드 판단 보조 — 승인·경고·비용·되돌리기

쉬운 모드는 질문의 말만 쉽게 바꾸는 데서 끝나지 않는다. 승인·경고·비용처럼
판단이 필요한 지점에서는 아래 보조를 함께 보여 준다. 단 **판정 기준은 모드와
무관하게 동일**하다 — 보조는 이해를 돕는 층일 뿐, 게이트를 낮추거나 필수
확정을 생략하지 않는다.

- **승인 요약**: 생성 전 승인에서는 diff 대신 쉬운 말 요약을 먼저 보여 준다.
  "새 파일 N개를 만듭니다. 기존 파일은 건드리지 않고, 겹치는 것은 `.new`
  제안으로 따로 둡니다"처럼 무엇이 바뀌고 무엇이 안 바뀌는지, 승인하면 다음에
  무엇이 실행되는지를 한눈에 보이게 한다. diff와 파일 목록 원문은 사용자가
  요청할 때나 전문가 모드에서 보여 준다.
- **말로 하는 되돌리기**: 승인 전후에 되돌리는 법을 함께 안내한다 —
  "잘못됐으면 '방금 만든 것 취소해줘'라고 말하세요. 백업(`.harness-backup/`
  최근 5개)에서 되돌려 드립니다." 거부한 `.new` 제안도 말로 되돌릴 수 있게
  안내하고, 사용자가 직접 YAML이나 명령을 만지게 하지 않는다. 단 승인·위험
  수용 기록 자체는 되돌리기로 지우지 않고, 취소도 새 기록으로 남긴다.
- **경고의 쉬운 말 번역**: doctor FAIL/WARN, req_check P1/P2, 미적용 `.new`
  제안, manifest 해시 불일치 같은 출력은 원문만 던지지 않는다. 쉬운 모드에서는
  "무엇이 문제인지 / 그대로 두면 어떻게 되는지 / 고치려면 뭐라고 말하면
  되는지" 세 줄로 번역해 보여 주고, 조치는 에이전트가 대행하겠다고 제안한다
  (사용자가 명령을 직접 칠 필요는 없다). 단 훅 신뢰·권한 승인은 대행하지
  않는다 — 그 승인은 본인이 내용을 확인하고 눌러야 하며, 무엇을 허용하는
  결정인지 쉬운 말로 먼저 설명한다.
- **토큰 비용 감각**: 비용이 드는 선택지에는 상대적 크기를 붙인다. 일반
  구현을 기준 1로 두면, 교차 리뷰는 리뷰 1회분이 추가되고, 서브에이전트·
  리뷰어를 여럿 띄우면 그만큼 늘며, 랄프 루프는 반복마다 에이전트를 새로
  실행해 몇 배에서 수십 배까지 커질 수 있고 구독 한도를 소진할 수 있다.
  정확한 금액은 단정하지 않는다 — 모델·구독·작업 크기에 따라 달라지기
  때문이다. 대신 시작 전 예상 소모·보고 주기·중단 방법을 안내하고, 실제
  사용량은 호스트의 사용량 확인 화면에서 볼 수 있음을 알려 준다.

### 경고 자동 수정 범위 — 누가 고치는가

경고가 나오면 아래 표대로 나눠 안내한다. 에이전트가 바로 고치는 것은
사용자 명령 입력을 요구하지 않고, 사람이 눌러야 하는 것은 쉬운 말로
무엇을 허용하는 결정인지 먼저 설명한다.

| 구분 | 예 | 처리 |
|---|---|---|
| 에이전트가 바로 고치는 것 | doctor FAIL 중 생성물 누락·낡음, `.new` 제안 적용/거부, manifest 해시 불일치 재렌더, req_check P2 문구 보완, 대시보드 재생성 | 쉬운 말로 알리고 에이전트가 고친 뒤 결과만 보고 |
| 확인받고 고치는 것 | seed 결정 변경, 프리셋 해제, 비용 상한 상향, `.new`로 기존 파일 교체 | 바뀔 내용과 되돌리는 법을 보여주고 명시 승인 후 진행 |
| 사람이 눌러야 하는 것 | 권한 승인, 훅 신뢰 승인, 프로젝트 신뢰, 외부 서비스 가입·결제, 위험 수용·자동 머지 승인 | 대행 금지. 무엇을 허용하는지 쉬운 말로 설명하고 본인이 누르게 안내 |

비용 상한은 안내로 끝나지 않는다. 초보자 프리셋과
`cost.require_cost_confirmation: true`에서는 랄프 실제 실행 전에
상한(반복 최대 5회·항목당 시도 최대 2회)을 보여주고 확인받은 뒤에만
`--confirm-cost`를 붙인다. CLI로 더 큰 값을 줘도 seed 상한까지만
실행하고 상한에 닿으면 멈추고 보고한다. 이 상한은 반복 횟수 상한이지
토큰 금액 상한이 아니라고 함께 말한다.

## Phase 0 — Profiler (묻기 전에 읽기)

먼저 `python3 "$SKILL_DIR/scripts/scan_repo.py" .`로 자동 스캔해 초깃값을 잡는다.
스크립트가 탐지마다 confidence(HIGH=파일 존재로 확정 / MEDIUM=정황 추정 /
LOW=신호 없음 기본 제안)와 근거를 출력한다(`--json`이면 `detections`/`confidence` 필드).
스캔이 답한 것은 인터뷰에서 확인만 받는다.

- 스택: package.json / pom.xml / build.gradle / pyproject.toml / go.mod / Cargo.toml 등
- 구조: 단일 프로젝트 / 모노레포(apps, packages) / 다중 레포 힌트, 서비스 디렉터리 목록
- 기존 하네스: CLAUDE.md, AGENTS.md, .claude/ (settings, agents, skills, rules, hooks), .codex/ (config.toml, hooks.json), .agents/skills, .mcp.json
- 검증 수단: 테스트 명령, lint, CI 설정(.github/workflows 등), verify 스크립트 유무
- 계약/문서: contracts/, docs/adr, SRS/RFP 문서, traceability 파일
- 팀 신호: CODEOWNERS, CONTRIBUTING, 브랜치 보호 힌트

라우팅: HIGH → provenance(근거 파일)와 함께 조용히 기본값 적용 / MEDIUM → 인터뷰에서 확인 질문 /
LOW → 보류하고 차원 점수에 반영. confidence는 임의로 매기지 말고 스크립트 출력을 따른다.

## Phase 0.5 — 스펙 인터뷰 (소스·스펙이 없을 때만)

Phase 0 스캔에서 소스도 스펙 문서도 없으면, 바로 시작하지 말고 먼저 묻는다:
"스펙(요구사항/SRS/아키텍처)이 없는데, 스펙 인터뷰부터 할까요?
아니면 하네스만 구성하고 스펙은 나중에 정할까요?"
사용자가 스펙 인터뷰를 선택하면 `references/spec-interview.md`의 차원으로 진행하고,
건너뛰면 하네스 인터뷰로 바로 간다 (seed에 스펙 부재를 가정으로 기록).

스펙 문서가 이미 있으면: `python3 "$SKILL_DIR/scripts/audit_spec.py" .`로
보강 항목(누락 섹션, 수용 기준 없는 REQ, TBD 잔존)을 찾아 보고하고 묻는다:
"기존 스펙에서 보강할 항목 N개를 찾았는데, 인터뷰로 확정할까요?"
선택하면 보강 항목만 인터뷰로 확정해 spec-seed에 반영하고 문서를 다시 렌더한다
(기존 문서는 `.new` 제안으로 보호). 보강도 여섯 관점 대표 질문과 확장
제안 방식(`references/perspective-expansion.md`)으로 하며, 이미 답이 있는
관점은 묻지 않고 비어 있는 관점만 묻는다. 건너뛰면 보강 항목을 open_questions에 남긴다.
결과를 `spec-seed.yaml`에 결정화하고 게이트(Ambiguity ≤ 0.20,
problem/scope clarity ≥ 0.80) 통과 후
`python3 "$SKILL_DIR/scripts/render_specs.py" spec-seed.yaml --project-dir . --tasks`
로 요구사항/SRS/아키텍처 문서와 작업 원장을 생성한다.
요구사항 PM 모드(basic/full)가 정해졌으면 REQ별 담당(owner)·기한(due)·
마일스톤(milestone)·상태(status)도 인터뷰로 확정해 spec-seed에 기록한다.
full 모드면 승인자·승인 시각을 `approval`에 기록한 뒤에야 렌더된다.
스펙이 확정되면 그 내용을 근거로 하네스 인터뷰 질문을 줄인다.

## 요구사항 증분 작업 — 신규 생성(Interview Me) / 적합성 점검(Grill Me)

하네스 구성이 아니라 기존 스펙의 요구사항을 다루는 요청은 여기로 라우팅한다.
전체 스펙 인터뷰(Phase 0.5)와 구분한다.

- **신규 요구사항 추가/생성** ("신규 요구사항 추가해줘", "REQ 하나 만들어줘"):
  `references/requirement-create.md`의 Interview Me 절차로 진행한다.
  가장 먼저 기획 요구사항인지 개발 요구사항인지 선권고로 정한다
  (기능·사용자 경험·정책 결정이면 기획, 기술 구현·제약이면 개발).
  기획/간이 인터뷰는 기존 스펙이 없는 경우에 한다.
  기존 스펙이 있으면 기획 의도는 스펙에서 읽고,
  부족한 부분만 대표 질문으로 보완한 뒤
  개발 요구사항으로 이어간다. 기존 스펙이 있어도 기획 의도가 명확하지
  않으면 간이 인터뷰와 심층(전체 기획) 인터뷰 중 선택하게 하고,
  스펙에서 읽힌 부분은 다시 묻지 말고 불명확한 부분만 질문한다.
  선택지와 선권고를 제시하되 가정으로 넘어가는 경로는 없다.
  기존 스펙이 없으면 개발로 시작했더라도
  기획 의도가 없거나 약하면(왜 만드는지, 누구를
  위한 것인지, 성공 기준) 바로 개발 인터뷰로 가지 말고 전체 기획
  인터뷰와 간이 기획 인터뷰 중 둘 중 하나를 고르게 한다. 간이 기획
  인터뷰는 왜/누구/성공 기준만 대표 질문 2~3개로 짧게 묻고, 결과는
  목적·성공 지표·제외 범위만 채운 경량 기획 REQ로 기록해 개발 REQ에
  연결한다. 아무것도 안 하고 가정으로 넘어가는 경로는 두지 않는다. 기획 요구사항이면 문제 정의, 대상
  사용자, 사용자 여정·시나리오, 핵심 가치와 성공 지표, 정책·예외 규칙,
  화면·흐름, 우선순위와 범위 제외, 이해관계자 승인을 대표 질문으로
  확정하고, 기획 항목마다 개발 REQ 후보를 제안해 승인받아 등록한다.
  기획 REQ는 구현 대상이 아니다: tasks 원장·랄프 실행에 넣지 않고,
  생애주기는 기획 승인 → 개발 REQ 파생 → 개발 REQ만 실행이다.
  개발 REQ에는 `source_requirements`와 `derived_from`에 근거 기획 REQ
  ID를 기록한다. 시작 전 `scripts/req_check.py`와 기존 REQ 대조로
  중복·충돌(scope_out 포함)을 확인하고, 질문마다 권고안·대안·이유를
  먼저 제시해 승인/수정/거절로 확정한다.
  기획/개발자/설계자/인프라/품질/보안 여섯 관점의 대표 질문(관점별 1~2개, 총
  6~12개)만 frontier로 묻고, 답변에서 파생 후보를 만들어 묶음으로 먼저
  제안해 승인/수정/거절로 확정한다 (`references/perspective-expansion.md`).
  전부 하나씩 묻지 않는다. 디자인/감리/데이터/운영 조건부 관점은 신호가
  있을 때만 대표 질문 1~2개를 묻고 `perspective_reviews` 최소형으로
  기록한다. 디자인 관점은 제품 방향 형태가 화면 있는 형태
  (web/mobile-app/desktop)이거나 화면 신호가 있으면 UX 인터뷰로
  진행한다 — 디자인 담당 관점 대표 질문 묶음(여정·상태별
  화면·기기/접근성/디자인 시스템 재사용)을 선권고로 묻고, UX 파생
  후보는 먼저 제안해 승인받은 것만 등록한다. 화면 없는 형태는
  건너뛰고 사유를 not_applicable 기록으로 남긴다. 기록이 없으면
  req_check P1이다. 최소형은 {perspective, status, reason,
  requirements}이며 reviewer는 금지다.
  핵심 여섯 관점 기록은 강제하지 않는다. 단 고위험(project.risk
  high/regulated/sensitive-data)이면 감리 기록은 신호와 무관하게 필수다
  (P1, not_applicable+이유 인정). 관점 간 충돌·고비용 결정은
  `decisions` 결정 로그(선택지·결정·근거·결정권자·반대 의견)에 남긴다.
  승인된 파생 REQ는 `derived_from`, 거절 후보는
  `rejected_suggestions`에 기록한다. 문제·사용자·범위·수용 기준이
  확정되기 전에는 REQ를 쓰지 않는다.
  확정 후 spec-seed에 REQ를 추가하고 req_check 재실행, render_specs 재렌더로
  tasks/스냅샷 변경 이력까지 연결한다. traceability 원장은 사람이 행을
  채우는 구조라 새 REQ 행을 자동 등록하지 않는다 (불일치는 doctor/req_check 경고).
- **기존 요구사항 적합성 점검** ("요구사항 점검해줘", "적합한지 검증해줘",
  "grill me", "추가할 항목 없는지 봐줘"): `references/requirement-grill.md`의
  Grill Me 절차로 진행한다. 요구사항이 틀렸다고 가정하고 기획/개발자/설계자/
  인프라/품질/보안 여섯 관점에서 반박하며, 먼저 `scripts/req_check.py`로
  휴리스틱 신호(관점 커버리지와 기획-개발 연결 누락 포함)를 수집한다.
  대응 개발 REQ가 없는 기획 REQ, 근거 없는 개발 REQ, 기획 의도 부재를
  반드시 지적한다.
  발견 항목마다 심각도 P0/P1/P2와 근거 위치, 추가·수정 권고안을 내고,
  REQ별 판정(적합/보완 필요/재검토)과 추가 항목 목록을 따로 산출한다.
  점검만으로 문서를 고치지 않으며, P0/P1과 추가 항목은 Interview Me 절차로
  승인한 것만 반영한다.
- 역할 구분: `audit_spec.py`는 구조 누락(섹션·TBD·수용 기준 존재) 점검,
  `req_check.py`와 Grill Me는 내용 적합성 점검이다. req_check는 휴리스틱이라
  판정은 사람이 확정한다.

## Phase 1 — 심층 인터뷰 (질문 방식)

차원과 가중치, 질문 뱅크는 `references/interview-dimensions.md`를 따른다.

진행 규칙:

- 매 라운드: 게이트 차원(permission, verification)이 가장 약하면 그 차원의
  질문 **하나**만 한다. 게이트 차원이 충분히 확정됐으면, 전제가 확정된
  독립 차원 질문들을 clarity가 낮은 순으로 번호 매긴 frontier 라운드로
  묶어 던진다. 전제가 다른 답변에 걸린 질문은 같은 라운드에 넣지 않는다.
  질문 전에 이유를 밝힌다. 전문가 모드: "지금 가장 약한 차원은 X
  (clarity 0.4)라서 이걸 묻습니다". 쉬운 모드·초보자 프리셋에서는
  내부 개념을 노출하지 않고 "아직 정해지지 않은 부분이 있어요.
  그래서 이걸 여쭤봐요"처럼 말한다.
- 답변 후: 해당 차원 clarity를 0.0–1.0으로 재채점하고 다음 frontier를
  다시 계산한다. 전체 Ambiguity 표시는 전문가 모드에서만 하고,
  쉬운 모드에서는 "조금 더 정하면 만들 수 있어요"처럼 진행 정도만
  쉬운 말로 알린다.
  `Ambiguity = 1 − Σ(clarity × weight)`
- 답변이 모호하면 같은 차원을 더 파고든다. 선택지를 줄 때는 각 선택의 **트레이드오프**를 함께 제시한다.
- 사용자가 "알아서 해줘"라고 하면: 기본값을 제안하고 근거를 밝힌 뒤, 그 차원을
  "기본값 채택(가정)"으로 기록한다. 가정은 seed에 명시한다.
- 종료 조건: Ambiguity ≤ 0.20 **그리고** 권한·검증 차원 clarity ≥ 0.80.
  사용자가 강제 진행을 원하면 경고와 함께 미결 차원을 seed의 `open_questions`에
  `"차원명: 내용"` 형식으로 전부 명시하고 진행한다 (약한 차원이 하나라도
  명시되지 않으면 코드 게이트가 거부한다). 단, 권한·검증 차원이 0.80 미만이면
  open_questions를 채워도 진행할 수 없다 — 그 두 차원은 인터뷰로 확정해야 한다.

대상 호스트(targets)도 새 차원을 만들지 않고 autonomy/team frontier 라운드에서
함께 묻는다. 선택지는 claude-code / codex / both이고 선권고는 both다
(공통 파일은 한 벌만 생기고 호스트별 파일만 갈라지므로, 나중에 다른 호스트를
추가하는 비용보다 처음부터 양쪽을 만드는 비용이 작다). 한쪽만 쓰는 팀이면
그쪽만 골라도 된다. 결정은 seed에 `targets: [claude-code, codex]`처럼 목록으로
기록한다 (both라는 값 자체는 쓰지 않는다). 구버전 seed에 targets가 없으면
claude-code만으로 간주한다.

TDD 모드는 하네스 구성 인터뷰에서 묻지 않는다. 구성 시에는 기본값
`recommended`와 `verification.tdd_confirmed: false`(미확정)를 seed에 두고,
생성 문서(CLAUDE.md/AGENTS.md 가드레일·검증 절)에 구현 착수 전 확인
안내를 남긴다. 선택 시점은 **요구사항·스펙 문서가 확정된 뒤 첫 구현
작업에 착수하기 전**이다. 그때 구현 착수 전 확인 항목으로 TDD 모드를
묻는다. 선택지는 off / recommended / required이고 선권고는 recommended다
(테스트 선행 습관을 강제 없이 만들 수 있다). recommended는 가드레일·
reviewer 점검 항목에 테스트 선행 권고를 넣되 위반 시 경고 수준이고,
required는 필수 규칙으로 써서 테스트 선행 증거가 없으면 reviewer가
FAIL로 판정하며 랄프 루프 프롬프트에도 단계가 강제된다. off는 TDD
문구를 만들지 않는다. 선택 결과는 seed `verification.tdd`에 기록하고
`verification.tdd_confirmed: true`로 바꿔 재렌더한 뒤 구현을 시작한다.
이 선택은 스펙 확정 게이트에서 묻는다: 구현 착수 전 `req_check.py`와
Grill Me로 수용 기준·제외 범위·예외 조건(`exceptions`)·기획 근거
연결과 기획 명확성(목적 한 문장, 측정 가능한 성공 지표, 제외 범위)을
통과해야 구현을 시작하고, 통과 못 하면 간이/심층 인터뷰로 되돌린다.
측정 불가 성공 지표, 예외 조건 누락, 열린 질문(`open_questions`)
잔존, `depends_on` 참조·순환 오류는 req_check P1로 막는다. 구조화 AC의
ID 연결(verifies/verification 끊긴 참조), BDD 신호 있는 개발 REQ의
판정·근거 누락, BDD required 범주(정상·예외·권한·경계·상태) 누락도
P1이다. 간이 경로는 `interview.planning_path: simple`로 기록해 BDD
판정을 기본값 처리한다. 기획
REQ는 목적(`purpose`)·성공 지표(`success_metrics`)·제외 범위
(`scope_out`)가 필수 필드이고, 여정(`journey`)·정책 규칙
(`policy_rules`)·승인자(`approver`)도 기록하며, 모호 표현이 남으면
대표 질문으로 되묻고 가정으로 넘기지 않는다.
성공 지표 항목에는 선택 필드 `baseline`(기준선, 현재 값)과
`measure: {owner, when, source}`(측정 담당·시점·관찰 방법)를 기록하고,
비어 있으면 req_check가 P2로 경고한다. 비기능(`nonfunctional`)의
성능 항목은 허용 회귀 범위를 `{metric, budget, tolerance}` 구조로
기록할 수 있다(budget 목표 상한, tolerance 감수할 저하 상한). 성능
신호가 있는데 수치 상한이 없으면 P2이며, 상한 초과는 verify·reviewer
판정에서 완료로 처리하지 않고 수정하거나 사람 승인을 받는다. 순서는 기획 인터뷰 →
개발 후보 번역 → 기획 외 5개 관점 대표 질문이다.
기존 seed에 이미 `verification.tdd`가 있고 `tdd_confirmed`가 없으면
확정된 값으로 보고 구현 착수 시 다시 묻지 않는다 (사용자가 바꾸고
싶을 때만 변경 가능). 테스트 선행 여부는 사후에 기계적으로 완전 검증할
수 없어 기록과 reviewer 판정으로 보완한다는 한계를 고지한다.
리워드 해킹 검증: 구현 완료 선언 전 `scripts/reward_hack_check.py
--base <작업 시작 SHA 또는 PR base>`로 테스트 삭제·skip·assert 약화와
통과 기준 파일(verify.sh·seed·policy·훅) 변경을 P1로 막고,
하드코딩·예외 삼키기·TODO/stub은 경고로 본다. reviewer 지침에도
base 명시를 넣는다 — base 없이 기본 실행만 하면 main 직접 커밋
범위가 확정되지 않는다(분기점이 없으면 최근 500개 커밋 중 테스트·통과 기준 파일을
건드린 최근 100개 커밋 개별 검사로 폴백하며 경고를 낸다 —
무해한 커밋을 쌓아도 약화가 범위 밖으로 밀리지 않는다). 정상
테스트 추가·수정은 허용한다. 구현과 다른 세션의 reviewer가 수용 기준
원문과 diff를 직접 대조하는 독립 검증을 거치며, 랄프 루프는 반복 전후
스냅샷으로 같은 검사를 자동 실행해 P1이면 완료 처리하지 않는다. 기계
검사가 못 잡는 교묘한 무력화는 독립 검증·사람 리뷰 몫이라는 한계를
명시한다.
영향 목록 검사: REQ 선택 필드 `code_paths`(관련 파일 경로, 디렉터리
접두사는 끝 슬래시)를 기록해 두면 `scripts/impact_check.py`가 git diff
변경 파일에서 직접 영향 REQ, depends_on으로 연결된 REQ,
source_requirements/planning_trace로 연결된 기획 REQ, AC verification
연결 테스트까지 목록으로 보여 준다. 자동 수정은 하지 않고 알려주기
까지만 하며, 랄프 루프는 반복 전후 변경 파일로 목록을 만들어 로그와
reviewer 프롬프트에 전달한다(완료 차단 없음). code_paths가 비어 있는
REQ와 공유 라이브러리 등 간접 의존은 잡히지 않으므로 목록이 비었다고
영향이 없다고 판정하지 않으며, 그 영역은 연결 테스트와 reviewer
독립 검증이 잡는다는 한계를 명시한다. req_check는 code_paths 경로
형식을 P2로 보고, `--project-dir`를 주면 AC verification이 가리키는
tests[].path와 code_paths의 파일 실재도 P2로 검사한다 (차단 아님).
render_specs 재검사는 프로젝트 폴더를 아니까 자동으로 돌려 WARN으로
출력한다. done인데 links.pr·verify 기록이 모두 없으면 증거 없음(P2)이고
품질 탭에도 그렇게 표시된다.
코드 지도(`scripts/code_map.py`): 기본 꺼짐·수동 생성·조언 전용이다.
인터뷰 선택지·자동 생성이 없고, 사람이 generate를 실행한 프로젝트에만
`.harness/code-map.json`(gitignore)이 생긴다. 모듈·파일·import 관계만
기계 추출한다(Python·JS/TS·Java/Kotlin만 간선, Java/Kotlin은 패키지
단위, 그 외 파일 목록만; 호출 그래프·의미 요약 없음). query로 관계를
묻고 check로 낡음(HEAD SHA+작업 트리 지문)을 확인하며 해석 커버리지를
표시한다. 최신 지도면 impact_check가 깊이 2 역방향 간선의 영향 REQ
후보를 "그래프 추론"으로 구분해 더하고, 낡았으면 추론 없이 경고만
한다. doctor는 지도 있을 때만 낡음·손상 WARN, 잔소리는 지도 있을 때만
포인터 한 줄을 알린다. 게이트·완료 판정 근거로 쓰지 않고 code_paths를
자동으로 채우지 않는다. 파일럿 첫 브라운필드 과제 2~3건은 지도 없이
기준선을 남긴 뒤 켜서 비교한다.

구현 방식도 같은 게이트에서 TDD 모드 선택과 함께 묻는다. 하네스 구성
인터뷰에서는 묻지 않고 기본값 `interactive`와
`implementation.mode_confirmed: false`(미확정)를 seed에 두며, 생성
문서에 구현 착수 전 확인 안내를 남긴다. 선택지는 일반 구현
(`interactive`, 선권고 — 사람이 방향을 잡으며 단계마다 확인) / 랄프
루프 자율 개발(`ralph` — 작업 원장을 반복 실행)이다. 랄프 루프는
반복마다 에이전트를 새로 실행해 토큰 소모가 일반 구현보다 훨씬
크므로, 선택지 설명에 이 경고를 반드시 표시한다. 랄프를 고르면 진행
상황 보고 주기(항목 완료마다 / N회 반복마다 / 종료·중단 시에만)도 그
자리에서 묻고, 시작 전에 예상 토큰 소모·보고 주기·중단 방법(Ctrl+C
또는 반복 상한)을 안내한 뒤 진행 여부를 한 번 더 확인한다. 선택
결과는 seed `implementation.mode`와
`implementation.ralph_report_interval`(--report-every 값: 0=종료·중단
시에만, 1=매 반복, N=N회 반복마다)에 기록하고
`implementation.mode_confirmed: true`로 바꿔 재렌더한 뒤 구현을
시작한다. 기존 seed에 `implementation.mode`가 있고 `mode_confirmed`가
없으면 확정된 값으로 보고 다시 묻지 않는다 (사용자가 바꾸고 싶을 때만
변경 가능).

일반 구현(`interactive`)으로 확정되면 아래 순서로 진행한다.

1. 스펙 확정 게이트 통과 확인(req_check·Grill Me, TDD·구현 방식·교차 리뷰·오케스트레이션 확정 기록)
2. 작업 원장에서 `depends_on`이 풀린 항목 1건을 고르고 수용 기준을 확인
3. 확정된 TDD 모드대로 구현(테스트 선행 여부 기록)
4. `verify.sh` 실행, 실패하면 수정 후 재실행
5. `reward_hack_check.py`(base 명시)와 `impact_check.py`로 약화·영향 목록 확인
6. 교차 리뷰가 확정돼 있으면 읽기 전용 리뷰 수행, P0/P1은 수정 후 재검증
7. 완료 기록(tasks 상태·links.pr/verify 증거)을 남기고 결과 보고

교차 리뷰 사용 여부도 같은 게이트에서 구현 방식과 함께 묻는다. 선택지는
사용(`implementation.cross_review: codex`, 선권고 — 로컬에 codex CLI가
있으면 사용) / 사용 안 함(`off`)이고, 구성 인터뷰에서는 묻지 않고 기본값
`codex` + `implementation.cross_review_confirmed: false`(미확정)를 seed에
두며 생성 문서에 구현 착수 전 확인 안내를 남긴다. 교차 리뷰는 다른
모델이 읽기 전용으로 한 번 더 보는 절차라 토큰이 추가로 들고 실세션
동작은 아직 미검증이므로 선택지 설명에 고지한다. 선택 결과를 기록하고
`cross_review_confirmed: true`로 재렌더한 뒤 구현을 시작한다. 기존
seed에 `cross_review` 값이 있고 확정 플래그가 없으면 확정된 값으로 보고
다시 묻지 않는다.

교차 리뷰 절차(사용 확정 시): 구현과 verify를 통과한 뒤 완료 선언·PR
전에 `codex exec -s read-only` 또는 `codex review --uncommitted`로
읽기 전용 리뷰만 수행한다. 코덱스에게 파일 수정 권한을 주지 않는다.
기준은 AGENTS.md/REVIEW.md 규칙과 스펙(spec-seed·요구사항 문서·수용
기준)이며, 지적마다 파일:줄 번호, 실패 시나리오, 재현 테스트를
리포트받는다. 치명적 결함(P0/P1)이 있으면 구현 쪽이 수정한 뒤 verify와
교차 리뷰를 다시 수행하되 수정-재리뷰 루프는 최대 2라운드까지만 하고,
초과하거나 판정이 갈리면 사람 확인으로 넘긴다. 이 2라운드는
메인 세션 절차이며 랄프 자동 루프가 아니다. 확정된 교차 리뷰를
수행하지 못하면(CLI 없음·실행 실패·타임아웃·빈 출력·판정 줄 없음) 랄프는 완료로 선언하지
않고 후단 단계를 pending으로 남긴 채 비정상 종료해 재실행 때
재시도하며, 메인 세션에서는 사람 확인 후 PR 요약에 교차 리뷰
미수행을 표시한다. 단 시작 SHA가 없어 fallback(`codex review --uncommitted`)으로 돌면 판정 줄 형식은 요구하지 않고 P0/P1 토큰 검사만 하며, 비고에 fallback으로 구분해 기록한다. 빈 출력과 인코딩 깨짐(NUL·UTF-16·대체 문자 과다)은 fallback에서도 pending이다. 랄프 흐름에서는 최종 커밋·PR 전에
확정된 경우 자동 실행 1회만 하고(범위는 루프 시작 SHA 기준 diff라
앞선 작업 커밋분도 포함), P0/P1 지적이 있으면 PR을 열지 않고 사람
확인으로 넘긴다. 판정은 프롬프트가 요구하는 마지막 줄 표기
("교차 리뷰 판정: P0/P1 있음/없음")가 기준이며, "P0/P1 지적 없음"
같은 부정 표현을 지적으로 세지 않는다.

오케스트레이션 방식도 같은 게이트에서 함께 묻는다. 선택지는 순차 랄프
(`implementation.orchestration: sequential`, 선권고 — depends_on
ready-set 순서로 한 작업씩 실행) / 외부 오케스트레이터 연동
(`external` — 외부 도구가 실행하고 하네스는 spec-seed·tasks.yaml
원장과 verify·게이트 계약만 제공) / 사용 안 함(`off`)이고, 구성
인터뷰에서는 묻지 않고 기본값 `sequential` +
`implementation.orchestration_confirmed: false`(미확정)를 seed에 두며
생성 문서에 구현 착수 전 확인 안내를 남긴다. 병렬 실행과 외부 연동은
토큰 소모가 순차보다 훨씬 크므로 선택지 설명에 경고한다. 작업 패킷
필드(owned_paths·interface_contract·merge_order), 병렬 가능 판정
게이트, lane manifest, fan-in 순차 통합, bounded verify-fix 루프와
외부 연동 계약은 `references/orchestration.md`를 따른다. 병렬
레인·worktree 직접 구현, 스웜, best-of-N 상시, fan-in 자동 merge는
넣지 않는다(PR 자동화 3단계 auto-merge는 게이트를 갖춘 별도
선택지로, 이 판정과 무관하다). 순차 랄프는 depends_on ready-set 스케줄링, blocked 시 독립
작업 계속, 실패 피드백 다음 시도 주입을 한다.

PR 자동화 단계는 새 차원을 만들지 않고 autonomy/team frontier 라운드에서 함께 묻는다.
선권고는 `draft`(1단계)다. 단계 차이(none/draft/ready/auto-merge — 단계 표는
`references/generation-rules.md`의 PR 자동화 절 참고)와 3단계(auto-merge)의 위험(체크 통과 시 사람 확인
없이 머지까지 진행)을 제시하고, 질문 시점에 전제를 고지한다: GitHub 레포와 `gh` CLI가
필요하고 GitLab은 지원하지 않는다. 전제가 맞지 않으면 `none`을 권고한다.
단계를 정하면 base 브랜치·브랜치 접두사를 확인하고, 2·3단계면 라벨/리뷰어,
3단계면 머지 방식과 위험 수용(`risk_acceptance`의 `target: auto-merge` 구조화 항목)·승인자·
승인 외부 증거(`interview.approval_evidence`)를 함께 확정한다.

요구사항 PM 모드도 새 차원을 만들지 않고 autonomy/team frontier 라운드에서
함께 묻는다. 선권고는 `basic`(담당·기한·마일스톤·진행현황)이다.
모드 차이(none/basic/full — 표는 `references/generation-rules.md`의
요구사항 PM 절 참고)와 한계를 제시하고 질문 시점에 고지한다: 파일 기반
보고이며 정적 대시보드는 생성 시점 스냅샷이고 실시간은 `--serve`
서버 접속(127.0.0.1, 자동 열기 없음, 종료 Ctrl+C)의 실행 탭뿐이며,
full의 GitHub Issues
연동은 GitHub + `gh` CLI 전제이며 GitLab/Jira는 지원하지 않는다. 모드를
정하면 report_path와 기한 임박 기준(overdue_warn_days)을 확인하고,
basic/full이면 세션 시작 잔소리
(`pm.nag_on_start`: summary 선권고/detail/off — 기한 초과·장기 차단·담당
미정·기한 임박을 텍스트로 상기, 항목 없으면 무출력)도 함께 묻는다.
대시보드 동작은 묻지 않는다 (자동실행 없음, 수동 `--html`/`--serve`). full이면
승인 게이트(승인 기록과 승인 외부 증거 없이는 스펙 렌더 거부)를 함께 확정한다.
MCP 서버를 고르면 사내 미러 유무도 묻는다: 있으면 `mcp.registry`에 https
URL을 기록하고, 없으면 npx 자동 설치·무결성 미검증을 고지한다.

제품 방향 결정은 기획 인터뷰 앞단에서 한다. 형태(웹/앱/API/배치 등),
구조(모놀리식/모듈러 모놀리식/MSA), 배포 환경을 항목마다 묻지 않고
대표 질문으로 묶어 신호(사용자 접점, 팀 수·규모, 배포 독립성, 데이터
경계, 규제·기존 인프라)를 근거로 선권고해 묻는다. 배포 환경은
온프레미스/클라우드/하이브리드, 클라우드면 VM/컨테이너/서버리스/기존
관리형 서비스 활용 여부, 기존 시스템 연동 여부까지 포함한다. 결정을
spec-seed `product_direction: {form, architecture, deployment:
{environment, runtime, managed_services, existing_integration},
rationale}`와 `decisions` 로그(topic에 "제품 방향" 포함)에 기록한다.
이미 정해진 프로젝트는 다시 묻지 않고 기록만 한다. 방향이나 배포
환경이 비어 있으면 req_check가 P2로 경고한다(차단 아님).
Round 0 (토폴로지 확정): 제품 방향이 MSA이거나 다중 프로젝트/MSA가
감지되면 다른 차원보다 먼저 서비스 인벤토리, 소유권, 계약 경계를
확정한다. 토폴로지가 틀리면 나머지 결정이 전부 흔들린다.

## Phase 2 — Seed 결정화

인터뷰 결과를 `harness-seed.yaml`로 쓴다. 스키마는 `references/harness-seed-schema.md`.
seed에는 결정뿐 아니라 **근거(rationale), 기각한 대안(rejected), 가정(assumptions)**을 남긴다.
특히 `interview.decisions`에 permission과 verification 결정의 근거를 반드시 남긴다
(없으면 게이트가 거부한다). 샌드박스를 끄거나 deny_paths/deny_commands 중 하나라도 비웠다면
`interview.risk_acceptance`에 target별 구조화 수용 항목({target, accepted: true, reason 10자 이상})을 적는다. 구버전 문자열 리스트는 거부된다.
인터뷰 진행자는 `interview.interviewer`에 기록하고, 승인자·승인 시각
(`interview.approver`/`approved_at`)은 Phase 3 승인 후 채운다.
PR 자동화 결정은 seed의 `pr` 섹션(`automation`, `base_branch`, `branch_prefix`,
`labels`, `reviewers`, `merge_method`)에 기록한다. `pr` 섹션이 없거나
`automation: none`이면 기존 동작 그대로다. `auto-merge`면 `risk_acceptance`에
`target: auto-merge` 구조화 항목을 적고, 승인자(`interview.approver`)와 승인
외부 증거(`interview.approval_evidence`)가 기록된 뒤에야
validate/render를 통과한다 (`--force` 우회 불가).
요구사항 PM 결정은 seed의 `pm` 섹션(`mode`, `report_path`,
`overdue_warn_days`)에 기록한다. `pm` 섹션이 없거나 `mode: none`이면 기존
동작 그대로다. spec-seed에도 `pm`을 기록할 수 있으며, PM 모드 결정 순서는
spec-seed `pm.mode` > harness-seed `pm.mode` > `none`이다. basic/full에서
must REQ의 owner/due/milestone 누락은 경고만 하고 렌더는 진행하므로,
누락이 있으면 사용자에게 알리고 채울지 확인한다.

대상 호스트 결정은 seed 최상위 `targets` 목록에 기록한다
(claude-code/codex, both=[claude-code, codex]). 빈 배열·알 수 없는 값·중복은
validate/render가 거부한다.

생성기는 seed만 입력으로 받는다. 인터뷰 대화 내용을 생성 단계에서 다시 해석하지 않는다.

검증: `python3 "$SKILL_DIR/scripts/validate_seed.py" harness-seed.yaml`
(스크립트 경로는 스킬 설치 위치 기준이다. 위 "스크립트 경로 찾기" 절대로 `$SKILL_DIR`를 먼저 정한다.)
(모호성 게이트, 필수 차원, 차원 최소 점수, permission/verification 결정 근거,
위험 수용 기록을 검사한다. 실패하면 Phase 1로 돌아간다.)

## Phase 3 — 승인 게이트

사용자에게 보여준다:

1. seed 요약 (차원별 결정 한 줄씩, 대상 호스트(targets)와 PR 자동화 단계·요구사항 PM 모드 포함 — PR 2·3단계면 리뷰어/라벨/체크 대기, 3단계면 자동 머지까지, PM full이면 승인 게이트와 GitHub Issues 연동까지 간다는 점을 명시)
2. 생성될 파일 목록과 각 파일의 역할
3. 기존 파일과 충돌하는 항목과 처리 방식(.new 제안)
4. 미결 질문 / 가정 목록

승인 없이 Phase 4로 가지 않는다. 승인받으면 seed의 `interview.approver`에 승인자,
`interview.approved_at`에 승인 시각(ISO 8601, 시간대 포함), 그리고 승인 외부
증거 `interview.approval_evidence`({type: git-commit|pr|codeowners, ref})를
기록한다. auto-merge/pm full/고위험(project.risk high/regulated/
sensitive-data)에서는 증거가 없으면 렌더가 거부되고, 그 외에는
WARN이다. 증거 참조는 형식에 더해 오프라인 실존 확인(git 커밋·CODEOWNERS 파일)을 하고,
PR 실존과 승인자의 실제 승인은 사람이 대조해야 한다.

## Phase 4 — 생성 (결정적 렌더)

`python3 "$SKILL_DIR/scripts/render_harness.py" harness-seed.yaml --project-dir . --dry-run --diff` 로 먼저 미리보고,
승인 후 `--dry-run` 없이 실행한다. 생성 규칙은 `references/generation-rules.md`.
렌더러 자체가 모호성 게이트와 결정 근거를 검사해 미달 시 거부한다.
`--force`는 사용자가 명시적으로 강제 진행을 승인한 경우에만 쓴다.
적용하지 않을 `.new` 제안은 지우지 말고
`render_harness.py harness-seed.yaml --project-dir . --reject <상대경로>`로 거부 기록을 남긴다.
기록은 `.harness/rejected.yaml`에 경로+제안 해시로 저장돼, 같은 제안은 재렌더해도
다시 생기지 않고 제안 내용이 바뀔 때만 다시 제안된다.
적용 시 원본 백업(`.harness-backup/<시각>/`)은 최근 5개까지만 유지된다.

생성 범위 (seed targets와 결정에 따라 포함/제외):

공통 (targets와 무관하게 한 벌만):

- `verify.sh` — 단일 검증 진입점 (테스트/lint/계약 검사를 한곳에).
  실행 결과·시각·커밋을 `.harness/last-verify.json`에 남겨 품질 탭
  신선도(기록 없음/오래됨 경고)의 기준이 된다
  `verification.verify_script: false`면 만들지 않고 Stop 훅도 배선하지 않는다
- `.github/workflows/harness-verify.yml` — `verification.ci_gate: true`일 때만.
  verify.sh를 호출하므로 `verify_script: true`와 함께 쓰는 것을 권장한다
- `.claude/hooks/protect_paths.py`, `.claude/hooks/stop_verify.sh` — 공통 훅
  스크립트. 위치는 `.claude/hooks/`로 고정한다 (codex만인 프로젝트에도 이
  경로에 생기고 `.codex/hooks.json`이 이를 가리킨다). 보호 훅은 Claude 입력
  (Read/Edit/Write/NotebookEdit/MultiEdit의 file_path, Grep/Glob 검색, Bash)과 Codex 입력(apply_patch
  패치 본문의 파일 헤더, Bash)을 모두 검사한다
- `scripts/create_pr.py` — `pr.automation`이 `none`이 아닐 때만 생성되는 PR 자동화
  스크립트 (seed의 pr 설정 내장, 단계 표기). `none`이면 만들지 않는다.
  단계 표와 동작 규칙은 `references/generation-rules.md`의 PR 자동화 절 참고.
  단계를 바꿔 재렌더하면 생성 스크립트가 새 설정으로 갱신되고, `none`으로 바꾸면
  기존 생성 스크립트를 자동 삭제하지 않고 경고하며 doctor가 FAIL을 낸다 (수동 삭제 안내).
- `scripts/pm_report.py` — `pm.mode`가 `none`이 아닐 때만 생성되는 PM
  진행현황 보고 스크립트 (seed의 pm 설정 내장, 모드 표기). `--html`로
  단일 파일 HTML 대시보드(`docs/pm-dashboard.html`)를 생성한다. 대시보드는
  개요/개발/PM/품질/변경 이력/실행/그래프 탭으로 나뉘어 담당자별 필터·
  오늘 할 일, 마일스톤 남은 가중치·잔여 일수·차단 기간, REQ별 검증
  상태(마지막 verify 실행 신선도, 수용 기준·테스트·verify 연결·완료
  증거 없음·TDD 증거), 변경 이력(수용 기준·정책·예외 변경은 건수+해시
  요약), REQ·마일스톤·담당자
  관계 그래프(인라인 SVG, 드래그·줌·검색·필터·선택 상세, 연결 없는
  REQ는 추적 끊김 표시)와 실행 탭(오피스/카드/타임라인 —
  `reports/execution-events.jsonl` 원장)을 보여준다. `--serve`는 별도
  대시보드가 아니라 같은 대시보드를 로컬 서버 하나로 127.0.0.1에만
  띄우는 수동 모드다 (주소만 출력, 자동으로 열지 않음, 종료 Ctrl+C,
  실행 탭 polling 갱신). 정적 `--html`은 생성 시점 스냅샷이다.
  일반 세션 서브에이전트는 `.claude/hooks/execution_event.py`를
  SubagentStart/SubagentStop에 직접 배선한 경우에만 표시되는 선택
  연동이다 (기본 배선 없음, 실세션 미검증). 랄프 에이전트는 별도
  CLI 세션이다. 모든 탭(개요·개발·PM·품질·변경 이력·실행·그래프)에서 REQ 행/노드를 선택하면 같은 상세 패널이 열려 제목·종류(기획/개발)·상태·담당·기한·마일스톤·수용 기준·연결된 기획/개발 REQ·문서/PR 링크·차단 사유 등 원장에 있는 필드만 보여줍니다 (없는 필드는 표시하지 않음). 키보드(Enter/Space)로 열고 닫기 버튼·Esc로 닫습니다.
  외부 참조 없는 단일 파일 원칙을 유지해 인라인 CSS/JS로 구현한다 (CDN 금지).
  대시보드 자동실행 스크립트는 생성·배선되지 않는다.
  `pm.nag_on_start`가 `off`가 아니면 `scripts/nag_on_start.py`도 생성되고
  SessionStart 훅 경로에 배선돼 잔소리 요약을 출력한다.
  `pm.mode=full`이면 `scripts/sync_issues.py`(GitHub Issues 연동, 기본
  dry-run)도 생성된다. 모드 표와 동작 규칙은
  `references/generation-rules.md`의 요구사항 PM 절 참고.
  모드를 바꿔 재렌더하면 생성 스크립트가 새 설정으로 갱신되고, 모드를
  낮추면 기존 생성 스크립트를 자동 삭제하지 않고 경고하며 doctor가 FAIL을
  낸다 (수동 삭제 안내).
- `.harness/policy.json` — targets·codex 매핑·pr·pm 결정을 기록해 doctor가
  seed·생성물과 대조한다
- `.gitignore` — 필요한 제외 항목을 기존 줄에 병합 (기존 줄 보존, 중복 없음)
- `traceability.yaml` — REQ→설계→코드→테스트 연결 원장 (요구사항 추적이 켜진 경우, 행은 사람이 채움)
- `docs/adr/` — 결정 기록 시작점
- `.harness/` — interview-state.yaml, manifest.yaml (드리프트·미적용 제안 기록)
- `reports/.gitkeep`, 정책 체커 복사본(AKS/VM 프리셋)

Claude Code 타깃일 때만 (`targets`에 claude-code 포함):

- `CLAUDE.md` — 프로젝트 지침 (공통 본문 + Claude Code 호스트 절)
- `.claude/settings.json` — permissions(deny baseline), sandbox, hooks 배선.
  기존 파일은 deep merge해 기존 allow·model을 보존하고, 양립 불가한 충돌 시 `.new` 제안
  하네스 상태 파일(settings·settings.local.json·훅·verify.sh·
  .harness/policy.json·manifest.yaml·.mcp.json·.codex 설정)은 보호 훅이
  직접 편집과 셸 쓰기를 차단한다(읽기 허용). 변경은 seed를 고쳐
  재렌더하는 경로로만 한다. 보존 allow·MCP는 재렌더로 자동 승인되지
  않는다 — 렌더 이후 새로 생긴 항목은 사용자 승인 후
  `--accept-preserved`로 재렌더할 때만 보존 기록에 넣고, 모델이
  승인 없이 이 플래그를 임의로 쓰지 않는다. network=ask에서는 전송
  명령 직접 형태만 승인 요청이 걸리고 래퍼·복합 형태는 훅이 차단한다
- `.claude/rules/` — 경로 스코프 규칙
- `.claude/agents/` — seed에서 결정한 전문가 에이전트 + 검증 리뷰어(reviewer, 기본 포함;
  `verification.reviewer: false`면 제외) (그 외 과잉 생성 금지).
  서브에이전트와 reviewer는 기본 `model: inherit`로 현재 사용자가 쓰는
  모델을 상속한다. 티어 구분(fast=haiku / standard=sonnet / deep=opus)과
  reviewer 등 검증 역할 상향은 상위 모델 사용 승인 기록
  (`cost.model_upgrade_approval`)이 있을 때만 매핑하고, 승인 없으면
  inherit로 되돌린다. 현재 모델이 낮은 모델이면 reviewer 품질이 떨어질
  수 있음을 인터뷰에서 경고하고 검증 역할만 상향할지 묻는다.
  description에는 발동 조건을 "Use when ..." 형태로 적는다
- `.claude/skills/` — 프로젝트 전용 스킬 (description에 "Use when ..." 발동 조건 포함)
- `.mcp.json` — 승인된 MCP allowlist만, additive (기존 항목 보존)
- `.claude/hooks/precompact_handoff.py` — PreCompact 핸드오프 훅
- `.harness/managed-settings.json` + `.harness/managed-settings.README.md` —
  `team.managed_settings: true`일 때 조직 배포용 설정과 배포 안내를 생성한다.
  실제 배포는 안내에 따라 수동으로 하며, 남은 수동 작업으로 보고한다
- 서비스별 override(MSA): 서비스 `CLAUDE.md` + `.claude/settings.json`

Codex 타깃일 때만 (`targets`에 codex 포함):

- `AGENTS.md` — 프로젝트 지침. CLAUDE.md와 같은 공통 본문(같은 렌더 소스)에
  Codex 호스트 절만 다르다. reviewer/전문가 역할은 본문의 에이전트 역할 절에
  기술한다 (Codex 에이전트·규칙 파일 형식은 공식 확인하지 못해 생성하지 않는다)
- `.codex/config.toml` — autonomy→approval_policy(ask/gated→on-request,
  auto→never 단 bypass forbidden이면 on-request로 제한),
  permission.sandbox→sandbox_mode(켜짐 workspace-write, 꺼짐 danger-full-access),
  network→network_access(deny/ask→false, allow→true) 매핑과. `network: ask`는 호스트마다 다르게 표현된다 — Claude Code는 WebFetch/WebSearch를 permissions `ask`로 두어 확인 후 허용하지만, Codex는 ask를 표현할 확인된 키가 없어 `network_access=false`로 차단 쪽으로 제한하고 config.toml 주석으로 안내한다. "확인 후 허용"이 양쪽 공통 동작이 아님을 인터뷰에서 고지한다. MCP 변환은
  MCP allowlist의 `[mcp_servers.<name>]` command/args 변환(context7 버전 핀 유지).
  확인된 키만 쓴다. 기존 config.toml이 다르면 덮어쓰지 않고 `.new`로 제안한다
- `.codex/hooks.json` — SessionStart 잔소리, PreToolUse 보호 훅
  (Bash|apply_patch 매처), Stop verify 훅. 기존 파일은 deep merge로 사용자
  훅을 보존하고 구조 충돌 시 `.new`로 제안한다. 훅 명령 경로는 git 루트
  기준(`$(git rev-parse --show-toplevel ...)`)으로 만든다 — Codex가 훅을
  어느 cwd에서 실행하는지 확인하지 못해 상대 경로에 의존하지 않는다
- `.agents/skills/` — 프로젝트 전용 스킬 (Claude 쪽과 같은 SKILL.md 내용)
- 서비스별 override(MSA): 서비스 `AGENTS.md`

both면 양쪽 모두 생성하고 공통 파일은 한 벌만 만든다. targets를 바꿔
재렌더하면 이전 호스트 잔존 파일은 자동 삭제하지 않고 경고하며 doctor가
WARN을 낸다 (필요 없으면 수동 삭제).

모델이 자유 작성하는 것은 도메인 특화 문구뿐이다. settings/hooks/verify는 템플릿 렌더로 만든다.

## Phase 5 — 사후 검증 (Doctor)

생성 후 `python3 "$SKILL_DIR/scripts/doctor.py" .`를 실행하고 (항목 수는 구성에 따라 다르다.
manifest 부재는 FAIL, manifest의 seed 해시와 현재 seed 대조, 드리프트·미적용 제안·
메타데이터 예산·컨텍스트 린트(지침 파일 줄 수 상한·깨진 내부 링크 WARN)
검사 포함. 하위 폴더에서 실행해도 상위로 탐색해 프로젝트 루트를 찾는다. 중첩 git에서는 가장 가까운 git 루트가 기준이다 — 하네스 폴더 자체가 git 루트면 바깥 레포가 있어도 경로 어긋남으로 보지 않고, git 루트가 하네스 폴더보다 위에 있을 때만 Codex 훅 경로 어긋남을 FAIL로 낸다),
결과와 함께 아래를 보고한다:

- 모든 JSON/YAML 파싱 가능 여부
- 호스트별 검사: claude-code면 settings의 hook 경로·CLAUDE.md·에이전트, codex면 AGENTS.md·.codex/config.toml(TOML 파싱·매핑)·.codex/hooks.json(파싱·훅 배선). 한쪽만 선택했는데 다른 쪽 잔존 파일이 있으면 WARN (자동 삭제 대상 아님)
- `verify.sh` 실행 가능 여부 (dry-run 또는 실제 실행 결과)
- seed 결정과 생성 파일의 일치 여부 (누락/과잉). PR 자동화는 `.harness/policy.json`의
  pr 결정과 `scripts/create_pr.py`의 존재·단계를 대조한다. `automation: none`인데
  생성 스크립트가 남아 있으면 FAIL이므로, 자동 삭제되지 않은 파일을 수동으로 지우고 재렌더한다.
  요구사항 PM도 policy의 pm 결정과 `scripts/pm_report.py`/`sync_issues.py`/
  `nag_on_start.py`의 존재·모드, SessionStart 훅 배선, 구버전
  `dashboard_on_start.py`·배선 잔존, full 모드 승인
  기록을 대조한다 (구조 불일치는 FAIL, 기한 초과는 WARN).
  PM이 켜져 있으면 `scripts/pm_report.py`로 진행현황을 한 번 보여준다
- 남은 수동 작업 목록 (예: managed settings 배포, MCP 인증, Codex 프로젝트 신뢰와 `/hooks` 훅 신뢰 승인 — 승인 전에는 Codex 훅이 동작하지 않는다)
- doctor가 미적용 `.new` 제안으로 FAIL을 내면 해소 절차를 안내한다:
  각 `.new`를 원본과 diff로 비교 → 적용할 것은 원본 교체(백업은 `.harness-backup/`, 최근 5개 유지),
  적용하지 않을 것은 `--reject <상대경로>`로 거부 기록(그냥 지우면 재렌더 시 다시 생긴다) →
  `render_harness.py` 재실행으로 manifest 갱신 → doctor 재실행.
  거부 기록된 제안은 미적용 제안으로 세지 않는다.
  `.harness/interview-state.yaml.new`도 같은 절차로 해소한다
  (인터뷰 상태는 seed가 원본이므로, seed와 어긋나면 seed 기준으로 교체 후 재렌더).
- manifest가 없어 FAIL이면 재렌더로 manifest를 먼저 만든다.
  seed 해시가 어긋나면 seed 변경분이 아직 렌더에 반영되지 않은 것이므로 재렌더한다.
- 다음 단계 제안: 구현 방식은 스펙 확정 게이트에서 이미 정한다
  (`implementation.mode` — 일반 구현 선권고 / 랄프 루프 자율 개발).
  랄프를 골랐으면 작업 원장이 있을 때 `scripts/ralph_loop.py`로 실행하며, 반복을 시작하기 전에 preflight로 작업 원장 형식·`verify.sh` 존재·verify 셸·에이전트 CLI 실행 가능 여부(`--pr`이면 `scripts/create_pr.py` 존재까지)를 먼저 확인해 하나라도 없으면 반복·시도 횟수를 소모하지 않고 시작 전에 중단한다(`--dry-run`은 경고만).
  preflight는 seed 미확정 플래그(구현 방식/TDD/교차 리뷰/오케스트레이션)를 경고만 하고(하드 차단 아님) 미확정 착수 사실을 실행 이벤트 원장에 기록하며, `spec-seed.yaml`이 있으면 req_check를 돌려 P0/P1이 있을 때 기본 차단한다(P2는 차단 아님, `--dry-run`은 비차단 안내만).
  우회는 `--force-gate` 명시로만 가능하고 우회 사실이 로그와 실행 이벤트 원장에 남는다. **사용자 승인 없이 모델이 임의로 `--force-gate`를 써서 우회해서는 안 된다** — 차단되면 P0/P1 항목을 사용자에게 보고하고, 우회할지는 사용자가 정한다.
  `--agent claude|codex`로 실행 호스트를 고른다 (기본은 seed targets 첫 항목). 프롬프트는 기본적으로 stdin으로 전달한다(codex는 `codex exec -`, claude는 `claude -p` stdin). Windows `.cmd` 래퍼의 `%*`가 여러 줄 argv를 잘라먹기 때문이며, 임시 파일 경로는 `HARNESS_PROMPT_FILE`로도 제공한다. `--prompt-mode file|argv`로 바꿀 수 있다. 스크립트 실행에는 Python 3.8 이상이 필요하다.
  진행 상황 보고 주기는 게이트에서 물어 seed
  `implementation.ralph_report_interval`에 기록해 둔 값을
  `--report-every`에 반영한다 (시작 직전에 다시 묻지 않는다). 랄프는
  토큰 소모가 크므로 시작 전에 예상 소모·보고 주기·중단 방법을 안내하고
  진행 여부를 한 번 더 확인한다.
  PR까지 자동으로 올리려면 `--pr` 옵션(기본 꺼짐)을 쓴다. `--reviewer`와 함께 써야 하며,
  모든 작업 완료 + verify 통과 + reviewer PASS 후 커밋까지 수행하고 생성된
  `scripts/create_pr.py`를 호출한다. 따라서 `pr.automation`이 `none`이 아닌 seed로
  렌더돼 있어야 하고, 단계에 따라 Draft PR까지만(draft) 또는 자동 머지까지(auto-merge)
  갈 수 있음을 시작 전에 고지한다.

## 재실행 / 진화

- seed가 이미 있으면: 전체 재인터뷰가 아니라 **변경된 차원만** 다시 묻는다.
- 하네스 사용 중 반복 실패가 관찰되면: 규칙 추가를 제안하되, 자동 적용하지 않고 승인받는다.
- seed 변경 이력은 git으로 관리한다. seed가 하네스의 소스 오브 트루스다.

## 업그레이드

새 버전 zip을 받으면 기존 스킬 폴더를 백업한 뒤 같은 위치
(Claude Code: `.claude/skills/harness-interview` 또는 `~/.claude/skills/harness-interview`,
Codex: `.agents/skills/harness-interview` 또는 `~/.agents/skills/harness-interview`)에
새 폴더로 교체하고 해당 호스트를 새 세션으로 다시 시작한다.
프로젝트의 seed와 `.harness/` 기록은 건드리지 않는다.
교체 후 `validate_seed.py` → `render_harness.py --dry-run --diff` → 재렌더 → `doctor.py` 순으로 확인한다.
구버전 manifest는 재렌더 시 새 형식으로 갱신되고, 거부 기록(`.harness/rejected.yaml`)은 유지된다.
강화한 게이트에 구버전 seed가 걸리면(permission/verification 근거 누락,
위험 수용 기록 없는 sandbox off·deny 비움, auto-merge/full/고위험인데
`approval_evidence` 없음) seed에 근거와 외부 증거 참조를 채워 다시 검증한다.
구버전 seed/policy의 `pm.dashboard_on_start`·
`dashboard_on_start_consent`는 무시되니 지워 정리하고, 기존
`dashboard_on_start.py`·SessionStart 배선 잔존은 직접 지운 뒤 재렌더한다.
구버전 seed에 `targets`가 없으면 claude-code만으로, `pr` 섹션이 없으면
`automation: none`으로, `pm` 섹션이 없으면 `mode: none`으로 취급돼 기존
동작 그대로다. Codex까지 쓰려면 seed에 `targets: [claude-code, codex]`를
추가하고 재렌더한다. 구버전 작업 원장의 `pending`
상태는 `todo`로 매핑해 읽는다.

## 한계 (사용자에게 과장하지 않는다)

- clarity는 진행자의 자기채점이라 게이트는 점수 일관성과 기록 존재만 강제한다.
  "우회 불가" 같은 표현으로 보증 범위를 과장하지 않는다.
- 보호 경로 훅은 서브셸·eval/exec·timeout·변수 경유·인코딩 파이프·here-doc
  같은 우회 패턴까지 검사하지만, 인터프리터 경유 실행(python3 -c 등),
  스크립트 파일 내용, 값을 알 수 없는 변수/명령 치환 결과의 실행은 잡지
  못한다. 결정적 차단은 settings deny와 샌드박스가 담당하고 훅은 이중 방어다.
- doctor는 seed+policy+manifest를 함께 변조하면 탐지하지 못하고,
  `approval_evidence`는 참조 형식에 더해 오프라인으로 가능한 실존 확인
  (git 커밋·CODEOWNERS 파일)까지 검사한다. PR 실존과 승인자가 실제로
  승인했는지는 사람이 대조한다.
- PR 자동화는 GitHub + `gh` CLI 전제이며 GitLab은 지원하지 않는다. 실제 gh/PR
  실환경은 아직 검증되지 않았고 dry-run·목(mock) 검증만 했다. 사용 전 `gh` 인증과
  push 권한을 확인하고, `create_pr.py --dry-run`으로 실행될 명령을 먼저 본다.
  auto-merge는 실행 전에 베이스 브랜치 보호·필수 승인 리뷰·필수 체크를 확인해
  미충족·확인 불가면 중단하고, `--base`로 seed 결정과 다른 베이스를 지정할 수 없다.
  레포 브랜치 보호 설정에서 auto-merge 허용이 필요할 수 있다.
- 요구사항 PM은 파일 기반 보고다. 정적 대시보드는 생성 시점 스냅샷이고,
  `--serve` 서버 접속일 때만 실행 탭이 실시간 갱신된다 (127.0.0.1 전용,
  자동 열기 없음, 종료 Ctrl+C). 외부 서비스 상시 연동은 아니며 세션
  시작 자동 최신화/열기는 없다. 실행 이벤트 원장
  (`reports/execution-events.jsonl`)에는 프롬프트 본문·비밀·파일 내용을
  기록하지 않는다.
  GitHub Issues 연동(full)은 GitHub + `gh` CLI 전제이며 GitLab/Jira는
  지원하지 않는다. 실제 gh 이슈 생성 실환경은 미검증이고 dry-run·목(mock)
  검증만 했으며, 라벨/마일스톤은 레포에 미리 있어야 한다. 사용 전
  `sync_issues.py`(기본 dry-run)로 실행될 명령을 먼저 본다.
- 실제 Claude Code에서의 스킬 트리거와 deny 규칙 의미론은 아직 검증되지 않았다.
  `evals/trigger-cases.yaml`의 수동 평가 기록이 쌓이기 전까지 발동 정확도를 단정하지 않는다.
- 실제 Codex 세션에서의 동작도 아직 검증되지 않았다. config.toml/hooks.json/
  AGENTS.md 생성과 보호 훅의 apply_patch 입력 처리는 목(mock)·단위 테스트로만
  검증했다. 본문·파일 헤더를 찾을 수 없는 apply_patch 입력은 fail-closed로 차단한다. Codex 프로젝트 신뢰와 `/hooks` 훅 신뢰 승인을 받기 전에는 훅이
  동작하지 않으므로, 승인 후 보호 훅이 실제로 차단하는지 한 번 확인한다.
- Codex 에이전트·경로 스코프 규칙 파일 형식과 승인된 티어의 Codex 모델
  매핑은 공식 확인하지 못해 생성하지 않는다. reviewer/전문가 역할은
  AGENTS.md 본문 기술로 수행하며 기본은 현재 사용자가 쓰는 모델이다.
  상위 모델은 seed 승인 기록이 있을 때만 승인 범위 안에서 쓴다.
  config.toml에는 공식 확인된 키(approval_policy, sandbox_mode,
  network_access, mcp_servers command/args)만 쓴다. url 방식 MCP는 변환하지
  않고 주석으로 남기니 필요하면 수동 설정한다.
- TDD 모드(required 포함)는 테스트 선행 여부를 사후에 기계적으로 완전
  검증하지 못한다. 커밋 순서·실패→통과 기록과 reviewer 판정으로 보완하는
  것이며, 기록 자체를 꾸미면 잡을 수 없다.
