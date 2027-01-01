# harness-interview — 인터뷰로 하네스를 구성하는 메타 스킬

버전 **0.12.35 (파일럿 단계 — 트리거 실세션 미실측)** · 변경 내역은 [CHANGELOG.md](CHANGELOG.md), 라이선스는 [LICENSE](LICENSE)(MIT)를 보세요.

"하네스 구성해줘" 한 줄로 추측해서 만들지 않습니다.
**심층 인터뷰**(질문 방식; 기획 범위를 고르는 간이/심층(전체 기획) 인터뷰와는 다름 — 게이트 차원은 한 질문씩, 독립 차원은 frontier 라운드; 가장 약한 차원 공략, 선권고 후 승인/수정/기각,
모호성 점수 게이트)로
어떤 하네스가 필요한지 먼저 확정하고, 결정을 `harness-seed.yaml`에 결정화한 뒤,
승인 게이트를 거쳐 프로젝트 하네스를 결정적으로 생성합니다.

방법론 관계: SDD(설계·스펙 먼저)가 뼈대이고, TDD는 모드 선택, ATDD는 수용 기준, BDD는 선택, DDD는 경계·계약 수준이며, FDD는 SRS 단위와 겹쳐 별도 절차가 없습니다. Interview Me에서 정하는 수용 기준이 곧 합격 기준(ATDD)이고, Grill Me·`req_check`·리뷰가 그 기준으로 판정합니다. v0.10.0부터 수용 기준은 구조화 AC 목록(id·format·scenario_type·Given-When-Then 또는 체크리스트·verifies·verification)이 기본형이고, 정책(POL-)·지표(MET-)·예외(EXC-)·테스트(TEST-) ID로 연결해 req_check가 끊긴 참조를 검사합니다. BDD는 SRS별 판정입니다: 권한·상태 전이·업무 규칙·사용자 흐름 신호가 있는 SRS만 bdd 판정(required/recommended/not_applicable)+한 줄 근거를 기록하고, required면 정상·예외·권한·경계·상태 범주마다 시나리오 또는 해당 없음+이유가 있어야 합니다(누락 P1). 신호 없는 SRS와 간이 기획 경로는 무기록이 기본값입니다. 실행 가능한 BDD 도구는 선택적으로 붙일 수 있으나 강제하지 않으며 기본 설치도 하지 않습니다. 구형 문자열 acceptance는 읽을 때 구조화 AC로 정규화해 호환을 유지하되 마이그레이션 안내(P2)가 뜹니다.

개발 철학: SDD로 스펙 정의 → RFP(왜·무엇) → SRS 서브 태스크(누가·모듈) →
인터페이스 계약(개발 전, 주고받는 지점만) → BDD 검증 → TDD 개발.
작은 프로젝트는 계약을 생략하고, 쉬운 모드는 용어 없이 묻고 기록만 매핑합니다.
번호는 RFP-001/SRS-001식으로 분리하고, 구형 REQ-는 읽되 마이그레이션 안내(P2)를 냅니다.
계약 변경은 `impact_check.py --contract IF-001`로 추적하고, 대시보드에서
RFP 아래 SRS와 계약 상세 팝업을 봅니다. 성공 목표·기준은 SRS마다 `success_goal`+`success_criteria`(SC-, 측정 가능한 문장+verification 검증 방법)로 정확히 적고, 없으면 묻거나 제안하되 제안은 `origin: proposed`·`[제안]`으로 표시합니다. 제안 기준은 구현 시작 전 확정해야 합니다. UX 답변은 design 기록 `ux_answers`나 연결 요구사항에 실제로 있어야 합니다.
데이터베이스 설계는 최상위 `database.tables`(DB-)에 테이블·컬럼·키·인덱스·
보관 기간·마이그레이션(MIG-)·코드 경로(code_paths)를 기록하고 SRS
`database_tables`와 연결합니다. 데이터 없으면 `not_applicable`+사유로
생략합니다. 중복·끊긴 FK/인덱스/SRS·마이그레이션 누락, 스키마 변경 시
새 마이그레이션 없음은 req_check P1이고, 테이블·마이그레이션 파일 변경
영향은 `impact_check.py --database DB-001`로 추적합니다. 대시보드 요구사항 탭 옆 데이터베이스 탭에서 ERD와 테이블 상세를 봅니다(DB 기록 없으면 탭 숨김). 기존 seed는
그대로 동작합니다.

## 누가 쓸 수 있나 — 전제 수준

이 도구는 **Claude Code/Codex 기본 사용이 가능하고, git·터미널 명령 복붙이
가능한 사람**을 전제로 합니다. 즉 "개발은 알지만 하네스 설계는 처음인 사람"용입니다.

- **개발을 전혀 모르면** 아직 단독 사용을 보장하지 않습니다. 초보자
  프리셋(`interview.preset: beginner`)이 안전 기본값 고정, 기획 중심
  질문 축소, 비용 상한 강제, 경고 자동 수정 범위 안내를 더해 막히는
  지점을 줄이지만, 설치·로그인·권한 승인과 실제 초보자 실측은 남아
  있습니다. 실측 전에는 "초보자 단독 사용 가능"이라고 말하지 않습니다. 쉬운 모드는 질문의 말만 쉽게 바꾸는 층이며, 프리셋이 안전 기본값과 상한을 더합니다.
- Claude Code/Codex를 켜서 대화로 파일 수정을 시켜본 적만 있다면 인터뷰까지는
  가능하지만, 승인과 경고 판단에서 도움이 필요합니다.
- 쉬운 모드에서는 판단을 돕기 위해 승인 시 diff 대신 쉬운 말 요약, 말로 하는
  되돌리기 안내, 경고의 쉬운 말 번역과 다음 행동, 토큰 비용 감각(상대적 크기)을
  함께 보여 줍니다. 핵심 질문은 쉬운 질문 문안을 그대로 쓰고 용어표는
  SKILL.md가 원본입니다. 추천안 승인은 요약을 보고 명시 승인한 경우에만
  확정으로 인정하며, 침묵·"모르겠어요"만으로는 인정하지 않습니다.
  단 판정 기준과 게이트 엄격함은 모드와 무관하게 동일합니다.
- **초보자 프리셋**: 쉬운 모드+안전 기본값(gated·샌드박스·네트워크 ask·
  PR draft까지·모델 상속)+비용 상한(랄프 반복 최대 5회·시도 최대 2회·
  실행 전 `--confirm-cost` 확인)을 코드가 강제합니다. 디자인 선택은
  형태·종류만 묻고 종류 세부·UX 깊이(간단 UX 고정)·디자인 스킬
  참고(auto 고정)는 묻지 않습니다. 안전값을 벗어난 seed는 렌더가
  거부됩니다. 게이트 하향·권한 승인 자동화는 하지 않습니다.

## 최소 경로와 확장 경로

처음이라면 **최소 경로**만 따라가면 됩니다. 나머지는 필요할 때 여는 확장입니다.

- **최소 경로**: 설치 → "하네스를 인터뷰로 구성해줘" → 인터뷰 답변 → 승인 → 생성 → doctor 확인.
  스펙 인터뷰와 랄프 루프는 건너뛰어도 됩니다.
- **확장 경로**: 스펙이 없을 때의 스펙 인터뷰(요구사항/SRS/아키텍처 생성),
  기존 스펙 보강 점검, SRS 작업 원장 기반 랄프 루프 자율 개발, 프리셋 규칙,
  트리거 평가 세트.

## 기능 요약

- **인터뷰 엔진**: 심층 인터뷰 방식(게이트 차원 한 질문씩 + 독립 차원 frontier 라운드), 가장 약한 차원 공략, 백지 질문 대신
  근거 있는 권고안을 먼저 제시하고 승인/수정/기각받는 선권고 방식, 모호성 게이트
  (Ambiguity ≤ 0.20, 권한·검증 차원 최소 점수) 통과 전 생성 금지.
  `validate_seed.py`/`render_harness.py`가 clarity로 ambiguity를 재계산하고,
  결정 근거(`interview.decisions`의 permission/verification 항목) 유무까지
  검사해 미달 시 생성을 거부합니다. 다만 clarity 자체는 인터뷰 진행자가
  매기는 자기채점이라, 게이트는 점수의 일관성과 근거 기록을 강제할 뿐
  점수가 실제 이해도를 정확히 반영하는지까지 보증하지는 않습니다
  (아래 "한계와 미검증 항목" 참고).
- **의도 정확도**: RFP·SRS 렌더 직전 쉬운 말 3줄 되묻기(A 원하는 것 / B 빼는 것 /
  C 성공 기준)로 확인하고 정정은 결정 기록(`decisions`)에 남긴 뒤 반영합니다.
  clarity 근거는 problem·scope 두 곳만 사용자 원문 1줄이나 문서·스캔 인용을
  `interview.clarity_evidence`에 남기며, 없으면 req_check P2입니다.
- **스펙 단계**: 소스·스펙 없으면 스펙 인터뷰 여부 먼저 확인, 있으면 보강 항목
  점검 후 인터뷰로 확정. 요구사항/SRS/아키텍처(인프라 포함) 문서 생성
- **요구사항 증분 작업 (구 1.1.0, 관점 확장은 구 1.3.0, 설계자 관점 추가는 구 1.4.0)**: 기존 스펙에 신규
  요구사항 1건을 추가하는 Interview Me 절차. 기획/개발자/설계자/인프라/품질/보안
  시작 시 기획/개발 요구사항 종류를 먼저 정하고, 기획이면 기획자 인터뷰
  후 SRS를 도출해 연결합니다. 여섯 관점을 전부 묻지 않고 관점별
  대표 질문 1~2개(총 6~12개)만 묻고,
  답변에서 파생 후보를 만들어 먼저 제안해 승인/수정/거절로 확정합니다
  (`references/perspective-expansion.md`). 중복·충돌 선확인, 문제·사용자·
  범위·수용 기준 게이트는 유지됩니다. 또,
  기존 요구사항이 지금도 적합한지 틀렸다고 가정하고 반박하는 Grill Me
  적합성 점검(P0/P1/P2 발견 항목, 요구사항별 판정, 추가 항목 목록 산출, 승인한
  것만 반영)을 제공합니다. 결정적 보조 도구 `scripts/req_check.py`가 ID 중복,
  제목 유사 중복, scope_out 충돌, 측정 불가 수용 기준, PM 필드 누락,
  비기능·보안·데이터·KPI 신호와 여섯 관점 커버리지 부재를 휴리스틱으로 수집합니다
  (아래 "요구사항 생성·적합성 점검" 참고).
- **대상 호스트 (구 1.0.0, OpenCode는 v0.11.0에서 추가·실험적 — 실세션 미검증)**: 인터뷰에서 Claude Code / Codex / OpenCode(실험적 — 실세션 미검증) 조합
  (선권고 both=Claude Code+Codex)을 고르면 seed `targets`에 기록되고
  호스트별 생성물이 갈라집니다. Claude Code는
  CLAUDE.md·`.claude/settings.json`·규칙·에이전트, Codex는 AGENTS.md·
  `.codex/config.toml`·`.codex/hooks.json`·`.agents/skills`, OpenCode는
  AGENTS.md·`opencode.json`·`.opencode/skills`·`.opencode/agents`·
  `.opencode/plugins/harness.js`를 만들며,
  공통 파일(seed/policy/verify/훅 스크립트 등)은 한 벌만 생성합니다.
  구버전 seed에 `targets`가 없으면 claude-code만으로 간주합니다.
  OpenCode 라벨 제거 조건: 실제 OpenCode 세션에서 `.env`·`.env.local`
  읽기 차단과 session.created 대시보드 서버 자동 실행이 확인되면
  그때 실험적 표기를 제거합니다.
- **TDD 모드**: 하네스 구성 인터뷰에서 묻지 않습니다 (v0.9.8부터). 기본값
  recommended + `verification.tdd_confirmed: false`로 두고, 요구사항·스펙
  문서가 확정된 뒤 첫 구현 착수 전에 off / recommended(선권고) / required를
  물어 확정합니다 (생성 문서에 구현 착수 전 확인 안내가 들어갑니다).
  recommended는 테스트 선행 권고 문구와 reviewer 점검 항목(위반 시 경고),
  required는 필수 규칙 + 테스트 선행 증거가 없으면 reviewer FAIL 판정 +
  랄프 루프 프롬프트 단계 강제를 넣습니다. 기존 seed에 `verification.tdd`가
  이미 있으면 확정된 값으로 보고 다시 묻지 않습니다.
- **구현 방식**: TDD와 같은 스펙 확정 게이트에서 함께 묻습니다 (v0.9.8부터).
  구성 인터뷰에서는 묻지 않고 기본값 interactive +
  `implementation.mode_confirmed: false`로 두며, 게이트에서 일반 구현
  (선권고) / 랄프 루프 자율 개발 중 선택합니다. 랄프는 반복마다
  에이전트를 새로 실행해 토큰 소모가 훨씬 크다는 경고를 선택지 설명에
  표시하고, 고르면 보고 주기(`implementation.ralph_report_interval`)도
  그 자리에서 물어 시작 전 예상 소모·보고 주기·중단 방법을 안내해
  한 번 더 확인합니다. 기존 seed에 `implementation.mode`가 이미 있으면
  다시 묻지 않습니다.
- **교차 리뷰**: 같은 게이트에서 구현 방식과 함께 묻습니다. 사용
  (`implementation.cross_review: codex`, 선권고 — codex CLI가 있으면
  사용) / 사용 안 함(`off`) 중 고르고, 토큰 추가 소모와 실세션 미검증을
  고지합니다. 사용 시 구현·verify 통과 후 `codex exec -s read-only`
  또는 `codex review --uncommitted`로 읽기 전용 교차 리뷰를 받고
  (수정 권한 없음). 랄프 자동 실행은 1회뿐이며 최종 커밋·PR 전에
  루프 시작 SHA 기준 diff(앞선 작업 커밋분 포함)로 실행하고,
  P0/P1 지적이 있으면 PR을 열지 않고 사람 확인으로 넘깁니다
  (판정은 마지막 줄 "교차 리뷰 판정: P0/P1 있음/없음" 표기가
  기준이라 "P0/P1 지적 없음" 출력이 오탐으로 막히지 않습니다).
  수정-재리뷰 최대 2라운드는 랄프 자동 루프가 아니라 메인 세션
  절차입니다. 확정된 교차 리뷰를 수행하지 못하면(CLI 없음·실행
  실패·타임아웃·빈 출력·판정 줄 없음) 랄프는 완료로 선언하지 않고 후단 단계를 pending으로
  남긴 채 비정상 종료해 재실행 때 재시도하며, 메인 세션에서는 사람
  확인 후 PR 요약에 교차 리뷰 미수행을 표시합니다. 단 시작 SHA가 없어 fallback(`codex review --uncommitted`)으로 돌면 판정 줄 형식은 요구하지 않고 P0/P1 토큰 검사만 하며, 비고에 fallback으로 구분해 기록한다. 빈 출력과 인코딩 깨짐(NUL·UTF-16·대체 문자 과다)은 fallback에서도 pending이다. 확정 판정은 게이트와
  랄프가 같은 기준을 쓰며, done 저장 뒤 교차 리뷰·커밋·PR이
  실패하면 `ralph_post_steps`에 pending으로 남아 재실행 때 구현을
  다시 하지 않고 후단 단계부터 재시도합니다. blocked 등 미완료
  항목이 남아 있으면 완료로 선언하지 않습니다. RFP 요구사항은 구현
  대상이 아니라 tasks 원장에 들어가지 않습니다(생애주기: 기획
  승인 → SRS 파생 → SRS만 원장에서 실행).
- **오케스트레이션**: 같은 게이트에서 함께 묻습니다. 순차 랄프
  (`implementation.orchestration: sequential`, 선권고) / 외부
  오케스트레이터 연동(`external`) / 사용 안 함(`off`) 중 고르고,
  병렬 실행·외부 연동의 토큰 소모 경고를 고지합니다. 작업 패킷
  필드(owned_paths·interface_contract·merge_order), 병렬 가능 판정
  게이트, lane manifest, fan-in 순차 통합, bounded verify-fix
  루프와 외부 연동 계약(원본은 spec-seed·tasks.yaml 유지)은
  `references/orchestration.md`에 있습니다. 순차 랄프는 depends_on
  ready-set 스케줄링, blocked 시 독립 작업 계속, 실패 피드백 다음
  시도 주입을 합니다. 병렬 레인·worktree 직접 구현, 스웜,
  best-of-N 상시, fan-in 자동 merge는 넣지 않습니다
  (PR 자동화 3단계 auto-merge는 게이트를 갖춘 별도 선택지입니다).
- **제품 방향·목표·회귀 범위**: 기획 인터뷰 앞단에서 형태(웹/앱/API/
  배치 등), 구조(모놀리식/모듈러 모놀리식/MSA), 배포 환경(온프레미스/
  클라우드, VM/컨테이너/서버리스/기존 관리형 서비스 활용, 기존 시스템
  연동)을 대표 질문으로 묶어 신호 기반으로 선권고해 정하고
  `product_direction`과 `decisions` 로그에 기록합니다. 이미 정해진
  프로젝트는 다시 묻지 않으며, 비어 있으면 req_check P2 경고입니다.
  성공 지표에는 `baseline`(기준선)과 `measure`(측정 담당·시점·관찰
  방법) 선택 필드를, 비기능 성능 항목에는 허용 회귀 범위
  `{metric, budget, tolerance}` 구조를 기록할 수 있습니다. 비어
  있으면 P2 경고이고, 상한 초과는 verify·reviewer 판정에서 완료로
  처리하지 않습니다.
