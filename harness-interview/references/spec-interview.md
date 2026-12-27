# 스펙 인터뷰 — 소스·스펙이 없을 때 요구사항/SRS/아키텍처 생성

프로젝트에 소스도 스펙 문서도 없으면, 먼저 스펙 인터뷰부터 할지 사용자에게 묻는다 (자동 시작하지 않는다).
하네스 인터뷰와 같은 원칙: 심층 인터뷰 방식(게이트 차원 problem·scope는 한 질문씩, 독립 차원은 frontier 라운드), 가장 약한 차원 공략, 모호성 게이트.
질문은 백지로 던지지 않고 선권고한다 — 기존 답변·일반 관행을 근거로
"권고: X — 이유는 ..."를 먼저 제시하고 사용자가 승인/수정/기각하게 한다.
권고를 그대로 승인하면 clarity를 높게 잡되, 근거가 가정인 경우 0.7 상한을 적용한다.

## 차원 (가중치)

| 차원 | 가중치 | 묻는 것 |
|---|---|---|
| problem | 0.16 | 누가, 어떤 문제를, 왜 지금 푸는가 |
| users | 0.12 | 사용자 유형과 각자의 핵심 시나리오 |
| scope | 0.16 | 이번 범위 / 범위 밖 (명시적으로) |
| functional | 0.16 | 핵심 기능 목록과 우선순위 (MVP 경계) |
| nonfunctional | 0.12 | 성능·보안·가용성·규제 제약 |
| architecture | 0.10 | 시스템 경계, 외부 연동, 데이터 소유권·데이터베이스 설계 |
| infrastructure | 0.10 | 배포 환경(클라우드/온프레미스/AKS/VM), 네트워크, IaC, CI/CD, 관측성, 백업·재해복구, 비용 상한 |
| acceptance | 0.08 | 완료 판정 기준 (측정 가능하게, v0.10.0 구조화 AC) |

게이트: Ambiguity ≤ 0.20 이고 problem/scope clarity ≥ 0.80.
게이트 통과 전에는 스펙 문서를 만들지 않는다.
- **원문 인용은 problem·scope 두 곳만**: clarity 점수 옆에 `interview.clarity_evidence.problem/scope`로 사용자 원문 1줄 또는 기존 문서·스캔 근거 인용을 남긴다. 원문이 없으면 문서·스캔 인용으로 대체하고, "알아서 해줘" 위임은 clarity 상한 0.7을 유지한다. 비밀·개인정보는 가리고 인용한다. non-goal 필드는 만들지 않는다(scope_out이 이미 강제).
- **렌더 직전 3줄 되묻기**: RFP·SRS 문서를 렌더하기 직전, 쉬운 말 3줄로 되묻는다 — 원하는 것(A) / 빼는 것(B) / 성공 기준(C). RFP가 여러 개면 프로젝트 3줄 + must RFP 제목 목록을 보여 준다. "맞아요"로 끝내지 말고 "다른 곳만 짚어 주세요"라고 묻고, 정정이 나오면 그 정정을 결정 기록(decisions)에 남긴 뒤 반영해 다시 보여 준다. 쉬운 모드·전문가 모드 모두 같은 3줄이다. 확인 사실을 새 필드로 기록해 렌더를 막지는 않는다.
render_specs.py가 선언 ambiguity를 믿지 않고 clarity×가중치로 재계산해 판정한다.
problem/scope 최소 점수는 open_questions로도 우회할 수 없다.
단, clarity는 진행자의 자기채점이라 게이트는 재계산과 기록을 강제할 뿐
점수의 타당성까지 보증하지 않는다.

## 제품 방향 결정 (기획 인터뷰 앞단)

차원 인터뷰 전에 제품 방향부터 정한다. 형태와 구조가 흔들리면 기능·
비기능·아키텍처 결정이 전부 흔들리기 때문이다.

