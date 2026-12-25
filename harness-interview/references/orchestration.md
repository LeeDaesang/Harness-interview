# 오케스트레이션 가이드

스펙 확정 게이트에서 오케스트레이션 방식을 묻고 seed
`implementation.orchestration`(sequential|external|off)에 기록한다.
선권고는 **순차 랄프(sequential)**다. 병렬 실행과 외부 연동은 에이전트
세션이 늘어 토큰 소모가 순차보다 훨씬 크므로, 선택지 설명에 토큰
경고를 반드시 표시한다. 이 문서는 on-demand 참조다 — 매 세션 읽지
않고, 오케스트레이션을 정하거나 외부 도구와 연동할 때만 연다.

병렬 레인·worktree 직접 구현, 스웜 상시 사용, best-of-N 상시,
fan-in 자동 merge는 이 하네스에 넣지 않는다. 여기서 말하는 자동
merge는 오케스트레이션 fan-in 병합의 자동화이며, PR 자동화
3단계(`pr.automation: auto-merge`, 위험 수용·승인자·승인 증거
게이트를 갖춘 별도 선택지)와는 무관하다. 병렬 협업이 단일 에이전트보다
성공률을 낮추는 관찰이 있어, 병렬은 아래 판정 게이트를 통과한
작업에만 조건부로 허용한다.

## 순차 랄프 (sequential, 기본값)

- `depends_on` 선행이 모두 done인 ready 작업만 priority
  (must>should>could) 순으로 한 번에 하나씩 실행한다.
- 한 작업이 blocked가 돼도 독립 작업은 계속 실행한다. 남은 작업이
  모두 선행 대기로 막히면 보고하고 종료한다.
- 실패한 시도의 verify 출력·reviewer 지적·리워드 해킹 발견은 다음
  시도 프롬프트에 피드백으로 주입한다.
- 실행 이벤트 원장: 랄프는 작업 시작·시도 종료·verify·reviewer·
  교차 리뷰·blocked·게이트 실패·PR 단계를
  `reports/execution-events.jsonl`에 짧은 상태 이벤트로 기록한다
  (시각·run_id·역할/라벨·task_id·연결 REQ·이벤트·상태·메시지.
  프롬프트 본문·비밀·파일 내용 미기록, 2MiB 초과 시 최근
  2,000줄 유지). 대시보드 에이전트 탭이 이를 에이전트별 상태 표·오피스/카드/타임라인으로
  보여준다. 정적 파일(`--html`)은 생성 시점 스냅샷이고, 같은
  대시보드를 로컬 서버(127.0.0.1 전용, 주소만 출력·브라우저 자동 열기
  없음. `pm.dashboard_server: auto`면 세션 시작 자동 실행, off면 수동
  `--serve`)에 띄우면 에이전트 탭이
  polling으로 실시간 갱신된다. 종료는 `--stop-server` 또는 수동 서버
  터미널에서 Ctrl+C다. 랄프 에이전트는 별도 CLI 세션이며,
  일반 세션 서브에이전트는 선택 연동 훅을 직접 배선한 경우에만
  같은 원장에 기록된다.

## 작업 패킷 필드

병렬이든 외부 연동이든, 작업을 나눌 때는 패킷마다 다음을 적는다.

| 필드 | 뜻 |
|---|---|
| `depends_on` | 선행 작업 ID. 선행 완료 전에는 시작하지 않는다 |
| `owned_paths` | 이 작업만 수정할 수 있는 경로. 겹치면 순차 강등 |
| `forbidden_paths` | 건드리면 안 되는 경로 (게이트·채점 기준 파일 포함) |
| `interface_contract` | 다른 작업과 공유하는 계약. 동결 전 병렬 금지 |
| `verification_command` | 완료 판정 명령 (기본 `./verify.sh`) |
| `merge_order` | fan-in 통합 순서 |
| `parallelizable` + 이유 | 병렬 가능 판정 결과와 근거 |

스키마·마이그레이션·lockfile은 단일 소유자만 수정한다.

## 병렬 가능 판정 게이트

다음을 모두 만족할 때만 병렬을 허용한다. 하나라도 어긋나면 순차다.