- **하네스 생성**: seed 결정화 → 승인 게이트 → 결정적 렌더
  (CLAUDE.md/AGENTS.md, settings/config, 규칙, 훅, verify.sh 등). 기존 파일은 덮어쓰지 않고
  .new 제안·diff·백업으로 처리하며, 적용하지 않을 제안은 거부 기록을 남겨
  같은 제안이 반복 생성되지 않게 할 수 있습니다. settings.json과 .gitignore는
  기존 내용을 보존하는 병합을 시도합니다 (아래 "병합 규칙" 참고).
- **검증**: doctor 점검(항목 수는 구성에 따라 다름; seed 게이트 재검증·
  manifest 부재/항목 누락 FAIL·핵심 생성물 본문 의미 대조·seed 해시 대조·
  드리프트·미적용 제안·메타데이터 예산 포함),
  검증 리뷰어(reviewer) 기본 포함, 트리거 평가 세트
- **자동 개발**: SRS 작업 원장 → 랄프 루프 → verify 게이트(선택 시 리뷰 판정까지)
  통과분만 완료·커밋,
  진행 보고 주기는 스펙 확정 게이트에서 정해 seed에 기록.
  베이스 브랜치(seed `pr.base_branch`, 기본 main)에서는 `--commit`/`--pr`을
  거부하고(dry-run은 경고만) feature 브랜치에서만 실행합니다
- **자기개선(RSI) 최소 수준**: 실행 기록 고정 분류(`category_code`)의 최근 30일
  반복(일반 3건·치명 2건)을 `scripts/improvements.py scan`이 감지해
  `.harness/improvements.yaml`에 제안합니다. 제안까지만 자동이고 승인·기각·보류·
  폐기는 사람이 CLI로 결정하며, 승인 규칙은 렌더 입력으로 반영됩니다.
  보안·게이트 완화 방향 규칙(검증·테스트·검사·승인·리뷰·검토·CI·CI 체크·린트·
  게이트를 건너뛰거나 무시하거나 없이 머지·커밋·배포·완료하는
  문장 등)은 승인할 수 없습니다.
- **PR 자동화 (선택, 0.7.0)**: 인터뷰의 autonomy/team 라운드에서 단계를 정하면
  (none/draft/ready/auto-merge, 선권고 draft) `scripts/create_pr.py`가 생성돼
  push부터 PR 생성, 단계에 따라 리뷰 요청·CI 체크 대기·자동 머지까지 수행합니다.
  기본값 `none`이면 기존 동작 그대로입니다. GitHub + `gh` CLI 전제이며
  GitLab은 `platform.provider: gitlab`으로 지원합니다 (아래 "PR 자동화" 참고)
- **CI/CD**: 원격 CI 1스텝 루프는 랄프 `--pr --watch-ci`로 CI를 기다리고
  (GitHub `gh pr checks --watch`, GitLab `glab ci status --wait`·실패
  job 로그 `glab ci trace`), 실패 요약(2,000자 이내·비밀 가림)을 보고
  기본 1회(최대 2회) 고쳐 같은 feature 브랜치에 다시 올립니다
  (force push 금지). 수정 후 게이트 변조·리워드 해킹 P1·로컬
  verify·reviewer PASS를 모두 통과해야 올립니다. 인프라 실패와 같은 실패
  반복은 자동 수정 없이 보고만 합니다. CD는 seed `deployment`
  (target/tool/rollback/measure)에 배포 대상·도구·롤백·측정을 기록하고,
  운영 배포는 위험 수용·승인자·승인 증거 게이트를 거칩니다. 배포 도구는
  새로 만들지 않고 기존 도구 연결만 합니다
- **보안 보완 (구 1.5.0)**: YAML 입력 상한(크기 1MiB·중첩 깊이 64·항목
  100,000개·문자열 100,000자, 앵커/별칭 폭주 포함)을 모든 YAML 로딩 경로에
  적용하고, 승인 외부 증거(`interview.approval_evidence`), MCP 사내 미러
  (`mcp.registry`, https만 허용해 npx 설정에 `--registry` 반영)를 게이트로
  검사합니다. 보호 훅은 서브셸·eval/exec·timeout·변수 경유·인코딩 파이프·
  here-doc 같은 우회 패턴까지 따라가며 검사합니다 (아래 "보안과 신뢰 경계" 참고).
  짧은 글롭·브레이스 확장·파라미터 확장 조립으로 비밀 파일에 닿는 형태도 차단하고, `.env.example` 같은 허용 이웃은 오탐하지 않습니다.
- **요구사항 PM (선택, 0.8.0)**: 인터뷰의 autonomy/team 라운드에서 모드를 정하면
  (none/basic/full, 선권고 basic) 요구사항에 담당·기한·마일스톤·상태를 기록하고
  `scripts/pm_report.py`로 진행현황(완료율·기한 초과·차단·미정)을 보고하고
  단일 파일 HTML 대시보드(`docs/pm-dashboard.html`)를 생성합니다. 대시보드
  개요 탭에는 현재 진행 단계(state `stage` 기록만, 없으면 기록 없음)·
  요구사항 구현 진척율(완료/전체·상태별 건수)·에이전트 상태(실행 이벤트
  원장 기준 작업 중/대기/완료/차단, 맡은 요구사항, 마지막 이벤트 시각,
  이벤트 없으면 기록 없음)가 표시됩니다.
  대시보드 브라우저는 세션 시작 시 자동으로 최신화·열리지 않습니다
  (v0.9.7에서 자동 열기 제거 — `pm_report.py --html` 수동 생성). 대신
  basic/full에서 `pm.dashboard_server: auto`(기본)면 SessionStart 훅이
  로컬 서버(127.0.0.1)를 자동 실행해 접속 주소만 출력하고, 이미 떠
  있으면 중복 실행하지 않습니다. `off`면 자동 실행하지 않습니다.
  구버전 seed/policy의
  `pm.dashboard_on_start`·`dashboard_on_start_consent`는 읽되 무시하고
  경고 후 정리하게 하며, 기존 `scripts/dashboard_on_start.py`와
  SessionStart 배선 잔존은 재렌더/doctor가 감지해 안내합니다 (스크립트
  자동 삭제 없음). 모든 탭(개요·요구사항·데이터베이스·검증·변경이력·에이전트)에서 RFP/SRS 행/노드를 선택하면 같은 상세 패널이 열려 제목·종류(기획/개발)·상태·담당·기한·마일스톤·수용 기준·연결된 기획/SRS·문서/PR 링크·차단 사유 등 원장에 있는 필드만 보여줍니다 (없는 필드는 표시하지 않음). 키보드(Enter/Space)로 열고 닫기 버튼·Esc로 닫습니다.
  에이전트 탭은 `reports/execution-events.jsonl` 원장을 에이전트별 상태 표·오피스/카드/타임라인으로 보여주고, 같은 대시보드를 로컬 서버(127.0.0.1 전용, 주소만 출력·브라우저 자동 열기 없음. dashboard_server=auto면 세션 시작 자동 실행, off면 수동 `--serve`)에 띄우면 실시간 갱신됩니다 (아래 "요구사항 PM" 참고).
  세션 시작 잔소리(`pm.nag_on_start`: off/summary/detail,
  선권고 summary, 구버전 seed 기본 summary)는 SessionStart 훅에서 기한 초과·장기 차단(3일 이상)·담당 미정·기한
  임박을 텍스트로 상기시키며, 항목이 없으면 아무것도 출력하지 않습니다. full 모드는 승인 게이트와 GitHub/GitLab Issues
  연동(`scripts/sync_issues.py`, 기본 dry-run)을 더합니다. 생성 시점
  기준 스냅샷이며, 실시간은 `--serve` 서버 접속으로 봅니다 (아래 "요구사항 PM" 참고)
  새 완화·오탐 문장은 패턴부터 고치지 말고 골든 코퍼스(`tests/fixtures/weakening_golden.json`)에 먼저 넣고, 기존 코퍼스 전체가 유지될 때만 패턴을 바꾼다. 판정 근거는 `improvements.py explain --rule "<문장>"`로 확인한다.

## 빠른 시작

1. 압축 해제: 받은 zip을 풀어 `harness-interview/` 폴더를 얻습니다.
   (이미 폴더로 받았다면 이 단계는 건너뜁니다.)
2. 설치: 이 폴더를 호스트의 스킬 경로에 복사합니다.
   Claude Code는 프로젝트 `.claude/skills/` 또는 전역 `~/.claude/skills/`,
   Codex는 프로젝트 `.agents/skills/` 또는 전역 `~/.agents/skills/`,
   OpenCode는 프로젝트 `.opencode/skills/` 또는 전역
   `~/.config/opencode/skills/`입니다.
3. 해당 호스트(Claude Code/Codex/OpenCode)를 **새 세션으로 다시 시작**합니다. 스킬은 세션 시작 시 로드되므로,
   이미 열려 있던 세션에서는 새로 복사한 스킬이 보이지 않을 수 있습니다.
4. Claude Code, Codex 또는 OpenCode에서: "이 프로젝트에 맞는 하네스를 인터뷰로 구성해줘"
5. 스펙이 없으면 스펙 인터뷰부터 할지 물어봅니다. 질문에 답하면 게이트 통과 후
   승인받고 하네스가 생성됩니다.
6. 자동 개발까지(확장): 작업 원장(`tasks.yaml`) 작성 후 랄프 루프 실행.
   경로는 설치 위치에 따라 다릅니다.
   - Claude 프로젝트 설치: `python3 .claude/skills/harness-interview/scripts/ralph_loop.py --project-dir . --dry-run`
   - Codex 프로젝트 설치: `python3 .agents/skills/harness-interview/scripts/ralph_loop.py --project-dir . --dry-run`
   - OpenCode 프로젝트 설치: `python3 .opencode/skills/harness-interview/scripts/ralph_loop.py --project-dir . --dry-run`
   - 전역 설치: `python3 ~/.claude/skills/harness-interview/scripts/ralph_loop.py --project-dir . --dry-run`
     (Codex 전역은 `~/.agents/skills/...`)

자세한 내용은 아래 설치·사용 섹션을 보세요.

## 인터뷰는 얼마나 걸리나

- **예상 질문 수**: 기존 소스가 있어 스캔으로 많이 확정되면 5~10개 안팎,
  백지 프로젝트에서 스펙 인터뷰까지 하면 15~25개 안팎입니다.
  게이트 차원(권한·검증, 스펙은 문제·범위)은 한 질문씩, 서로 독립적인 차원은
  frontier 라운드로 묶어 묻기 때문에 라운드 수는 질문 수보다 적습니다.
- **소요 시간**: 답변 속도에 따라 보통 10~30분입니다. 중단해도
  `.harness/interview-state.yaml`에 상태가 저장돼 이어서 재개할 수 있습니다.
- **clarity 채점**: 차원마다 0.0~1.0으로 매깁니다. 0.0~0.3 거의 모름,
  0.4~0.6 방향만 있음, 0.7~0.8 결정됨(근거·기각 대안 기록 시 0.8),
  0.9~1.0 예외까지 확정. 권고를 그대로 승인하면 높게 잡되, 근거가 가정이면
  0.7이 상한입니다. 전체 모호성은 `Ambiguity = 1 − Σ(clarity × 가중치)`로
  계산하고, 0.20 이하 + 게이트 차원 0.80 이상이어야 생성 단계로 갑니다.
- **frontier 라운드 답변 형식**: 라운드로 묶인 질문은 번호별로 답하면 됩니다.

  ```
  (스킬) frontier 라운드 — 전제가 확정된 독립 차원 3개입니다.
  Q1. [team] 권고: 프로젝트 공유 — 이유는 팀 레포라서입니다. 승인/수정/기각?
  Q2. [cost] 권고: 현재 모델 상속 — 서브에이전트도 사용자가 쓰는 모델로 실행합니다. 낮은 모델이면 reviewer 품질 경고를 함께 알립니다.
  Q3. [mcp_memory] 권고: MCP 없이 시작 — 필요해지면 추가하는 편이 안전합니다.

  (답변) Q1 승인 / Q2 수정: 검증 역할만 상향 승인 / Q3 승인
  ```

  일부만 답해도 됩니다. 답한 차원은 재채점되고, 남은 차원으로 다음 라운드가 다시 계산됩니다.

## 실제 세션 예시

```
사용자: 이 프로젝트에 맞는 하네스를 인터뷰로 구성해줘

스킬: Phase 0 스캔 결과입니다. build.gradle [HIGH]로 Spring 프리셋,
      k8s/ 디렉터리 [MEDIUM]로 private-aks 후보를 탐지했습니다.
      스펙 문서는 없습니다. 스펙 인터뷰부터 할까요,
      아니면 하네스만 구성하고 스펙은 나중에 정할까요?
사용자: 하네스만 구성해줘

스킬: 지금 가장 약한 차원은 permission (clarity 0.0)이라 이걸 묻습니다.
      권고: 샌드박스 켜고 autoAllow는 끄기, .env와 ~/.ssh/** 차단
      — 이유는 비밀값 보호가 게이트 차원이라 평균으로 상쇄할 수 없어서입니다.
      승인/수정/기각?
사용자: 승인. 네트워크는 패키지 설치만 허용해줘

스킬: (전문가 모드 예시 — verification 질문 → frontier 라운드 3개 → 재채점.
쉬운 모드에서는 내부 개념 없이 "아직 정해지지 않은 부분이 있어요"로 안내)
      Ambiguity 0.135 (≤0.20), permission 0.9 / verification 0.9 (≥0.80)
      — 게이트 통과. seed 요약과 생성 파일 목록입니다. 승인하시겠습니까?
사용자: 승인

스킬: 생성 완료. doctor 점검: FAIL 0 (항목 수는 구성에 따라 다름).
      남은 수동 작업: CI에 verify.sh 연결.
```

## 구조

```
harness-interview/
├── SKILL.md                          # 메타 스킬 본체 (Phase 0~5, 본문에 버전 표기)
├── harness-interview-가이드-v0.12.35.html  # 사용 가이드 (zip에 함께 포함)
├── CHANGELOG.md                      # 버전별 변경 내역
├── LICENSE                           # MIT
├── references/
│   ├── interview-dimensions.md       # 차원·가중치·질문 뱅크·채점 가이드
│   ├── easy-mode.md                  # 쉬운 모드 상세 (쉬운 질문 문안·용어표·판단 보조, 쉬운 모드/프리셋에서만 읽음)
│   ├── harness-seed-schema.md        # seed 스키마
│   ├── generation-rules.md           # 생성 규칙 (무덮어쓰기, 최소 생성 등)
│   ├── spec-interview.md             # 스펙 인터뷰 차원 (인프라 포함 8개)
│   ├── requirement-create.md         # 신규 요구사항 생성 (Interview Me)
│   ├── requirement-grill.md          # 기존 요구사항 적합성 점검 (Grill Me)
│   ├── perspective-expansion.md      # 여섯 관점 대표 질문·확장 제안 (구 1.3.0)
│   └── orchestration.md              # 오케스트레이션 가이드·외부 연동 계약 (0.10.0)
├── scripts/
│   ├── audit_spec.py                 # 기존 스펙 구조 누락 점검 (섹션·TBD)
│   ├── req_check.py                  # 요구사항 적합성 점검 (AC ID 연결·BDD 판정/범주 검사 포함)
│   ├── impact_check.py               # 코드 변경 영향 목록 표시 (code_paths 역추적, 자동 수정 없음)
│   ├── code_map.py                   # 코드 지도 최소 구현 (기본 꺼짐·수동 생성·조언 전용)
│   ├── improvements.py               # 자기개선(RSI) 반복 감지·제안·승인·기각·보류·폐기 CLI
│   ├── reward_hack_check.py          # 리워드 해킹 검사 (테스트 약화·게이트 변경 차단)
│   ├── render_specs.py               # spec-seed → 요구사항/SRS/아키텍처 렌더 (게이트 재계산)
│   ├── scan_repo.py                  # Phase 0 자동 스캔 (탐지별 confidence 포함)
│   ├── init_seed.py                  # seed·interview-state 초기화 (기존 파일 보존)
│   ├── validate_seed.py              # 모호성 게이트·결정 근거 검증 (ambiguity 재계산)
│   ├── render_harness.py             # seed → 하네스 파일 렌더 (게이트 검사, dry-run/diff/백업, .new 거부 기록)
│   ├── ralph_loop.py                 # 랄프 루프 자율 개발 (원장→구현→verify 게이트)
│   ├── doctor.py                     # 생성 후 무결성 점검 (게이트 재검증·의미 대조, 하위 폴더 상향 탐색)
│   ├── hook_selftest.py              # 보호 훅 자가진단 (차단·허용 케이스 실행, 파일 무변경, --json)
│   ├── hook_selftest_cases.json      # 자가진단 케이스 fixture 단일 원본
│   ├── check_k8s_policy.py           # k8s 정책 경량 검사 (:latest·평문 Secret 등)
│   ├── create_pr_template.py         # 프로젝트 scripts/create_pr.py 생성 템플릿
│   ├── pm_report_template.py         # 프로젝트 scripts/pm_report.py 생성 템플릿
│   ├── nag_on_start_template.py     # 프로젝트 scripts/nag_on_start.py 생성 템플릿
│   ├── sync_issues_template.py       # 프로젝트 scripts/sync_issues.py 생성 템플릿
│   ├── execution_event_template.py   # 서브에이전트 이벤트 훅 템플릿 (기본 생성 없음, 배선 요청 시 수동 생성)
│   ├── _gate.py                      # 모호성 게이트 공유 로직 (validate/render/render_specs 공용)
│   ├── _pyversion.py                 # Python 3.8+ 버전 가드 (모든 스크립트 공용)
│   ├── _spec_schema.py               # 구조화 AC·ID·BDD 판정 정규화 (v0.10.0, 구형 문자열 호환)
│   ├── _yaml_guard.py                # YAML 입력 상한 가드 (모든 로딩 경로 공용, 1.5.0)
│   └── _yaml_lite.py                 # 내장 최소 YAML 파서 (PyYAML 없을 때, 같은 상한 적용)
├── .github/workflows/ci.yml          # Python·OS 매트릭스 CI 설정 (실행 실측은 별도)
├── examples/
│   ├── harness-seed.example.yaml      # MSA 예시 seed
│   ├── spec-seed.example.yaml         # 스펙 인터뷰 예시 seed
│   └── tasks.example.yaml             # 랄프 루프 작업 원장 예시
└── tests/                             # 자동 테스트 (표준 라이브러리 unittest, 총 1140개)
    ├── test_harness.py
    ├── test_audit_remediation.py
    ├── test_perspective_questions.py
    ├── test_architect_perspective.py
    ├── test_security_hardening.py          # 보안 보완 테스트 36개
    ├── test_ac_bdd.py          # v0.10.0 구조화 AC·BDD 판정 테스트 25개
    ├── test_rfp_srs_bdd.py     # RFP-SRS-인터페이스 계약-BDD 테스트 12개
    ├── test_srs_numbering.py   # RFP/SRS 번호·구형 REQ 호환 테스트 7개
    ├── test_spec_quality_gates.py  # UX 답변·제안 기준·측정 우회 게이트 테스트 13개
    ├── test_database_design.py  # DB 설계·검증·코드 연관성·관계도 탭 테스트 15개
    ├── test_recommended_fixes.py  # 선권고·r2·r3 수정(브랜치 가드·CI 루프 게이트·가림) 테스트 24개
    ├── test_perspectives.py    # v0.10.0 조건부 관점·기록·결정 로그 테스트 21개
    ├── test_impact.py          # v0.10.0 영향 목록 검사 테스트 15개
    ├── test_code_map.py        # 코드 지도·SpannerCG 선택지 테스트 19개
    ├── test_ux_interview.py    # UX 인터뷰·디자인 스킬·종류 선택 테스트 33개
    ├── test_pilot_security_bundle.py  # 파일럿 전 보안 묶음·프리셋 접기·r2 후속 테스트 35개
    ├── test_full_review_p1_bundle.py  # 전면검토 P1 묶음 테스트 14개
    ├── test_improvement_dashboard.py  # 대시보드 개선 테스트 20개
    ├── test_improvement_hardening.py  # CI·MCP 핀·공허 verify 개선 테스트 15개
    ├── test_generated_artifacts.py  # 생성물 검증 테스트 3개
    └── ...                          # 이하 주제별 테스트 파일 생략 (전체 목록은 tests/ 폴더 참고)
```