- **형태(form)**: web / mobile-app / api / batch / cli / library /
  desktop / embedded / other. 신호: 사용자 접점(브라우저·모바일·
  외부 시스템 연동·주기 실행), 오프라인·푸시 필요성.
- **구조(architecture)**: monolith / modular-monolith / msa /
  serverless / other. 신호: 팀 수와 배포 독립성, 서비스별 확장·장애
  격리 필요성, 데이터 소유 경계, 운영 역량. 단일 팀·초기 단계면
  모듈러 모놀리식을 선권고한다 — 경계는 코드 모듈로 나누되 배포는
  하나로 유지해 MSA 운영 비용 없이 나중에 분리할 수 있다.
- 백지로 묻지 않고 신호를 근거로 선권고해 승인/수정/거절로 확정한다.
- **배포 환경(deployment)**: environment(온프레미스 on-premise /
  클라우드 cloud / 하이브리드 hybrid), runtime(VM / 컨테이너 /
  서버리스 / 기존 관리형 서비스 managed), managed_services(활용할
  기존 관리형 서비스 목록), existing_integration(기존 시스템 연동
  여부와 대상). 신호: 규제·데이터 위치, 기존 인프라와 운영 역량,
  트래픽 변동성, 연동 대상 시스템의 계약·인증 방식. 항목마다 묻지
  말고 "배포는 어디에, 어떤 형태로, 기존 시스템과 어떻게 붙이나요"
  대표 질문 하나로 묶어 선권고한다.
- 결정은 spec-seed 최상위 `product_direction: {form, architecture,
  deployment: {environment, runtime, managed_services,
  existing_integration}, rationale}`와 `decisions` 로그(topic에
  "제품 방향" 포함, 선택지·결정·근거·결정권자)에 기록한다.
- 이미 정해진 프로젝트(기존 스펙·코드에서 형태·구조·배포 환경이
  읽히는 경우)는 다시 묻지 않고 그 값을 기록만 한다. 방향이나 배포
  환경이 비어 있으면 req_check가 P2로 경고한다(차단 아님).
- 구조가 MSA로 정해지면 하네스 인터뷰 Round 0 토폴로지 확정(서비스
  인벤토리·소유권·계약 경계)으로 이어진다.
- 형태가 화면 있는 형태(web/mobile-app/desktop)이거나 화면
  신호(로그인 페이지·대시보드 화면·화면 전환 같은 화면·페이지 복합
  키워드 포함)가 있으면 구성 단계에서 간단 UX(선권고, 화면 흐름·빈
  화면/오류/로딩·기기 대응 대표 질문 2~3개)와 상세 UX(여정·
  상태별 화면·기기/접근성/디자인 시스템 재사용·형태별 질문까지)
  중 골라 `interview.ux_depth`에 기록하고, 기획 인터뷰 뒤에 그
  깊이로 UX 인터뷰를 진행한다
  (`references/perspective-expansion.md` UX 인터뷰 절). 화면 없는
  api/batch/cli/library는 `ux_depth: not_applicable`로 기록하고
  사유를 perspective_reviews design not_applicable 기록으로
  남긴다. 화면 있는 형태에서는 `ux_depth` 미기록·`not_applicable`이어도
  design `not_applicable` 기록이면 req_check P1이다. UX 파생 후보는 먼저
  제안해 승인받은 것만 REQ로 등록한다.
  깊이 선택 때 UX 설계 스킬 참고(`interview.ux_design_skill`,
  auto 선권고 — 설치돼 있으면 스타일·팔레트·폰트·UX 규칙 근거로
  파생 후보 제안/답변 대조, 없으면 내장 질문 폴백)와 구현 단계
  화면 구성 스킬 참고(`interview.frontend_design_skill`, auto
  선권고 — 없으면 내장 규칙 폴백)도 함께 고르고 참고한 스킬
  이름을 기록한다. 두 스킬 모두 동봉·복사하지 않는다.