1. 작업 간 `depends_on`이 없고, 공유 `interface_contract`가 동결됐다.
2. `owned_paths`가 서로 겹치지 않는다 (code_paths 비중첩 포함).
3. 공유 계약·마이그레이션·lockfile을 건드리지 않는다.
4. 레인은 최대 2~3개로 제한하고, 토큰 상한과 중단 조건을 먼저 정한다.
5. 읽기는 병렬로 적극 활용하되, 쓰기는 조건부로만 병렬화한다.

## lane manifest

레인(병렬 작업 단위)마다 다음을 기록한다. 기록이 없으면 통합하지
않는다.

```yaml
lanes:
  - task_id: REQ-014
    base_sha: "<시작 커밋>"
    branch: "feature/req-014"
    owned_paths: ["src/notify/"]
    verification_command: "./verify.sh"
    pr_url: null
    status: running  # running | verified | merged | blocked
```

`.env` 전체 복사는 금지한다. 포트·DB·캐시는 파일 격리와 별도
규칙으로 나눈다. 레인 삭제 전 미커밋·미푸시·열린 PR을 검사한다.

## fan-in 순차 통합

1. 각 레인은 검증 증거(verify 결과, reviewer 판정)를 제출한다.
2. 통합 담당 한 명이 `merge_order` 순서대로 하나씩 병합한다.
3. 병합할 때마다 통합 테스트(verify)를 다시 실행한다. 개별 green이
   merged green을 보장하지 않는다.
4. fan-in 자동 merge는 하지 않는다. 최종 머지와 배포는 사람 승인
   대기로 멈춘다.

## bounded verify-fix 루프

- 검증 실패 수정은 최대 2~3회까지만 반복한다. 같은 실패가 반복되면
  사람에게 escalate한다.
- 소유 범위(`owned_paths`)를 벗어나면 중단한다.
- 테스트·스펙·채점 기준 파일 변경은 자동 수정 대상에서 제외한다.
  리워드 해킹 무결성 검사가 verifier보다 우선한다.

## 외부 오케스트레이터 연동 계약 (external)

실행은 외부 도구가 맡고, 하네스는 원본과 게이트 계약만 제공한다.

- **원본 유지**: 스펙 원본은 `spec-seed.yaml`, 작업 원본은
  `tasks.yaml` 원장이다. 외부 도구의 DB를 원본으로 삼지 않으며,
  외부 도구가 만든 spec.md/tasks.json 같은 이중 원본을 만들지 않는다.
- **읽기 계약**: 외부 도구는 tasks 원장의 `id`, `title`, `status`,
  `depends_on`, `priority`, `acceptance`, `code_paths`를 읽는다.
  실행 순서는 depends_on ready-set과 priority를 따른다.
- **판정 계약**: 완료 판정은 `./verify.sh` 종료 코드(0=통과)와
  reviewer 판정(VERDICT: PASS)을 따른다. verify를 건너뛰거나
  채점 기준 파일을 바꾸는 실행은 완료로 인정하지 않는다.
- **쓰기 계약**: 상태 변경(todo→done/blocked)과 시도 횟수는 tasks
  원장에 기록한다. 스펙(seed·요구사항)은 외부 도구가 자동 수정하지
  않는다. 스펙 변경은 인터뷰·승인 절차를 거친다.
- **보고 계약**: 작업마다 변경 파일, verify 결과, reviewer 판정,
  교차 리뷰 수행 여부(미수행이면 사유)를 보고한다. PR 본문에
  REQ/AC ID, 변경 범위, 검증 결과, 위험, 롤백을 적는다.
- **비용 계약**: 토큰 상한과 중단 조건을 시작 전에 정하고, 사용량을
  보고한다. 상한을 넘기면 새 작업을 시작하지 않는다.
- 실제 연동은 실측 후 dry-run(읽기만)부터 시작한다.


## 랄프 완료·후단 단계

- 기획 REQ(requirement_kind: planning)는 구현 대상이 아니다.
  tasks 원장에 넣지 않으며, 구버전 원장에 섞여 있어도 랄프가
  선택하지 않는다. 생애주기: 기획 승인 → 개발 REQ 파생
  (source_requirements 연결) → 개발 REQ만 원장에서 실행.
- blocked·in-progress 등 미완료 구현 항목이 남아 있으면 랄프는
  완료로 선언하지 않는다.
- done 저장 뒤 교차 리뷰·커밋·PR이 실패하면 작업의
  `ralph_post_steps`에 pending으로 남고, 재실행 때 구현을 다시
  하지 않고 후단 단계부터 재시도한다.