위 트리는 스킬 패키지 자체입니다. PR 자동화를 켜면 프로젝트 쪽에
`scripts/create_pr.py`가, 요구사항 PM을 켜면 `scripts/pm_report.py`와
(잔소리가 off가 아니면) `scripts/nag_on_start.py`가,
full이면 `scripts/sync_issues.py`도 생성됩니다 (패키지 `scripts/`와 별개).

자동 테스트 실행 (패키지 루트에서): `python3 -m unittest discover -s tests -v`

커버리지 측정 도구와 트리거 평가 세트는 개발 자산이라 패키지에 동봉하지
않습니다(다이어트). 커버리지는 재측정하지 않아 수치를 표기하지 않습니다.

모든 스크립트는 `--help`를 지원합니다.

## 설치 (Claude Code / Codex / OpenCode)

```bash
# 0) zip으로 받았다면 먼저 압축 해제
unzip harness-interview.zip

# Claude Code 프로젝트 전용 (전역은 ~/.claude/skills/)
mkdir -p .claude/skills
cp -r harness-interview .claude/skills/

# Codex 프로젝트 전용 (전역은 ~/.agents/skills/)
mkdir -p .agents/skills
cp -r harness-interview .agents/skills/

# OpenCode 프로젝트 전용 (전역은 ~/.config/opencode/skills/)
mkdir -p .opencode/skills
cp -r harness-interview .opencode/skills/
```

복사 후에는 해당 호스트를 새 세션으로 다시 시작하세요. 스킬 목록은 세션 시작 시
로드됩니다. 스크립트는 **Python 3.8 이상**이 필요합니다(실제 하한은 `shlex.join`이며, 미달 시 각 스크립트가 한국어 안내와 함께 종료하고 doctor는 FAIL로 보고합니다). PyYAML이 없으면 내장 최소 파서로
동작합니다(폐쇄망 대응).

Codex에서 생성된 하네스를 쓸 때는 **프로젝트 신뢰(trust)**와 **`/hooks`에서
훅 신뢰 승인**이 필요합니다. 승인 전에는 `.codex/hooks.json`의 보호 훅·Stop
verify·SessionStart 대시보드가 동작하지 않습니다. 승인 후에는 보호 경로
차단이 실제로 되는지 한 번 확인하세요 (실제 Codex 세션 동작은 아직
미검증입니다 — 아래 한계 참고).

OpenCode에서 생성된 하네스를 쓸 때는 플러그인
(`.opencode/plugins/harness.js`)이 실제로 로드되는지 첫 세션에서
`.env` 읽기가 차단되는지로 확인하세요. V1/V2 이중 export의 실제
로드는 아직 미검증이며, 로드되지 않으면 `opencode.json` permission
규칙만 남습니다. 샌드박스 격리는 OpenCode permission 설정으로
강제되지 않습니다.

### 호스트별 차이

| 항목 | Claude Code | Codex | OpenCode |
|---|---|---|---|
| 스킬 설치 | `.claude/skills/` (전역 `~/.claude/skills/`) | `.agents/skills/` (전역 `~/.agents/skills/`) | `.opencode/skills/` (전역 `~/.config/opencode/skills/`) |
| 지침 파일 | `CLAUDE.md` | `AGENTS.md` (공통 본문 동일, 호스트 절만 다름) | `AGENTS.md` (Codex와 공유) |
| 설정 | `.claude/settings.json` (deep merge) | `.codex/config.toml` (병합 안 함, 다르면 `.new`) | `opencode.json` (병합 안 함, 다르면 `.new`) |
| 훅 배선 | settings.json hooks | `.codex/hooks.json` (deep merge, 사용자 훅 보존) | `.opencode/plugins/harness.js` |
| 에이전트/규칙 | `.claude/agents/`, `.claude/rules/` | 파일 형식 미확인 — AGENTS.md 본문 기술 | `.opencode/agents/`, 규칙은 본문 기술 |
| MCP | `.mcp.json` | config.toml `[mcp_servers.<name>]` | opencode.json `mcp` |
| 적용 전제 | — | 프로젝트 신뢰 + `/hooks` 훅 신뢰 승인 | 플러그인 로드 실세션 확인 |

### 환경 안내 (Windows/macOS)

- **macOS/Linux**: 그대로 동작합니다. Stop 훅의 timeout은 GNU `timeout`이 없는
  macOS에서도 동작하도록 python3로 겁니다.
- **Windows**: 생성 훅 명령은 공유 산출물의 이식성을 위해 머신별 절대
  경로를 박지 않고 `python3`와 `bash`를 그대로 씁니다. 따라서
  `python3` 별칭이 실제 Python 3.8+로 실행되어야 하고, Stop 훅용으로
  PATH에 Git Bash의 `bash`가 필요합니다. doctor는 두 명령을 실제로
  실행해 깨진 shim·오래된 Python·WSL bash 런처를 경고합니다.
  `verify.sh` 실행 셸은 `HARNESS_VERIFY_SHELL` 환경변수 > Git Bash >
  PATH의 bash > sh 순으로 찾으며, WSL 런처(`system32\bash.exe`)는
  Windows 경로의 스크립트를 실행하지 못해 제외합니다. 적합한 셸이
  없으면 Git Bash 설치나 `HARNESS_VERIFY_SHELL` 지정을 안내하고
  종료합니다(verify를 건너뛰고 성공 처리하지 않음). Claude Code
  샌드박스도 Windows 네이티브에서는 지원이 제한적이라, 샌드박스를
  전제로 한 권한 정책은 WSL/컨테이너 안에서 확인하세요.
- 경로에 공백이 있으면 수동 실행 명령의 경로를 따옴표로 감싸세요.

### 스킬이 발동하지 않을 때

"하네스 구성해줘"라고 했는데 스킬이 시작되지 않으면 순서대로 확인하세요.

1. 폴더 위치: Claude Code는 `.claude/skills/harness-interview/SKILL.md`
   (전역 `~/.claude/skills/...`), Codex는 `.agents/skills/harness-interview/SKILL.md`
   (전역 `~/.agents/skills/...`)가 실제로 있는지 확인합니다.
   압축 해제 시 폴더가 한 겹 더 중첩(`harness-interview/harness-interview/`)되지 않았는지 보세요.
2. 새 세션: 복사 후 해당 호스트를 다시 시작했는지 확인합니다.
3. 명시 호출: 그래도 안 되면 스킬 이름을 직접 언급하세요.
   예: "harness-interview 스킬로 이 프로젝트 하네스를 인터뷰로 구성해줘"
4. 수동 실행: 아래 수동 실행 명령으로 Phase 0 스캔부터 직접 돌릴 수도 있습니다.

## 사용

Claude Code 또는 Codex에서:

> 이 프로젝트에 맞는 하네스를 인터뷰로 구성해줘

스킬이 Phase 0(`scan_repo.py` 자동 스캔)부터 시작합니다. 코드가 답할 수 있는 것은
묻지 않고, 게이트 차원은 한 질문씩, 독립 차원은 frontier 라운드로 묶어 묻습니다.

루트 아래 프로젝트가 여럿인 멀티 프로젝트면 프로젝트별로 개별로
구성하는 것을 선권고합니다. 스캔이 프로젝트별 언어·빌드/테스트 명령·기존 문서·
진행 경로를 파악하고, 작성된 게 있으면 읽어서 구성하고 아무것도
없으면 의도 파악부터 스펙 정의까지 인터뷰로 진행합니다.
`init_seed.py --multi .`가 프로젝트마다 seed를 만듭니다.
Ambiguity ≤ 0.20이고 권한·검증 차원 clarity ≥ 0.80이 될 때까지 파일을 만들지 않으며,
렌더러가 이를 재계산해 미달 시 생성을 거부합니다. 점수만이 아니라 근거도 봅니다:
`interview.decisions`가 비어 있거나 permission/verification 결정의 근거(rationale)가
없으면 거부되고, 샌드박스를 끄거나 deny_paths/deny_commands 중 하나라도 비우는 구성은
`interview.risk_acceptance`에 구조화 수용 항목({target, accepted: true, reason})이 있어야 합니다.
승인자·승인 시각·인터뷰 진행자는 `interview.approver`/`approved_at`/`interviewer`에 남깁니다.
인터뷰 상태는 `.harness/interview-state.yaml`에 저장돼 중단 후 재개할 수 있습니다. 인터뷰 수준 모드는 seed `interview.mode`가 원본이며 state `mode`와 동기화되고, 재렌더 때도 state의 `mode`가 seed 값으로 유지됩니다. 둘이 어긋나면 seed 기준으로 state를 맞춥니다.

수동 실행도 가능합니다 (프로젝트 루트에서 실행).
설치 위치에 따라 `S`를 잡으세요: Claude 프로젝트 `.claude/skills/harness-interview/scripts`,
Codex 프로젝트 `.agents/skills/harness-interview/scripts`,
전역은 `~/.claude/skills/...` 또는 `~/.agents/skills/...`입니다.

```bash
S=.claude/skills/harness-interview/scripts   # Codex: S=.agents/skills/harness-interview/scripts
python3 $S/scan_repo.py .
python3 $S/init_seed.py .
python3 $S/validate_seed.py harness-seed.yaml
python3 $S/render_harness.py harness-seed.yaml --project-dir . --dry-run --diff
python3 $S/render_harness.py harness-seed.yaml --project-dir .
python3 $S/doctor.py .
python3 $S/hook_selftest.py .   # 보호 훅 차단·허용 자가진단(파일 무변경, --json·--timeout 가능, fixture 오류 시 exit 2)
# 적용하지 않을 .new 제안을 거부 기록으로 남기기 (상대경로 지정)
python3 $S/render_harness.py harness-seed.yaml --project-dir . --reject .claude/settings.json
```

`doctor.py`는 하위 폴더에서 실행해도 상위로 탐색해 프로젝트 루트를 찾습니다. 중첩 git에서는 가장 가까운 git 루트가 기준이라, 하네스 폴더 자체가 git 루트면 바깥 레포가 있어도 Codex 훅 경로 어긋남으로 보지 않고 git 루트가 하네스 폴더보다 위에 있을 때만 FAIL을 냅니다.
manifest(`.harness/manifest.yaml`)가 없으면 FAIL이며, manifest에 기록된 seed 해시와
현재 `harness-seed.yaml`이 다르면 seed 변경 후 재렌더가 필요하다고 보고합니다.
doctor는 seed 게이트를 재검증하고(clarity 재계산·게이트 차원 최소·decisions
근거·구조화 risk_acceptance·승인자/승인일), 보호 훅·`verify.sh`·
`scripts/create_pr.py`·`scripts/nag_on_start.py` 본문을 정책/템플릿
기대값과 의미 대조합니다. manifest 해시를 함께 고쳐도 본문이 다르면 FAIL이고,
manifest 항목을 지워도 기대 파일 목록(seed/policy 도출)과 대조해 FAIL입니다.
의도적으로 고친 파일은 재렌더 후 `.new` 제안을 `--reject`로 거부 기록하면
해소됩니다. **컨텍스트 린트**도 함께 돕니다: 지침 파일(CLAUDE.md/AGENTS.md
300줄, `.claude/rules/*.md`·스킬 SKILL.md 200줄 상한 — 생성물 실측보다
여유 있는 상한이라 생성물이 자기 린트에 걸리지 않습니다)이 상한을 넘거나
내부 마크다운 링크가 깨졌으면 WARN으로 알립니다 (FAIL 아님). 지침은
매뉴얼이 아니라 지도 수준으로 두고 상세는 docs/로 옮기라는 신호입니다. **변조 탐지 한계**: seed+policy+manifest를 함께 일관되게
변조하면 doctor는 탐지할 수 없습니다. 무결성이 중요하면 버전 관리·서명·CI
같은 외부 기준으로 고정하세요 (doctor 출력에도 매번 명시됩니다).
모든 쓰기 경로(생성물·`.new`·백업·`.gitignore`/`.mcp.json` 병합·
policy/manifest·render_specs 산출물·pm_report `--write`/`--html`·
sync_issues issue-map 등)는 실경로(realpath) 기준 프로젝트 안이어야 하며,
밖을 가리키는 symlink면 한국어 오류로 거부합니다. 프로젝트 내부 symlink는
허용합니다.

## 생성되는 것 (seed 결정에 따라)

대상 호스트는 seed `targets`(claude-code/codex/opencode 조합, both=[claude-code, codex])가
정합니다. 아래에서 호스트 표기가 없는 것은 공통 생성물(한 벌만)입니다.

- `CLAUDE.md` (Claude) / `AGENTS.md` (Codex/OpenCode) — 프로젝트 지침. 공통 본문은
  같은 렌더 소스에서 생성돼 동일하고 호스트 절만 다릅니다. 가드레일·프리셋
  규칙·에이전트 역할·PM/PR 정책 요약을 포함합니다
- `.codex/config.toml` (Codex) — autonomy→approval_policy, sandbox→sandbox_mode,
  network→network_access 매핑과 MCP `[mcp_servers]` 변환 (공식 확인된 키만).
  `network: ask`는 Claude Code에서 WebFetch/WebSearch 확인 후 허용(permissions `ask`)으로 표현되지만, Codex는 ask를 표현할 확인된 키가 없어 `network_access=false`로 차단 쪽으로 제한되고 주석으로 안내됩니다. 양쪽이 같은 "확인 후 허용" 동작은 아닙니다.
  기존 파일이 다르면 덮어쓰지 않고 `.new`로 제안합니다
- `.codex/hooks.json` (Codex) — SessionStart 잔소리, PreToolUse 보호 훅
  (Bash|apply_patch), Stop verify. 기존 파일은 deep merge로 사용자 훅을 보존합니다.
  프로젝트 신뢰와 `/hooks` 훅 신뢰 승인이 있어야 동작합니다
- `.agents/skills/` (Codex) — 프로젝트 스킬 (Claude 쪽 `.claude/skills/`와 같은 내용)
- `opencode.json` (OpenCode) — permission 패턴 규칙(deny 경로는 뒤에 두어
  마지막 매칭 우선으로 차단, `.env`는 `*.env`·`*.env.*` 패턴이라
  `.env.local`·하위 `.env`도 deny되고 예시 파일만 허용)과 MCP
  local/remote 변환. 기존 파일이
  다르면 덮어쓰지 않고 `.new`로 제안합니다. 샌드박스 격리는 강제되지 않습니다
- `.opencode/plugins/harness.js` (OpenCode) — 보호 훅 위임, 세션 시작
  잔소리·대시보드 서버 자동 실행, 세션 idle Stop verify. V1/V2 이중
  export이며 실제 로드는 미검증입니다
- `.opencode/skills/`, `.opencode/agents/` (OpenCode) — 프로젝트 스킬과
  전문가 에이전트·reviewer (모델 고정 없음)