형태·종류는 단계별로 좁혀 고르게 한다 — 1단계 형태(웹/앱/
데스크톱/API), 2단계 종류(`interview.product_kind`: 게임/정보
관리/쇼핑·결제/콘텐츠·미디어/업무 도구/커뮤니티·소셜/교육/직접
입력), 3단계 종류별 세부(`interview.product_kind_detail`: 게임
장르, 관리 대상 데이터 등). 각 단계마다 선권고와 예시를 붙이고
모르겠으면 추천으로 진행해 가정으로 기록한다. 종류에 따라 UX
인터뷰 질문과 파생 후보가 달라진다
(`references/perspective-expansion.md` 종류별 분기 표).

## 진행 규칙

- 게이트 차원(problem, scope)이 가장 약하면 질문 하나만 한다. 게이트 차원이
  충분히 확정됐으면 전제가 확정된 독립 차원 질문들을 clarity가 낮은 순으로
  번호 매긴 frontier 라운드로 묶고, 답변 후 재채점해 다음 라운드를 다시 계산한다.
  전제가 다른 답변에 걸린 질문은 같은 라운드에 넣지 않는다.
- "알아서 해줘" → 제안 기본값을 가정(assumption)으로 기록, clarity 상한 0.7.
- 기능은 RFP ID(RFP-001...)와 SRS ID(SRS-001...)를 붙여 결정화한다. 각 항목에 우선순위와 수용 기준.
- 요구사항을 정할 때는 먼저 기획 요구사항인지 개발 요구사항인지 정한다.
  기능·사용자 경험·정책 결정은 `requirement_kind: planning`, 기술
  구현·제약은 `requirement_kind: development`다. 기획 요구사항은
  문제 정의, 대상 사용자, 사용자 여정·시나리오, 핵심 가치와 성공 지표,
  정책·예외 규칙, 화면·흐름, 우선순위와 범위 제외, 이해관계자 승인을
  대표 질문으로 확정한다. 그 뒤 기획 항목마다 SRS 후보를 제안해
  승인받아 등록하고, SRS의 `source_requirements`/`derived_from`에
  RFP 요구사항 ID를 연결한다.
- 기획/간이 인터뷰는 기존 스펙이 없는 경우에 한다. 기존 스펙이 있으면
  그 스펙을 기준으로 인터뷰해서 확장한다. 기획 의도는 스펙에서 읽고,
  부족한 부분만 대표 질문으로 보완한 뒤 개발 요구사항으로 이어간다.
- 기존 스펙이 없는 상태에서 개발 요구사항으로 시작했더라도 왜 만드는지,
  누구를 위한 것인지,
  성공 기준이 없거나 약하면 전체 기획 인터뷰와 간이 기획 인터뷰 중
  하나를 고르게 한다. 간이 기획 인터뷰는 왜/누구/성공 기준만 대표
  질문 2~3개로 짧게 묻는다. 아무것도 안 하고 가정으로 넘어가는
  경로는 두지 않는다.
- 요구사항 PM 모드(basic/full, 하네스 인터뷰 autonomy/team 라운드에서 확정,
  선권고 basic)가 켜져 있으면 REQ별 담당(owner)·기한(due, YYYY-MM-DD)·
  마일스톤(milestone)·상태(status: todo|in-progress|in-review|done|blocked)도
  함께 확정한다. estimate는 선택이다. must REQ의 담당·기한·마일스톤 누락은
  렌더가 경고만 하고 진행하므로, 인터뷰에서 채우는 것을 원칙으로 한다.
  full 모드면 승인자·승인 시각·범위를 spec-seed `approval`에 기록하고
  승인 외부 증거(`approval.evidence` 또는 harness-seed
  `interview.approval_evidence`)를 연결한 뒤에야 렌더된다 (없으면 거부).
- 범위 밖 항목은 명시적으로 적는다. 안 적으면 나중에 범위 크리프가 된다.
- 아키텍처 결정은 대안과 기각 사유까지 기록해 ADR 후보로 남긴다.
- 데이터 신호(저장·조회·이력·마이그레이션)가 있으면 테이블·컬럼·키·
  인덱스·보관 기간·마이그레이션·코드 경로를 대표 질문으로 확정해
  최상위 `database.tables`(DB-, 마이그레이션 MIG-)에 기록하고,
  SRS는 `database_tables: [DB-001]`로 연결한다. 저장하지 않으면
  `database.decision: not_applicable`과 사유를 남긴다. 스키마 변경은
  새 마이그레이션 없이 하지 않는다(req_check P1).
- 요구사항 보완은 여섯 관점(기획/개발자/설계자/인프라/품질/보안) 대표 질문과
  확장 제안 방식으로 한다 (`references/perspective-expansion.md`).
  관점마다 대표 질문 1~2개만 frontier로 묻고(총 6~12개), 답변에서
  파생 후보를 만들어 묶음으로 제안해 승인/수정/거절로 확정한다.
  승인된 파생 REQ는 `derived_from`, 거절 후보는 `rejected_suggestions`에
  기록한다. 미승인 후보는 clarity를 높게 잡지 않는다.
  디자인/감리/데이터/운영 조건부 관점은 신호가 있을 때만 묻고
  `perspective_reviews` 최소형으로 기록하며(reviewer 금지), 충돌·
  고비용 결정은 `decisions` 결정 로그에 남긴다.

## 산출물 (spec-seed.yaml → 결정적 렌더)

인터뷰 결과를 `spec-seed.yaml`에 결정화하고 `scripts/render_specs.py`로 렌더한다.

- `docs/requirements.md` — 문제, 사용자, 범위/범위 밖, RFP/SRS 목록
- `docs/srs.md` — REQ별 상세, 비기능 요구사항, 수용 기준
- `docs/architecture.md` — 시스템 경계, 연동, 데이터, 결정과 대안
- `tasks.yaml` — REQ를 랄프 루프 작업 원장으로 변환 (선택, PM 필드 포함)
- `scripts/pm_report.py` — PM 진행현황 보고 + HTML 대시보드 `--html`
  (pm.mode != none일 때)
- `scripts/nag_on_start.py` — 세션 시작 잔소리 텍스트 요약
  (pm.nag_on_start != off일 때, 항목 없으면 무출력)
  대시보드 브라우저는 자동 열기 없이 정적 파일은 `pm_report.py --html`로
  수동 생성하고, 로컬 서버는 `pm.dashboard_server: auto`(기본)면 세션
  시작 훅이 자동 실행해 주소만 출력한다 (off면 수동 `--serve`만)
- `scripts/sync_issues.py` — GitHub Issues 연동 (pm.mode=full일 때, 기본 dry-run)
- `.harness/spec-snapshot.yaml` — 요구사항 스냅샷 (pm_report --changes 기준)

PM 모드 결정 순서: spec-seed `pm.mode` > harness-seed `pm.mode` > `none`.
보고 사용법과 한계(파일 기반, 생성 시점 기준·실시간 아님)는 README의
"요구사항 PM" 절과 `references/generation-rules.md`를 따른다.

스펙이 확정되면 하네스 인터뷰로 이어진다. seed의 goal/traceability 차원은
스펙 인터뷰 결과를 근거로 채워 질문을 줄인다.

## 기존 스펙이 있을 때 (보강 인터뷰)