- `.claude/settings.json` (Claude) — permissions deny baseline(.env 계열은 `**/.env`·`**/.env.*` 패턴으로 `.env.local`·하위 폴더 `.env`까지 Read/Edit/Write deny), sandbox 명시(filesystem denyRead에 deny_paths와 같은 `**/.env`·`**/.env.*` 패턴 렌더 — 패턴 반영까지 doctor가 검증하고 실제 강제는 플랫폼/세션이 결정. Claude deny는 allow보다 우선해 `.env.example` 같은 예시 파일도 settings 단계에서는 막힙니다. 보호 훅은 예시 파일을 허용하므로 두 단계의 범위가 다릅니다),
  Stop 훅(verify, 120초 timeout, 세션 종료 비차단), PreCompact 핸드오프 훅.
  기존 파일이 있으면 deep merge를 시도해 기존 allow 목록·model 같은 설정을 보존하고(보존 allow·MCP 설정은 해시를 policy에 기록해 doctor가 변경·광역 권한을 경고합니다. 렌더 이후 새로 생긴 allow·MCP는 재렌더로 자동 승인되지 않으며 사용자 승인 후 `--accept-preserved`로 재렌더할 때만 보존 기록에 들어갑니다. settings.local.json도 같은 기준으로 검사합니다),
  양립할 수 없는 충돌이 있을 때만 `.new`로 제안합니다 (아래 "병합 규칙")
- `.claude/rules/` (Claude) — guardrails.md(항상) + 프리셋 규칙 (private-aks, spring, python, vm-onprem, blank-pm;
  `paths:` 스코프로 관련 작업에서만 로드)
- `.claude/agents/`, `.claude/skills/` (Claude) — 인터뷰에서 확정된 것 + 검증 리뷰어(reviewer, 기본 포함).
  Codex는 에이전트 파일 대신 AGENTS.md 에이전트 역할 절에 reviewer/전문가 역할을 기술하고, OpenCode는 `.opencode/agents/`에 만듭니다.
  서브에이전트와 reviewer는 기본 `model: inherit`로 현재 사용자가 쓰는
  모델을 상속합니다. 티어 구분(fast=haiku / standard=sonnet / deep=opus)과
  reviewer 등 검증 역할 상향은 상위 모델 사용 승인 기록
  (`cost.model_upgrade_approval`)이 있을 때만 매핑되고, 승인 없으면
  inherit로 되돌아갑니다. 현재 모델이 낮은 모델이면 reviewer 품질이
  떨어질 수 있음을 인터뷰에서 경고하고 검증 역할만 상향할지 묻습니다.
  description에는 발동 조건을 "Use when ..." 형태로 적습니다
- `.mcp.json` (Claude) — 승인된 allowlist가 있을 때만 (기존 항목 보존). Codex는 config.toml `[mcp_servers]`, OpenCode는 opencode.json `mcp`로 변환합니다
- `verify.sh` — 테스트+lint 단일 진입점 (로컬 훅과 CI 공용, 프리셋 정책 검사 연결).
  실행이 끝나면 결과·시각·커밋을 `.harness/last-verify.json`에 남깁니다
  (best-effort라 기록 실패가 verify 결과를 바꾸지 않고, `.gitignore`에
  등록됩니다). 대시보드 검증 탭이 이 기록으로 신선도를 표시합니다.
  `verification.verify_script: false`면 verify.sh를 만들지 않고 Stop 훅도 배선하지 않습니다.
  lint/test 명령이 비어 있으면 경고가 출력되고 파일에도 WARNING이 남습니다.
  이 상태로는 항상 통과하므로 게이트로 쓸 수 없습니다.
- `.github/workflows/harness-verify.yml`(GitHub) 또는 `.gitlab-ci.yml`(GitLab) —
  `verification.ci_gate: true`일 때만 생성되는 CI 게이트.
  verify.sh를 호출하므로, CI 게이트를 쓰려면 `verify_script: true`를 함께 유지하는 것을 권장합니다.
- `scripts/create_pr.py` — `pr.automation`이 `none`이 아닐 때만 생성되는 PR 자동화
  스크립트 (seed의 pr 설정 내장, 단계 표기). `none`이면 만들지 않습니다.
  단계를 바꿔 재렌더하면 새 설정으로 갱신되고, `none`으로 바꾸면 기존 생성
  스크립트를 자동 삭제하지 않고 경고하며 doctor가 FAIL을 냅니다 (수동 삭제 필요)
- `scripts/pm_report.py` — `pm.mode`가 `none`이 아닐 때만 생성되는 PM 진행현황
  보고 스크립트 (seed의 pm 설정 내장, 모드 표기). `--html`로 단일 파일
  HTML 대시보드를 만듭니다. `pm.mode=full`이면
  `scripts/sync_issues.py`(GitHub/GitLab Issues 연동)도 생성됩니다.
  `pm.nag_on_start`가 `off`가 아니면 `scripts/nag_on_start.py`도
  생성되고 SessionStart 훅으로 배선됩니다. `pm.dashboard_server`가
  `auto`(기본)면 SessionStart 훅(OpenCode는 플러그인 session.created)이 `pm_report.py --ensure-server`로
  로컬 서버를 자동 실행해 주소만 출력합니다 (브라우저 자동 열기 없음,
  중복 실행 없음). 구 대시보드 자동 열기 스크립트는 생성되지 않습니다. 모드를 바꿔 재렌더하면 갱신되고,
  모드를 낮추면 기존 생성 스크립트를 자동 삭제하지 않고 경고하며 doctor가
  FAIL을 냅니다 (수동 삭제 필요)
- `.harness/policy.json` — targets·codex/opencode 매핑·TDD 모드·pr·pm 결정 기록. doctor가 seed·생성물과 대조합니다
- `.harness/managed-settings.json` + `.harness/managed-settings.README.md` —
  `team.managed_settings: true` 또는 `team.sharing: managed`일 때 생성되는 조직 배포용 설정과 배포 안내.
  실제 배포(관리자 권한·조직 정책 적용)는 이 스킬이 하지 않으니 README 안내대로 수동으로 진행하세요.
- `.gitignore` — 하네스 산출물 중 제외가 필요한 항목을 기존 내용에 병합합니다
  (기존 줄 보존, 중복 추가 없음). 비밀 파일 `.env*`도 제외하되
  `!.env.example`·`!.env.sample`·`!.env.template` 예시만 예외로 되살리고,
  대시보드 서버 상태·로그(`.harness/dashboard-server.json`·
  `.harness/dashboard-server.log`)도 커밋 대상에서 제외합니다.
- `traceability.yaml` — RFP/SRS→설계→코드→테스트 원장 (추적 켜진 경우). 빈 원장만 생성되며 행은 사람이 채웁니다 (자동 등록 없음)
- `docs/adr/` — 결정 기록 시작점
- `.claude/hooks/` — 공통 훅 스크립트 위치 (codex/opencode만인 프로젝트에도 여기 생깁니다).
  protect_paths(금지 경로 강제, fail-closed, Claude file_path + Codex apply_patch/Bash + OpenCode 플러그인 변환 입력 검사),
  stop_verify, precompact_handoff(Claude 전용)
- `.harness/` — interview-state.yaml(인터뷰 재개), manifest.yaml(생성 파일 해시·드리프트 검사.
  무덮어쓰기 규칙의 유일한 예외로 렌더마다 직접 갱신됩니다)
- MSA인 경우 서비스별 override (Claude: `CLAUDE.md` + `.claude/settings.json`, Codex/OpenCode: `AGENTS.md`)
- AKS/VM 프리셋인 경우 `scripts/check_k8s_policy.py`와 import하는
  `scripts/_pyversion.py` 복사본 (verify.sh 연결)
- `reports/.gitkeep` — Stop 훅 로그 폴더
- `.mcp.json`은 additive 병합이라 manifest 드리프트 검사에서 제외됩니다

기존 파일은 덮어쓰지 않고 `.new`로 제안하며, `--diff`로 unified diff를 보여주고
적용 시 원본을 `.harness-backup/<시각>/`에 백업합니다. 백업은 최근 5개까지만 유지되고
오래된 백업은 정리되므로, 오래 보관할 원본은 별도로 복사해 두세요.
seed의 경로가 프로젝트 밖을 가리키면(경로 탈출) 렌더를 거부하고, 파일명이 되는
이름(에이전트·스킬·서비스 등)은 `^[a-z0-9][a-z0-9-]*$` 형식을 따라야 합니다.

### 병합 규칙

파일 종류마다 기존 파일 처리 방식이 다릅니다.

| 대상 | 방식 |
|---|---|
| `.claude/settings.json` | deep merge. 기존 allow 목록·model 등 seed와 충돌하지 않는 설정은 보존하고, deny·sandbox·훅 배선을 병합합니다. 같은 키에 양립할 수 없는 값이 있어 병합이 불가능하면 원본을 유지하고 전체를 `.new`로 제안합니다 |
| `.codex/hooks.json` | deep merge. 사용자 훅을 보존하고 하네스 훅 배선만 교체합니다. 파싱 실패/구조 충돌 시 원본을 유지하고 `.new`로 제안합니다 |
| `.codex/config.toml` | 병합하지 않습니다. 내용이 다르면 원본을 유지하고 `.new`로 제안합니다 |
| `.mcp.json` | additive 병합. 기존 서버 항목을 보존하고 새 항목만 추가합니다 |
| `.gitignore` | 줄 단위 병합. 기존 줄을 보존하고 필요한 항목만 중복 없이 추가합니다 |
| 그 외 파일 (CLAUDE.md, 규칙, 에이전트 등) | 내용이 다르면 `.new` 제안. 원본은 건드리지 않습니다 |
| `.harness/manifest.yaml` | 유일한 예외. 해시 기록이 목적이라 렌더마다 직접 갱신됩니다 |
| `.harness/rejected.yaml` | 거부한 제안의 기록. 재렌더해도 유지됩니다 (아래 거부 절차) |
| `scripts/create_pr.py` | 생성 스크립트. 단계·설정을 바꿔 재렌더하면 새 seed 설정으로 갱신됩니다. 직접 편집하지 말고 seed의 `pr` 섹션을 바꾸세요 | `automation: none`으로 바꾸면 자동 삭제 없이 경고 + doctor FAIL (수동 삭제) |
| `scripts/pm_report.py`, `scripts/sync_issues.py`, `scripts/nag_on_start.py` | 생성 스크립트. 모드·설정을 바꿔 재렌더하면 새 seed 설정으로 갱신됩니다. 직접 편집하지 말고 seed의 `pm` 섹션을 바꾸세요 | 모드를 낮추면 자동 삭제 없이 경고 + doctor FAIL (수동 삭제) |
| `.harness/policy.json` | targets·codex 매핑·TDD·pr·pm 결정 기록 (doctor 대조용). 렌더마다 갱신됩니다 | — |

### .new 제안이 생겼을 때 (doctor FAIL 해소)

doctor가 "미적용 .new 제안 있음"으로 FAIL을 내면 이렇게 해소합니다.

1. 각 `.new` 파일을 원본과 비교합니다: `diff -u 원본 원본.new`
   (렌더 시 `--diff`를 붙이면 unified diff가 바로 출력됩니다.)
2. 적용할 제안은 원본을 `.new` 내용으로 교체합니다.
   원본 백업은 `.harness-backup/<시각>/`에 이미 있습니다 (최근 5개 유지).
3. 적용하지 않을 제안은 그냥 지우지 말고 거부 절차로 기록합니다 (아래).
   기록 없이 지우면 다음 렌더에서 같은 제안이 다시 생깁니다.
4. `render_harness.py`를 다시 실행해 manifest를 갱신하고, `doctor.py`로 재확인합니다.

### .new 제안 거부 절차

제안을 받아들이지 않기로 했다면 거부로 기록해 같은 제안이 반복되지 않게 합니다.

```bash
python3 $S/render_harness.py harness-seed.yaml --project-dir . --reject .claude/settings.json
```

- `--reject <상대경로>`는 해당 파일의 `.new` 제안을 거부로 기록합니다.
  경로는 프로젝트 루트 기준 상대경로이며, 프로젝트 밖을 가리키는 경로는 거부됩니다.
- 기록은 `.harness/rejected.yaml`에 경로와 제안 내용의 해시로 남습니다.
- 이후 재렌더에서 **같은 내용의 제안은 다시 만들지 않습니다.**
  seed가 바뀌어 제안 내용이 달라지면 해시가 달라지므로 다시 제안됩니다.
  즉 거부는 "이 파일은 영원히 건드리지 마라"가 아니라 "이 제안 내용은 받지 않겠다"입니다.
- 거부를 되돌리고 싶으면 `.harness/rejected.yaml`에서 해당 항목을 지우고 재렌더하세요.

`.harness/interview-state.yaml.new`도 같은 절차입니다. 인터뷰 상태의 원본은
seed이므로, seed와 어긋나면 seed 기준으로 교체한 뒤 재렌더하세요.
doctor FAIL에는 항목별 조치 안내가 함께 출력됩니다.

## 보안과 신뢰 경계 (구 1.5.0)

이 패키지가 읽는 파일(seed/spec-seed/tasks/traceability/거부 기록 등)과
생성물이 읽는 원장은 **신뢰할 수 없는 입력**으로 취급합니다. 레포에 커밋된
파일을 그대로 읽는 경우가 많기 때문입니다. 신뢰 경계는 다음과 같습니다.

- **YAML 입력 상한**: 모든 YAML 로딩 경로(validate/render/doctor/
  render_specs/req_check/ralph_loop, 생성되는 pm_report/sync_issues의 내장
  로더, create_pr의 원장 리더와 k8s 정책 체커의 파일 크기 검사)에 같은
  상한을 적용합니다 — 파일/텍스트 크기 1MiB(1,048,576바이트), 중첩 깊이
  64, 항목 수(앵커/별칭 확장 후) 100,000개, 문자열 100,000자. billion
  laughs류 앵커/별칭 폭주와 자기 참조(재귀) 앵커는 확장 규모를 실제로
  펼치지 않고 세어 한국어 오류로 거부합니다. PyYAML이 없어 내장 최소
  파서(`_yaml_lite`)로 읽을 때도 같은 상한이 적용됩니다. 생성 스크립트
  (pm_report/sync_issues)는 단독 실행 파일이라 같은 검사를 내장 복사본으로
  가지며, PyYAML이 없는 환경에서는 앵커/별칭/병합 키를 확장 규모를 셀 수
  없어 명시 거부합니다 (앵커를 풀어 쓰거나 PyYAML을 설치하세요).
  상한을 넘는 정상 파일은 나눠서 쓰세요. 상한은 자원 고갈 방지용이며
  내용의 안전성을 보증하지 않습니다.
- **승인 외부 증거 (`approval_evidence`)**: seed 안의 approver/approved_at
  기록만으로는 승인 증거가 부족합니다. 외부 시스템에 남는 증거 참조를
  `interview.approval_evidence: {type: git-commit|pr|codeowners, ref: "..."}`로
  연결하세요 (spec-seed는 `approval.evidence`). `pr.automation: auto-merge`,
  `pm.mode: full`, 또는 고위험(`project.risk: high|regulated|sensitive-data`)
  이면 없으면 validate/render가 **거부**하고(구버전
  seed도 같은 정책, `--force` 우회 불가), 그 외에는 없으면 WARN(doctor
  WARN)입니다. full 스펙 렌더는 spec `approval.evidence` 또는 harness-seed
  `interview.approval_evidence` 중 한 곳에 유효한 증거가 있으면 됩니다.
  검사는 참조 형식에 더해 오프라인으로 가능한 실존 확인(git 커밋·CODEOWNERS
  파일)을 합니다. PR 실존과 승인자가 실제로 승인했는지는 사람이
  git/PR/CODEOWNERS에서 대조해야 합니다.
- **대시보드 자동 열기 제거 (v0.9.7)**: 세션 시작 자동 최신화/브라우저 열기와
  자동 열기 동의 게이트(`dashboard_on_start_consent`)는 없습니다.
  구버전 seed/policy에 `pm.dashboard_on_start`·
  `dashboard_on_start_consent`가 남아 있으면 값과 무관하게 무시하고
  WARN으로 정리를 안내합니다. 기존 프로젝트의
  `scripts/dashboard_on_start.py` 생성본과 SessionStart 배선 잔존은
  재렌더가 감지해 경고하고(하네스 배선은 병합으로 제거, 스크립트는
  자동 삭제하지 않음) doctor가 FAIL로 표시하므로, 스크립트를 직접
  지우고 재렌더하세요.
- **MCP 공급망 (`mcp.registry`)**: npx MCP 서버는 실행 시점에 패키지를
  자동 설치하므로, 버전 핀만으로는 공급망 무결성이 보장되지 않습니다
  (무결성 미검증). 사내 미러가 있으면 `mcp.registry`에 https URL을 적으세요.
  자격증명(user:pass@)·쿼리·프래그먼트가 있는 URL과 http URL은 거부합니다
  (seed/policy에 비밀이 기록되는 것을 막기 위해서입니다). 지정하면 Claude
  `.mcp.json`과 Codex `.codex/config.toml` 양쪽 npx 설정 args 앞에
  `--registry=<url>`이 반영되고 `.harness/policy.json`에 기록되며, doctor가
  설정에서 registry가 빠졌는지 대조합니다. 서버별 `--registry` 명시가
  이미 있으면 그쪽을 존중합니다. registry가 없으면 렌더와 doctor가 npx
  자동 설치·무결성 미검증을 경고합니다. 미러 자체의 무결성(미러가 검증된
  패키지만 제공하는지)은 조직이 보장해야 합니다.
- **보호 훅 한계**: 생성되는 보호 훅(`protect_paths.py`)은 명령 위치 기준으로
  따옴표/이스케이프 분할, 서브셸·그룹·함수·케이스, 환경변수 경유
  (`X=curl; $X`, `${X}rl`, `curl${IFS}...`), 래퍼(sudo/env/command/exec/
  eval/timeout/nice/xargs/find -exec/busybox/setsid/컨테이너 exec 등),
  `bash -c` 안쪽, 셸 here-doc/here-string 본문, 프로세스 치환으로 셸에
  먹이는 echo 리터럴, 인코딩 파이프(`base64 -d | sh`)까지 따라가며
  검사합니다. echo/printf 인자, git commit/tag 메시지, which/command -v
  조회, mycurl 같은 부분 문자열, cat here-doc 본문(문서 데이터)은 오탐이라
  통과합니다. git plumbing인 `diff-tree`/`diff-index`/`diff-files`의
  패치 출력과 `cat-file`의 보호 파일 내용 출력(`--batch` 포함)도
  차단하고, `--stat`/`--name-only`/경로 축소나 `cat-file -t`·일반 파일
  조회 같은 안전 형태는 허용합니다. 다만 **훅 한계**가 있습니다: 인터프리터 경유 실행
  (python3 -c, perl -e, node -e 등), 스크립트 파일 내용(bash script.sh,
  source script.sh), 값을 알 수 없는 변수/명령 치환 결과를 명령 위치에
  쓰는 경우는 정적 검사로 잡을 수 없습니다. 결정적 차단은 settings.json
  deny와 샌드박스가 담당하고, 훅은 이중 방어입니다.