스펙 문서가 이미 있으면 새로 만들지 않는다. `scripts/audit_spec.py`로
누락 섹션, 수용 기준 없는 REQ, 범위 밖 미명시, TBD 잔존을 찾아 보고하고,
보강 인터뷰를 할지 먼저 묻는다. 진행하면 보강 항목만 차원으로 삼아
같은 게이트로 확정하고, spec-seed에 반영해 문서를 다시 렌더한다.
보강 인터뷰는 기존 스펙을 기준으로 인터뷰해서 확장하는 흐름이다.
기획 의도는 스펙에서 읽고, 부족한 부분만 대표 질문으로 보완한 뒤
개발 요구사항으로 이어간다. 기존 스펙이 있어도 기획 의도가 명확하지
않으면 간이 인터뷰와 심층(전체 기획) 인터뷰 중 선택하게 한다.
스펙에서 읽힌 부분은 다시 묻지 말고 불명확한 부분만 질문하며,
선택지와 선권고를 제시하되 가정으로 넘어가는 경로는 없다. 의도
명확성은 왜/누구/성공 기준/정책/승인 다섯 항목 중 스펙에서 인용
가능한 항목 수로 판정하고, 인용한 근거는 결정 기록에 "항목: 스펙
위치" 형식으로 남긴다. 열린 질문(`open_questions`)이 남아 있으면
스펙 확정으로 보지 않는다. 보강 인터뷰도 여섯 관점 대표 질문과 확장
제안 방식을 쓴다
(`references/perspective-expansion.md`). 기존 스펙에서 이미 답이 있는
관점은 묻지 않고, 비어 있는 관점의 대표 질문만 묻고 확장 제안한다.
`req_check.py`의 관점 커버리지 경고로 비어 있는 관점을 먼저 확인한다.
기존 문서는 덮어쓰지 않고 `.new`로 제안한다.

## 증분 요구사항 작업 (기존 스펙이 확정된 뒤)

- 신규 요구사항 1건 추가는 전체 스펙 인터뷰를 다시 하지 않고
  `references/requirement-create.md`(Interview Me)로 진행한다. 먼저
  기획/개발 요구사항 종류를 정하고, 기획이면 기획자 인터뷰 후 SRS를
  도출해 연결한다. PM·기획·
  여섯 관점 대표 질문·확장 제안과 중복·충돌 선확인, 문제·사용자·범위·수용 기준 게이트를
  거치며, KPI는 spec-seed `success_metrics`에 기록한다.
- 기존 요구사항 적합성 점검은 `references/requirement-grill.md`(Grill Me)로
  진행한다. `scripts/audit_spec.py`는 구조 누락 점검, `scripts/req_check.py`와
  Grill Me는 내용 적합성 점검이다.

## 스펙 확정 게이트의 오케스트레이션 선택

스펙이 확정돼 구현으로 넘어갈 때, TDD·구현 방식·교차 리뷰와 함께
오케스트레이션 방식을 묻는다. 선택지는 순차 랄프
(`implementation.orchestration: sequential`, 선권고) / 외부
오케스트레이터 연동(`external`) / 사용 안 함(`off`)이다. 병렬 실행과
외부 연동은 토큰 소모가 순차보다 훨씬 크다는 경고를 표시한다.
작업 패킷·병렬 가능 판정·lane manifest·fan-in·외부 연동 계약은
`references/orchestration.md`를 따른다. 원본은 spec-seed·tasks.yaml
원장이며, 외부 도구가 이중 원본을 만들지 않는다.

## 인터뷰 수준 모드 (쉬운 모드 / 전문가 모드)

시작 때 수준을 한 번 묻고 seed `interview.mode`(`easy` 기본 권고 |
`expert`)에 기록해 다음 세션에도 유지한다. 모드 전환 안내는 단계가 바뀔 때마다 한 줄로 안내한다: "모드를 바꾸려면 '전문가 모드로 바꿔줘'
또는 '쉬운 모드로 바꿔줘'라고 말하세요." 매 질문마다는 아니며
단계 전환 시점에만 붙인다. 사용자가 그렇게 말하면 그 시점부터
질문 방식이 바뀌고 선택이 기록돼 다음 세션에도 유지되며, 한 번
확인한 뒤 기록을 갱신한다. 판정 기준과
필수 결정 항목은 모드와 무관하게 동일하다.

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