- **doctor 한계**: doctor는 seed/policy/manifest와 생성물의 일관성을
  검사합니다. seed+policy+manifest를 함께 일관되게 변조하면 탐지할 수
  없고, `approval_evidence`는 참조 형식에 더해 오프라인으로 가능한 실존 확인(git 커밋·CODEOWNERS 파일)까지 검사합니다. PR 실존과 승인자가 실제로 승인했는지는 사람이 대조해야 합니다. 무결성이 중요하면 seed/policy를 버전 관리·
  서명·CI 같은 외부 기준으로 고정하세요.

## PR 자동화 (선택)

인터뷰에서 새 차원을 만들지 않고 autonomy/team frontier 라운드에서 함께 묻습니다.
선권고는 `draft`이며, 먼저 연계 플랫폼(`platform.provider: github|gitlab|none`)을 고르게 하고 단계 차이와 3단계(auto-merge)의 위험, 전제(사용자 CLI 로그인, 토큰 미저장)를 질문 시점에 고지합니다. GitHub는 PR·Actions(`.github/workflows/harness-verify.yml`), GitLab은 MR·`.gitlab-ci.yml`입니다. 결정은 seed의 `platform`·`pr` 섹션에 기록됩니다.

```yaml
platform:
  provider: github  # github | gitlab | none (없으면 github)
pr:
  automation: draft        # none | draft | ready | auto-merge (기본 none)
  base_branch: main        # 기본 main
  branch_prefix: feature/  # 기본 feature/
  labels: []               # 2·3단계에서 PR에 붙일 라벨
  reviewers: []            # 2·3단계 리뷰어 (비우면 CODEOWNERS에 맡김)
  merge_method: squash     # squash | merge | rebase (기본 squash, 3단계에서 사용)
```

`pr` 섹션이 없거나 `automation: none`이면 기존 동작 그대로이며
`scripts/create_pr.py`를 만들지 않습니다.

| 단계 | `automation` | 자동으로 하는 것 | 사람이 하는 것 / 하지 않는 것 |
|---|---|---|---|
| 0 | `none` (기본) | 없음 (기존 동작, `create_pr.py` 미생성) | push·PR·리뷰 요청·머지 전부 |
| 1 | `draft` | push + Draft PR 생성 | Ready 전환·리뷰 요청·머지는 사람. 리뷰어 지정·체크 대기·머지는 절대 하지 않음 |
| 2 | `ready` | push + 일반 PR 생성 + 리뷰어(CODEOWNERS 또는 seed `reviewers`)·라벨 지정 + CI 체크 대기(`gh pr checks --watch`) 후 결과 보고 | 머지는 사람 |
| 3 | `auto-merge` | 2단계 전부 + 체크 통과 시 `gh pr merge --auto`로 자동 머지 (`merge_method` 적용) | — (머지까지 자동이라 아래 게이트 필수) |

3단계 게이트: `pr.automation: auto-merge`는 seed의 `interview.risk_acceptance`에
`{target: auto-merge, accepted: true, reason}` 구조화 항목과 `interview.approver`(승인자),
그리고 승인 외부 증거 `interview.approval_evidence`(git-commit/pr/codeowners 참조)가
모두 있어야 합니다 (구 1.5.0).
하나라도 없으면 validate/render가 거부하며, `--force`로도 우회할 수 없습니다.
구버전 seed도 같은 정책입니다.

생성된 `scripts/create_pr.py`의 동작:

- `--dry-run`이면 실행하지 않고 실행될 명령만 출력합니다. 실제 실행 전에 먼저 확인하세요.

  ```bash
  python3 scripts/create_pr.py --dry-run   # 실행될 명령만 출력
  python3 scripts/create_pr.py             # 실제 push + PR 생성 (단계대로)
  ```
- 실제 실행 시 `gh` 인증을 확인하고, base 브랜치(`base_branch`)에서는 실행을 거부하며,
  작업 트리가 더러우면 거부합니다 (`--allow-dirty`로 명시 허용한 경우만 진행).
- push 후 PR을 생성합니다. 제목·본문은 `tasks.yaml`/traceability 원장을 우선 쓰고,
  없으면 커밋 메시지를 씁니다. 본문에는 verify 결과 자리가 있으며
  `--verify-result`로 결과를 채워 넣을 수 있습니다.
- 라벨/리뷰어 지정과 체크 대기(`gh pr checks --watch`)는 2·3단계만 합니다.
  체크가 실패하면 비정상 종료(non-zero)로 끝납니다.
- `--record-links [SRS-001[,SRS-002]]`를 주면 생성 뒤(2단계 이상은 CI
  체크 통과 뒤) `spec-seed.yaml` 대상 SRS에 `links.pr`와 `links.ci`를
  기록해 done 증거 경로를 닫습니다. 대상을 생략하면 `status: done`인
  SRS 전체입니다. CI 링크는 `--ci-url`이 없으면 2단계 이상에서 PR
  checks/MR pipelines 주소로 유도하고, 1단계(draft)는 CI를 기다리지
  않으므로 `--ci-url`이 없으면 pr만 기록합니다(ci가 있어야 done
  증거로 인정됩니다). 기록은 주석·다른 필드를 보존하는 줄 단위
  편집입니다. 지원 형태는 블록형 SRS의 flow/block mapping
  `links` 또는 `pr_url`/`ci_url` 별칭입니다. 시퀀스형
  `links`(키와 같은 열의 대시 포함)·스칼라 `links`(다음 줄
  포함)·다음 줄 flow mapping·flow형 SRS·닫는 중괄호를 확신할
  수 없는 flow `links`는 파일을
  건드리지 않고 실패를 알립니다. 기록된 `spec-seed.yaml`
  변경은 사람이 커밋합니다. 이미 만든 PR/MR(CI 실패 후
  재시도·웹 UI 생성)은 `--record-links --pr-url <URL>`로
  명령 실행 없이 기록만 합니다(CI 통과를 검증하지 않으므로
  체크 결과를 확인한 뒤 실행하세요). 이 기록 전용 경로는
  자동화가 `none`이어도 동작합니다.
- 자동 머지는 3단계만 합니다. 1단계(draft)는 리뷰어 지정·체크 대기·머지를 절대 하지 않습니다.
- 3단계(auto-merge)는 실행 전에 베이스 브랜치 보호·필수 승인 리뷰·필수 체크를
  확인해 미충족·확인 불가면 push 전에 중단합니다. `--base`로 seed 결정과 다른
  베이스를 지정할 수 없습니다.

전제와 주의:

- `gh` 인증과 레포 push 권한이 필요합니다. auto-merge는 레포 브랜치 보호 설정에서
  auto-merge 허용이 필요할 수 있습니다.
- 실제 gh/PR 실환경은 아직 검증되지 않았고 dry-run·목(mock) 검증만 했습니다.
  처음에는 `draft` 단계와 `--dry-run`으로 확인하면서 쓰세요.
- 단계를 바꿔 재렌더하면 `scripts/create_pr.py`가 새 설정으로 갱신되고
  `.harness/policy.json`의 pr 결정도 갱신돼 doctor가 대조합니다.
  `none`으로 바꾸면 기존 생성 스크립트는 자동 삭제되지 않고 경고와 함께
  doctor FAIL이 나므로, 파일을 수동으로 지운 뒤 재렌더하세요.

## 요구사항 PM (선택)

인터뷰에서 새 차원을 만들지 않고 autonomy/team frontier 라운드에서 함께 묻습니다.
선권고는 `basic`이며, 모드 차이와 한계(파일 기반 보고, 생성 시점 기준·
실시간 아님, 브라우저 자동 열기 없음)를 질문 시점에 고지합니다.
basic/full이면 세션 시작 잔소리(`nag_on_start`, 선권고 `summary`)와
대시보드 로컬 서버 자동 실행(`dashboard_server`, 선권고 `auto`)도
함께 묻습니다. 결정은 seed의
`pm` 섹션에 기록됩니다.

```yaml
pm:
  mode: basic              # none | basic | full (기본 none, 선권고 basic)
  report_path: docs/pm-report.md   # pm_report --write 저장 위치
  overdue_warn_days: 3     # 기한 임박으로 표시할 일수
  dashboard_server: auto  # auto(기본)|off — 세션 시작 시 로컬 서버 자동 실행+주소 출력(브라우저는 열지 않음, 중복 실행 없음)
  nag_on_start: summary  # off|summary(선권고)|detail — 세션 시작 잔소리. 구버전 seed 기본 summary
```

`pm` 섹션이 없거나 `mode: none`이면 기존 동작 그대로이며 PM 스크립트를
만들지 않습니다. PM 모드 결정 순서: spec-seed `pm.mode` > harness-seed
`pm.mode`(render_specs의 `--harness-seed` 또는 프로젝트의 harness-seed.yaml)
> `none`. `report_path`/`overdue_warn_days`는 spec-seed 값이 있으면 우선합니다.

| 모드 | 자동으로 하는 것 | 사람이 하는 것 / 하지 않는 것 |
|---|---|---|
| `none` (기본) | 없음 (기존 동작, PM 스크립트 미생성) | 담당·기한 추적 전부 |
| `basic` (선권고) | `scripts/pm_report.py` 생성. 요구사항에 담당·기한·마일스톤·상태 기록, 진행현황 보고 + HTML 대시보드 | 원장 갱신은 사람/에이전트가 파일로 |
| `full` | basic 전부 + 승인 게이트(승인 기록 없으면 render_specs 거부) + `scripts/sync_issues.py` 생성 | 이슈 실제 생성은 `--execute` 명시 시에만 |

요구사항 필드 (spec-seed `requirements`, 전부 선택 — 없으면 기존 동작):

```yaml
requirements:
  - id: SRS-001
    title: "주문 생성 API"
    priority: must
    owner: team-a          # 담당
    due: "2027-01-15"      # 기한 YYYY-MM-DD
    milestone: M1
    estimate: 5            # 선택 (숫자 또는 "3d" 같은 문자열)
    status: in-progress    # todo|in-progress|in-review|done|blocked
    acceptance:                    # v0.10.0 구조화 AC (구형 문자열도 정규화 호환)
      - id: AC-001
        format: scenario           # scenario | checklist
        scenario_type: normal      # normal|exception|permission|boundary|state|alternative
        given: "재고가 있는 상품"
        when: "주문 생성을 요청한다"
        then: "201과 주문 ID를 반환한다"
        verifies: [MET-002]        # 정책 POL-/지표 MET-/예외 EXC- ID
        verification: [TEST-001]   # tests에 {id, path}로 선언한 테스트 ID
    bdd: {decision: recommended, rationale: "멱등 규칙이 있어 핵심 흐름만 시나리오로 고정"}  # 신호 있는 SRS만
    tests: [{id: TEST-001, path: "tests/test_order_create.py"}]
    policy_rules: [{id: POL-001, text: "중복 요청은 멱등 키로 1건만 생성"}]
    exceptions: [{id: EXC-001, text: "재고 부족 시 409"}]
```

- 날짜 형식·상태 열거·타입 오류는 render_specs가 거부합니다.
  구버전 상태값 `pending`은 읽을 때 `todo`로 매핑됩니다.
- 정책: basic/full에서 must 우선순위 SRS의 owner/due/milestone 누락은
  **경고만 하고 렌더는 진행**합니다. 누락은 pm_report의 미정 목록에 계속
  표시되니 거기서 채우면 됩니다.
- `render_specs --tasks`는 위 필드를 tasks.yaml 작업 원장에 함께 기록하고,
  랄프 루프는 todo 항목만 집으며 PM 필드를 보존합니다
  (in-progress/in-review는 건드리지 않습니다).

진행현황 보고 (`scripts/pm_report.py`):

```bash
python3 scripts/pm_report.py                    # 마크다운 보고 (stdout)
python3 scripts/pm_report.py --json             # JSON 보고
python3 scripts/pm_report.py --today 2027-01-20 # 기준일 지정 (테스트·재현)
python3 scripts/pm_report.py --write            # pm.report_path에 저장
python3 scripts/pm_report.py --changes          # 스냅샷 대비 요구사항 변경 이력
python3 scripts/pm_report.py --html             # HTML 대시보드 → docs/pm-dashboard.html
python3 scripts/pm_report.py --html --write     # 대시보드와 마크다운 보고 동시 저장
python3 scripts/pm_report.py --serve            # 같은 대시보드를 로컬 서버로 수동 실행 (127.0.0.1:8765, 종료 Ctrl+C)
python3 scripts/pm_report.py --serve --port 9000 # 포트 지정 (0이면 빈 포트 자동)
python3 scripts/pm_report.py --server-status    # 자동 실행된 서버 상태·주소·pid
python3 scripts/pm_report.py --stop-server      # 이 프로젝트 서버만 종료
```

HTML 대시보드 (`--html [경로]`, basic/full):

- 단일 파일 자급자족입니다. 외부 CDN/폰트/이미지/스크립트 참조 없이
  인라인 CSS/JS만 써서 파일만 열면 동작합니다. React/Tailwind 같은
  스택을 CDN으로 끌어오지 않고, 절제된 실무형 대시보드 시각 언어
  (무채색 위주 + 강조색 1개, tabular-nums, 요약 숫자 4개)를 인라인으로
  구현합니다.
- 개요 탭에 현재 진행 단계·요구사항 구현 진척율·에이전트 상태 요약을
  한눈에 보여줍니다. 단계는 `.harness/interview-state.yaml`의 `stage`
  기록만 읽고 없거나 알 수 없는 값이면 원장 상태로 추정하지 않고
  "기록 없음"으로 표시합니다. 에이전트 상태는 실행 이벤트 원장 요약
  (작업 중/대기/완료/차단, 맡은 요구사항, 마지막 이벤트 시각)이며
  이벤트가 없으면 "기록 없음"입니다. `--serve`에서는 상단 에이전트
  목록도 에이전트 탭과 함께 polling으로 갱신됩니다.
- 한 화면에 다 넣지 않고 탭으로 나눕니다 (기본 개요, 키보드 화살표 이동
  가능). 탭은 개요/요구사항/데이터베이스/검증/변경이력/에이전트입니다.
  개요·요구사항은 상시 표시하고, 데이터베이스·변경이력·에이전트는
  해당 기록이 있을 때만 표시하며 기록이 없으면 숨깁니다(기록이 생기면 다시 표시).
  검증 탭은 관계 그래프 때문에 요구사항이 있으면 검증 기록이 없어도 표시합니다.
  개요는 현재 진행 단계·진척율·에이전트 상태 요약, 오늘 할 일
  (기한 초과·차단·임박), 상태별 건수·마일스톤·차단 현황·담당자별
  진척율(완료율 중복 표시 없음), 요구사항 탭은 전체 목록·담당자 필터·
  RFP/SRS 문서/PR 링크와 상세, 데이터베이스 탭은 ERD와
  테이블 상세(DB 기록 없으면 숨김), 검증 탭은
  마지막 verify 실행 시점·결과·커밋(기록 없으면 "기록 없음", 7일 넘으면
  오래됨 경고)과 verify·게이트·리워드 해킹 검사 기록(없으면 기록 없음),
  SRS별 수용 기준·테스트·verify 연결·완료 증거(증거 레코드 기준 표시는
  후단계라 지금은 PR·verify 문자열 기준이며 req_check 판정과 다를 수
  있음)·TDD 증거 유무, 변경이력 탭은 스냅샷
  대비 원장·스펙 최근 변경 요약을, 에이전트 탭은 에이전트별 상태
  (맡은 요구사항·마지막 이벤트)와 실행 이벤트 원장의 오피스/카드/
  타임라인을 보여줍니다. 검증 탭에는 관계 그래프(RFP/SRS·마일스톤·담당자
  노드와 소속·담당·파생 연결)도 인라인 SVG로 함께 들어갑니다 (결정적 열 배치, 노드 드래그·확대/축소·
  검색·타입 필터·호버 연결 강조·선택 상세, 연결 없는 RFP/SRS는
  추적 끊김으로 구분, 노드 400개 상한 경고). derived_from은 실제
  RFP/SRS ID와 일치할 때만 요구사항 간 연결로 그립니다.
- 모든 탭(개요·요구사항·데이터베이스·검증·변경이력·에이전트)에서 RFP/SRS 행/노드를 선택하면 같은 상세 패널이 열려 제목·종류(기획/개발)·상태·담당·기한·마일스톤·수용 기준·연결된 기획/SRS·문서/PR 링크·차단 사유 등 원장에 있는 필드만 보여줍니다 (없는 필드는 표시하지 않음). 키보드(Enter/Space)로 열고 닫기 버튼·Esc로 닫습니다.
- 선택 필드(없으면 표시하지 않음, 기존 파일 호환): RFP/SRS의
  `links: {doc, pr}`(또는 `doc_url`/`pr_url`; `links.ci`/`ci_url`은
  대시보드 표시가 아니라 req_check 완료 증거 전용), `blocked_since`(차단
  시작일), `blocked_reason`(차단 사유), `tests`/`verify`(연결 기록),
  `tdd_evidence`(TDD 증거 기록).
  링크는 http(s)와 상대 경로만 허용하고 위험한 스킴은 버립니다.
  TDD 모드는 harness-seed `verification.tdd`를 읽습니다.