### RFP-SRS-인터페이스 계약-BDD 구조

철학: SDD로 스펙 정의 → RFP(왜·무엇) → SRS 서브 태스크(누가·모듈) →
인터페이스 계약(개발 전, 주고받는 지점만) → BDD 검증 → TDD 개발.
작은 프로젝트(모듈·담당 하나, 외부 연동 없음)는 계약을 생략하고 AC로
충분하며, 경계가 생기면 그때 추가한다. 쉬운 모드에서는 용어를 묻지 않고
왜/누가·나눈 일·주고받는 것·상황 예시로 묻고 기록만 매핑한다.


스펙은 네 층으로 기록한다. 새 선택지를 묻는 단계가 아니라 기존
기획/SRS에 연결을 명시하는 기록 규칙이다.

- **RFP**: RFP 요구사항(`requirement_kind: planning`)가 기준 문서 단위다.
  왜 만드는지(purpose), 무엇을 만족해야 하는지(success_metrics),
  제외 범위(scope_out), 승인자(approver)를 확정한다. RFP에는
  담당자·공정율을 직접 적지 않는다.
- **SRS 서브 태스크**: SRS(`requirement_kind: development`)가
  구현 단위다. `covers: [RFP-001]`로 덮는 RFP를 N:M으로 연결하고
  (구 `source_requirements`도 같은 뜻으로 합쳐 읽는다),
  `modules: [order]`로 담당 모듈을 적는다. 담당자(owner)·상태
  (status)·추정(estimate)은 SRS에 있으며, RFP 공정율은 덮는 SRS의
  estimate 가중 완료율로 계산한다.
- **성공 목표·기준은 SRS마다 정확히 적는다.** 각 SRS에 한 문장
  `success_goal`과 측정 가능한 `success_criteria`
  (`{id: SC-001, text, verification: [TEST-001 또는 측정 방법],
  origin: user|proposed}`)를 둔다. RFP `success_metrics`(MET-)와
  별개이며 다른 SRS 기준으로 대신하지 않는다. 없으면 묻거나
  제안하되 제안은 `origin: proposed`·표시 `[제안]`으로 확정과
  구분한다. 연결된 SRS 누락·측정 불가·검증 누락은 req_check P1.
- **인터페이스 계약**: 서브 태스크 간 계약은 최상위 `interfaces`에
  적는다. `id: IF-001`, 제공 모듈(provider_module), 사용 모듈
  (consumer_modules), 제공·사용 SRS(provider_srs/consumer_srs),
  연산·이벤트(operations: kind operation|event)마다 요청(request)·
  응답(response)·오류(errors)를 적는다. 흐름은
  제공 모듈→계약→사용 모듈로 표시한다.
- **BDD**: BDD 자체가 인터페이스 정의는 아니다. BDD 시나리오
  (AC `format: scenario`, Given-When-Then)에 `interfaces: [IF-001]`을
  적어 계약이 실제 흐름에서 지켜지는지 검증한다. 계약이 있는데
  연결된 BDD 시나리오가 없으면 req_check P2, 끊긴 계약·SRS·RFP
  참조는 P1이다.
- 계약이 바뀌면 `impact_check.py --contract IF-001`로 영향 SRS와
  연결 BDD 시나리오를 추적한다. 계약 `code_paths` 파일이 바뀌어도
  같은 목록이 나온다. 대시보드 요구사항 탭에서 RFP 아래 SRS,
  계약 칩, 계약 클릭 상세 팝업(연산·이벤트, 요청·응답·오류,
  BDD 시나리오)을 확인한다.
- `interfaces`/`covers`/`modules`가 없는 기존 프로젝트는 그대로
  동작한다. 모듈이 하나뿐이거나 계약 경계가 없으면 억지로 만들지
  않는다.