- 라이트/다크 모드(prefers-color-scheme)를 따르고 모바일 폭에서는 표가
  가로 스크롤됩니다. 빈 상태와 긴 제목 말줄임을 포함합니다.
- **정적 파일은 생성 시점 스냅샷이며 실시간이 아닙니다.** 원장을 고친 뒤 다시 생성하거나, 아래 `--serve` 서버 접속으로 보세요.
- 출력 경로는 실경로(realpath) 기준 프로젝트 안이어야 하며, 밖을 가리키는
  symlink면 거부합니다 (`--write`/`--output`/`--html` 공통, 절대경로도 동일).

대시보드 자동 열기 없음 (v0.9.7): 세션 시작 시 대시보드를 자동으로
최신화하거나 브라우저로 열지 않습니다. 정적 파일은 필요할 때
`pm_report.py --html`로 생성해 열고, 로컬 서버는
`pm.dashboard_server: auto`(기본)면 세션 시작 훅이 자동 실행해 주소를
출력합니다 (off면 `--serve`로 수동 실행). 구버전 프로젝트에 `scripts/dashboard_on_start.py`나
SessionStart 배선이 남아 있으면 재렌더/doctor가 잔존으로 감지해
안내합니다 (스크립트는 자동 삭제하지 않으니 직접 지우고 재렌더).

에이전트 탭과 로컬 서버 (basic/full):

- 별도 대시보드가 아닙니다. 실행되는 건 서버 프로세스 하나뿐이고,
  같은 대시보드(탭 개요·요구사항·데이터베이스·검증·변경이력·에이전트)를 주소로 접속해 봅니다.
- 정적 파일 vs 서버 접속: `--html`은 생성 시점 스냅샷이라 실시간이
  아닙니다. 서버는 같은 대시보드를 `127.0.0.1`에만 바인딩하고
  주소(기본 `http://127.0.0.1:8765/`)만 출력하며 브라우저를 자동으로
  열지 않습니다. 요청 Host가 `127.0.0.1`·`localhost`·`::1` 중 하나가
  아니면 403으로 거부해 DNS 리바인딩을 막습니다. 요청이 30분 없으면 자동 종료됩니다(다시 띄우려면 `--serve`). `pm.dashboard_server: auto`(기본)면 SessionStart 훅이
  `--ensure-server`로 자동 실행합니다. 신원(`/api/health` 프로젝트
  식별자·pid·포트와 `.harness/dashboard-server.json`)이 확인된 서버가
  이미 떠 있으면 중복 실행하지 않고, 다른 프로젝트/프로그램이 기본
  포트를 쓰면 실제 bind 시도로 다음 포트를 찾습니다. `off`면 자동
  실행하지 않으며 수동 `--serve [--port N]`(0이면 빈 포트 자동)만
  씁니다. 상태는 `--server-status`, 종료는 `--stop-server`(신원이
  확인된 이 프로젝트 서버만) 또는 수동 서버 터미널에서 Ctrl+C입니다.
  에이전트 탭과 개요의 에이전트 상태 요약은
  `/api/execution-events`를 2초마다 polling해 갱신되고, 다른 탭은
  새로고침할 때 최신 파일 상태로 다시 렌더링됩니다.
- 실행 이벤트 원장 `reports/execution-events.jsonl`: 랄프 루프가
  작업 시작·시도 종료·verify·reviewer·교차 리뷰·blocked·게이트
  실패·PR 단계를 짧은 상태 이벤트로 기록합니다 (시각·run_id·
  에이전트 역할/라벨·task_id·연결 SRS·이벤트·상태·짧은 메시지).
  프롬프트 본문·비밀·파일 내용은 기록하지 않습니다. `reports/`
  관례대로 gitignore·커밋 제외 대상이며, 2MiB를 넘으면 최근
  2,000줄만 남기고, 대시보드는 최근 500건까지 표시합니다.
  프로젝트 밖을 가리키는 symlink면 랄프는 실행을 거부하고
  대시보드·서버는 그 파일을 읽지 않습니다.
- 에이전트 탭은 에이전트별 상태 표와 오피스 뷰(귀여운 캐릭터
  애니메이션 GIF 내장 data URI, 외부 자산 없음), 에이전트 카드·타임라인을 함께
  보여줍니다. 캐릭터를 누르면(키보드 Enter/Space 포함) 상세 팝업이
  열려 담당 요구사항·작업·상태·마지막 이벤트·메시지·시도 횟수·경과와
  최근 활동을 보여주고, 닫기 버튼·Esc·바깥 클릭으로 닫으면 눌렀던
  캐릭터로 포커스가 돌아갑니다. 아래 상세 패널에도 같은 내용이 남습니다.
  캐릭터는 CSS/SVG로 그리지 않고 생성한 귀여운 마스코트의 상태별
  애니메이션 GIF 4종을 내장해 쓰며(눈 뜨는 정도를 상태마다 차등해
  작업 중은 눈을 크게 뜨고 땀 흘리며 깜빡이고, 대기는 처진 눈꺼풀로
  졸며 눈이 감기고 Zzz가 떠오르고, 완료는 전 프레임 웃는 눈으로
  반짝이고, 차단·오류는 굵은 X자 눈으로 떨며 ! 표시), 역할(구현·리뷰·교차
  리뷰·verify·서브에이전트·게이트·PR·루프)마다 색조·명찰이 다르고
  상태 말풍선도 함께 바뀝니다. 캐릭터 이미지는 에이전트 탭에만 있고
  개요 탭 에이전트 상태 요약에는 넣지 않습니다. CSS 움직임(둥실·
  꾸벅·떨림)은 `prefers-reduced-motion`에서 꺼지지만 GIF 자체
  애니메이션은 계속 재생됩니다.
- 랄프 에이전트는 별도 CLI 세션입니다. 일반 세션 서브에이전트 표시용
  이벤트 훅은 기본 생성하지 않습니다(다이어트). 필요하면 패키지의
  `execution_event_template.py`로 `.claude/hooks/execution_event.py`를
  수동 생성해 Claude Code `SubagentStart`/`SubagentStop`에 직접
  배선하는 선택 연동만 남습니다 (실제 세션 표시 미검증). 훅은
  agent_type과 시작/종료만 기록하고 응답 본문·트랜스크립트 경로·원본
  세션 ID는 기록하지 않습니다.
- pm.mode=none이면 `pm_report.py` 자체가 생성되지 않아 에이전트 탭과
  서버도 없습니다. 이벤트 기록(랄프)은 PM 모드와 무관하게 남습니다.

세션 시작 잔소리 (`pm.nag_on_start`, basic/full):

| 값 | 동작 |
|---|---|
| `summary` (선권고, 구버전 seed 기본) | 기한 초과·장기 차단(3일 이상)·담당 미정·기한 임박의 건수와 가장 오래된 항목, 다음 행동 한 줄을 텍스트로 출력 |
| `detail` | 항목 목록까지 출력 |
| `off` | 훅을 배선하지 않습니다 |

- 대시보드는 화면, 잔소리는 텍스트 요약으로 역할을 나눕니다. 데이터는
  기존 tasks.yaml/spec-seed.yaml 원장을 재사용하고 새 데이터 파일을
  만들지 않습니다.
- 해당 항목이 없거나 원장이 없으면 아무것도 출력하지 않습니다
  (조용함이 기본). 실패해도 세션 시작을 막지 않습니다 (항상 exit 0).
- 텍스트 출력만이라 동의 게이트가 필요 없습니다.
  끄려면 seed의 `pm.nag_on_start`를 `off`로 바꾸고 재렌더하세요.
  생성 스크립트는 자동 삭제되지 않으니 수동으로 지운 뒤 재렌더하세요.

- tasks.yaml(상태 원본)/spec-seed.yaml(요구사항 원본)/traceability.yaml을
  읽어 (담당·기한 등 PM 필드는 spec-seed가, 상태는 작업 원장이 우선) 상태별·담당자별·마일스톤별 건수, 완료율(건수 기준 + 우선순위 가중
  must=3/should=2/could=1), 기한 초과, 기한 임박(`overdue_warn_days` 이내),
  차단(blocked), 담당/기한 미정 목록을 보여줍니다.
- 변경 이력: render_specs가 `.harness/spec-snapshot.yaml`에 요구사항
  스냅샷을 저장합니다(이전 스냅샷은 `spec-snapshot.prev.yaml` 보관).
  `--changes`는 추가/삭제/변경된 RFP/SRS(제목·우선순위·담당·기한·마일스톤·상태와
  수용 기준·정책 규칙·예외 변경)를 보여주며, 스냅샷이 없으면 그 사실을
  알립니다. 수용 기준(acceptance)·정책(policy_rules)·예외(exceptions)는
  본문 전체가 아니라 건수+해시 요약으로 비교해 합격 기준이 조용히 바뀐
  것을 드러내고, 구 스냅샷에 없던 필드는 거짓 변경으로 표시하지 않습니다. 재렌더 전이면 아직 반영되지
  않은 변경을, 재렌더 후이면 마지막 렌더에서 반영된 변경을 보여줍니다.

승인 게이트와 GitHub/GitLab Issues 연동 (full 모드):

- spec-seed에 `approval: {approver, approved_at, scope}` 기록이 없으면
  render_specs가 **거부**합니다 (경고가 아닙니다). 승인 후 기록하거나
  모드를 basic으로 낮추세요. 승인 외부 증거도 필요합니다: spec
  `approval.evidence` 또는 harness-seed `interview.approval_evidence` 중
  한 곳에 `{type, ref}`가 없으면 거부합니다 (구 1.5.0).
- `scripts/sync_issues.py`는 SRS별 `gh issue create`/`glab issue create` 명령을 만들되
  **기본은 dry-run**(명령만 출력)이고 `--execute`를 명시할 때만 실제로
  만듭니다. 라벨(SRS ID, `milestone:<이름>`), 마일스톤, 담당자(owner가
  GitHub/GitLab 사용자명 형식일 때 `--assignee`)를 포함합니다.
- 생성된 이슈는 `.harness/issue-map.yaml`에 SRS→이슈 번호로 기록돼
  다시 실행해도 중복 생성하지 않습니다.
- doctor는 PM 모드와 생성물 존재·모드 일치, full 승인 기록을 검사합니다
  (구조 불일치는 FAIL). 기한 초과는 WARN으로만 알립니다.

전제와 주의:

- 파일 기반 보고입니다. 정적 대시보드는 생성 시점 스냅샷이고,
  `--serve` 서버 접속일 때만 에이전트 탭과 개요 요약이 실시간 갱신됩니다 (다른 탭은
  새로고침 시 최신화). 외부 서비스 상시 연동은 아닙니다.
- Issues 연동은 platform.provider의 gh/glab 사용자 CLI 로그인이 필요하고(토큰 미저장), 라벨과 마일스톤은 레포에 미리 있어야 합니다(없으면 CLI가 실패합니다).
  Jira는 지원하지 않습니다.
- 실제 gh/glab 이슈 생성 실환경은 아직 검증되지 않았고 dry-run·목(mock)
  검증만 했습니다. 처음에는 dry-run으로 명령을 확인하면서 쓰세요.
- 모드를 바꿔 재렌더하면 생성 스크립트와 `.harness/policy.json`의 pm
  결정이 갱신돼 doctor가 대조합니다. 모드를 낮추면 기존 생성 스크립트는
  자동 삭제되지 않고 경고와 함께 doctor FAIL이 나므로, 파일을 수동으로
  지운 뒤 재렌더하세요.

## 요구사항 생성·적합성 점검 (구 1.1.0, 관점 확장 구 1.3.0, 설계자 관점 구 1.4.0)

전체 스펙을 새로 만드는 스펙 인터뷰와 별개로, 기존 스펙의 요구사항을
증분으로 다루는 두 절차를 제공합니다. 기획/개발자/설계자/인프라/품질/보안 여섯
관점을 거치되, 전부 하나씩 묻지 않습니다. 관점마다 대표 질문 1~2개만
frontier 라운드로 묻고(질문 총량 기본 6~12개 + 제안 승인 1라운드),
답변을 근거로 파생 요구사항 후보를 만들어 먼저 제안합니다. 사용자는
묶음/개별 단위로 승인/수정/거절하고, 승인된 것만 RFP/SRS로 등록되며
출처는 `derived_from`, 거절 후보는 `rejected_suggestions`에 기록돼
다시 제안되지 않습니다. 미승인 후보는 확정 요구사항이 아닙니다.
대표 질문과 확장 규칙 표는 `references/perspective-expansion.md`를 보세요.
디자인/감리/데이터/운영 조건부 관점은 신호(화면·접근성, 규제·증적,
지표 정의·이벤트, 수동 처리 등)가 있을 때만 대표 질문을 묻고,
디자인 관점은 제품 방향 형태가 화면 있는 형태(web/mobile-app/
desktop)이거나 화면 신호(로그인 페이지·대시보드 화면·화면 전환 같은
화면·페이지 복합 키워드 포함)가 있으면 구성 단계에서 **간단 UX**
(선권고, 화면 흐름·빈 화면/오류/로딩·기기 대응 대표 질문 2~3개)와
**상세 UX**(사용자 여정·화면 흐름, 빈 상태·오류·로딩·권한 없음
같은 상태별 화면과 문구·피드백, 반응형/기기·접근성·기존 디자인
시스템 재사용·형태별 질문까지) 중 골라 `interview.ux_depth`에
기록하고 그 깊이로 **UX 인터뷰**를 진행합니다. 간단으로 골라도
최소 질문은 반드시 거칩니다. 이때 **UX 설계 스킬** 참고
(`interview.ux_design_skill`, auto 선권고 — 설치된 스킬(예:
ui-ux-pro-max)의 스타일·팔레트·폰트·UX 규칙을 근거로 상세 UX
파생 후보를 제안하고 간단 UX 답변을 대조, 없으면 내장 질문
폴백)와 구현 단계 **화면 구성 스킬** 참고
(`interview.frontend_design_skill`, auto 선권고 — 화면 구현 때
설치된 스킬(예: frontend-design) 참고를 생성 하네스 규칙에
명시, 없으면 내장 규칙 폴백)도 함께 고릅니다. 두 스킬 모두
동봉·복사하지 않고 참고한 이름만 seed·state·policy에 기록하며,
없어도 인터뷰·구현이 막히지 않습니다. 형태 다음에는 종류
(`interview.product_kind`: 게임/정보 관리/쇼핑·결제/콘텐츠·
미디어/업무 도구/커뮤니티·소셜/교육/직접 입력)와 종류별 세부
(`interview.product_kind_detail`)를 단계별로 좁혀 고르게 하며,
각 단계마다 선권고·예시를 붙이고 모르겠으면 추천으로 진행해
가정으로 기록합니다. 종류에 따라 UX 인터뷰 질문과 파생 후보가
달라집니다. 선권고로 묻고,
UX 파생 후보를 먼저 제안해 승인받은 것만 요구사항으로 등록합니다
(derived_from 연결, 거절은 사유 기록). 화면 없는 API·백엔드는
건너뛰고 사유를 기록하며, 화면 신호가 있는데 기록이 없으면
req_check가 P1로 잡습니다. 화면 있는 형태에서는 `ux_depth`가
미기록이거나 `not_applicable`이어도 design `not_applicable` 기록으로
건너뛸 수 없어 P1입니다(화면 없는 형태의 `not_applicable`+사유는 허용). 상태별 화면 SRS는 BDD 판정 신호입니다.
`perspective_reviews` 최소형({perspective, status, reason, requirements},
design은 depth: simple|detailed와 참고한 UX 설계 스킬 skill 포함)으로
기록합니다. reviewer 필드는 두지 않습니다 — 검토 기록이 실제 승인으로
읽히면 안 되기 때문입니다. 핵심 여섯 관점 기록은 강제하지 않습니다.
단 **risk 차등 게이트**: 고위험(`project.risk: high|regulated|sensitive-data`)
이면 감리 관점 기록은 신호 키워드와 무관하게 필수(P1, not_applicable+이유도
인정)이고, 승인 외부 증거도 필수이며, interviewer와 approver가 같으면
직무 분리 경고가 나옵니다 (차단 아님).
관점 간 충돌·되돌리기 비싼 결정은 `decisions` 결정 로그(선택지·결정·
근거·결정권자·반대 의견)에 남깁니다.
스펙 인터뷰와 기존 스펙 보강에도 같은 방식을 쓰며, 보강 시에는 이미
답이 있는 관점을 묻지 않고 비어 있는 관점만 묻습니다.

| 관점 | 대표 질문에서 묻는 것 | 확장 제안 예 | Grill Me에서 반박하는 것 |
|---|---|---|---|
| 기획 | 핵심 사용자·KPI, 제외 범위 | 지표 측정, 알림 정책, 성능 목표 | 가치·KPI 부재, 예외·정책 충돌, scope_out 침범 |
| 개발자 | 계약 변경 여부, 데이터 소유·마이그레이션 | 타임아웃·재시도·멱등성, 계약 버전 | 계약 깨짐, 데이터 정합성, 동시성 |
| 인프라 | 배포 환경·규모, 장애 보장 수준 | 헬스체크·롤백, 관측성, 백업·복구 | 배포·롤백 부재, 관측성·비용 |
| 품질 | 수용 기준, 실패하면 안 되는 경계 | 경계값·회귀 테스트, 성능 측정 | 측정 불가 기준, 테스트 공백 |
| 보안 | 민감 데이터·권한, 감사 대상 | 암호화·접근통제·감사로그·보존/파기 | 권한 빈칸, 개인정보·감사 누락 |

**신규 요구사항 생성 (Interview Me)** — "신규 요구사항 추가해줘"로 시작합니다.
가장 먼저 기획 요구사항인지 개발 요구사항인지 선권고로 정합니다
(기능·사용자 경험·정책 결정이면 기획, 기술 구현·제약이면 개발).
기획 요구사항이면 문제 정의, 대상 사용자, 사용자 여정·시나리오, 핵심
가치와 성공 지표, 정책·예외 규칙, 화면·흐름, 우선순위와 범위 제외,
이해관계자 승인을 대표 질문으로 확정합니다. 그 뒤 기획 항목마다 개발
SRS 후보를 제안해 승인받아 등록하고, SRS의
`source_requirements`/`derived_from`에 RFP 요구사항 ID를 연결합니다.
기획/간이 인터뷰는 기존 스펙이 없는 경우에 합니다. 기존 스펙이 있으면
기획 의도는 스펙에서 읽고, 부족한 부분만 대표 질문으로 보완한 뒤 개발
요구사항으로 이어갑니다. 기존 스펙이 있어도 기획 의도가 명확하지
않으면 간이 인터뷰와 심층(전체 기획) 인터뷰 중 선택하게 하고,
스펙에서 읽힌 부분은 다시 묻지 말고 불명확한 부분만 질문합니다.
선택지와 선권고를 제시하되 가정으로 넘어가는 경로는 없습니다. 기존 스펙이 없는 상태에서 개발 요구사항으로
시작했더라도 왜 만드는지, 누구를 위한 것인지, 성공 기준이 없거나
약하면 전체 기획 인터뷰와 간이 기획 인터뷰 중 하나를
고르게 합니다. 간이 기획 인터뷰는 왜/누구/성공 기준만 대표 질문
2~3개로 짧게 묻고, 결과는 목적·성공 지표·제외 범위만 채운 경량
RFP 요구사항으로 기록해 SRS에 연결합니다. 아무것도 안 하고 가정으로
넘어가는 경로는 두지 않습니다. RFP 요구사항에는 여정(`journey`)·정책
규칙(`policy_rules`)·승인자(`approver`)를, SRS에는 예외/오류
조건(`exceptions`)과 기획→개발 대응(`planning_trace`)을 기록합니다. 수용 기준은 구조화 AC로 적고 정책·지표·예외·테스트 ID와 연결하며, BDD 신호가 있는 SRS는 판정과 근거를 남깁니다(required면 범주별 시나리오 검사). 대시보드 RFP/SRS 상세에도 BDD 판정·근거와 AC가 표시됩니다.
순서는 기획 인터뷰 → 개발 후보 번역 → 기획 외 5개 관점 대표
질문입니다.
질문마다 권고안·대안·이유를 먼저 제시하고 승인/수정/거절로 확정합니다.
시작 전에 기존 RFP/SRS와 중복·충돌(scope_out 포함)을 확인하고, 문제·사용자·
범위·수용 기준이 확정되기 전에는 요구사항을 쓰지 않습니다. 확정 후 spec-seed에
SRS(owner/due/milestone/status 포함)를 추가하고 결정·가정·미결을 기록한 뒤
재렌더해 tasks/스냅샷 변경 이력까지 연결합니다. traceability 원장은 사람이
행을 채우는 구조라 새 SRS 행을 자동 등록하지 않으며, 빠뜨리면 doctor와
req_check가 불일치를 경고합니다.
자세한 절차는 `references/requirement-create.md`를 보세요.

**기존 요구사항 적합성 점검 (Grill Me)** — "요구사항 점검해줘", "grill me"로
시작합니다. 대응 SRS가 없는 RFP 요구사항, 근거 없는 SRS, 기획
의도 부재를 먼저 지적하고, 요구사항이 틀렸다고 가정하고 여섯 관점에서
반박해 깨지는 지점을
찾습니다. 발견 항목마다 심각도 P0/P1/P2, 근거 위치(요구사항 ID/문서 위치),
추가·수정 권고안을 내고, 요구사항별 판정(적합/보완 필요/재검토)과
**추가 항목 목록**을 따로 산출합니다. 점검만으로 문서를 고치지 않으며,
P0/P1과 추가 항목은 Interview Me 절차로 승인한 것만 반영합니다.
자세한 절차와 질문 뱅크는 `references/requirement-grill.md`를 보세요.

**결정적 보조 도구 `scripts/req_check.py`**:

```bash
python3 $S/req_check.py spec-seed.yaml          # 마크다운 보고 (발견 시 exit 1)
python3 $S/req_check.py spec-seed.yaml --json   # JSON 보고
python3 $S/req_check.py spec-seed.yaml --project-dir .  # 경로 실재까지 검사
```

ID 중복, 제목 유사 중복, scope_out과 겹치는 요구사항, 기획/개발 종류 오류와
기획-개발 연결 누락, 수용 기준 없음/측정 불가
표현, 측정 불가 성공 지표·개발 예외 조건 누락·열린 질문 잔존·
depends_on 참조/순환 오류(P1), 고위험 프로젝트의 감리 기록 누락(P1),
승인자·priority 누락, done인데 지문 일치 증거 레코드(reports/evidence.jsonl)·
CI 연결 PR이 없는 증거 없음, "없음" 단독
제외 범위(P2), must SRS의 owner/due/milestone 누락(PM 모드),
문제·사용자·범위 누락,
비기능·보안·데이터·KPI 신호와 여섯 관점(기획/개발자/설계자/인프라/품질/보안)
커버리지 부재를 검사합니다. 관점 신호 부재는 경고(P2) 수준입니다. 키워드·토큰 기반
**휴리스틱이라 실제 적합성을 판정하지 못합니다.** 발견이 없다고 적합한 것이
아니고, 발견이 있다고 반드시 틀린 것도 아니므로 Grill Me로 사람이 확정하세요.
역할 구분: `audit_spec.py`는 구조 누락(섹션·TBD·수용 기준 존재) 점검,
`req_check.py`와 Grill Me는 내용 적합성 점검입니다.

완료 증거는 이렇게 남깁니다:
`HARNESS_EVIDENCE_SRS=SRS-001 HARNESS_EVIDENCE_SC=SC-001 HARNESS_EVIDENCE_TESTS=TEST-001 ./verify.sh`
를 실행하면 `reports/evidence.jsonl`에 지문 포함 레코드가 append되고,
req_check가 지문이 현재 작업 트리와 같은 pass 레코드만 done 증거로
인정합니다. 또는 요구사항 `links`에 PR(`links.pr`)과 CI 결과
(`links.ci`)를 함께 남기세요(`create_pr.py --record-links`가 생성
뒤 자동으로 기록하고, 이미 만든 PR은 `--pr-url`로 기록만 합니다).
레코드는 gitignore 대상이라 로컬에만
남고 커밋을 따라가지 않으며, 지문은 위조 방지가 아니라 증거 누락·
낡음 방지용입니다. 지문은 작업 트리 기준(증거 파일·`.harness/`·
기본 경로의 spec-seed.yaml·tasks.yaml·traceability.yaml 제외)이라
그 메타 편집(status done 표시 포함)은 증거를 낡게 하지 않지만,
그 밖의 문서·파일 편집은 지문을 바꿉니다. 제외는 기본 경로
기준이라 커스텀 `traceability.ledger` 경로 파일은 제외되지
않습니다. 레코드는 있는데 트리가 바뀐 경우 req_check는
"완료 증거 레코드는 있으나 작업 트리가 바뀌어 낡았습니다"로
구분해 알립니다. 대시보드 검증 탭의 증거
표시는 후단계입니다.

**리워드 해킹 검증 `scripts/reward_hack_check.py`** — 모델이 성공처럼
보이게 만드는 변경을 git diff 기준으로 검사합니다. 테스트 파일·케이스
삭제, skip/xfail 추가, assert 약화와 통과 기준 파일(verify.sh·seed·
policy·훅) 변경, 실행 설정 경유 약화(conftest.py·pytest.ini·
CI 워크플로·composite action·CircleCI·pyproject addopts/coverage
하한·package.json/Makefile/GNUmakefile 테스트 명령·pom.xml/gradle
테스트 skip·vite/playwright 러너 설정·codecov 하한·테스트 래퍼
스크립트·sitecustomize.py·CODEOWNERS 변경, 미추적 폴더 안 새
conftest.py 포함)는 P1로 막고, 수용 기준 예시 값 하드코딩·예외 삼키기·
TODO/stub은 P2 경고로 봅니다. 정상적인 테스트 추가·수정은 허용하며,
사람이 승인한 테스트 변경은 승인 기록을 남기고 `--allow-test-change`로
낮춥니다. reviewer는 작업 시작 SHA나 PR base를 `--base`로 명시해
실행합니다. 기본 실행은 기본 브랜치와의 merge-base가 기준이고,
분기점을 못 찾으면(main 직접 커밋 등) 최근 500개 커밋 중
테스트·통과 기준 파일을 건드린 최근 100개 커밋을 개별 검사하며
경고를 냅니다 — 약화 커밋 뒤에 무해한 커밋을 10개 이상 쌓아도
잡히지만, 검사 범위보다 오래된 커밋은 보지 않으므로,
정확한 범위는 `--base` 명시가 기준입니다. 랄프 루프는 반복 전후 스냅샷으로 같은 검사를 자동 실행해
P1이면 완료 처리하지 않고, 결과를 reviewer 프롬프트에 전달합니다.
구현과 다른 세션의 reviewer가 수용 기준 원문과 diff를 직접 대조하는
독립 검증이 함께 필요하며, 기계 검사가 못 잡는 교묘한 무력화는 그
몫입니다.

**영향 목록 검사 `scripts/impact_check.py`** — 코드가 바뀌면 어디까지
영향이 닿는지 목록으로 보여 줍니다. SRS 선택 필드 `code_paths`(관련
파일 경로, 디렉터리 접두사는 끝 슬래시)를 기록해 두면 git diff 변경
파일을 역추적해 직접 영향 SRS, `depends_on`으로 연결된 SRS,
`source_requirements`/`planning_trace`로 연결된 RFP 요구사항, AC
verification 연결 테스트까지 표시합니다. 자동 수정은 하지 않고
알려주기까지만 하며, 수정은 목록과 테스트 결과를 보고 에이전트나
사람이 합니다. 랄프 루프는 반복 전후 변경 파일로 같은 목록을 만들어
로그와 reviewer 프롬프트에 전달합니다(완료 차단은 하지 않음).
`code_paths`가 비어 있는 SRS와 공유 라이브러리 등 간접 의존은
잡히지 않으므로 목록이 비었다고 영향이 없는 것이 아니며, 그 영역은
연결 테스트 실행과 reviewer 독립 검증이 잡습니다. `req_check.py`는
`code_paths` 경로 형식을 P2로 보고, `--project-dir`를 주면 AC
verification이 가리키는 `tests[].path`와 `code_paths`가 실제 파일인지도
P2로 검사합니다 (차단 아님 — 아직 만들지 않은 테스트를 먼저 선언하는
흐름은 막지 않습니다). render_specs 재검사는 프로젝트 폴더를 아니까
자동으로 이 검사를 돌려 P2를 WARN으로 출력합니다.

**코드 지도 (`interview.code_map_tool`)** — 기본 꺼짐·조언 전용입니다.
선택지는 `none`(기본 꺼짐, 선권고) | `builtin`(내장 코드 지도) |
`spannercg`(외부 SpannerCG 조언 전용 참고)이며 전문가 모드·팀
프로젝트에서만 묻습니다. 쉬운 모드·초보자 프리셋에서는 묻지 않고
`none`으로 기록합니다. 선택과 실제로 참고한 이름
(`interview.code_map_tool_name`)은 seed·state·policy에 남습니다.

내장 코드 지도 `scripts/code_map.py`는 자동 생성이 없으며, 사람이
`python3 $S/code_map.py generate --project-dir .`를 실행한 프로젝트에만
`.harness/code-map.json`이 생깁니다(gitignore, 커밋하지 않음). 모듈·파일·
import 관계만 기계적으로 뽑고(Python·JS/TS·Java/Kotlin만 간선,
Java/Kotlin은 패키지 단위, 그 외 언어는 파일 목록만), 호출 그래프·의미
요약은 없습니다. `query <파일|모듈|패키지>`로 지도 전체를 읽지 않고
import 관계를 묻고, `check`로 낡음을 확인합니다(생성 시점 HEAD SHA +
작업 트리 지문 비교, 해석 커버리지 표시). 최신 지도가 있으면
`impact_check`가 역방향 간선 깊이 2까지의 영향 SRS 후보를 "그래프
추론"으로 구분해 더하고, 낡았으면 추론 없이 경고만 합니다. doctor는
지도가 있을 때만 낡음·손상을 WARN하고, 세션 시작 잔소리는 지도가 있을
때만 포인터 한 줄을 알립니다. 지도는 게이트·완료 판정 근거가 아니며
`code_paths`를 자동으로 채우지 않습니다. 파일럿에서는 첫 브라운필드
과제 2~3건을 지도 없이 수행해 기준선을 남긴 뒤 켜서 비교합니다.

**SpannerCG 선택지** — 용도는 심볼·호출 경로·영향 범위(blast
radius) 조회와, 팀 공용 인스턴스가 있으면 클론하지 않은 저장소까지
보는 다중 저장소 조회입니다. 큰 브라운필드 저장소에서 "이 함수
바꾸면 어디가 깨지나"를 물을 때 쓰면 좋고, 검색 몇 번으로 끝나는
작은 저장소에서는 이득이 없을 수 있습니다. 하네스에 동봉하지 않고
자동 설치도 하지 않습니다. 인터뷰에서 선택하면 다운로드·설치 안내를
제시해 사용자가 직접 다운받아 설치하고, 설치 확인(`spannercg` 명령
또는 MCP 도구 `spannercg_explore`) 후에만 조언으로 참고합니다.
다운로드는 npm 패키지 `@google-cloud/spannercg`(예:
`npm i -g @google-cloud/spannercg@<버전 핀>`, Node.js 22.16+ 필요)와
소스·문서 https://github.com/cloudspannerecosystem/spannercg 입니다.
버전은 확인한 값으로 고정하고 무핀 `npx -y`는 피하며, 전역 설정을
건드리는 `spannercg install`보다 프로젝트 MCP 설정 방식을 권합니다.
팀 공용이면 플랫폼 팀의 Spanner Enterprise 인스턴스(과금·IAM·CI
동기화 운영)에 `spannercg connect`와 gcloud 인증으로 붙고, 로컬
단독이면 Docker Spanner Omni 컨테이너(자원 부담 큼, Windows 공식
지원 없음)가 필요해 개인 실험용으로만 안내합니다. 설치돼 있지 않거나
설치하지 않으면 내장 코드 지도로 폴백하고 이름 기록은 빈 값으로
둡니다. 실제로 참고했으면 `code_map_tool_name`에 `spannercg`를
기록합니다. 조언 전용이라 게이트·완료 판정·영향 목록 추론의 근거로
쓰지 않으며, 그래프는 마지막 동기화 기준이라 낡을 수 있어 수정 전
원본 파일을 직접 확인합니다. `--store-source`(소스 원문 저장)는 기본
끔을 유지하고, 비밀 파일(.env류·키 파일) 제외 패턴을
`spannercg.json`에 명시해 제외를 확인하기 전에는 민감 저장소에
붙이지 않습니다(MCP 조회 결과는 보호 훅을 거치지 않습니다).

## 스펙 인터뷰 (소스·스펙이 없을 때)

백지 프로젝트면 하네스 인터뷰 전에 스펙 인터뷰부터 할지 먼저 묻습니다
(자동으로 시작하지 않습니다). 선택하면 문제·사용자·범위·
기능·비기능·아키텍처·인프라·수용 기준 8개 차원을 같은 모호성 게이트로 확정하고,
`spec-seed.yaml`에서 요구사항/SRS/아키텍처 문서를 생성합니다.
게이트는 선언 ambiguity가 아니라 clarity로 재계산해 판정합니다.
`--tasks`를 붙이면 SRS가 랄프 루프 작업 원장으로 변환됩니다.
요구사항 PM(basic/full)이 켜져 있으면 SRS별 담당·기한·마일스톤·상태도
함께 확정해 spec-seed에 기록합니다 (위 "요구사항 PM" 참고).
스펙 문서가 이미 있으면 보강 항목을 찾아 보고하고, 인터뷰로 확정할지 먼저 묻습니다.

## 랄프 루프 자율 개발 (확장 경로)

하네스 구성 후, 작업 원장(`tasks.yaml`, 예시: `examples/tasks.example.yaml`)에
SRS 단위 항목을 적고 루프를 돌리면 한 항목씩 구현하고 `verify.sh` 게이트를
통과한 것만 완료 처리합니다. 반복 시작 전 preflight로 작업 원장 형식·`verify.sh` 존재·verify 셸·에이전트 CLI 실행 가능 여부(`--pr`이면 `scripts/create_pr.py` 존재까지)를 먼저 확인해, 하나라도 없으면 반복·시도 횟수를 소모하지 않고 시작 전에 중단합니다(`--dry-run`은 경고만). seed 미확정 플래그(구현 방식/TDD/교차 리뷰/오케스트레이션)는 경고만 하고 미확정 착수 사실을 실행 이벤트 원장에 기록합니다. `spec-seed.yaml`이 있으면 req_check를 돌려 P0/P1이 있을 때 기본 차단하고(P2는 차단 아님, `--dry-run`은 비차단 안내만), 우회는 `--force-gate` 명시로만 가능하며 우회 사실이 로그와 실행 이벤트 원장에 남습니다. **사용자 승인 없이 모델이 임의로 `--force-gate`를 써서 우회해서는 안 됩니다.** 에이전트 실행이 실패하면 verify가 통과해도
완료로 처리하지 않습니다. 같은 항목이 3회 연속 실패하면 중단하고 보고합니다.

실행 호스트는 `--agent claude|codex`로 고릅니다 (claude=`claude -p`,
codex=`codex exec`, 프롬프트는 마지막 인자). 기본값은 seed `targets`의
첫 항목이고, 없으면 claude입니다. `--agent-cmd`로 명령을 직접 지정하면
그쪽이 우선합니다. seed `verification.tdd`가 required면 프롬프트에 TDD
단계(실패 테스트 작성→실패 확인→최소 구현→통과→리팩터)와 기록 요구가
강제되고, recommended면 권고 문구가 붙습니다.

```bash
# S는 설치 위치 기준 (Claude: .claude/skills/..., Codex: .agents/skills/...)
python3 $S/ralph_loop.py --project-dir . --dry-run     # 다음 항목 확인
python3 $S/ralph_loop.py --project-dir . --agent codex --dry-run  # Codex로 실행
python3 $S/ralph_loop.py --project-dir . --commit --report-every 5 --reviewer  # 5회마다 보고, 리뷰 판정까지
python3 $S/ralph_loop.py --project-dir . --reviewer --pr  # 전부 완료+verify+reviewer PASS 후 커밋하고 PR까지
```

프롬프트 전달은 `--prompt-mode`로 정합니다. 기본 `stdin`은 여러 줄 프롬프트를
stdin으로 전달합니다(codex는 `codex exec -`, claude는 `claude -p` stdin 읽기).
Windows `.cmd` 래퍼(npm `codex.cmd` 포함)의 `%*`는 여러 줄 인자를 보존하지
못해 argv로 넘기면 첫 줄에서 잘리기 때문입니다. stdin/file 모드에서는 프롬프트
임시 파일 경로도 `HARNESS_PROMPT_FILE` 환경변수로 함께 제공하며(이중 경로),
임시 파일은 프로젝트 밖 시스템 임시 디렉터리에 만들고 실행 후 지웁니다.
프롬프트에 비밀이 섞이면 임시 파일에도 남을 수 있으니 주의하세요.
`file` 모드는 파일로만 주고 argv에는 한 줄 안내만 붙이며, `argv` 모드는 기존
방식(마지막 인자)으로 여러 줄 프롬프트에서 .cmd 잘림 경고를 출력합니다.

브랜치 가드: 베이스 브랜치(seed `pr.base_branch`, 기본 main)에서
`--commit`/`--pr`을 실행하면 거부합니다(dry-run은 경고만). feature
브랜치에서 실행하세요. `--pr --watch-ci`를 붙이면 PR/MR의 원격 CI를
기다리고(GitLab은 `glab ci status --wait`, 실패 로그는 `glab ci trace`),
실패하면 요약(2,000자 이내·비밀 가림)을 근거로 기본 1회
(최대 2회, `--ci-fix-attempts`) 고쳐 게이트 변조·리워드 해킹 P1·
로컬 verify·reviewer PASS를 모두 통과한 뒤 같은 feature
브랜치에 다시 올립니다(force push 금지). 인프라 실패와 같은 실패
반복은 자동 수정 없이 보고만 합니다.

`--pr`은 기본 꺼짐이며 `--reviewer`와 함께 써야 합니다. 모든 작업이 완료되고
verify와 reviewer 판정(PASS)을 통과한 뒤에야 커밋까지 수행하고 생성된
`scripts/create_pr.py`를 호출합니다. 따라서 `pr.automation`이 `none`이 아닌
seed로 렌더돼 `create_pr.py`가 있어야 하며, 단계에 따라 Draft PR까지만
(draft) 또는 자동 머지까지(auto-merge) 진행될 수 있습니다.

> **비용·안전 경고**
> - 반복마다 에이전트 세션이 새로 뜨므로 항목 수×시도 횟수만큼 토큰 비용이 듭니다.
>   `--max-iterations`/`--max-attempts`로 상한을 걸고, 처음에는 `--dry-run`과
>   작은 원장(1~2개 항목)으로 시작하세요.
> - `--commit`은 `git add -A`를 쓰지 않고 변경 파일만 명시 스테이징합니다.
>   루프 시작 전부터 dirty였던 경로와 비밀 파일(*.pem/id_rsa/credentials 등),
>   `.env*`·reports·`*.new`는 커밋 범위에서 제외됩니다. 그래도 루프 시작 전
>   작업 트리를 깨끗하게 두는 편이 안전합니다.
> - 랄프 루프는 반복 시작 시 verify.sh·보호 훅·설정 해시와 작업 원장
>   스냅샷을 고정합니다. 에이전트가 게이트 파일이나 원장을 바꾸면 변조로
>   보고 완료 처리 없이 중단합니다 (원장은 루프만 기록합니다).
> - `--reviewer`는 별도 reviewer 서브에이전트 프로세스가 아니라, 같은
>   `--agent-cmd`에 리뷰 프롬프트를 보내 `VERDICT: PASS`를 요구하는 방식입니다.
>   독립성은 프롬프트 수준이므로, 강한 독립 검증이 필요하면 완료 후
>   reviewer 서브에이전트를 따로 호출하세요.
> - 자율 실행은 샌드박스/일회용 컨테이너 안에서만 권장합니다.

시작 전에 진행 상황 보고 주기(항목 완료마다/N회마다/종료 시에만)를 정하세요.
계약 변경·배포 같은 위험 작업은 하네스의 deny/훅/승인 게이트가 막는 구조를 유지하세요.

## 업그레이드

새 버전 zip을 받으면 스킬 폴더만 교체합니다. 프로젝트에 생성된 하네스와
`harness-seed.yaml`, `.harness/` 기록은 건드리지 않습니다.

1. 기존 설치 폴더를 백업하거나 이름을 바꿔 둡니다.
   (Claude: `.claude/skills/harness-interview` 또는 `~/.claude/skills/...`,
   Codex: `.agents/skills/harness-interview` 또는 `~/.agents/skills/...`)
2. 새 zip을 풀어 같은 위치에 `harness-interview/` 폴더를 넣습니다.
   폴더가 한 겹 더 중첩되지 않았는지 확인하세요.
3. 해당 호스트를 새 세션으로 다시 시작합니다.
4. 프로젝트 루트에서 재렌더하고 doctor로 확인합니다.

   ```bash
   python3 $S/validate_seed.py harness-seed.yaml
   python3 $S/render_harness.py harness-seed.yaml --project-dir . --dry-run --diff
   python3 $S/render_harness.py harness-seed.yaml --project-dir .
   python3 $S/doctor.py .
   python3 $S/hook_selftest.py .
   ```

- 구버전에서 만든 `.harness/manifest.yaml`은 재렌더 시 새 형식으로 갱신됩니다.
  manifest가 아예 없으면 doctor가 FAIL을 내므로, 먼저 재렌더해 manifest를 만드세요.
- 거부 기록(`.harness/rejected.yaml`)은 업그레이드와 재렌더를 거쳐도 유지됩니다.
  같은 내용의 제안은 다시 생기지 않고, 제안 내용이 바뀐 경우에만 다시 제안됩니다.
- 강화된 게이트 때문에 구버전 seed가 거부될 수 있습니다. 대표적으로
  `interview.decisions`에 permission/verification 근거가 없거나,
  샌드박스를 끄거나 deny를 비웠는데 `interview.risk_acceptance`가 없는 경우입니다.
  seed에 근거와 위험 수용 사유를 채워 넣으면 됩니다. seed 형식 자체의
  `version: 1`은 패키지 버전(현재 0.12.35)과 별개의 seed 스키마 버전입니다.
- 구버전 seed에 `targets`가 없으면 claude-code만으로 간주합니다.
  `verification.tdd` 값이 있으면 확정된 값으로 보고 다시 묻지 않으며,
  없으면 미확정으로 보고 생성 문서에 구현 착수 전 TDD 모드 선택 안내가
  들어갑니다 (모드 문구는 off로 취급). Codex까지 쓰려면 seed에
  `targets: [claude-code, codex]`를 추가하고 재렌더하세요. targets를 바꿔 재렌더하면 이전 호스트 잔존 파일은
  자동 삭제되지 않고 doctor가 WARN으로 표시합니다.
- 구버전 seed에 `pr` 섹션이 없으면 `automation: none`으로 취급돼 기존 동작
  그대로입니다. PR 자동화를 켜려면 인터뷰로 단계를 정해 seed에 `pr` 섹션을
  추가하고 재렌더하세요. 반대로 `none`으로 되돌리면 기존 `scripts/create_pr.py`는
  자동 삭제되지 않으니 수동으로 지워야 doctor FAIL이 해소됩니다.
- 구버전 seed에 `pm` 섹션이 없으면 `mode: none`으로 취급돼 기존 동작
  그대로입니다. 요구사항 PM을 켜려면 인터뷰로 모드를 정해 seed에 `pm` 섹션을
  추가하고 재렌더하세요. 구버전 작업 원장의 `pending` 상태는 `todo`로
  매핑해 읽습니다. 반대로 모드를 낮추면 기존 PM 생성 스크립트는 자동
  삭제되지 않으니 수동으로 지워야 doctor FAIL이 해소됩니다.
- v0.9.7부터 대시보드 세션 시작 자동 최신화/브라우저 열기가 없습니다.
  로컬 서버 자동 실행은 `pm.dashboard_server: auto`(기본, basic/full)일
  때만 SessionStart 훅이 수행하고 `off`로 끌 수 있습니다. 구버전 seed/policy의
  `pm.dashboard_on_start`·`dashboard_on_start_consent`는 읽되 무시하고
  WARN으로 정리를 안내합니다. 기존 `scripts/dashboard_on_start.py`와
  SessionStart 배선 잔존은 재렌더/doctor가 감지해 안내하며, 스크립트는
  자동 삭제하지 않으니 직접 지우고 재렌더하세요.
- 구 v1.5.0부터 승인 외부 증거(`interview.approval_evidence`)가
  `pr.automation: auto-merge`와 `pm.mode: full`에서는 필수입니다 (구버전
  seed도 거부). 그 외 구성에서는 없으면 WARN입니다. v0.10.0 안에서
  고위험(`project.risk: high|regulated|sensitive-data`)도 필수 대상에
  들어갔으니, 고위험 seed는 재렌더 전에 증거를 연결하세요.
  npx MCP를 쓰는데 `mcp.registry`(사내
  미러 https URL)가 없으면 npx 자동 설치·무결성 미검증 경고가 나옵니다.
  YAML 입력 상한(크기 1MiB 등)을 넘는 파일은 한국어 오류로 거부됩니다.
- 구 v1.2.0부터 `interview.risk_acceptance`는 구조화 항목
  (`{target, accepted: true, reason}`)만 인정합니다. 구버전 문자열 리스트는
  부정문 오통과 위험 때문에 마이그레이션 안내와 함께 거부됩니다(하위 호환
  없음). `interview.approver`가 비어 있거나 `approved_at`이 미래 날짜면
  거부되고, decisions rationale은 10자 이상이어야 합니다.
- 문제가 생기면 백업해 둔 구버전 폴더로 되돌리고 새 세션을 시작하세요.
  프로젝트 파일은 재렌더 전까지 바뀌지 않으므로, 재렌더 전이라면 되돌리기만으로 충분합니다.

## 트리거 평가

> **성숙도: 파일럿 단계.** 트리거 평가는 아직 **미실측**입니다
> (수동 평가 기록 없음). 실세션 결과가 기록되기
> 전까지 발동 정확도를 보증하지 않습니다.

스킬이 의도한 요청에서만 발동하는지는 실제 Claude Code·Codex·OpenCode
세션에서 각각 수동으로 확인합니다. 트리거 평가 케이스 세트는 개발
자산이라 패키지에 동봉하지 않으며(다이어트), 수동 기록이 없으면
트리거 동작은 아직 검증되지 않은 것입니다. 실세션 없이 결과를
기록하지 않습니다(가짜 결과 금지). 파일럿 체크리스트 A절의 발동
3문구·near-miss 3문구는 진행 중 빠른 확인용 축소본이고, 축소본
통과만으로 트리거 검증 완료로 세지 않습니다.

## 한계와 미검증 항목

- **clarity 자기채점**: 모호성 게이트는 clarity 점수로 계산되지만, 그 점수는
  인터뷰 진행자(모델)가 매깁니다. 코드 게이트는 ambiguity 재계산, 게이트 차원
  최소 점수, 결정 근거와 위험 수용 기록의 존재를 검사할 뿐, 점수 자체가
  실제 이해도를 반영하는지나 근거가 타당한지는 판단하지 않습니다.
  점수를 부풀리면 게이트는 통과합니다. 승인 단계에서 seed 요약을 사람이
  확인하는 절차가 그래서 필요합니다.
- **보호 훅 한계**: 보호 훅은 서브셸·eval/exec·timeout·변수 경유·인코딩
  파이프·here-doc 같은 흔한 우회 패턴과 git plumbing
  (`diff-tree`/`diff-index`/`diff-files` 패치, `cat-file` 보호 파일
  내용 출력)까지 검사하지만(안전 형태는 허용),
  인터프리터 경유 실행(python3 -c 등), 스크립트 파일 내용, 값을 알 수 없는
  변수/명령 치환 결과를 명령 위치에 쓰는 경우는 잡을 수 없습니다.
  결정적 차단은 settings의 deny 규칙과 샌드박스가 담당하고, 훅은 이중
  방어입니다 (위 "보안과 신뢰 경계" 참고).
- **실제 Claude Code 동작 미검증**: 스킬 트리거(어떤 문장에서 발동하는지)와
  생성된 deny 규칙·훅의 실제 의미론은 실제 Claude Code 세션에서 아직
  검증되지 않았습니다. 훅 스크립트 자체의 차단·허용은
  `hook_selftest.py`로 확인할 수 있지만(신뢰한 프로젝트에서만 실행),
  세션에서 호스트가 훅을 부른다는 뜻은 아닙니다. 수동 평가를 돌리고
  결과를 기록하기 전까지는 발동 정확도를 보증하지 않습니다.
- **PR/MR 자동화 실환경 미검증**: `platform.provider`로 GitHub(`gh` PR)/GitLab(`glab` MR)/none을 고릅니다. 실제 gh/glab 실환경은 아직 검증되지 않았고 dry-run·목(mock) 검증만 했습니다. 사용자 CLI 로그인·push 권한이 필요하고 토큰은 저장하지 않으며, auto-merge는 브랜치 보호에서
  auto-merge 허용이 필요할 수 있습니다.
- **요구사항 PM은 파일 기반**: 실시간 대시보드나 외부 서비스 상시 연동이
  아닙니다. 진행현황은 원장 파일을 고친 뒤 `pm_report.py`를 다시 실행해야
  최신이 됩니다. Issues 연동(full)은 platform.provider의 GitHub/GitLab 전제이며 Jira는 지원하지 않습니다. 실제 gh/glab 이슈 생성 실환경은 미검증이고
  dry-run·목(mock) 검증만 했으며, 라벨/마일스톤은 레포에 미리 있어야 합니다.
- **실제 Codex 동작 미검증**: AGENTS.md/config.toml/hooks.json 생성과 보호
  훅의 apply_patch 입력 처리는 목(mock)·단위 테스트로만 검증했습니다. 실제
  Codex 세션에서 프로젝트 신뢰·`/hooks` 훅 신뢰 승인 후 훅이 실제로
  차단하는지, config.toml 매핑이 의도대로 적용되는지는 아직 확인하지
  못했습니다. Codex 에이전트/규칙 파일 형식과 승인된 티어의 Codex 모델
  매핑은 공식 확인하지 못해 생성하지 않으며, 기본은 현재 사용자가 쓰는
  모델로 수행하고 상위 모델은 seed 승인 기록이 있을 때만 승인 범위 안에서
  씁니다. config.toml에는 확인된 키만 씁니다
  (url 방식 MCP는 변환하지 않고 주석으로 남깁니다).
- **TDD 선행 검증 한계**: 테스트가 구현보다 먼저 작성됐는지는 사후에
  기계적으로 완전 검증할 수 없습니다. required 모드도 커밋 순서·실패→통과
  기록과 reviewer 판정으로 보완하는 것이며, 기록을 꾸미면 잡을 수 없습니다.
- **변조 탐지 한계 (doctor 한계)**: doctor의 의미 대조는 seed/policy를
  기준으로 합니다. seed+policy+manifest를 함께 일관되게 변조하면 탐지할
  수 없고, `approval_evidence`는 참조 형식에 더해 오프라인으로 가능한 실존 확인(git 커밋·CODEOWNERS 파일)까지 검사합니다. PR 실존과 승인자가 실제로 승인했는지는 사람이 대조해야 합니다. 무결성이 중요하면 외부 기준(버전 관리·서명·CI)
  으로 고정하고, 외부 증거 참조는 사람이 대조하세요.
- **경계 미세 패치 정책**: 완화 검사 경계 미세 패치는 실사용 빈도 증거가
  있거나 정기 배치 창구(누적 5건 또는 사용자 요청 시)에서만 처리합니다.
- **백업 보관**: `.harness-backup/`은 최근 5개까지만 유지됩니다.
  장기 보관이 필요한 원본은 git 등 별도 수단으로 관리하세요.

## 설계 출처

후보 조사(2026-12-13)의 부품 조합입니다: 공개된 인터뷰형 하네스 설계 사례의 인터뷰 엔진,
harness-maker의 profiler confidence routing·결정적 렌더·비파괴 병합,
harness-architect의 phase gate, MoAI의 승인 게이트·manifest 개념,
ECC의 사후 감사 아이디어. 인터뷰 차원은 하네스 결정용으로 새로 설계했습니다.

## 라이선스

이 스킬 패키지는 MIT([LICENSE](LICENSE))입니다. 생성물(프로젝트에 렌더되는
훅·스크립트·설정·문서)은 사용자 프로젝트의 라이선스를 따르며, 이 스킬을
재배포할 때는 LICENSE를 함께 동봉하세요.
