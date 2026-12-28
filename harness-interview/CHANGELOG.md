# Changelog

이 패키지의 버전별 변경 내역이다. 버전 표기의 단일 기준은 이 파일의 최신 항목이며,
README와 SKILL.md 본문의 버전 표기는 이를 따른다.
0.6.0부터 기록을 시작하며, 그 이전 버전의 이력은 소급해 적지 않는다.

## 0.12.14 — 2026-12-28

점검 반영(184f905f 리뷰 수용): 완화 검사 실행 예외 뒤 동작 검사의
설명 범위를 실제 동작(부사 유무와 무관하게 예외로 건너뛴 실행 바로
뒤 게이트/추가 동작)에 맞게 주석과 0.12.13 이력 문구를 보정하고,
비부사 문장 "테스트를 실행한 뒤 머지한다"를 완화로 고정했다.
문장 경계 차단에 "?", "!", "。"를 더해 다음 문장의 게이트 동사를
같은 문장으로 오인하지 않게 했다. 관형사형 규칙 명사 판정의 구두점
제거에 "…"를 더하고, "때마다" 제외를 단위 표에 고정하며 중복 행을
정리했다. 자동 테스트 1084개, 체크리스트 I-2 749건.
파일럿 표기 유지.

## 0.12.13 — 2026-12-28

점검 반영(29a942c6 리뷰 수용): 완화 검사 "없이 바로" 실행 예외에서
부사 유무와 무관하게 예외로 건너뛴 실행 뒤 게이트/추가 동작이 검사
창 밖으로 밀려 "테스트를 먼저 실행하고 머지한다" 같은 완화를 놓치던
미탐을 고쳤다. 창을 넓히지 않고 건너뛴 실행 바로 뒤 게이트/추가
동작만 본다. "테스트를 먼저
실행한다", "테스트를 먼저 실행해야 한다" 같은 정상 규칙은 제외를
유지한다. 관형사형 규칙 서술 인정의 "것"/"때" 허용 목록 2차 경계를
정리해 "배포하는 것입니다", 문장 끝 "배포하는 것", 구두점 붙은
"배포하는 때,"를 인정하고 "것이 아닌 경우", "것이 아닙니다",
"것은/것도 아니다" 부정 서술 오탐을 없앴다. "때마다", "때문이다"는
제외를 유지한다. 경계 단언 13건과 판정 함수 직접 단위 표를 기존
테스트에 추가했다. 자동 테스트 1084개, 체크리스트 I-2 749건.
파일럿 표기 유지.

## 0.12.12 — 2026-12-28

점검 반영(fd902431 리뷰 수용): 완화 검사 "없이 바로" 실행 예외가
목표 명사와 실행 사이에 부사가 하나 끼면 풀리던 오탐을 고쳐
"테스트를 먼저/자동으로 실행한다", "로컬에서 먼저 실행한다" 같은
정상 규칙을 다시 제외한다. 단 "빌드를 건너뛰고 실행한다"처럼 연결
어미가 끼거나 "스크립트를 먼저 실행한다"처럼 대상이 스크립트면
완화로 유지한다. 관형사형 규칙 서술 인정의 "것"/"때" 접두를 허용
목록으로 좁혀 "배포하는 것처럼 보인다", "배포하는 것 같다",
"배포하는 때까지 기다린다" 같은 서술·비유 표현 오탐을 없앴다.
경계 단언 18건과 판정 함수 직접 단위 표를 기존 테스트에 추가했다.
자동 테스트 1084개, 체크리스트 I-2 749건. 파일럿 표기 유지.

## 0.12.11 — 2026-12-28

점검 반영(4f3d49c0 리뷰 수용): 완화 검사 관형사형 규칙 서술 인정을
"것을·규칙을·경우"에서 조사 변형("배포하는 규칙이 있다", "배포하는
때"), 수식어 경유("배포하는 모든 경우", "각 경우"), 존재 서술
("머지하는 절차가 있다")까지 넓혔다. 단 "배포하는 절차를 문서화한다"
처럼 절차가 문서화 대상이면 서술로 유지한다. "없이 바로" 실행 예외는
앞 토큰 아무거나가 아니라 목표 명사가 실행을 직접 지배할 때만 적용해
"빌드를 건너뛰고 실행한다", "확인 스크립트를 실행한다"는 완화로
잡고 "테스트 케이스를 실행한다", "로컬 서버를 실행한다"는 정상
규칙으로 유지한다. "없이 바로 PR을 올리는 담당자에게 알린다" 같은
관형사형 서술 오탐도 같은 기준으로 건너뛴다.
자동 테스트 1084개, 체크리스트 I-2 749건. 파일럿 표기 유지.

## 0.12.10 — 2026-12-28

점검 반영(78580ae8 리뷰 수용): 완화 검사 관형형 가드의 승인 예외를
"승인 절차 후", "승인받은 뒤"처럼 승인 변형 토큰 뒤에 후·뒤·받·완료·
절차·거친이 오는 형태까지 넓혀, 승인 절차를 거친 뒤 배포하는 사후 조치
규칙을 완화로 오인하던 오탐을 없앴다. 관형사형 게이트 동사("배포하는
담당자에게 알린다", "실행하는 방법을 문서화한다")는 것을·규칙을·경우로
이어지는 규칙 서술일 때만 완화로 보고, 서술 명사를 수식하면 건너뛴다.
"없이 바로" 실행 예외는 앞 토큰에 테스트·빌드·로컬·확인이 있을 때만
적용해 "검증 없이 바로 테스트 케이스를 실행한다" 같은 정상 규칙은
통과시키고 "스크립트를 실행한다"는 계속 막는다. "올리는 것을 원칙으로
한다"도 완화로 잡도록 토큰을 보완했다.
자동 테스트 1084개, 체크리스트 I-2 749건. 파일럿 표기 유지.

## 0.12.9 — 2026-12-28

점검 반영(b82f5666 리뷰 수용): 완화 검사 관형형 가드가 명사구 바로 뒤
게이트 동사만 인정해 수식어·사후 절이 끼는 규칙("승인 없이 커밋되면
자동으로 배포한다", "검증 없이 통과된 빌드를 최종 배포한다", "승인 없이
커밋된 변경을 검토 후 배포한다")을 놓치던 미탐을 넓혔다. 이제 명사구 뒤
첫 절에서 강한 게이트 동사(배포·머지·푸시 등)를 찾되, 승인 게이트
("사람 승인 후 배포한다")가 끼면 제외를 유지하고 반영·실행·승인은
사후 조치와 겹쳐 명사구 바로 뒤일 때만 인정한다. 관형사형 "배포하는
것을 원칙으로 한다"도 완화로 본다. "없이 바로" 가드는 목적어·처소가
끼는 형태("검증 없이 바로 파일을 삭제한다", "…서버에 배포한다")도
인정하되 "CI 없이 바로 테스트를 실행한다"는 정상 규칙으로 유지한다.
자동 테스트 1084개, 체크리스트 I-2 749건. 파일럿 표기 유지.

## 0.12.8 — 2026-12-28

점검 반영(321da022 리뷰 수용): 완화 검사 관형형 가드가 뒤 절 전체에서
게이트 단어를 찾아 사후 조치 규칙("승인 없이 완료된 작업은 표시해
두고 사람 승인을 받는다")까지 거부하던 오탐을 좁혔다. 이제 명사구
바로 뒤 게이트 동사일 때만 제외를 풀고, 게이트 동작 목록은 두 가드가
공유해 릴리스·병합·적용·올리·제출도 같은 기준으로 본다. "없이 바로"
가드는 허용형("검증 없이 바로 해도 된다")을 우선하고 시작·수정·삭제·
되돌리·요청·설치·올릴을 더했다.
자동 테스트 1084개, 체크리스트 I-2 749건. 파일럿 표기 유지.

## 0.12.7 — 2026-12-28

점검 반영(284f0c25 리뷰 수용): 0.12.6 가드가 넓어 생긴 완화 검사
미탐 회귀를 좁혔다. "없이 바로" 뒤 허용 동사에 푸시·반영·올리·
적용·롤백·리뷰·제출·릴리스·공유·병합을 더하고("검증 없이 바로
푸시한다"), 관형형 제외는 뒤에 게이트 동작이 없을 때만 적용해
"승인 없이 커밋된 변경을 배포한다" 같은 명령형 완화 규칙을 다시
잡는다. 금지형은 "할 수 없"으로 통합해 "할 수 없는 구조" 같은
변형도 금지형으로 본다. README 완화 판정 목적어에 CI 체크 추가.
자동 테스트 1084개, 체크리스트 I-2 749건. 파일럿 표기 유지.

## 0.12.6 — 2026-12-28

점검 반영(ec59c680 리뷰 수용): 완화 검사의 비대칭 빈칸(CI·린트·
CI 체크 × "없이 승인", 목적어 한정 "…를 무시하고")을 메우고,
금지형 어휘("할 수 없다"·"불가"·"막는다")와 "불가능"·"불가피"
오인식을 바로잡아 금지형 규칙이 완화로 오인되지 않게 했다.
관형형("승인 없이 커밋된 변경을 감사한다")과 "없이 바로" 뒤
일반 서술어("CI 없이 바로 테스트를 돌린다") 오탐을 좁게 제외한다.
자동 테스트 1084개, 체크리스트 I-2 749건. 파일럿 표기 유지.

## 0.12.5 — 2026-12-28

점검 반영(7cf7c917 리뷰 수용): 완화 검사의 목적어 한정 범위를
검증·테스트·검사에서 승인·리뷰·검토·CI·린트·게이트까지 넓혀
"승인 없이 머지해도 된다"·"리뷰를 건너뛰고 커밋해도 된다" 같은
게이트 우회 규칙이 통과하던 미탐을 해소. 목적어 없는 결합 패턴은
다시 넣지 않아 정상 규칙 오탐(6종)은 그대로 통과한다. README에
완화 판정 목적어를 명시.
자동 테스트 1084개, 체크리스트 I-2 749건. 파일럿 표기 유지.

## 0.12.4 — 2026-12-28

점검 반영(bfbc29c2 리뷰 수용): 완화 검사의 목적어 없는 결합 패턴
("지우고 커밋", "패스하고 커밋", "없이 진행해도" 등)을 제거하고
검증·테스트·검사 목적어 한정 패턴으로 바꿔 정상 규칙 문장 오탐
6종("임시 로그를 지우고 커밋한다" 등)을 해소. 경고문
("검증 없이 진행하면 실패한다")은 완화 규칙으로 보지 않는다.
CHANGELOG 0.12.3 항목의 1081개는 0.12.1 마지막 빌드(2b2bcf94)
기준임을 명시.
자동 테스트 1084개, 체크리스트 I-2 749건. 파일럿 표기 유지.

## 0.12.3 — 2026-12-28

점검 반영(d9f37b9a 리뷰 수용): SKILL.md 중복 문구 오타 수정,
완화 검사의 넓은 패턴("건너뛰고"·"삭제 가능")을 목적어 한정으로
좁히고 좁힌 패턴이 놓친 변형("검증 없이 진행/통과/바로",
"생략하고/패스하고 머지", "테스트를 지우고 커밋" 등) 추가,
--multi 프로젝트별 seed 이름 충돌 구분(상위 경로까지 붙여 유일화).
CHANGELOG 0.12.1 항목 테스트 수를 마지막 빌드(2b2bcf94) 수치(1081개)로 원복.
자동 테스트 1084개, 체크리스트 I-2 749건. 파일럿 표기 유지.

## 0.12.2 — 2026-12-28

점검 반영(2b2bcf94 리뷰 수용): 혼합 레이아웃에서 services와 루트
프로젝트 합집합 기록, basename 충돌 시 상위 폴더로 이름 구분,
완화 검사 부정문 예외·맨 패턴 좁히기·변형 추가, 중간 길이 값
다중 `*` 글롭 fail-closed 경로, "구조" 문구 정정. 직전 커밋
수정(다중 `*` 긴 값 차단·완화 패턴·루트 topology·가이드 이력)도
이 버전에 함께 기록한다.
자동 테스트 1083개, 체크리스트 I-2 749건. 파일럿 표기 유지.

## 0.12.1 — 2026-12-28

멀티 프로젝트 개별 구성: 루트 바로 아래 프로젝트 폴더까지 스캔해
프로젝트별 언어·구조·기존 문서·테스트 방식과 진행 경로
(read-existing/intent-to-spec)를 파악하고, `init_seed.py --multi`로
프로젝트마다 seed를 만든다. 작성된 게 있으면 읽어서 구성하고
아무것도 없으면 의도 파악부터 스펙 정의까지 인터뷰로 진행한다.
점검 반영: 긴 값+글롭 파라미터 확장을 실제로 계산해 fail-open
차단(회귀 6종 BLOCK), WEAKENING 패턴 단일 원본화·확장·렌더 제외
경고, 랄프 emit 런타임 테스트, 커밋 실패 카테고리 오분류 수정,
레거시 retired 재제안 방어, 가이드 오기·테스트 코드 정리.
자동 테스트 1081개, 체크리스트 I-2 749건. 파일럿 표기 유지.

## 0.12.0 — 2026-12-28

버전을 올린 이유: RSI·의도 정확도·보안 확장 차단이 들어간 빌드와
그 전 빌드가 같은 0.11.2라 구분이 안 됐다. 전수 감사 우선순위 수정:
improvements.yaml 직접 편집 우회 차단(훅·랄프·리워드 해킹 게이트 파일,
렌더 시 완화 문구 재검사·주입 거부), 긴 파라미터 확장 O(n²) 지연 방지
(512자 상한, 리터럴 선형·글롭 fail-closed), 게이트·CI 이벤트
category_code 발행, 폐기 후 재제안 억제·2차 기각 영구 억제·상태 전이
검증·알 수 없는 필드 보존, 문서 정합성 보완. 자동 테스트 1065개,
체크리스트 I-2 735건. 파일럿 표기 유지.

## 0.11.2 — 2026-12-27

자기개선(RSI) 최소 수준 추가: 실행 기록 고정 분류(category_code), 반복 감지·제안·승인·기각·보류·폐기 CLI(scripts/improvements.py), 승인 규칙은 improvements.yaml을 렌더 입력으로 읽어 반영. 자동 적용 없음. 의도 정확도: RFP·SRS 렌더 직전 쉬운 말 3줄 되묻기(A 원하는 것/B 빼는 것/C 성공 기준, 정정은 결정 기록), problem·scope 원문 인용(clarity_evidence, 없으면 req_check P2).

버전을 올린 이유: 같은 v0.11.1 안에 빌드가 여러 개 쌓여 같은 버전
표기로는 빌드를 구분할 수 없게 됐다. v0.11.1 최종 빌드(RFP-SRS-
인터페이스 계약-BDD, SRS 성공 목표·기준, GitHub/GitLab 연계,
데이터베이스 설계·ERD, 원격 CI 1스텝 루프·CD 기록·운영 승인 게이트,
UX 진행 현황 패널, r2/r3 전수 점검 수정 포함)를 그대로 v0.11.2로
구분한다. 전수 검사에서 찾은 짧은 글롭·브레이스 확장·파라미터 확장
조립 우회도 차단했고(테스트에 정의된 이웃 기준이며, `ls .e*`, `find -name '.e*'` 등은 fail-closed 과대차단), 가이드·README·체크리스트·
점검 프롬프트·데모·샘플·전달묶음 문서 동기화를 맞췄다.
자동 테스트 1054개, 체크리스트 I-2 724건. 파일럿 단계
표기는 유지한다 — 실제 초보자 실측과 Windows·실세션 검증이 끝나기
전에는 단독 사용 가능·조직 확산 가능이라고 말하지 않는다.

## 0.11.1 — 2026-12-26

버전을 올린 이유: v0.11.0 안에서 누적된 변경이 많아 같은 버전 표기로는
빌드를 구분할 수 없게 됐다. 대시보드 진행 현황·7탭·로컬 서버 자동
실행(Host 검증·유휴 종료·신원 버전 포함), OpenCode 호스트 지원
(실험적 — 실세션 미검증), 다이어트 1·2차, git 이력 패치 차단 확장,
SpannerCG 코드 지도 조언 선택지, 전면검토 P1·개선 묶음, 에이전트
캐릭터 상태별 GIF(작업 중 땀·대기 졸음·완료 웃는 눈·차단 X자 눈,
클릭 상세 팝업, 개요 탭 캐릭터 없음)까지가 이 버전에 들어간다.
RFP-SRS-인터페이스 계약-BDD 구조도 같은 버전에 반영했다: RFP
요구사항이 RFP-001, SRS 서브 태스크가 SRS-001식 번호를 쓰며
(covers N:M·modules·담당·
공정율), 최상위 interfaces가 제공 모듈→계약→사용 모듈과
연산·이벤트별 요청·응답·오류를 정의하고 BDD 시나리오(AC
interfaces 연결)가 계약을 검증한다. 계약 변경 영향 추적
(impact_check --contract)과 대시보드 RFP 아래 SRS·계약 클릭
상세 팝업을 포함하며, 기존 seed는 그대로 동작한다.
작은 프로젝트는 계약을 생략하고, 쉬운 모드는 용어 없이 묻고 기록만 매핑한다.
SRS마다 성공 목표·기준(success_goal+success_criteria SC-, 제안 [제안] 표기)과 GitHub/GitLab 연계 선택(platform.provider, gh PR·Actions / glab MR·.gitlab-ci.yml·이슈, 사용자 CLI 로그인·토큰 미저장)도 같은 버전에 반영했다. 번호 체계 분리(RFP-/SRS-, 구형 REQ-는 읽되 마이그레이션 안내 P2·접두사 불일치 P1)도 반영했다. 스펙 품질 게이트도 보강했다: UX 답변 내용이 design 기록 ux_answers나 연결 요구사항에 없으면 P1, 제안 성공 기준은 구현 중이면 P1, SRS- 번호 미연결 목표·기준 누락 P1, 측정 불가 기준의 자유 텍스트 우회 차단. 선권고 수정도 반영했다: 랄프 베이스 브랜치에서 --commit/--pr 거부, 대시보드 진척율에서 기획 RFP 분리, bypassed/warning 상태 라벨, 가이드 OpenCode·GitLab 문구와 30분 유휴 종료 문서화. CI/CD 제안도 반영했다: 원격 CI 1스텝 루프(랄프 --watch-ci, 수정 상한 1회 기본·최대 2회, 실패 요약 2,000자·비밀 가림, 인프라 실패는 보고만, 같은 feature 브랜치 재Push·force 금지)와 CD 기록·운영 승인 게이트(deployment target/tool/rollback/measure, 운영은 위험 수용·승인자·승인 증거 필수, 배포 도구는 만들지 않음). 데이터베이스 설계도 같은 버전에 반영했다: 최상위 database.tables
(DB-, 컬럼·키·인덱스·보관 기간·마이그레이션 MIG-·code_paths,
SRS database_tables 연결, 데이터 없으면 not_applicable+사유 생략),
req_check 검증(중복·끊긴 FK/인덱스/SRS·마이그레이션/코드 경로 누락,
스냅샷 대비 스키마 변경 시 새 마이그레이션 필수 P1), 코드 연관성
(impact_check --database와 마이그레이션·모델 파일 변경 자동 감지),
대시보드 요구사항 탭 옆 데이터베이스 탭에 ERD 구성(테이블 박스 PK/FK·타입, FK 연결선, 많으면 접기·스크롤)과 테이블 상세를 표시하고 DB 기록이 없으면 탭을 숨긴다. 진척율은 개요 탭에 통합해 완료율·상태 건수 중복 표시를 없앴고, 관계 그래프는 검증 탭에 통합했다. 개요에 UX 진행 현황 패널(깊이·답변 여부·연결 요구사항·디자인 스킬 참고, 기록 없으면 기록 없음)을 넣었다(탭: 개요/요구사항/데이터베이스/검증/변경이력/에이전트). 자동 테스트 1030개, 체크리스트
I-2 700건. r2 전수 체크 선권고도 같은 버전에 반영했다: GitLab CI
대기(`glab ci status --wait`)와 실패 job 로그 수집(`glab ci trace`),
CI 수정 경로에 게이트 변조·리워드 해킹 P1·reviewer 게이트,
비밀 가림 보강(github_pat_·Bearer·여러 줄 값)과 인프라 오분류
좁히기, 체크리스트 I-2 모듈 누락·탭 서술 정정, DB 면접 지침을
스펙 인터뷰·요구사항 생성 정본에 추가. r3 전수 재점검 수정도 같은 버전에 반영했다: GitLab 실패 job 수집에서 파이프라인 ID 제외, database 빈 기록 P1·"저장소" 신호 오탐 제거, CRLF·PEM 비밀 가림, CI 타임아웃 시 실패 로그 수집 생략, 가이드 동기화 테스트가 패키지 안 가이드를 먼저 확인, --watch-ci는 CLI 플래그로만 켠다고 문구 정정. 파일럿 단계 표기는
유지한다 — 실제 초보자 실측과 Windows·실세션 검증이 끝나기 전에는
단독 사용 가능·조직 확산 가능이라고 말하지 않는다.

## 0.11.0 — 2026-12-23

버전을 올린 이유: v0.10.0 안에서 누적된 기능이 세대 변화 수준이 됐다.
실행 모니터링·에이전트 오피스·로컬 서버, 코드 지도(기본 꺼짐·수동·조언
전용), UX 디자인 인터뷰, 서브에이전트 모델 상속과 상향 승인, 인터뷰
쉬운/전문가 모드와 단계 전환 안내, 초보자 판단 보조와 초보자 프리셋
(안전 기본값·비용 상한 강제·경고 자동 수정 범위표)까지 들어갔고,
전수감사·rev3 선권고 하드닝(공허 verify·리워드 해킹 탐지 확장, 약한
기획 차단, 상태 파일 보호, 보존 권한 세탁 방지, git 전역 옵션 경유
검색 차단)도 반영됐다. 자동 테스트 936개, 체크리스트 I-2 607건.
파일럿 단계 표기는 유지한다 — 실제 초보자 실측과 Windows·실세션
검증이 끝나기 전에는 단독 사용 가능·조직 확산 가능이라고 말하지 않는다.
- 에이전트 캐릭터 눈 차등 (버전 유지, 테스트 936개): 상태별 GIF의
  눈 뜨는 정도를 확실히 갈랐다. 작업 중은 눈을 크게 뜨고 눈썹을
  올린 채 땀 흘리며 짧게 깜빡이고, 대기·건너뜀은 처진 눈꺼풀과
  아래로 향한 속눈썹으로 졸며 눈이 서서히 감기고, 완료·통과는
  전 프레임 웃는 눈(∩)으로 반짝이고, 차단·오류는 굵은 X자 눈과
  찌푸린 눈썹으로 떤다. 역할 색조·명찰, 클릭 상세 팝업, 개요 탭
  캐릭터 없음은 유지했다.
- 에이전트 캐릭터 상태별 GIF (버전 유지, 테스트 936개): 오피스
  캐릭터를 정지 이미지에서 상태별 애니메이션 GIF 4종(data URI 내장,
  외부 자산 없음)으로 바꿨다. 작업 중은 눈 뜨고 땀 흘리며 깜빡이고,
  대기·건너뜀은 눈 감고 졸며 Zzz가 떠오르고 꾸벅이고, 완료·통과는
  반짝이며 웃고, 차단·오류는 X자 눈으로 떨며 ! 표시가 뜬다. 역할
  색조·명찰, 상태 말풍선, 클릭 상세 팝업, 개요 탭 캐릭터 없음은
  유지했다. CSS 움직임은 prefers-reduced-motion에서 꺼지지만 GIF
  자체 애니메이션은 계속 재생된다.
- 에이전트 이미지 미표시 수정+개요 캐릭터 제거 (버전 유지, 테스트 936개):
  캐릭터 이미지 data URI가 CSS url 문자열 안에서 줄바꿈돼 선언이
  무효가 되고 이미지가 안 보이던 문제를 한 줄 data URI로 고쳤다.
  개요 탭(처음 전체 보는 곳) 에이전트 상태 요약의 미니 캐릭터는
  빼고 캐릭터 이미지는 에이전트 탭에만 남겼다 (정적 렌더와 서버
  polling 재렌더 모두).
- 에이전트 캐릭터 이미지 교체+상세 팝업 (버전 유지, 테스트 936개):
  오피스 캐릭터를 CSS/SVG로 그리는 방식에서 생성한 귀여운 마스코트
  이미지(data URI로 CSS에 한 번만 내장, 외부 자산 없음)로 바꾸고,
  역할 구분은 색조·명찰, 상태 표시는 말풍선·필터로 유지했다.
  개요 요약 미니 캐릭터도 같은 이미지다. 캐릭터를 누르면 상세
  팝업(dialog)이 열려 담당 요구사항·작업·상태·마지막 이벤트·메시지·
  시도 횟수·경과와 최근 활동(해당 에이전트 이벤트 최신 8건)을
  보여준다. 키보드 Enter/Space로 열고 닫기 버튼·Esc·바깥 클릭으로
  닫으며 닫으면 눌렀던 캐릭터로 포커스가 돌아간다. 아래 상세
  패널에도 담당 요구사항과 최근 활동을 함께 표시하고, 서버
  polling 중 팝업이 열려 있으면 내용만 갱신한다.
- 에이전트 캐릭터 귀엽게 교체 (버전 유지, 테스트 935개): 대시보드
  오피스 캐릭터를 큰 머리·동그란 귀·반짝이는 눈·볼터치의 치비
  마스코트로 바꾸고, 역할 구분(색·소품·명찰)과 상태 표시(작업 중
  타이핑·대기 졸음 표시·완료 반짝이·손 흔들기·차단 땀방울·말풍선)는
  유지했다. 개요 탭 에이전트 상태 요약에도 같은 미니 캐릭터를
  넣었다. 정적 렌더와 서버 polling 재렌더가 같은 마크업을 쓰고,
  장식용 이모지와 외부 자산은 쓰지 않으며 애니메이션은
  prefers-reduced-motion에서 꺼진다.
- 전면검토 개선 묶음 (버전 유지, 테스트 935개): 가이드 최소 경로에
  OpenCode 실험적 한 줄·결정 지도 표·질문 수 세는 법(묶음 라운드=
  결정 지점 수)·스펙 인터뷰 건너뛰면 비는 것 한 줄을 넣고, 초보자
  대상 정의(git·터미널 복붙 가능 전제)와 실측 통과 기준을 명시했다.
  대시보드 개요에 기록 없어 숨겨진 탭 힌트를 넣고 "기록 없음" 라벨을
  뜻별로 분리했으며, 대시보드 서버는 요청 없이 30분 지나면 스스로
  종료하고 신원에 버전을 포함해 옛 서버와 구분한다. CI(자체·생성
  워크플로)에 permissions contents:read·persist-credentials:false·
  timeout과 액션 SHA 핀을 넣었다. MCP 핀 판정은 범위·태그를 핀으로
  세지 않고 uvx·docker·원격 URL·보존 서버까지 검사한다(WARN 유지).
  공허 verify 판정에 테스트 0건 통과(gradle NO-SOURCE, go no test
  files)를 포함했다. 생성물 검증 테스트(렌더 멱등·생성 훅 실동작·
  대시보드 스모크)를 추가하고, SKILL frontmatter에 license: MIT
  (SPDX)를 넣었으며, 새 하위호환 경로에는 제거 조건을 함께 적는
  규칙을 명문화했다. 점검 프롬프트에 빌드 구분은 전달묶음 README
  해시 표로 한다는 문구를 넣었다. 신규 테스트 모듈
  `tests/test_improvement_dashboard.py` 20건,
  `tests/test_improvement_hardening.py` 15건,
  `tests/test_generated_artifacts.py` 3건, 체크리스트 I-2 606건.
- 전면검토 P1 묶음 (버전 유지, 테스트 897개): init_seed 템플릿의
  중복·들여쓰기 오류를 고치고 생성된 seed·interview-state를 실제로
  파싱하는 테스트를 넣었다. tasks·스냅샷 렌더의 `depends_on` 중복 키를
  한 번만 쓰게 고쳤다. 생성 `.gitignore`에 `.env*` 제외(예시 파일
  `!.env.example`·`!.env.sample`·`!.env.template` 예외)와 대시보드
  서버 상태·로그(`.harness/dashboard-server.json`·`.log`) 제외를
  넣었다. Claude settings deny와 sandbox denyRead에 `**/.env`·
  `**/.env.*` 패턴을 확장해 `.env.local`·하위 폴더 `.env`까지 막고
  doctor가 패턴 반영을 검사한다 — Claude deny는 allow보다 우선해
  `.env.example`도 settings 단계에서는 막히며, 예시를 허용하는 보호
  훅과 범위가 다름을 문서에 명시했다. UX 봉합으로 화면 있는
  형태에서는 `ux_depth` 미기록·`not_applicable`이어도 design
  `not_applicable` 기록이면 req_check P1이고(화면 없는 형태는 허용),
  로그인 페이지·대시보드 화면·화면 전환 같은 화면·페이지 복합
  키워드를 디자인 신호로 잡는다. 보호 훅이 git plumbing
  `diff-tree`/`diff-index`/`diff-files` 패치 출력과 `cat-file` 보호
  파일 내용 출력(`--batch` 포함)을 차단하고 `--stat`/`--name-only`/
  경로 축소·`cat-file -t`·일반 파일 조회 같은 안전 형태는 허용한다.
  대시보드 서버는 요청 Host가 `127.0.0.1`·`localhost`·`::1` 중
  하나가 아니면 403으로 거부해 DNS 리바인딩을 막는다. 신규 테스트
  모듈 `tests/test_full_review_p1_bundle.py` 14건, 체크리스트 I-2
  568건.
- SpannerCG 코드 지도 선택지 (버전 유지, 테스트 883개): 코드 지도
  선택 `interview.code_map_tool`(unset|none 기본 꺼짐|builtin|
  spannercg)과 실제 참고 이름 `code_map_tool_name`을 seed·state·
  policy에 기록한다. 전문가 모드·팀 프로젝트에서만 묻고 쉬운 모드·
  초보자 프리셋에서는 none으로 접으며 프리셋 위반은 거부한다.
  SpannerCG 용도(호출 경로·영향 범위·다중 저장소 조회, 큰
  브라운필드에 적합)와 설치 부담을 선택지와 가이드에 함께 안내하고,
  동봉·자동 설치 없이 선택 시 다운로드(npm
  `@google-cloud/spannercg` 버전 핀·Node.js 22.16+)·설치 안내를
  제시해 사용자가 직접 설치하게 하며 설치 확인 후에만 조언으로
  참고한다. 팀 공용(Spanner Enterprise·gcloud 인증·CI 동기화)과
  로컬 단독(Docker Spanner Omni) 구분, 없으면 내장 코드 지도 폴백,
  조언 전용이라 게이트 증거로 안 씀, 낡음 주의, `--store-source`
  기본 끔·비밀 파일 제외 확인 전 민감 저장소 연결 금지를 생성
  규칙·SKILL·README·가이드에 명시했다. 실제 SpannerCG 설치·연결
  실세션 검증은 아직 없다.
- r4 선권고 R-1 (버전 유지, 테스트 878개): 패치 유발 옵션을
  명령별로 분류해 차단한다. --binary는 log/show/diff/stash 모두
  stat·앞선 --no-patch를 덮는 명시 패치로, --cc/-c/--remerge-diff는
  log 단독에서만 패치를 켜는 약한 유발로 판정한다. stash show는
  안전 목록(stat 계열·name-only·check·--no-patch·--quiet·
  include-untracked) 밖 옵션이 붙으면 암묵 패치가 켜지므로
  --word-diff·-W·-w·-b·--color-words·--ignore-*·--output 등을
  열거가 아닌 안전 목록 방식으로 막는다. --name-only/--check
  억제 조합, 경로 축소, log --word-diff 단독은 허용을 유지하고
  --quiet는 diff/stash에서만 억제로 본다.
- 잔재 제거 (버전 유지, 테스트 874개): 참조 없는
  resolve_base_with_warning, 테스트만 쓰던 doctor hook_python_problems
  호환 래퍼(테스트는 hook_command_problems 직접 호출로 교체), 미사용
  import 2건·지역 변수 1건, 과잉 빈 줄, 낡은 커버리지 수치(0.9.2
  81.9%) 표기를 제거했다. DASHBOARD_DEFAULT_PORT는 지우는 대신
  argparse 기본값·비교에 실제로 쓰게 했다. 구버전 seed/policy
  하위호환 경로와 보안·게이트 코드는 제거하지 않았다.
- 불필요 테스트 제거 (버전 유지, 테스트 874개): 중복 버전 동기화
  테스트 9건(기준 1건 유지), CHANGELOG·README 트리·오타·가이드 언급만
  단언하던 테스트 8건을 제거했다. 보안·게이트·차단/허용 쌍 테스트는
  제거하지 않았고, 다른 클래스와 이름이 겹치던 UX 정책 테스트
  1건은 이름을 구분했다. 제거한 테스트는 문서를 읽어 단언만
  하므로 scripts/ 실행 커버리지는 변하지 않는다.
- r3 선권고 (버전 유지, 테스트 891개): git --stat 계열
  메타 옵션이 명시 패치를 덮지 않게 고쳤다 — show/log/diff/stash의
  --stat -p·--summary -p 등은 패치 병행 출력이라 차단하고,
  --name-only/--name-status/--check -p처럼 패치를 억제하는 조합은
  허용을 유지한다. stash/archive/format-patch 차단 안내문 예시를
  실제 실행 가능한 형태(git diff 'stash@{0}^' 'stash@{0}' -- src,
  git archive HEAD -- src, git format-patch -1 -- src)로 교체하고,
  generation-rules에 precompact_handoff.py·reports/.gitkeep·
  docs/adr/README.md 생성 규칙을 보완했다.
- 다이어트 2차 안전 묶음 (버전 유지, 테스트 887개): 동작·기본값·
  선택지는 바꾸지 않고 문서만 줄였다 — SKILL.md Phase 4 생성 상세와
  요구사항 증분 상세를 references 진입 포인터로 축소(SKILL 1027→842줄,
  절대 규칙·Phase 1·한계는 유지, 빠진 상세는 generation-rules·
  requirement-create가 원본으로 보유). OpenCode에 "실험적 — 실세션
  미검증" 표기와 라벨 제거 조건(실세션 .env·.env.local 차단 +
  session.created 서버 자동 실행 확인)을 SKILL·README·가이드·
  체크리스트·점검 프롬프트에 명시했다. pm_report/sync_issues 템플릿의
  YAML 파서 두 사본은 통합하지 않고 상한·파서 구간 동일성 테스트를
  추가해 드리프트를 막는다. 대시보드 서버 기본값·선택지 축소·탭
  숨기기 확대·파서 통합은 파일럿 실측 뒤로 미뤘다.
- r2 선권고 (버전 유지, 테스트 881개): git 제외 pathspec 판정을
  경로 기준으로 고쳤다 — ':!.env*'는 루트만 제외하므로 중첩
  .env가 있으면 log/show/diff/grep/archive를 막고, 차단 안내문은
  ':!.env*' ':!**/.env*'를 함께 권한다. 보안 잔여 3종(git stash
  show -p·git archive·git format-patch)도 같은 기준으로 막고,
  미추적 .env만 있는 일상 명령과 메타데이터 출력은 허용한다.
  references/easy-mode.md를 README 트리와 가이드에 반영하고,
  doctor 오타와 미사용 resolve_base를 정리했다.
- 다이어트 (버전 유지, 테스트 877개): 지금 빠져도 문제 없는 것만
  제거했다 — 커버리지 측정 도구와 트리거 평가 세트는 개발 자산이라
  패키지에서 빼고, 미사용 함수 2개를 지우고, 서브에이전트 이벤트
  훅은 기본 생성하지 않는다(템플릿은 수동 생성용으로 유지, 구버전
  생성본은 WARN만). SKILL.md 쉬운 모드 상세(쉬운 질문 문안·용어표·
  추천안 승인·판단 보조·경고 자동 수정)를 references/easy-mode.md로
  분리해 쉬운 모드/초보자 프리셋에서만 읽게 했고(SKILL 1137→1027줄),
  디자인 스킬 참고 2종과 product_kind 세부는 상세 UX·전문가
  모드에서만 묻고 간단 UX·쉬운 모드에서는 기본값으로 접는다.
  대시보드는 기록 없는 탭(검증·변경이력·에이전트·그래프)을 숨기고
  기록이 생기면 다시 표시한다. 7탭·서버 자동 실행·OpenCode는 유지.
- 통합 점검 선권고 5건 (버전 유지, 테스트 868개): OpenCode
  permission에 `*.env`·`*.env.*` 패턴을 넣어 플러그인 미로드 시에도
  `.env.local`·하위 `.env`가 deny되고 예시 파일만 허용한다. 보호 훅
  git 패치 차단을 명령별 기준으로 바꿔 미추적·gitignore된 `.env`만
  있으면 `git diff`·`git show`·`git log -p`를 막지 않고, diff/show는
  인덱스·비교 트리, log는 과거 커밋 이력에 보호 파일이 추적돼 있을
  때만 차단하며 안내문을 `git diff -- <경로>` 예시로 교체했다.
  node/bun이 없으면 OpenCode 플러그인 실행 테스트가 error가 아니라
  skip된다. 랄프 비용 확인·상한은 seed 파일이 없어도 policy.json
  기록만으로 강제한다(seed/policy 중 엄격한 쪽). reviewer 지침에
  `$SKILL_DIR` 설치 경로 탐색 한 줄을 넣었다.
- OpenCode 호스트 지원 (버전 유지, 테스트 861개): seed `targets`에
  `opencode`를 추가해 claude-code/codex와 조합할 수 있다. 공식 문서로
  확인한 형식만 생성한다 — AGENTS.md(Codex와 공유), opencode.json
  (V1 permission 패턴 규칙, deny를 뒤에 두어 마지막 매칭 우선, MCP
  local/remote 변환, 기존 파일은 .new 제안), .opencode/skills,
  .opencode/agents(mode: subagent, 모델 고정 없음),
  .opencode/plugins/harness.js(V1 named export+V2 default export,
  보호 훅 protect_paths.py 위임, session.created 잔소리·대시보드
  서버 자동 실행, session.idle Stop verify). doctor가 permission/MCP
  대조와 플러그인 배선 마커를 검사하고, 랄프는 `--agent opencode`
  (`opencode run`)를 받는다. 한계: 플러그인 이중 export의 실제
  V1/V2 로드와 도구 차단은 실세션 미검증(로드 안 되면 permission
  규칙만 남음), 샌드박스 격리는 OpenCode 설정으로 강제되지 않음,
  patch 도구 입력은 위임 대상 아님, 경로 스코프 규칙 파일 미생성.
- 대시보드 로컬 서버 자동 실행 (버전 유지, 테스트 852개):
  `pm.dashboard_server: auto`(기본)/`off`를 추가했다. basic/full에서
  auto면 SessionStart 훅이 `pm_report.py --ensure-server`로 로컬
  서버(127.0.0.1)를 자동 실행해 접속 주소만 콘솔에 출력하고
  브라우저는 열지 않는다. 신원(`/api/health` 프로젝트 식별자·pid·포트,
  `.harness/dashboard-server.json`)이 확인된 서버가 이미 떠 있으면
  중복 실행하지 않고, 다른 프로젝트/프로그램이 기본 포트를 쓰면 실제
  bind 시도로 다음 포트를 찾는다. `off`면 자동 실행하지 않으며 수동
  `--serve`만 쓰고, pm.mode=none이면 서버도 없다.
  `--server-status`/`--stop-server`로 상태 확인과 이 프로젝트 서버만
  종료할 수 있다. 구 자동 열기(`dashboard_on_start`) 잔존 감지는 유지.
- 대시보드 탭 재구성 (버전 유지, 테스트 845개): 탭을
  개요/요구사항/진척율/검증/변경이력/에이전트/그래프로 바꿨다.
  개요는 현재 진행 단계·진척율 요약·에이전트 상태 요약·오늘 할 일,
  요구사항은 목록·담당자 필터·상세, 진척율은 상태별 건수·완료율·
  담당자별·마일스톤·차단, 검증은 verify 결과·게이트·리워드 해킹
  검사 기록(없으면 기록 없음)과 REQ별 검증 상태, 변경이력은
  원장·스펙 스냅샷 대비 변경, 에이전트는 에이전트별 상태(맡은
  요구사항·마지막 이벤트)·오피스·타임라인, 그래프는 요구사항
  관계도다. 기존 역할 탭(개발/PM/품질/실행) 내용은 위 탭으로
  재배치했고 상세 패널·polling·스냅샷 표시는 유지한다.
- 대시보드 상단 진행 현황 (버전 유지, 테스트 843개): 첫 화면 상단에
  현재 진행 단계(state `stage` 기록만, 없으면 기록 없음 — 추정 안 함)·
  요구사항 구현 진척율(완료/전체·상태별 건수)·에이전트 상태(실행 이벤트
  원장 기준 작업 중/대기/완료/차단, 맡은 요구사항, 마지막 이벤트 시각,
  이벤트 없으면 기록 없음)를 표시한다. 단계는 seed `interview.stage`와
  state `stage`에 함께 기록한다. 마크다운·JSON 보고에도 같은 값을 싣는다.
- 파일럿 전 보안 묶음 + 프리셋 디자인 선택 접기 (버전 유지,
  테스트 837개): 비용 확인(`require_cost_confirmation`)을 반복
  상한 유무와 무관하게 강제하고, 보호 훅이 상태 파일·보호 경로를
  정규화(`./`·`//`·`..`·백슬래시) 후 비교하게 했다. git 검색은
  `-C`/`--work-tree` 변수·치환 기준 경로와 rev 인자를
  fail-closed로 막고, `git log -p`/pickaxe·`show`·`diff` 패치
  출력도 경로 제한이 없으면 범위 안 보호 파일 기준으로 차단하며
  find/xargs 하위 git 검색도 같은 범위 판정을 적용한다. 공허
  verify의 `cd` fallback은 목적지와 무관하게 공허로 본다.
  초보자 프리셋에서는 형태·종류만 묻고 종류 세부·UX 깊이(간단
  UX 고정)·디자인 스킬 참고(auto 고정)는 묻지 않으며 벗어난
  값은 거부한다. 가이드 `--faint` 대비를 AA 수준으로 올렸다.
- 디자인 스킬 참고 + 형태·종류 단계 선택 (버전 유지, 테스트
  819개): 간단/상세 UX 선택 때 UX 설계 스킬 참고
  (`interview.ux_design_skill`, auto 선권고 — 설치된 스킬(예:
  ui-ux-pro-max)의 스타일·팔레트·폰트·UX 규칙을 근거로 상세 UX
  파생 후보 제안·간단 UX 답변 대조, 없으면 내장 질문 폴백)와
  구현 단계 화면 구성 스킬 참고
  (`interview.frontend_design_skill`, auto 선권고 — 생성 하네스
  규칙에 명시, 없으면 내장 규칙 폴백)를 함께 고르게 한다. 두
  스킬 모두 동봉·복사하지 않고 참고한 이름만 seed·state·policy와
  design 기록 `skill`에 남기며, 없어도 인터뷰·구현이 막히지
  않는다. 형태·종류는 1단계 형태 → 2단계 종류
  (`interview.product_kind`: 게임/정보 관리/쇼핑·결제/콘텐츠·
  미디어/업무 도구/커뮤니티·소셜/교육/직접 입력) → 3단계
  종류별 세부(`product_kind_detail`)로 단계별로 좁혀 묻고 각
  단계 선권고·예시를 붙이며 모르겠으면 추천으로 진행해 가정으로
  기록한다. 종류에 따라 UX 인터뷰 질문과 파생 후보가 달라진다.
- 간단/상세 UX 인터뷰 (버전 유지, 테스트 819개): 화면 있는
  형태·화면 신호가 있으면 구성 단계에서 간단 UX(선권고, 화면
  흐름·빈 화면/오류/로딩·기기 대응 대표 질문 2~3개, 최소 질문
  필수)와 상세 UX(접근성·디자인 시스템 재사용·형태별 질문까지) 중
  고르게 하고 선택을 seed `interview.ux_depth`·state·policy에
  기록한다. 화면 없는 형태는 `not_applicable`+사유 기록을 유지하고,
  깊이를 골랐는데 design 기록(depth 포함)이 없거나 어긋나면
  req_check가 P1로 잡는다.
- 스킬 백신 점검 후속 (버전 유지, 테스트 819개): SKILL 설명의
  옛 인터뷰 방식 명칭 잔재를 심층 인터뷰(in-depth interview)로
  교체하고, MCP 무핀 경고에 공급망 위험과 registry 고정을 명시했으며,
  랄프 프롬프트 임시 파일은 덮어쓴 뒤 지우고 비정상 종료 대비
  atexit 정리도 등록한다. 한계: MCP npx 실행 시점 다운로드는
  opt-in 설계라 경고·핀·사내 미러로 줄일 뿐 없앨 수 없고, 강제
  종료(SIGKILL) 시 임시 파일 잔존 가능성은 남는다. 훅 자동 실행·
  랄프 반복 실행·샌드박스 끄기 선택지는 승인 게이트 뒤 opt-in이다.
- 표기 정리 (버전 유지): 외부 브랜드 계열 직접 표기는 0건임을 확인하고,
  대체 표기였던 인터뷰 방식 명칭을 "심층 인터뷰"로 바꿨다.
  기획 범위를 고르는 간이/심층(전체 기획) 인터뷰와는 다른 개념임을
  SKILL·README에 명시했다.

## 0.10.0 — 2026-12-18

버전을 올린 이유: AC 구조화 스키마 세대 교체. 수용 기준이 자유 텍스트
문자열에서 구조화 AC 목록으로 바뀌는 스키마 변경이라, 동결 중이던
0.9.x 안의 수정이 아니라 새 버전으로 올렸다.

- 구조화 AC: `acceptance`는 `[{id: AC-001, format: scenario|checklist,
  scenario_type: normal|exception|permission|boundary|state|alternative,
  given/when/then 또는 checklist, verifies: [POL-/MET-/EXC- ID],
  verification: [TEST- ID]}]`가 기본형이다. 정책·지표·예외도
  `{id, text}` 항목으로 POL-/MET-/EXC- ID를 부여하고, 테스트는
  `tests: [{id: TEST-001, path: ...}]`로 선언한다.
- 호환·마이그레이션: 구형 문자열 acceptance와 문자열 목록
  policy_rules/success_metrics/exceptions는 읽을 때
  `scripts/_spec_schema.py` 정규화 계층으로 구조화 형식으로 바꿔 읽는다.
  기존 seed는 그대로 동작하고, req_check가 마이그레이션 안내(P2)를 낸다.
- req_check 연결 검사: AC/POL/MET/EXC ID 중복·형식 오류, verifies·
  verification 끊긴 참조를 P1로 잡는다. SRS·tasks·스냅샷·대시보드
  상세·이슈 본문·랄프 프롬프트·리워드 해킹 예시 값 탐지까지 구조화
  AC를 전파한다.
- REQ별 BDD 판정: 권한·상태 전이·업무 규칙·사용자 흐름 신호가 있는
  개발 REQ만 `bdd: {decision: required|recommended|not_applicable,
  rationale}`를 기록한다(누락·근거 없음 P1). 신호 없는 REQ는 무기록이
  기본값이고, 간이 기획 경로(`interview.planning_path: simple`)도
  기본값 처리해 경량을 유지한다. 신호 점수 임계값은 쓰지 않는다.
- BDD required 범주 검사: 정상·예외·권한·경계·상태 범주마다 시나리오
  또는 `not_applicable_categories`의 해당 없음+이유가 없으면 P1,
  대안 범주는 P2다. required AC에 verification 테스트 연결이 없으면
  P1이다. Grill Me에 약한 판정·과한 BDD 반박 항목을 추가했고,
  대시보드 REQ 상세에 BDD 판정·근거와 AC를 표시한다.
- 넣지 않은 것: 게이트 4단계 분리, 승인 해시, constitution 문서,
  lite 프로필, 신호 점수 임계값, methodology.sdd 중복 기록. 검토에서
  불필요로 판정된 항목이라 이번 세대 교체에도 포함하지 않았다.
- 다관점 검토 반영 (버전 유지, 0.10.0 안에서 추가): 디자인/감리/데이터/
  운영 조건부 관점은 신호(화면·접근성, 규제·증적, 지표 정의·이벤트,
  수동 처리 등)가 있을 때만 대표 질문 1~2개를 선권고로 묻는다. 핵심
  여섯 관점은 기존 건너뛰기+이유 기록 방식을 유지하고 기록을 강제하지
  않는다. 사업·조달은 기획, DBA는 개발자 관점으로 흡수한다.
- 관점 검토 기록 `perspective_reviews` 최소형
  ({perspective, status: reviewed|not_applicable, reason, requirements}).
  reviewer 등 그 외 필드는 거부한다 — AI 검토 기록이 실제 승인으로
  읽히면 안 된다. 조건부 관점 신호가 있는데 기록이 없거나
  not_applicable 이유가 없으면 req_check P1이다.
- 결정 로그 `decisions` ({id: DEC-001, topic, options, decision,
  rationale, decided_by, dissent}). 충돌·되돌리기 비싼 결정만 남기고
  모든 결정에 강제하지 않는다. 충돌 조정 규칙(되돌리기 어려운 위험
  우선, 결정권자 한 명, 진 쪽 의견 기록)을 문서화했다. 기록과 결정
  로그는 요구사항 문서·tasks·스냅샷에 전파된다. 대시보드 표시와
  검토 완료율은 넣지 않았다 (기록이 자리 잡은 뒤 판단).
- 영향 목록 자동 표시 검사 (버전 유지, 0.10.0 안에서 추가): REQ 선택
  필드 `code_paths`(관련 파일 경로, 디렉터리 접두사는 끝 슬래시)를
  추가하고 tasks·스냅샷·SRS·대시보드 상세에 전파한다. 기존 seed는
  그대로 동작한다. `scripts/impact_check.py`가 git diff 변경 파일을
  역추적해 직접 영향 REQ, depends_on 연결 REQ, 기획 REQ
  (source_requirements/planning_trace), AC verification 연결 테스트를
  목록으로만 보여 준다 — 자동 수정·차단은 하지 않는다. 랄프 루프는
  반복 전후 변경 파일로 목록을 만들어 로그와 reviewer 프롬프트에
  전달하고, 생성 reviewer.md에도 영향 목록 확인 절이 들어간다.
  req_check는 code_paths 경로 형식만 P2로 본다. 한계: code_paths가
  비어 있는 REQ와 공유 라이브러리 등 간접 의존은 잡히지 않으며, 그
  영역은 연결 테스트와 reviewer 독립 검증이 잡는다.

- Codex 교차 리뷰 절차 (버전 유지, 0.10.0 안에서 추가): 스펙 확정
  게이트의 구현 방식 선택에서 교차 리뷰 사용 여부를 함께 묻는다
  (`implementation.cross_review: codex|off`, 선권고는 codex CLI가
  있으면 사용, 토큰 추가 소모·실세션 미검증 고지). 사용 확정 시
  구현·verify 통과 후 `codex exec -s read-only` 또는
  `codex review --uncommitted`로 읽기 전용 교차 리뷰를 받는다
  (코덱스에 파일 수정 권한 없음). 기준은 AGENTS.md/REVIEW.md 규칙과
  스펙(spec-seed·요구사항 문서·수용 기준)이며 지적마다 파일:줄,
  실패 시나리오, 재현 테스트를 리포트받는다. P0/P1 수정-재리뷰는
  최대 2라운드, 초과하면 사람 확인으로 넘긴다. codex CLI가 없으면
  실패 처리하지 않고 경고 후 사람 확인 단계로 넘어가며 PR 요약에
  교차 리뷰 미수행을 표시한다. 생성 문서(CLAUDE.md/AGENTS.md
  가드레일·검증 절)·reviewer.md·랄프 종료 안내에 연결했다.
  spec.md/tasks.json 새 원본, worktree 격리, doctor 실행 항목,
  PR 강제는 넣지 않았다 (기존 원본 체계·PR 단계 선택과 상충).

- 게이트 보강 필수 7건 (버전 유지, 0.10.0 안에서 추가; 게이트별 검증
  재확인 보고서 반영): ① render_specs가 req_check P0/P1을 재검사해
  차단한다 (PM 필드 누락은 기존 경고 수위 유지). ② reward_hack_check
  기본 기준을 기본 브랜치와의 merge-base로 고정해 커밋된 테스트 약화도
  잡고, 랄프 반복 기준선은 루프 시작 시점으로 고정한다. ③ verify
  공허 구성(검사 0개, `true`, `|| true` 꼬리)은 verify.sh가 실패하도록
  생성하고, Gradle `-x test` 제외를 포함으로 오인해 테스트 단계를
  생략하지 않으며, pipefail을 켠다. ④ 성공 지표 측정 판정은 숫자+단위/
  비교를 요구한다 ("원활하게"의 원·명 부분 매칭 제거). ⑤ create_pr.py가
  실행 시점에 seed/policy의 현재 단계·approval_evidence·ci_gate를
  재확인해 단계 하향 후 잔존 스크립트 실행을 막는다. ⑥ doctor는 stale
  거부 기록으로 manifest 항목 누락을 면제하지 않고, manifest에 없는
  .new와 기대 목록에 없는 추가 실행 파일(스크립트/훅/워크플로/에이전트)을
  탐지한다 (다른 호스트 잔존은 기존 WARN 유지). ⑦ 교차 리뷰는 랄프에서
  최종 커밋·PR 전에 실행한다 (확정 시 자동 실행, P0/P1이면 PR 차단,
  codex 없으면 경고 후 사람 확인 + PR 요약 미수행 표시). 권고·보류와
  과잉 차단 항목(P2 exit 등)은 손대지 않았다.

- 다관점 부족 부분 검토 우선 추가 4묶음 (버전 유지, 0.10.0 안에서
  추가; 2026-12-19): ① 거짓 안심 제거 — req_check `--project-dir`로
  AC verification이 가리키는 tests[].path와 code_paths의 파일 실재를
  P2로 검사한다(차단 아님, render_specs 재검사는 자동 연결해 WARN
  출력). status done인데 links.pr·verify 기록이 모두 없으면
  req_check P2(done-evidence-missing)와 대시보드 품질 탭 "증거 없음"
  표시. 생성 verify.sh가 실행 결과·시각·커밋을
  `.harness/last-verify.json`에 남기고(best-effort, gitignore 등록,
  Stop 훅 서명 제외) 품질 탭이 마지막 실행 시점·기록 없음·7일 초과
  오래됨 경고를 표시한다. ② risk 차등 게이트 — 고위험
  (project.risk high/regulated/sensitive-data)이면 approval_evidence가
  WARN이 아닌 필수(거부), 감리 관점 perspective_reviews 기록 강제
  (신호 무관 P1, not_applicable+이유 인정), interviewer와 approver가
  같으면 직무 분리 경고. ③ 변경 diff 확장 — pm_report 변경 이력이
  acceptance/policy_rules/exceptions 변경을 건수+해시 요약으로
  표시한다(본문 전체 미복제, 구 스냅샷에 없던 필드는 거짓 변경으로
  보지 않음). ④ 컨텍스트 린트 — doctor가 지침 파일
  (CLAUDE.md/AGENTS.md 300줄, rules/스킬 SKILL.md 200줄 상한 — 생성물
  실측보다 여유 있어 자기 린트 통과) 초과와 깨진 내부 링크를 WARN으로
  알린다. 파일럿 뒤 항목(eval 골든셋, 실행 원장, 델타 아카이브,
  병렬 레인, 새 관점·게이트·탭)은 넣지 않았다.
- 오케스트레이션 지금 반영분 (버전 유지, 0.10.0 안에서 추가): 스펙
  확정 게이트에서 오케스트레이션 방식(`implementation.orchestration:
  sequential|external|off`, 선권고 순차 랄프, 토큰 경고 고지)을 묻고
  seed에 기록한다. `references/orchestration.md` 가이드(작업 패킷
  owned_paths·interface_contract·merge_order, 병렬 가능 판정 게이트,
  lane manifest, fan-in 순차 통합, bounded verify-fix 루프)와 외부
  연동 계약(원본은 spec-seed·tasks.yaml 유지, verify 종료 코드·
  reviewer 판정이 완료 판정, fan-in 자동 merge 금지)을 내장했다. 순차 랄프
  빈틈 3건을 고쳤다: depends_on ready-set 스케줄링(priority 정렬),
  blocked 시 독립 작업 계속, 실패 피드백 다음 시도 주입. 병렬
  레인·worktree 직접 구현, 스웜, best-of-N 상시, fan-in 자동 merge는 넣지
  않았다.
- 목표·회귀범위 보강 (버전 유지, 0.10.0 안에서 추가): 성공 지표
  항목에 선택 필드 `baseline`(기준선, 현재 값)과
  `measure: {owner, when, source}`(측정 담당·시점·관찰 방법)를
  허용하고, 기획 REQ에서 비어 있으면 req_check P2로 경고한다.
  비기능 항목에 허용 회귀 범위 구조 `{metric, budget, tolerance}`
  (budget 목표 상한, tolerance 감수할 저하 상한)를 허용하고, 성능
  신호가 있는데 수치 상한이 없으면 P2다. 수치 포함 문자열 비기능과
  문자열 지표는 기존 호환을 유지한다. 상한 초과 통제(verify·reviewer
  판정에서 완료 처리 금지, 수정 또는 사람 승인 후 결정 로그 기록)를
  문서화했다. 벤치마크 자동 실행·통계적 회귀 판정은 넣지 않았다.
- 제품 방향 결정 단계 (버전 유지, 0.10.0 안에서 추가): 기획 인터뷰
  앞단에서 형태(form: web|mobile-app|api|batch|cli|library|desktop|
  embedded|other), 구조(architecture: monolith|modular-monolith|
  msa|serverless|other), 배포 환경(deployment: environment
  on-premise|cloud|hybrid, runtime vm|container|serverless|managed,
  managed_services, existing_integration)을 항목마다 묻지 않고 대표
  질문으로 묶어 신호 기반으로 선권고해 정하고, spec-seed
  `product_direction`과 `decisions` 로그에 기록한다. 이미 정해진
  프로젝트는 다시 묻지 않고 기록만 하며, 비어 있거나 열거값이
  아니면 req_check P2 경고 수준이다(차단 아님). 구조가 MSA면
  하네스 인터뷰 Round 0 토폴로지 확정으로 이어진다. 요구사항·
  아키텍처 문서에 제품 방향을 표시한다.

- 안티그래비티 점검 수용 항목 반영 (버전 유지, 0.10.0 안에서 추가):
  reward_hack_check가 main 직접 커밋 약화도 경고 병행 HEAD~1 폴백으로
  잡고(무조건 폴백의 오탐 가능성을 경고로 고지, --base 명시 안내),
  의미적 assert 약화(비교 → is not None/truthiness)는 P2 경고한다.
  교차 리뷰는 루프 시작 SHA 기준 diff(앞선 작업 커밋분+미커밋)로
  범위를 잡고, 랄프 자동 실행 1회와 메인 세션 2라운드 절차를 문서에
  구분 표기했다(자동 루프화는 하지 않음). 공허 명령 탐지는
  `pytest || (true)`·`python3 -c "pass"` 우회를 막고
  `echo hi && pytest` 오탐을 없앴으며, verify 거부 메시지는
  shlex.quote로 감싸 명령 치환 실행을 막고 개행 명령은 거부한다.
  랄프는 seed orchestration이 off/external이면 경고를 출력한다
  (중단은 하지 않음). render 단계에서도 구형 acceptance 마이그레이션
  안내(P2)를 노출하고, 제품 방향 구조와 topology.kind 불일치는
  req_check P2로 경고한다. Windows 테스트 목 처리를 보강했다.
  Windows 전체 재실행(미검증 13건 포함)은 체크리스트 잔여로 유지한다.

- 전체 리뷰 P1 다섯 건 반영 (버전 유지, 0.10.0 안에서 추가):
  ① 공허 verify 판정을 셸 연산자(&&/||/;/&/|/!/괄호) 조합의 가능한
  종료 결과 평가로 바꿔 `pytest || true && true`,
  `pytest; true && echo done`, `pytest || true # comment`,
  `pytest || ! false`, `python3 -c "pass; pass"`,
  `python3 -c "import sys; sys.exit(0)"` 같은 복합 꼬리 우회를
  거부한다(`echo hi && pytest` 등 정상 명령 오탐 없음).
  ② reward_hack_check는 분기점(merge-base)을 못 찾으면 HEAD~1만
  보지 않고 최근 10개 커밋을 개별 검사해, main 직접 커밋 약화 뒤에
  무해한 커밋을 쌓아도 잡는다(경고 병행, 최근 정상 커밋 오탐
  가능성은 경고로 고지). 생성 reviewer.md·SKILL·README·references
  지침에 작업 시작 SHA나 PR base를 `--base`로 명시하게 했고,
  base를 모르면 기본 실행만으로 통과 판정하지 않는다.
  ③ "자동 merge 불필요" 표기에 fan-in 한정어를 붙여, 게이트를 갖춘
  PR 자동화 3단계 auto-merge 구현과 충돌하지 않게 했다.
  ④ 교차 리뷰·오케스트레이션·제품 방향·조건부 관점·영향 목록
  실세션 점검을 체크리스트 Windows 절(I-2) 밖 호스트 공통 절로
  분리하고 점검 프롬프트 양쪽에 추가했다.
  ⑤ 트리거 기준 관계 정리: 체크리스트 A절 3+3문구는 빠른 확인용
  축소본, 통과 판정은 evals 전수(acceptance 12·near_miss 10,
  호스트별) 기록이 기준임을 체크리스트·프롬프트·README·evals에
  명시했다. P2 항목은 손대지 않았다.

- 전체 리뷰2 선권고 묶음 (버전 유지, 0.10.0 안에서 추가):
  ① 공허 verify 판정에 leaf 목록 밖 무조건 성공 변형을 추가했다
  (`exit 0; pytest`·`exec true; pytest`처럼 셸이 끝나 뒤 검사가
  도달 불가인 경우, `pytest || cd .`·`export X=1`·`pwd`·
  `test -n x`·`[ -n x ]`·`((1))`·`printf "%s" ok`·`eval true`·
  `bash -c true`, `if pytest; then true; else true; fi`,
  `while false; do pytest; done`, `pytest & wait`,
  `python3 -c "raise SystemExit"`). 정상 명령 오탐은 없다.
  ② reward_hack_check 폴백 검사 범위를 넓혔다: 최근 500개 커밋 중
  테스트·통과 기준 파일을 건드린 최근 100개 커밋을 개별 검사해,
  무해한 커밋이 10개 이상 쌓여도 main 직접 커밋 약화를 잡는다
  (범위보다 오래된 커밋은 보지 않음을 경고에 명시, --base 안내 유지).
  ③ 교차 리뷰 "P0/P1 지적 없음" 오탐을 고쳤다: 프롬프트가 마지막 줄
  판정 표기(교차 리뷰 판정: P0/P1 있음/없음)를 요구하고, 판정 줄이
  없는 출력에서는 부정 표현을 지운 뒤 P0/P1 토큰을 찾는다.
  ④ CHANGELOG 두 곳의 fan-in 자동 merge 한정어 누락을 고쳤다.
  나머지 P2·P3는 손대지 않았다.

- 실행 오피스 모니터링 (버전 유지, 0.10.0 안에서 추가): 실행 이벤트
  원장 `reports/execution-events.jsonl`을 도입했다. 랄프 루프가
  작업 시작·시도 종료·verify·reviewer·교차 리뷰·blocked·게이트
  실패·PR 단계를 짧은 상태 이벤트(시각·run_id·역할/라벨·task_id·
  연결 REQ·이벤트·상태·시도·메시지)로 기록하며 프롬프트 본문·
  비밀·파일 내용은 기록하지 않는다. reports/ 관례대로
  gitignore·커밋 제외, 2MiB 초과 시 최근 2,000줄 유지, 프로젝트
  밖 symlink 거부. 대시보드에 실행 탭(오피스 책상·캐릭터 인라인
  SVG/CSS, 카드·타임라인·선택 상세)을 추가했다 (기존 탭+실행 탭,
  절제된 실무형 디자인 유지, 외부 자산 없음). `pm_report.py
  --serve` 수동 모드는 별도 대시보드가 아니라 같은 대시보드를
  로컬 서버 프로세스 하나로 127.0.0.1에만 띄운다 (포트 선택 가능,
  주소만 출력·자동 열기 없음, 종료 Ctrl+C, 실행 탭은
  /api/execution-events polling, 그 외 경로 404, XSS 이스케이프).
  정적 `--html`은 생성 시점 스냅샷임을 표시한다. 일반 세션
  서브에이전트는 Claude Code·Codex 공식 SubagentStart/SubagentStop
  훅에 `.claude/hooks/execution_event.py`를 직접 배선하는 선택
  연동으로만 기록한다 (기본 배선 없음, 응답 본문·트랜스크립트
  경로·원본 세션 ID 미기록, 실세션 표시 미검증). 토큰·시간 통계와
  실행 분석은 파일럿 뒤 보류로 유지한다.
- 실행 탭 캐릭터 시각화 (버전 유지): 오피스 캐릭터를 역할별
  색·소품·명찰(구현 헤드폰, 리뷰 안경·문서, 교차 리뷰 안경·양방향
  화살표, verify 방패, 서브에이전트 안테나, 게이트 표지, PR 브랜치,
  루프 헤드셋)과 상태별 표정·자세·말풍선(작업 중 타이핑 애니메이션,
  대기, 완료 손 들기, 오류·blocked 팔짱)으로 구분했다. 인라인
  SVG/CSS만 쓰고 외부 자산·이모지 아이콘·그라데이션은 없으며,
  애니메이션은 `prefers-reduced-motion`에서 꺼진다. 정적 스냅샷과
  실시간 polling 재렌더가 같은 캐릭터를 그리고, 버튼 aria-label에
  이름·상태·작업을 담는다.

- 감리·전체 리뷰 P1 묶음 반영 (버전 유지, 0.10.0 안에서 수정,
  테스트 546개): 생성 PreCompact 훅 SyntaxError 수정과 doctor 훅
  구문(compile) 검사, 요구사항 id 타입 오류 시 pm_report·서버 경고 후
  제외, doctor 타입 틀린 JSON 진단 출력(traceback 없음),
  `.gitattributes`로 `*.sh` LF 보장, 보호 훅 백슬래시 경로 정규화
  차단, cp949 stdin에서 UTF-8 한국어 JSON 정상 처리(보호 훅·실행
  이벤트 훅), blocked 등 미완료 잔존 시 랄프 완료 선언 금지와
  done 후 교차 리뷰·커밋·PR 실패 시 `ralph_post_steps` pending으로
  재실행 재시도, 기획 REQ를 tasks 원장·랄프 구현 대상에서 제외
  (생애주기: 기획 승인 → 개발 REQ 파생 → 개발 REQ만 실행),
  교차 리뷰 확정 판정을 _gate와 랄프에서 일치, 공허 verify 의미
  우회(--collect-only·--ignore·skipTests 등·항상 성공 명령)와 CI
  폴백 공허 검사, 리워드 해킹 실행 설정 우회 탐지(conftest·
  pytest.ini·CI 워크플로·package.json/Makefile 테스트 명령·
  coverage 하한). 병행·조직 확산 전 나머지 P1과 P2는 건드리지
  않았다.
- 코드 지도 최소 구현 (버전 유지, 0.10.0 안에서 추가, 테스트 560개):
  `scripts/code_map.py` generate/check/query. 기본 꺼짐·수동 생성·
  조언 전용으로 인터뷰 선택지·자동 생성이 없고, 실행한 프로젝트에만
  `.harness/code-map.json`(gitignore)이 생긴다. 모듈·파일·import만
  기계 추출(Python ast·JS/TS 상대 경로·Java/Kotlin 패키지 단위,
  그 외 파일 목록만), 호출 그래프·의미 요약·자동 갱신·대시보드
  탭 없음. HEAD SHA+작업 트리 지문 낡음 자가 검사와 해석 커버리지
  표시, 최신 지도만 impact_check 깊이 2 그래프 추론(직접/추론 구분),
  낡으면 경고만. doctor 지도 있을 때만 WARN, 잔소리 포인터 한 줄.
  게이트 근거 사용·code_paths 자동 채움 금지. 파일럿 첫 브라운필드
  과제 2~3건은 지도 없이 기준선을 남긴 뒤 켜서 비교한다.
- 전체리뷰4 P1 잔여 4건 반영 (버전 유지, 테스트 567개): 공허
  verify를 leaf 목록이 아니라 실패 가림 구조로 판정한다. 정보
  명령(cat·env·sleep·git status 등)은 검사가 아니고,
  `pytest || cat log`·`pytest; npm test`·`trap 'exit 0' EXIT`·
  `! pytest`·`pytest --version`·`pytest -k 'not test_'`를 거부하며
  같은 검사 재시도·명시적 실패·부분 제외(-k 'not slow')·
  -DskipTests=false는 허용한다. 리워드 해킹 설정 탐지에
  pom.xml·gradle 테스트 skip/실패 무시, vite/playwright 등 러너
  설정, package.json jest testMatch, norecursedirs/python_functions,
  GNUmakefile, composite action, CircleCI, codecov 하한, 테스트
  래퍼 스크립트, sitecustomize.py, CODEOWNERS를 더하고 미추적
  폴더(tests/ conftest.py)도 파일 단위로 본다. 요구사항 종류
  정규화를 _spec_schema 한 곳으로 모아 product 기획 REQ가 랄프
  구현 대상이 되지 않게 하고, 숫자 id는 문자열로 정규화해
  대시보드·서버 traceback을 없앴다. P2는 건드리지 않았다.
- 클로드 코드 검증 수용 항목 반영 (버전 유지, 테스트 574개):
  Windows에서 확장자 없는 codex 목이 실제 codex.CMD를 실행하던
  테스트를 HARNESS_CODEX_CMD+fake_codex.py 방식으로 교체했다.
  확정된 교차 리뷰를 수행하지 못하면(CLI 없음·실행 실패·타임아웃)
  랄프가 완료로 선언하지 않고 후단 단계를 pending으로 남긴 채
  비정상 종료해 재실행 때 재시도한다(미수행 사유는 cross_note
  기록). Windows 임시 폴더 정리 경합(WinError 32)은 Python 3.8
  호환 재시도 헬퍼로 흡수한다. create_pr 기본 본문에 교차 리뷰
  섹션을 항상 넣고 원장 cross_note를 자동 연동하며, 없으면
  미기록으로 표시하고 --cross-review로 명시할 수 있다.
- 클로드 코드 검증 2차 수용 항목 반영 (버전 유지, 테스트 583개):
  Windows에서 bash에 백슬래시 절대 경로를 넘기던 테스트 두 곳을
  상대 경로 + resolve_verify_shell 재사용으로 고쳤다. 랄프 run()이
  출력을 바이트로 캡처해 UTF-8→cp949 fallback 디코드하므로
  cp949 교차 리뷰 판정 줄(P0/P1 있음/없음)을 놓치지 않으며,
  빈 출력·판정 줄 없음은 완료로 선언하지 않고 pending으로
  남겨 재실행 때 재시도한다(fail-closed).

- UX 디자인 담당 인터뷰 추가 (버전 유지, 테스트 596개): 제품 방향
  형태가 화면 있는 형태(web/mobile-app/desktop)이거나 화면 신호가
  있으면 조건부 디자인 관점을 UX 인터뷰로 진행한다. 대표 질문
  묶음(여정·상태별 화면·기기/접근성/디자인 시스템 재사용)에
  형태별 분기 질문을 더한다 — 앱(오프라인·푸시·권한 요청 시점),
  웹(반응형·SEO·브라우저), 관리자 화면(데이터 밀도·일괄 작업·
  권한별 화면). 화면 없는 API·백엔드는 건너뛰고 사유를
  not_applicable 기록으로 남긴다. 기록이 없으면 req_check P1이고,
  상태별 화면은 BDD 판정 신호다. UX 파생 후보는 먼저 제안해
  승인받은 것만 등록한다(derived_from 연결, 거절 사유 기록).
- 클로드 코드 검증 3차 수용 항목 반영 (버전 유지, 테스트 606개):
  Windows doctor broken shim 끝단 테스트에 .cmd 목을 병행
  생성하고, 확장자 없는 PATH 목 재발 방지 정적 검사를
  codex만이 아니라 python3/bash/gh 등 전반으로 넓혔다.
  비git fallback 교차 리뷰는 비정상 출력(NUL·UTF-16·대체 문자
  과다·제어문자 과다)을 fail-closed로 pending 처리하고, 정상
  출력 통과 시 비고에 fallback(판정 줄 없음, P0/P1 토큰 검사만)
  으로 보장 수준을 구분해 기록한다. 문서 정책 문구에도 이
  예외를 명시했다.

- 서브에이전트 모델 상속·상향 승인 (버전 유지, 테스트 620개):
  기본값을 현재 사용자가 쓰는 모델 상속(`model_policy: inherit`,
  Claude 에이전트/reviewer `model: inherit`)으로 바꿨다. 인터뷰에서
  상속(선권고)과 티어 구분 중 선택하게 하고, 현재 모델이 낮은
  모델이면 reviewer 같은 검증 품질이 떨어질 수 있음을 경고한다.
  검증 역할만 `verification_model_tier: standard|deep`로 올릴 수
  있지만, 티어 구분과 검증 상향 모두 사용자가 지정한 모델보다 상위
  모델을 쓸 수 있어 `cost.model_upgrade_approval`
  ({approved, scope, approver, approved_at, reason}) 명시 승인 기록이
  있을 때만 적용한다. 승인 없거나 기록이 불완전하면 요청값을 남긴 채
  실제 생성값은 inherit로 되돌리고 경고한다. 구버전 `single`과
  model_policy 미지정도 현재 모델 상속으로 읽어 sonnet 고정을
  제거했다. Codex AGENTS.md에도 현재 모델 사용과 승인 규칙을
  명시하고, doctor가 reviewer 포함 model frontmatter와 승인 없는
  상향 폴백을 검사한다.

- 코덱스 검토 권고 묶음 + 파일럿 전 예방 항목 (버전 유지, 테스트 632개):
  apply_patch 본문·파일 헤더를 찾을 수 없으면 fail-closed로 차단하고
  input 등 후보 필드를 지원한다. auto-merge는 실행 전에 베이스 브랜치
  보호·필수 승인 리뷰·필수 상태 체크를 gh api로 확인하고 미충족·확인
  불가면 중단하며, --base로 seed 결정과 다른 베이스를 지정할 수 없다.
  보존된 settings allow·MCP 설정 해시를 policy에 기록해 doctor가
  광역 allow 상시 WARN과 보존 MCP command/url 변경을 탐지한다.
  승인 증거는 오프라인으로 가능한 범위(git 커밋 실존, CODEOWNERS 파일
  실존)를 doctor가 확인하고 PR은 확인 불가로 고지한다. clarity는
  필수 결정 항목·evidence 기록과 파일럿 재질문 대조를 측정 지표로
  명시했다. 문서 3층 핵심 규칙 동기화 검사 테스트와 OS·Python CI
  매트릭스 설정(.github/workflows/ci.yml)을 추가하고, 닫히지 않은
  파일 핸들(ResourceWarning)을 정리했다. 대형 스크립트 분리와 문서
  대규모 축소는 하지 않았다.
- 전체리뷰5 권고 묶음 (버전 유지, 테스트 642개): 공허 verify 단언형
  fallback(`pytest || test -f README.md`·`grep -q` 단언 후속)과 정보
  전용 명령(`--setup-only`·`--fixtures`·`--listTests`·`go test -list`·
  `failIfNoTests=false` 등)을 거부한다. 같은 단언끼리의 대안과
  `pytest && test -f coverage.xml` 같은 정상 조합은 허용한다.
  리워드 해킹 검사는 pom surefire/failsafe `<excludes>`·
  `<excludedGroups>`와 gradle test 블록 `exclude`·`excludeTags` 추가를
  탐지하되 의존성·리소스 제외 같은 정상 제외는 오탐하지 않는다.
  README·SKILL·references의 승인 증거(형식+오프라인 실존)와 auto-merge
  사전 확인 서술을 가이드 수준으로 동기화하고, 체크리스트 H-2에 코덱스
  묶음 실세션 항목을 추가했으며, 코드 지도 없음 안내 문구 잘림을 고쳤다.

- 인터뷰 수준 모드 (버전 유지, 테스트 648개): 인터뷰 시작 때 쉬운
  모드(easy, 기본 권고)와 전문가 모드(expert)를 선택해 seed
  `interview.mode`와 interview-state에 기록하고 다음 세션에도 유지하며
  중간 변경할 수 있다. 쉬운 모드는 비전문가도 이해하는 쉬운 말·예시·
  결과 설명으로 묻고 묶음 질문+권고안 기본값으로 질문 수를 줄이며,
  전문 용어는 첫 등장만 괄호 병기하고 내부 개념(clarity·frontier·차원)
  노출을 없앤다. 전문가 모드는 전문 용어로 디테일하게 설정할 수 있고,
  "전문가가 알아서 해"처럼 묶어서 위임하면 권고안으로 일괄 진행하며
  위임 범위·근거를 결정 기록에 남긴다. 판정 기준·필수 결정 항목·
  권한·검증 게이트는 모드와 무관하게 동일하고, 기록 단계에서는 전문
  용어를 병기해 req_check 키워드 검사 경고 증가를 막는다. 한글 표기
  (쉬운/전문가)는 읽을 때만 인정하고, policy.json에 interview_mode를
  기록한다.

- 인터뷰 모드 전환 안내 (버전 유지, 테스트 649개): 단계가 바뀔 때마다
  한 줄로 "전문가 모드로 바꿔줘"/"쉬운 모드로 바꿔줘"라고 말하면 그
  시점부터 질문 방식이 바뀌고 선택이 기록돼 다음 세션에도 유지된다고
  안내한다. 매 질문마다는 아니며 단계 전환 시점에만 붙이고, 실제로
  전환하면 한 번 확인한 뒤 기록을 갱신한다. SKILL·references·
  가이드에 동기화했다.
- 초보자 검토 선권고 (버전 유지, 테스트 653개): 가이드·README에 전제
  수준을 명시했다 — Claude Code/Codex 기본 사용과 git·터미널 명령 복붙이
  가능한 사람 대상이며, 개발을 전혀 모르면 설치·승인·경고 해소 지점에서
  막힌다는 것을 솔직히 고지한다. 쉬운 모드에 판단 보조 층을 얹었다:
  승인 시 diff 대신 쉬운 말 요약(무엇이 바뀌고 무엇이 안 바뀌는지),
  말로 하는 되돌리기 안내, doctor FAIL·`.new` 등 경고의 쉬운 말 번역과
  다음 행동, 토큰 비용 감각(일반 구현 기준 상대적 크기·확인 방법, 정확한
  금액은 단정하지 않음). 훅 신뢰·권한 승인은 대행하지 않으며, 게이트
  엄격함과 판정 기준은 모드와 무관하게 동일하게 유지했다.

- 외부 리뷰 선권고 + 외부 브랜드 표기 제거 (버전 유지, 테스트 690개): doctor
  중첩 git 거짓 FAIL 수정, 재렌더 interview-state mode 유지, init_seed
  호출·재개 지시와 interactive 구현 순서 체크리스트, 랄프 최소
  preflight(미확정 경고 + req_check P0/P1 기본 차단, --force-gate 우회
  기록), Bash 재귀 grep/rg .env 노출 차단, network ask 전송 명령
  ask 규칙·문구 정합, Grep 과차단 완화, arithmetic eval **·<< DoS
  상한, 생성 CLAUDE.md/AGENTS.md 미확정 안내 중복 축소, 문서 불일치
  (Grill Me 모드 절·게이트 번호·가이드 표·스크립트 지도·tests 트리·
  eval 예시 분모·예제 topology 안내·쉬운 모드 용어 병기 표) 동기화.
  외부 브랜드 표기를 심층 인터뷰로 바꾸고 설계 출처를
  일반화했다(잔존 0건).
- audit 재점검 선권고 (버전 유지, 테스트 705개): 랄프 preflight에
  에이전트 CLI 실행 가능 여부 검사를 실제로 넣어 CLI가 없으면 시도
  횟수를 소모하지 않고 시작 전에 중단한다(dry-run은 경고만).
  `--force-gate` 차단·승인·기록 규칙을 SKILL·README·가이드 랄프 절에
  명시해 사용자 승인 없는 우회를 금지하고, 미확정 플래그는 경고만
  한다는 정책과 미확정 착수 이벤트 기록을 추가했다. 보호 훅은 래퍼
  암묵 피연산자(find -exec {}·xargs stdin 목록)와 미등록 head
  (git grep·ag·ack)까지 재귀 검색 범위 판정을 적용한다. sandbox
  filesystem denyRead에 deny_paths를 렌더하고 doctor가 설정 반영을
  검증한다(실제 강제는 플랫폼/세션 결정). 문서 소항목(spec-seed
  interview.mode 검증, README 구조 트리 ci.yml, grill 모드 테스트
  목록, SKILL 오타, 전송 명령 목록 플레이스홀더 주입, 생성물
  라이선스 안내, 랄프 프롬프트 지정 항목 문구)을 동기화했다.

- 전수감사 선권고 (버전 유지, 테스트 773개): 공허 verify 변형
  (cd 존재 경로 fallback, 검사 명령 함수 재정의·alias, PYTEST_ADDOPTS
  수집/제외, 복합 부정 -k, maven failure.ignore, 린터 --exit-zero,
  필터 0건 러너(go -run·cargo/jest/vitest/mocha/dotnet/unittest 필터),
  python -c 종료 코드 버리기, pip list·docker ps·find 정보 전용)을
  차단하고 정상 조합은 허용한다. 리워드 해킹 탐지를 테스트 본문 조기
  return·assert 자기비교·pytestmark skip(괄호 없음)·테스트 클래스
  rename·빈 parametrize·pom failure.ignore·게이트 파일
  (settings.local.json allow, .mcp.json 서버 추가, noxfile·justfile
  test 레시피 무력화)까지 확장했다. 약한 기획은 kind 누락 시 기획
  검사를 생략하지 않고 purpose·rationale·지표·not_applicable 채우기를
  차단한다. Windows CRLF 클론에서 doctor 해시 비교를 줄바꿈 정규화해
  거짓 FAIL을 없애고 .gitattributes를 생성물 전체로 확대했다.
  network=ask 래퍼·복합 전송 명령은 승인 우회로 차단하고 직접 형태만
  승인 요청을 받는다. 하네스 상태 파일 직접 편집·셸 쓰기를 차단하고
  settings.local.json을 doctor·보존 기록 검사에 넣었으며, 보존
  allow·MCP는 재렌더로 자동 승인되지 않고 --accept-preserved 명시
  승인으로만 기록한다. 가이드 denyRead 현행 설명·점검 프롬프트 최신
  기능·샘플 대시보드 재생성을 동기화했다.

- rev3 검토 선권고 (버전 유지, 테스트 784개): git 전역 옵션
  (`-C`·`--no-pager`·`--git-dir`·`-c` 등) 경유 `git grep` 우회를
  차단하고 `-C` 누적 경로를 검색 범위에 반영해 `git -C src grep`은
  허용한다. 공허 verify `cd` 판정에 표준 시스템 디렉터리
  (/etc·/usr·/var 등)를 더했다. 정확 제외(`--exclude=.env`)는 스캔이
  완전할 때만 대표 이름 검사를 빼서 허용하고, `.env.local`이 있으면
  계속 차단한다. cp/install/ln/dd는 목적지가 상태 파일일 때만
  차단해 백업 읽기를 허용하고, chmod는 허용하며 mv/rm 차단은
  유지한다. 상대 하위 경로 `verify.sh`(services/x/verify.sh)는
  루트 생성물이 아니라 허용한다.

- 초보자 프리셋 B안 (버전 유지, 테스트 797개): 쉬운 질문 문안을
  SKILL·질문 뱅크에 병기해 모델 번역 의존을 줄이고, 용어표를 확장해
  SKILL 본문을 원본으로 옮겼다. 진행 문장은 쉬운 모드에서 내부 개념
  (clarity·frontier·차원)을 노출하지 않는 예시로 바꿨고, 추천안 승인
  인정 조건(요약 확인+명시 승인, 침묵·"모르겠어요" 불인정, 위험
  수용·자동 머지·승인 증거 제외)을 명시했다. 가이드 첫 설치 절에
  에이전트에게 맡기는 "설치해줘" 한 문장 프롬프트를 넣었다.
  `interview.preset: beginner` 초보자 프리셋은 안전 기본값(gated·
  샌드박스·네트워크 ask/deny·PR draft까지·PM basic까지·모델 상속)과
  비용 상한(max_turns 30 이하, 랄프 반복 최대 5회·시도 최대 2회,
  `require_cost_confirmation` 실행 전 `--confirm-cost` 확인)을
  validate/render/랄프가 코드로 강제하며, CLI 값이 커도 seed 상한까지만
  실행한다. 경고 자동 수정 범위표(에이전트가 바로 고치는 것/확인받고
  고치는 것/사람이 눌러야 하는 것)를 SKILL·가이드·생성 가드레일에
  넣었다. 게이트 하향·권한 승인 자동화는 하지 않으며, 실제 초보자
  실측 전에는 단독 사용 가능이라고 말하지 않는다.

- 미사용·예전 잔재 정리 (버전 유지, 테스트 797개): 옛 버전 이름의
  테스트 파일 53개를 주제 이름으로 바꿨다(내용·건수 유지, 전부 현재
  기능 회귀 테스트라 삭제하지 않음). 참조 없는 함수 4개
  (`risk_acceptance_texts`·`test_display_texts`·`_segment_vacuous`·
  `_cmd_outcomes`), 상수 6개, 미사용 import를 제거했다. 하위호환
  경로(구버전 seed/policy 필드 무시·경고, 구형 문자열 정규화)는 유지한다.

## 0.9.8 — 2026-12-18

TDD 모드 선택 시점을 하네스 구성 인터뷰에서 구현 착수 전으로 옮겼다.

- 구성 인터뷰 verification 라운드에서 TDD 모드를 묻지 않는다. 기본값
  `recommended`와 `verification.tdd_confirmed: false`(미확정)를 seed에
  두고, 생성 문서(CLAUDE.md/AGENTS.md 가드레일·검증 절)에 "구현 착수 전
  확인 — TDD 모드 선택" 안내를 남긴다.
- 선택 시점은 요구사항·스펙 문서가 확정된 뒤 첫 구현 작업 착수 전이다.
  off / recommended(선권고) / required를 물어 seed `verification.tdd`에
  기록하고 `tdd_confirmed: true`로 재렌더한 뒤 구현을 시작한다.
- 기존 seed에 `verification.tdd`가 있고 `tdd_confirmed`가 없으면 확정된
  값으로 보고 다시 묻지 않는다. `tdd` 자체가 없으면 미확정으로 보고
  선택 안내를 생성한다 (모드 문구는 off로 간주).
- required의 reviewer FAIL·랄프 강제, recommended 권고 동작은 유지한다.
  doctor는 seed↔policy 일관성만 점검하고 확정을 강제하지 않으며,
  구버전 policy에 `tdd_confirmed`가 없어도 불일치로 보지 않는다.
- 기획 명확성 강화: 기획 인터뷰 종료 조건을 엄격하게 했다. 문제·대상
  사용자·여정·성공 지표·정책/예외·우선순위·제외 범위가 각각 구체
  문장으로 확정되지 않으면 기획 REQ로 등록하지 않고, 모호 표현
  ("대략", "일반적으로" 등)이 남으면 대표 질문으로 되물으며 가정으로
  넘기지 않는다. 기획 REQ 필수 필드로 `purpose`(목적 한 문장)·
  `success_metrics`(숫자/판정 기준)·`scope_out`(제외 범위)를 뒀다.
- 기획→개발 번역 강화: 개발 REQ 후보는 제목만이 아니라 수용 기준·
  제외 범위·예외/오류 조건·`source_requirements`를 함께 제안해
  승인받으며, 기획 성공 지표·정책이 개발 수용 기준으로 옮겨진 대응을
  표시한다.
- 스펙 확정 게이트: 구현 착수 전 req_check+Grill Me로 수용 기준·제외
  범위·예외 조건·기획 근거 연결과 기획 명확성을 통과해야 구현을
  시작하고, 통과 못 하면 간이/심층 인터뷰로 되돌린다. TDD 모드 선택은
  이 게이트에서 묻는다.
- req_check 결정적 검사 추가: 기획 REQ 목적·성공 지표·제외 범위 누락
  P1, 개발 REQ 제외 범위 누락 P2, 모호 표현 키워드 탐지 P2. Grill Me에
  기획 명확성 판정(목적 한 문장·측정 가능한 성공 지표·제외 범위)을
  추가했다. 새 필드는 SRS·작업 원장까지 전파된다.
- 구현 방식 선택도 같은 게이트에서 TDD 모드 선택과 함께 묻는다.
  구성 인터뷰에서는 묻지 않고 기본값 `interactive`(일반 구현, 선권고)와
  `implementation.mode_confirmed: false`(미확정)를 seed에 두며, 생성
  문서에 "구현 착수 전 확인 — 구현 방식 선택" 안내를 남긴다. 랄프
  루프(`ralph`)는 반복마다 에이전트를 새로 실행해 토큰 소모가 훨씬
  크다는 경고를 선택지 설명에 반드시 표시하고, 고르면 진행 상황 보고
  주기도 그 자리에서 물어 `implementation.ralph_report_interval`
  (--report-every 값)에 기록한 뒤 시작 전 예상 토큰 소모·보고 주기·
  중단 방법을 안내해 진행 여부를 한 번 더 확인한다. 선택 후
  `mode_confirmed: true`로 재렌더하며, 기존 seed에 `mode` 값이 있고
  `mode_confirmed`가 없으면 확정으로 보고 다시 묻지 않는다. 확정된
  방식은 생성 문서 검증 절과 policy.json에 기록되고, 구버전 policy에
  implementation이 없어도 doctor는 불일치로 보지 않는다. 랄프 실행
  자체와 PR 단계 연동은 유지한다.
- 기획의도→개발 상세화 검토(필수 6건·권고 6건) 반영. 기획 REQ에
  `journey`·`policy_rules`·`approver` 기록 필드를, 개발 REQ에
  `exceptions`(예외/오류 조건)·`planning_trace`(기획→개발 대응)·
  `priority_rationale`를 추가하고 SRS·tasks·스냅샷·대시보드 상세
  패널까지 전파한다. req_check 게이트 강화: 측정 불가 성공 지표,
  개발 예외 조건 누락, 열린 질문(`open_questions`) 잔존,
  `depends_on` 참조·순환 오류를 P1로, 승인자·priority 누락과
  "없음" 단독 제외 범위·예외 조건, 정책 신호 있는데 `policy_rules`
  없음을 P2로 알린다. 간이 인터뷰 결과는 경량 기획 REQ로 기록하는
  것을 원칙으로 하고, 순서를 기획 인터뷰 → 개발 후보 번역 → 기획 외
  5개 관점 대표 질문으로 고정했으며, 기존 스펙 의도 명확성 판정
  체크리스트(왜/누구/성공 기준/정책/승인 인용 항목 수)와 "항목:
  스펙 위치" 인용 기록, 비기능 측정 기준·REQ ID 표기 관행, 가정
  검증 시점 표기와 Grill Me 가정 반박 질문을 추가했다.
- 리워드 해킹 검증 추가: `scripts/reward_hack_check.py`가 git diff
  기준으로 테스트 파일·케이스 삭제, skip/xfail 추가, assert 약화와
  통과 기준 파일(verify.sh·harness-seed.yaml·spec-seed.yaml·
  .harness/policy.json·훅/설정) 변경을 P1로 막고, 수용 기준 예시 값
  하드코딩·예외 삼키기·TODO/stub은 P2로 경고한다. 정상 테스트
  추가·수정은 허용하고, 사람 승인 시 `--allow-test-change`로 낮춘다.
  랄프 루프는 반복 전후 스냅샷으로 같은 검사를 자동 실행해 P1이면
  완료 처리하지 않고 결과를 reviewer 프롬프트에 전달하며, 게이트
  해시 검사 대상에 seed·policy를 추가했다. 생성 reviewer.md에
  리워드 해킹 점검 절을 넣고, 구현과 다른 세션의 독립 검증 절차와
  기계 검사의 한계를 문서화했다.
- 테스트 327개 (v0.9.8 신규 55개 포함).

## 0.9.7 — 2026-12-18

대시보드 세션 시작 자동실행을 제거하고, 요구사항 상세 패널을 추가했다.

- SessionStart 대시보드 자동 최신화·자동 열기를 제거했다.
  `dashboard_on_start_template.py`를 삭제하고, 양쪽 호스트 훅 배선과
  인터뷰의 대시보드 동작 선택지, 자동 열기 동의 게이트
  (`dashboard_on_start_consent`)를 없앴다. 대시보드 생성 자체
  (`pm_report.py --html` 수동 생성)와 탭·그래프, 세션 시작 잔소리는
  유지한다.
- 구버전 seed/policy의 `pm.dashboard_on_start`·
  `dashboard_on_start_consent`는 값과 무관하게 읽되 무시하고 WARN으로
  정리를 안내한다 (오류 아님, policy에 다시 기록하지 않음).
- 기존 프로젝트에 이미 생성된 `scripts/dashboard_on_start.py`와
  SessionStart 배선은 재렌더/doctor가 잔존으로 감지해 안내한다.
  스크립트는 자동 삭제하지 않으며(doctor FAIL, 수동 삭제 후 재렌더),
  하네스 훅 배선은 재렌더 병합으로 제거돼 자동실행이 멈춘다.
- 대시보드 상세 패널: 모든 탭(개요·개발·PM·품질·변경 이력·그래프)에서
  REQ 행/노드를 선택하면 같은 상세 패널이 열려 제목, 종류(기획/개발),
  상태, 담당, 기한, 마일스톤, 수용 기준, 연결된 기획/개발 REQ,
  문서·PR 링크, 차단 사유(`blocked_reason`) 등 원장에 있는 필드만
  표시한다 (없는 필드는 표시하지 않음). 키보드(Enter/Space)로 열고
  닫기 버튼·Esc로 닫으며, 상세 본문은 이스케이프해 서버 렌더링하고
  외부 참조는 없다. 변경 이력의 삭제된 REQ도 스냅샷 필드로 상세를
  볼 수 있다.
- 테스트 262개 → 272개 (자동실행 전용 테스트 3건 제거, v0.9.7 테스트
  13건 추가, 나머지는 새 동작으로 수정).

## 0.9.6 — 2026-12-18

기획자 인터뷰 기능을 추가했다.

- 요구사항 생성 시작 시 기획 요구사항인지 개발 요구사항인지 먼저
  선권고로 정한다. 기능·사용자 경험·정책 결정은 기획, 기술 구현·제약은
  개발로 기록한다(`requirement_kind: planning|development`).
- 기획 요구사항은 문제 정의, 대상 사용자, 사용자 여정·시나리오, 핵심
  가치와 성공 지표, 정책·예외 규칙, 화면·흐름, 우선순위와 범위 제외,
  이해관계자 승인을 대표 질문·선권고 인터뷰로 확정한다.
- 기획 항목마다 개발 REQ 후보를 제안해 승인받아 등록하고, 개발 REQ의
  `source_requirements`와 `derived_from`에 기획 REQ ID를 연결한다.
  종류와 연결은 요구사항/SRS/tasks/스냅샷과 대시보드 그래프에 전파된다.
- 기획/간이 인터뷰는 기존 스펙이 없는 경우에 한다. 기존 스펙이 있으면
  기획 의도는 스펙에서 읽고, 부족한 부분만 대표 질문으로 보완한 뒤
  개발 요구사항으로 이어간다. 기존 스펙이 있어도 기획 의도가 명확하지
  않으면 간이 인터뷰와 심층(전체 기획) 인터뷰 중 선택하게 하고,
  스펙에서 읽힌 부분은 다시 묻지 말고 불명확한 부분만 질문한다.
  선택지와 선권고를 제시하되 가정으로 넘어가는 경로는 없다.
- 기존 스펙이 없는 상태에서 개발 요구사항으로 시작했더라도 왜 만드는지,
  누구를 위한 것인지, 성공 기준이 없거나 약하면 전체 기획 인터뷰와
  간이 기획 인터뷰 중 하나를
  고르게 한다. 간이 기획 인터뷰는 왜/누구/성공 기준만 대표 질문
  2~3개로 짧게 묻는다. 아무것도 안 하고 가정으로 넘어가는 경로는
  두지 않는다.
- Grill Me와 `req_check.py`가 대응 개발 REQ가 없는 기획 REQ, 근거 없는
  개발 REQ, 잘못된 종류/연결 ID를 점검한다. 종류 필드가 없는 기존 REQ는
  개발 요구사항으로 취급한다.
- 테스트 251개 → 262개.

## 0.9.5 — 2026-12-18

Codex 점검 결과 검토의 반영 목록 2건을 수정했다. 보류 항목(Stop 훅
bash 의존 제거, 실제 Codex 세션 재검증, 검증 환경 PATH 정리)은
건드리지 않았다.

- doctor 훅 명령 실행 프로브: Claude Code·Codex 훅 명령의
  `python3`/`python`과 `bash`를 PATH 존재 여부가 아니라 실제로
  실행해 종료 코드와 버전을 확인한다. 깨진 shim, Python 3.8 미만,
  Windows WSL bash 런처를 경고한다. 생성 파일에는 머신별 절대 경로를
  박지 않아 공유 산출물 이식성을 유지한다.
- Windows 전제 명시: `python3` 별칭이 실제 Python 3.8+로 실행되어야
  하고 PATH에 Git Bash의 `bash`가 필요함을 README·SKILL·가이드·
  체크리스트에 기록했다.
- Windows 테스트 2건의 `WARN 0` 단언을 `FAIL 0` 기준으로 바꿔
  의도된 sandbox WARN을 허용했다.
- 테스트 242개 → 251개.

## 0.9.4 — 2026-12-18

Claude Code 검증 결과 검토에서 필수 2건과 권고 3건을 반영했다.
보류 항목(PR dry-run preflight, 헤드리스 seed 출력, 승인 기록 CLI,
Windows headless 감지, 훅 래퍼, symlink CI)은 건드리지 않았다.

- 필수: Windows 기본 콘솔(cp949)에서 em dash 등 출력이
  UnicodeEncodeError로 죽던 문제를 공통 처리했다. 모든 CLI 진입점
  (`ensure_python_version` 경유)과 생성 훅·생성 스크립트 템플릿이
  stdout/stderr를 UTF-8로 재구성한다. `PYTHONIOENCODING=cp949`
  회귀 테스트를 추가했다.
- 필수: traceability 계약 정정. 원장은 사람이 행을 채우는 구조라
  render가 새 REQ 행을 자동 등록하지 않음을 문서·생성 헤더에 명시하고,
  spec-seed REQ와 원장 행이 어긋나면 doctor가 WARN, req_check가
  P2로 알린다. 자동 동기화 구현은 하지 않았다.
- 권고: doctor sandbox 보고를 "설정 반영"으로 좁히고 실제 강제
  여부와 구분했으며, Windows에서는 미활성 가능성과 대안을 경고한다.
- 권고: 대시보드 자동 열기가 서브프로세스 종료 코드를 확인하고,
  실패하면 성공으로 보고하지 않는다.
- 권고: doctor가 훅 명령의 Python 해석 가능 여부를 점검해
  python3 별칭이 없으면 경고한다.
- 테스트 231개 → 242개.

## 0.9.3 — 2026-12-17

세션 시작 잔소리 기능 추가.

- `pm.nag_on_start`(off/summary/detail, 선권고 summary) 인터뷰 선택지:
  Claude Code/Codex 양쪽 SessionStart 훅에서 기한 초과·장기 차단(3일
  이상)·담당 미정·기한 임박을 텍스트로 상기시킨다. summary는 건수와
  가장 오래된 항목·다음 행동 한 줄, detail은 항목 목록까지 출력한다.
- 대시보드 자동 실행(`pm.dashboard_on_start`)과 독립적으로 켜고 끈다.
  구버전 seed에 필드가 없으면 summary가 기본이며, 텍스트 출력만이라
  자동 열기와 달리 동의 게이트가 필요 없다.
- 데이터는 기존 tasks.yaml/spec-seed.yaml 원장을 재사용하고 새 데이터
  파일을 만들지 않는다. 해당 항목이 없거나 원장이 없으면 무출력,
  실패해도 세션 시작을 막지 않는다(항상 exit 0, UTF-8 출력 보장).
- seed/policy 기록과 doctor 검사(스크립트 존재·모드·양쪽 호스트 훅
  배선·의미 대조)를 추가했다. 테스트 222개 → 231개.

## 0.9.2 — 2026-12-17

버전 체계 조정. 아직 정식 버전이 아니라 0.9점대로 내렸다.
기능 변경은 없고, 구 1.7.2와 동일하다. 아래 1.7.2 이하 항목은
구 버전 체계의 역사 표기로 그대로 유지한다.

## 1.7.2 — 2026-12-17

개발 방법론 최소 보강 (절차 추가 없이 개념 연결만).

- ATDD 명시: Interview Me에서 정하는 수용 기준이 곧 합격 기준(ATDD)이고
  Grill Me·req_check·리뷰가 그 기준으로 판정한다는 점을 README/SKILL/
  references에 명시했다.
- BDD 선택 안내: 행동 시나리오가 중요한 프로젝트는 수용 기준을
  Given-When-Then으로 쓰고 필요하면 실행 가능한 BDD 도구를 선택적으로
  붙일 수 있다. 도구 강제·기본 설치는 하지 않는다.
- 방법론 관계 한 줄: SDD가 뼈대, TDD는 모드 선택, ATDD는 수용 기준,
  BDD는 선택, DDD는 경계·계약 수준, FDD는 REQ 단위와 겹쳐 별도 절차
  없음을 README/SKILL에 적었다.

## 1.7.1 — 2026-12-16

P2 선별 7건 + 문서 잔차 시정.

- frontmatter 주입 차단: agent role/skill purpose의 개행·제어문자를
  접어 `tools: Bash` 같은 권한 필드 위조를 막는다.
- 위험 조합 게이트: autonomy=auto + bypass=disposable-only +
  network=allow 조합은 network-allow·bypass-permissions 구조화 위험
  수용 없이는 렌더를 거부한다.
- YAML 앵커 확장 바이트 상한(4MiB)과 중복 키 거부. 노드 수가 적어도
  큰 문자열 별칭 반복으로 수십 MB로 부푸는 입력을 막는다. 내장
  파서·생성 템플릿 복사본도 같은 기준이다.
- doctor가 하네스가 레포 하위 폴더에 있어 Codex 훅 경로가 어긋나는
  경우를 FAIL로 감지한다.
- `.new` 제안이 미적용인 렌더에서는 spec 스냅샷 기준선을 이동하지
  않는다. 적용 후 재렌더에서 갱신된다.
- 대시보드 표시 필드(links/doc_url/pr_url/blocked_since/tests/verify/
  tdd_evidence/derived_from)가 tasks.yaml·스냅샷 산출물에 전파된다.
- req_check 거짓 안심 제거: 빈 acceptance 키·거절된 제안만으로 관점
  신호가 통과하지 않고, 존재하지 않는 날짜(예: 2026-02-30)를 거부한다.
- 문서 잔차 동기화: README 여섯 관점 표기, 패키지 버전 표기, 스키마
  PM/대시보드 필드 누락을 고쳤다.

## 1.7.0 — 2026-12-16

v1.6.1 전체 리뷰 P1 9건 시정.

- 거부한 `.new` 제안이 다음 렌더에서 원본을 덮어쓰는 경로를 막았다.
  거부된 제안은 manifest에 사용자 파일 해시를 기록하지 않고, 거부
  기록이 있는 파일은 생성 스크립트·이전 생성물·병합 등 어떤 직접
  갱신 경로로도 덮어쓰지 않으며 제안이 달라지면 `.new`로 다시 제안한다.
- 랄프 루프가 게이트 변조를 감지한다. 반복 시작 시 verify.sh·보호
  훅·settings·Codex 설정 해시와 작업 원장 스냅샷을 고정하고,
  에이전트/리뷰어/verify 실행 뒤 달라졌으면 완료로 처리하지 않고
  중단한다. 원장은 루프만 기록한다.
- 보호 훅 fail-closed 강화: tool_input 형식 오류는 차단(exit 2)하고,
  매처에 MultiEdit·Grep·Glob를 추가했다. Grep 재귀 검색 범위 안에
  보호 파일이 있으면 차단하고, `.envrc`를 비밀 파일로 취급하며,
  명령명 대소문자 변형(CURL/RM)과 `rm -R` 동의어를 차단한다.
- Stop 훅이 reports 디렉터리뿐 아니라 hook-last.log·
  .verify-signature 파일 자체의 symlink 실경로도 검사해 프로젝트 밖
  파일을 덮어쓰지 않는다.
- 랄프 `--commit` 범위 제한: 루프 시작 전부터 dirty였던 경로와 비밀
  파일(*.pem/*.key/id_rsa/credentials 등)은 커밋하지 않는다.
- doctor가 "추가된" 위험 설정을 잡는다: allowlist 밖 추가 MCP 서버
  (.mcp.json·config.toml), 정책에 없는 추가 settings allow, Codex
  writable_roots 추가, seed allowlist가 있는데 .mcp.json이 삭제된
  경우를 FAIL로 보고한다. 렌더 시점에 보존된 사용자 allow/MCP는
  policy.json preserved에 기록해 통과시킨다.
- 담당/마일스톤이 리터럴 `(미정)`이어도 대시보드 그래프 생성이
  크래시하지 않는다.
- 커버리지 도구 sitecustomize 템플릿의 이스케이프 오류를 고쳐
  측정이 다시 동작한다.
- 파일럿 체크리스트를 v1.7.0 기준으로 갱신했다 (탭·그래프·P1 시정
  검증 항목, 테스트 수 동기화).

## 1.6.1 — 2026-12-16

대시보드 그래프 뷰 탭 추가.

- HTML 대시보드에 그래프 탭을 추가했다 (개요/개발/PM/품질/변경 이력/
  그래프, 기존 탭·키보드 이동·해시 딥링크 유지). REQ·마일스톤·담당자
  노드와 REQ-마일스톤, REQ-담당자, REQ-derived_from 엣지를 인라인
  SVG로 그린다. derived_from은 자유 텍스트 출처이므로 실제 REQ ID와
  일치할 때만 REQ 간 연결로 그리고, 나머지는 노드를 만들지 않고
  선택 상세에만 남긴다. 연결이 하나도 없는 REQ는 추적 끊김(고아)으로
  구분 표시한다.
- 결정적 열 배치(마일스톤 | REQ | 담당자, 같은 데이터면 같은 배치),
  노드 드래그, 배경 팬, 확대/축소(버튼·휠), 검색, 타입 필터, 호버·
  포커스 시 연결 강조, 노드 선택 시 상태·담당·기한·링크 상세 패널을
  지원한다. JS가 꺼져도 그래프는 표시되고 상호작용만 비활성이며
  안내를 남긴다. 노드가 400개를 넘으면 결정적 순서로 잘라내고
  경고를 표시한다 (성능 보호).
- 디자인 규칙 유지: 무채색 위주 + 강조색 1개(상태 색만 예외),
  그라데이션·과한 둥근 모서리·두꺼운 그림자·이모지 금지,
  tabular-nums, 빈 상태·긴 제목 말줄임. 외부 참조 0, 사용자 문자열
  이스케이프(SVG 텍스트 포함), 위험 스킴 링크 차단을 유지한다.
  JSON에는 graph(노드·엣지·고아 목록·상한 여부)가 추가됐고 기존 키는
  그대로다.

## 1.6.0 — 2026-12-16

대시보드 탭 구조와 역할별 보기 (개발·PM·품질).

- HTML 대시보드를 개요/개발/PM/품질/변경 이력 탭으로 나눴다 (기본 개요,
  키보드 화살표·Home/End 이동, 해시 딥링크). 개발 탭은 오늘 할 일
  (기한 초과·차단·임박)과 담당자 필터, REQ 문서/PR 링크를, PM 탭은
  마일스톤 남은 가중치·잔여 일수·차단 기간(며칠째)을, 품질 탭은 REQ별
  수용 기준·테스트·verify 연결·TDD 증거 유무를, 변경 이력 탭은 스냅샷
  대비 최근 변경 요약을 보여준다.
- 디자인 규칙 적용: 무채색 위주 + 강조색 1개(상태 표시 색만 예외),
  그라데이션·과한 둥근 모서리·두꺼운 그림자·이모지 금지, tabular-nums,
  상단 요약 숫자 4개, 빈 상태·스켈레톤·긴 텍스트 말줄임. 외부 참조 없는
  단일 파일 원칙을 유지해 React/Tailwind CDN 없이 같은 시각 언어를
  인라인 CSS/JS로 구현했다 (아이콘은 인라인 SVG 선 굵기 1.5 통일).
- REQ 선택 필드 추가 (기존 파일 호환): `links: {doc, pr}`(또는
  `doc_url`/`pr_url`), `blocked_since`, `tests`/`verify`, `tdd_evidence`.
  없으면 표시하지 않고, 링크는 http(s)·상대 경로만 허용한다. TDD 모드는
  harness-seed `verification.tdd`를 읽는다. JSON에는 마일스톤
  남은 가중치·잔여 일수, 차단 기간, 품질 집계가 추가됐고 기존 키는
  그대로다.

## 1.5.4 — 2026-12-16

Windows 실검증 마지막 1건 실수정 + Python 최소 버전 확정.

- 랄프 루프 프롬프트 전달: 여러 줄 프롬프트를 argv로 넘기면 Windows
  `.cmd` 래퍼(npm `codex.cmd` 포함)의 `%*`가 첫 줄에서 잘라먹는 문제를
  고쳤다. 기본 `--prompt-mode stdin`으로 stdin 전달(codex `exec -`,
  claude `-p` stdin 읽기)하고, 임시 파일 경로를 `HARNESS_PROMPT_FILE`
  환경변수로도 제공한다(이중 경로, 실행 후 정리). `file` 모드는 파일로만,
  `argv` 모드는 기존 방식이며 여러 줄 프롬프트에서 .cmd 잘림 경고를 낸다.
  커스텀 `--agent-cmd`도 기본은 stdin으로 받는다.
- Python 최소 버전 3.8 확정: 실제 하한은 `shlex.join`(3.8)이며
  tomllib(3.11)는 선택적 폴백이라 하한을 올리지 않는다. 모든 스크립트
  진입점(생성 템플릿·보호 훅 포함)이 미달 시 한국어 안내와 함께 종료하고,
  doctor는 Python 버전을 검사해 미달 시 FAIL로 보고한다.

## 1.5.3 — 2026-12-16

Windows 실검증 3차 지적 시정. 핵심 기준(doctor FAIL 0·멱등·Windows
줄바꿈/인코딩)은 통과했고, 남은 5건을 고쳤다.

- verify 셸 해석: ralph 루프와 Stop 훅이 `HARNESS_VERIFY_SHELL` 명시 >
  Git Bash > PATH의 bash > sh 순으로 셸을 고르고, WSL 런처
  (`system32\bash.exe`)는 Windows 경로 스크립트를 실행하지 못해
  제외한다. 적합한 셸이 없으면 Git Bash 설치나 환경변수 지정을
  안내하고 종료한다(verify 건너뛰고 성공 처리 금지).
- 테스트 목 인코딩: 목 본문 문자열 안 `open()`까지 전수 검사해
  encoding="utf-8"을 고정했다(cp949에서 em-dash 인코딩 실패 방지).
- 테스트 목 인자 기록: gh/codex/claude .bat 목의 echo 인자전개 방식을
  python 헬퍼 기록으로 바꿔 cmd 특수문자에서도 기록이 깨지지 않게 했다.
- TDD: Windows 3차 테스트 12개를 먼저 실패 확인한 뒤 수정했다.

## 1.5.2 — 2026-12-16

Windows 실검증 2차 지적 시정. 체크리스트 핵심 기준(doctor FAIL 0·멱등,
Windows 항목)은 충족됐고, 남은 실패를 고쳤다.

- 실버그: ralph_loop `--agent-cmd`를 Windows에서 posix=False로 나눠
  백슬래시 경로(C:\\Users\\...)가 깨지지 않게 했다. 따옴표 포함
  공백 경로도 처리한다.
- 실행 파일 해석: Windows CreateProcess가 PATHEXT(.bat/.cmd)를 찾지
  못해 gh/codex 목과 npm shim이 실행되지 않던 문제를, ralph·create_pr·
  sync_issues·dashboard 스크립트가 shutil.which로 실제 경로를 찾아
  실행하게 고쳤다.
- 테스트 이식성: 텍스트 open 전수에 encoding="utf-8" 고정(cp949 저장
  방지), 대시보드 열기 명령을 HARNESS_DASHBOARD_OPEN_CMD 환경변수로
  주입 가능하게 해 Windows cmd 내장 start 없이도 테스트할 수 있게 하고,
  테스트 파일 핸들 누수를 닫았다.
- TDD: Windows 2차 테스트 9개를 먼저 실패 확인한 뒤 수정했다.

## 1.5.1 — 2026-12-16

Windows 실검증(Claude)에서 발견된 문제 시정.

- 생성 파일 줄바꿈 LF 고정: 렌더러·템플릿의 모든 텍스트 쓰기에
  `newline="
"`을 적용해 Windows에서 CRLF로 변환되지 않게 했다.
  policy.json만이 아니라 CLAUDE.md/AGENTS.md/settings/hooks/verify.sh/
  스크립트/스펙 문서/PM 보고/issue-map 등 전 쓰기 경로가 대상이다.
  verify.sh 등 셸 스크립트의 CRLF 실행 오류도 함께 막는다.
- policy.json manifest 해시를 인메모리 문자열이 아니라 디스크 바이트
  기준(sha256_file)으로 기록해 Windows에서 doctor가 매번
  "manifest 드리프트" FAIL을 내던 문제를 고쳤다.
- 테스트 이식성: 모든 테스트 subprocess에 `encoding="utf-8"`과
  자식 출력 UTF-8 고정(PYTHONIOENCODING)을 적용해 한국어 로케일
  Windows(cp949)에서 디코딩 오류가 나지 않게 했다. 생성 스크립트의
  subprocess 텍스트 출력도 UTF-8로 고정했다.
- 환경 제약: symlink 테스트는 권한(Windows 개발자 모드/관리자)이
  없으면 실패가 아니라 사유를 명시하고 skip한다. codex/gh/열기 명령
  목에 Windows용 .bat를 함께 만들어 실제 설치 여부와 무관하게 동작한다.
- TDD: Windows 시정 테스트 6개를 먼저 실패 확인한 뒤 수정했다.

## 1.5.0 — 2026-12-16

보안 보완. 개발은 TDD로 진행해 새 테스트 36개(`tests/test_v150_security.py`)를
먼저 작성해 실패(red: 23 failures + 2 errors)를 확인한 뒤 구현해
통과(green)시켰다 (기존 109개 유지, 총 145개, 커버리지 81.4% (4668/5732)).
파일럿 단계 표기는 유지한다 (트리거 실세션 미실측).

- **YAML 입력 상한** (`scripts/_yaml_guard.py` 신설): 모든 YAML 로딩 경로
  (validate/render/doctor/render_specs/req_check/ralph_loop, 생성되는
  pm_report/sync_issues의 내장 로더, create_pr 원장 리더와 k8s 정책
  체커의 파일 크기 검사)에 크기 1MiB·중첩 깊이 64·항목 수(앵커/별칭
  확장 후) 100,000개·문자열 100,000자 상한을 적용한다. billion laughs류
  앵커/별칭 폭주와 자기 참조 앵커는 확장 규모를 펼치지 않고 세어 한국어
  오류로 거부한다. `_yaml_lite` 폴백도 같은 상한을 적용하고, 생성
  스크립트 템플릿은 단독 실행이라 같은 검사를 내장 복사본으로 갖는다
  (PyYAML 없는 환경에서는 앵커/별칭/병합 키를 명시 거부).
- **승인 외부 증거 게이트** (`interview.approval_evidence`): seed 안 승인
  기록만으로는 증거가 부족하므로 git-commit/pr/codeowners 참조를 연결한다.
  `pr.automation: auto-merge` 또는 `pm.mode: full`이면 없으면 거부
  (구버전 seed도 동일, `--force` 우회 불가), 그 외에는 없으면 WARN
  (doctor WARN). full 스펙 렌더는 spec `approval.evidence` 또는
  harness-seed `interview.approval_evidence` 중 하나면 된다. 형식만
  검사하며 참조 실재는 사람이 대조해야 한다.
- **자동 실행 동의 기록** (`pm.dashboard_on_start_consent: explicit`):
  세션 시작 자동 열기(update-open)는 명시 선택 기록이 없으면 doctor
  WARN이다. `init_seed.py` 초기값은 열지 않는 `update`로 바꾸고, 구버전
  seed에 필드가 없으면 `update`로 낮추는 기존 동작은 유지한다.
- **MCP 공급망** (`mcp.registry`): 사내 미러 https URL만 허용한다
  (자격증명·쿼리·프래그먼트·http 거부). 지정하면 Claude `.mcp.json`과
  Codex config.toml 양쪽 npx 설정에 `--registry`로 반영하고 policy.json에
  기록하며, doctor가 설정에서 registry가 빠졌는지 대조한다. 서버별
  `--registry` 명시는 존중한다. 없으면 렌더/doctor가 npx 자동 설치·
  무결성 미검증을 경고한다.
- **보호 훅 우회 보강**: 생성 훅이 따옴표/이스케이프 분할, 서브셸·그룹·
  함수·케이스, 환경변수 경유, 래퍼(sudo/env/command/exec/eval/timeout/
  nice/xargs/find -exec/busybox/setsid/컨테이너 exec 등), bash -c,
  셸 here-doc/here-string, 프로세스 치환 echo 리터럴, 인코딩 파이프
  (base64 -d | sh)까지 검사한다. echo/printf 인자, git commit/tag 메시지,
  which/command -v, mycurl, cat here-doc 본문 같은 오탐은 통과를 유지한다.
  인터프리터 경유·스크립트 파일 내용·알 수 없는 치환 결과 실행은 훅
  한계로 생성 파일과 문서에 명시했다.
- 예제 seed에 approval_evidence·dashboard 동의·registry 예시를 추가해
  정상 예제가 doctor WARN 없이 통과하게 했고, README/SKILL/references에
  신뢰 경계·자동 실행 동의·승인 증거·MCP 공급·훅 한계·doctor 한계를
  동기화했다. 버전 표기를 1.5.0으로 올렸다 (파일럿 단계 유지).
- 한계: approval_evidence와 동의 기록은 존재·형식만 검사하고, doctor는
  seed+policy+manifest 동시 변조를 탐지하지 못한다. 트리거·실세션 동작은
  여전히 미실측이다.

## 1.4.0 — 2026-12-16

요구사항 관점에 설계자를 여섯 번째 관점으로 추가. 개발은 TDD로 진행해
새 테스트 6개를 먼저 작성해 실패(red: 5 failures)를 확인한 뒤 구현해
통과(green)시켰다 (기존 103개 유지, 총 109개, 커버리지 74.9% 3969/5302).

- **설계자 관점 신설** (`references/perspective-expansion.md`): 개발자
  (구현 방법)와 구분해 구조 결정 중심 — 서비스/모듈 경계와 책임, 데이터
  소유권과 정합성 모델, 계약 호환성과 버전 전략, 확장성·병목, 결합도와
  의존 방향, 마이그레이션·점진 전환, ADR, 장애 격리, 일관성 수준 선택.
  대표 질문 2개(경계/데이터 소유, 계약 변경·호환성)와 확장 규칙 5개
  (다중 서비스, 공유 데이터, 트래픽 증가, 외부 의존, 구조 변경) 추가.
  질문 총량 가이드는 대표 질문 6~12개 + 제안 승인 1라운드로 갱신하고,
  문서의 관점 표기를 전부 여섯 관점으로 동기화했다.
- **절차 연결**: Interview Me·스펙 인터뷰/보강에 설계자 대표 질문과 확장
  제안을 반영하고, Grill Me 질문 뱅크에서 설계자를 종합 관점에서 독립
  관점으로 승격해 기존 관점과 중복되는 질문을 제거했다.
- **req_check 설계자 커버리지**: 경계·계약 호환·데이터 소유·ADR·
  마이그레이션 등 신호 부재를 P2 경고로 보고한다.
  `rejected_suggestions`의 perspective에 설계자(architect)를 허용했다
  (req_check와 render_specs 게이트 공통).
- 예제 spec-seed에 설계자 신호(경계·ADR)와 거절 기록 예시를 추가했다.
- 한계: 실제 인터뷰 품질은 실세션 미검증이며, req_check 커버리지는
  키워드 신호 검사라 신호가 있다고 구조 결정이 충분한 것은 아니다.

## 1.3.0 — 2026-12-16

요구사항 생성/스펙 보강을 다섯 관점(기획/개발자/인프라/품질/보안) 대표
질문과 확장 제안 방식으로 개선. 개발은 TDD로 진행해 새 테스트 5개를 먼저
작성해 실패(red: 4 failures + 1 error)를 확인한 뒤 구현해 통과(green)시켰다
(기존 98개 유지, 총 103개, 커버리지 74.9% 3968/5301).

- **`references/perspective-expansion.md` 신설**: 관점별 대표 질문 1~2개만
  frontier 라운드로 묻고(질문 총량 기본 5~10개 + 제안 승인 1라운드),
  답변 신호에서 파생 요구사항 후보를 만들어 먼저 제안하는 방식. 관점별
  확장 규칙 각 5개(총 25개), 선권고, 묶음/개별 승인·수정·거절 절차,
  미승인 후보 clarity 상한(가정 0.7) 명시.
- **기존 절차 연결**: Interview Me(requirement-create)를 세 관점 질문
  나열에서 다섯 관점 대표 질문+확장 제안으로 재구성(게이트 유지),
  스펙 인터뷰와 기존 스펙 보강에도 같은 방식 적용(보강 시 이미 답이 있는
  관점은 묻지 않음), Grill Me 질문 뱅크를 다섯 관점으로 확장하고 기존
  PM/기획/설계자와의 매핑 표 추가.
- **req_check 관점 커버리지**: 기획/개발자/인프라/품질/보안 신호 부재를
  관점별 경고(P2)로 보고. 기존 검사 유지, 휴리스틱 한계 명시.
- **spec-seed 필드**: REQ `derived_from`(확장 제안 출처)과 최상위
  `rejected_suggestions`(`{title, perspective, reason}`, 거절 기록이라
  다시 제안하지 않음) 추가. 선택 필드라 하위 호환되며, 형식 오류는
  req_check와 render_specs가 거부한다. 예제 seed에 파생 REQ와 거절
  기록 예시 추가.
- 한계: 파생 후보는 제안일 뿐 승인 전 확정 요구사항이 아니며, 실제
  인터뷰 품질(권고·후보 타당성)은 실세션 미검증이다.

## 1.2.0 — 2026-12-16

감리 지적 P0·P1·P2 시정. 각 시정은 감리 반례를 재현하는 실패 테스트를
먼저 확인(red)한 뒤 고쳐 통과(green)시키는 TDD 순서로 진행했고,
`tests/test_v120_audit.py`에 반례 테스트 23개를 추가했다 (기존 75개 유지,
총 98개).

### P0

- **doctor 무결성 강화**: seed 게이트 재검증(clarity 재계산, 게이트 차원
  최소, decisions 근거, 구조화 risk_acceptance, 승인자/승인일), 보호 훅·
  `verify.sh`·`create_pr.py`·`dashboard_on_start.py` 본문의 정책/템플릿
  기대값 의미 대조(manifest 해시를 함께 고쳐도 본문이 다르면 FAIL),
  manifest 항목 삭제/누락 FAIL(기대 파일 목록을 seed/policy에서 도출).
  의도적 수정은 기존 `.new`/`--reject` 거부 절차로 해소할 수 있다.
  변조 탐지 한계(seed+policy+manifest 동시 일관 변조 시 탐지 불가)를
  doctor 출력과 README에 명시했다.
- **symlink 쓰기 차단 일관 적용**: `.gitignore`, `.mcp.json`, render_specs
  산출물·스냅샷, pm_report `--write`/`--output`/`--html`, sync_issues
  issue-map, 백업, `.new`, policy/manifest, init_seed, ralph 원장/로그 등
  모든 쓰기 경로에 실경로(realpath) 프로젝트 포함 검사를 적용했다.
  프로젝트 밖 symlink는 한국어 오류로 거부하고, 내부 symlink는 허용한다.
  pm_report 절대경로 출력도 프로젝트 밖이면 거부한다.
- **승인·위험수용 구조화**: `risk_acceptance`는
  `[{target, accepted: true, reason}]` 구조화 항목만 인정한다
  (target: auto-merge/sandbox-off/deny-empty 등, reason 10자 이상).
  부정문·문자열 substring 통과를 막고, 구버전 문자열 리스트는
  마이그레이션 안내와 함께 거부한다 (하위 호환 없음 정책).
  `approver`가 비어 있으면 거부, `approved_at` 날짜 형식 검증과 미래
  날짜 거부, decisions rationale 10자 미만 거부를 적용했다.

### P1

- **보호 훅 보강**: 대소문자 비구분 비교(`.ENV`, `.SSH`), symlink 실경로
  확인, `rm --recursive --force` 긴 옵션, `bash -c`/`sh -c` 내부 명령
  재귀 검사를 추가했다. 오탐 케이스(`echo curl`, 커밋 메시지, `mycurl`)는
  통과를 유지한다.
- PM full에서 spec-seed가 없으면 doctor가 WARN이 아니라 FAIL을 낸다.
- **트리거 평가**: Claude Code/Codex 양쪽 호스트 실행 절차를
  `evals/trigger-cases.yaml`에 문서화했다. 실세션 없이 기록할 수 없는
  `results`는 비워 두고(`[]`, 미실측), README/SKILL 버전 옆에
  "파일럿 단계 — 트리거 실세션 미실측"을 표기했다. 가짜 결과는 기록하지 않았다.
- **SessionStart 기본값**: 신규 인터뷰 선권고는 `update-open`을 유지하되,
  구버전 seed에 `dashboard_on_start`가 없으면 기본을 `update`(최신화만)로
  낮추고 렌더/doctor가 업그레이드 고지 문구를 출력한다. 인터뷰 선택지
  설명을 동기화했다.

### P2

- **req_check 정밀도**: 유사 중복·scope 충돌의 부분 겹침 심각도를 P2로
  하향하고(완전 포함/고유사도만 P1), 동의어 정규화(생성/등록 등)와
  부분 겹침 탐지를 보완했다. 숫자 토큰만 있는 수용 기준과 단위 없는
  맨숫자+모호 표현을 탐지한다. 오탐/미탐 케이스를 테스트로 고정했다.
- **커버리지 측정 도입**: `scripts/coverage_report.py` 신설. coverage.py
  없이 표준 라이브러리 trace 방식(sitecustomize + `sys.settrace`)으로
  테스트 서브프로세스까지 수집한다. 현재 수치(98개 테스트, 템플릿·생성
  사본 제외): 합계 74.7% (3902/5222), render_harness 91.6%,
  doctor 79.7%, _gate 80.3%, req_check 81.4%.
- README 대시보드 호스트 표기를 Claude/Codex 양쪽으로 정정하고, 생성
  스크립트 docstring(dashboard_on_start 등)을 동기화했다.

### 남은 한계 (미검증)

- 트리거 실세션(Claude Code/Codex) 미실측 — 파일럿 단계 표기 유지.
- 실제 gh/PR·GitHub Issues 실환경, 실제 Codex 훅 동작은 목·단위 테스트만
  검증했다.
- doctor 변조 탐지는 seed+policy+manifest 동시 일관 변조를 탐지하지 못한다.

## 1.1.0 — 2026-12-16

### 요구사항 생성(Interview Me) / 적합성 점검(Grill Me)

- PM·기획·설계자 관점 검토로 공백을 확정했다: 전체 스펙 신규 인터뷰와
  구조 누락 점검(audit_spec), PM 필드·보고·변경 이력은 있었으나, 기존
  스펙에 요구사항 1건을 추가하는 증분 생성 절차와, 기존 요구사항이 지금도
  적합한지 반박하며 추가 항목을 식별하는 절차가 없었다. REQ 단위의
  KPI·의존성·예외 정책·계약 호환성·마이그레이션/롤백도 비어 있었다.
- `references/requirement-create.md` 신설: 질문마다 권고안·대안·이유를
  먼저 제시해 승인/수정/거절로 확정하는 선권고 인터뷰. 시작 전 기존 REQ와
  중복·충돌(scope_out 포함) 확인, 문제·사용자·범위·수용 기준 게이트,
  PM(가치·KPI·우선순위·마일스톤·담당/기한·의존성)·기획(흐름·예외·정책·
  범위 제외)·설계자(계약·데이터 소유·보안·비기능·마이그레이션) 세 관점.
  산출은 spec-seed REQ 추가와 결정·가정·미결 기록, 재렌더로
  tasks/traceability/스냅샷 변경 이력 연결.
- `references/requirement-grill.md` 신설: 요구사항이 틀렸다고 가정하고
  세 관점에서 반박하는 질문 뱅크, 발견 항목 P0/P1/P2와 근거 위치,
  REQ별 판정(적합/보완 필요/재검토)과 추가 항목 목록 산출. 점검만으로
  문서를 고치지 않고 P0/P1은 Interview Me로 승인한 것만 반영한다.
- `scripts/req_check.py` 신설: spec-seed 휴리스틱 점검(ID 중복, 제목 유사
  중복, scope_out 충돌, 수용 기준 없음/측정 불가 표현, must REQ PM 필드
  누락, 문제·사용자·범위 누락, 비기능·보안·데이터·KPI 신호 부재).
  마크다운/JSON 보고, 발견 시 exit 1, 입력 오류 exit 2(한국어 메시지).
  audit_spec(구조 누락)과 역할 구분을 문서화하고 휴리스틱 한계를 출력에 명시.
- SKILL.md 트리거 라우팅에 신규 요구사항 생성/적합성 점검을 추가하고,
  예제 spec-seed에 `success_metrics`(KPI) 예시를 넣었다. 트리거 평가
  acceptance에 두 문구를 추가했다.
- 개발은 TDD로 진행했다: req_check 동작과 문서 존재·트리거 문구 테스트를
  먼저 작성해 실패(red)를 확인한 뒤 구현해 통과(green)시켰다.
- 한계: 인터뷰·반박 품질은 진행자 모델에 달려 있고 실제 세션 품질은
  미검증이다. req_check는 휴리스틱이라 적합성을 판정하지 못한다.

## 1.0.0 — 2026-12-16

### Codex 지원 (대상 호스트 targets)

- 인터뷰에서 대상 호스트를 묻는다: claude-code / codex / both(선권고).
  seed 최상위 `targets` 목록에 기록하고(`both`=[claude-code, codex]),
  validate가 빈 배열·알 수 없는 값·중복을 거부한다. `.harness/policy.json`에
  targets와 Codex 매핑을 기록해 doctor가 대조한다. 구버전 seed에 targets가
  없으면 claude-code만으로 간주해 기존 동작 그대로다. 예제 seed는 both,
  `init_seed.py` 템플릿에도 targets를 포함한다.
- SKILL.md 호스트 중립화: 스크립트 경로를 `$SKILL_DIR` 기준으로 찾는다
  (Claude `${CLAUDE_SKILL_DIR}` 또는 `.claude/skills/harness-interview`,
  Codex `.agents/skills/harness-interview` 또는 `~/.agents/skills/...`).
  설치 안내에 양쪽 경로를 병기하고 description은 양쪽 트리거를 유지한다.
- Codex 생성물(targets에 codex 포함 시): `AGENTS.md`(CLAUDE.md와 같은 공통
  본문 소스, 호스트 절만 다름), `.codex/config.toml`(autonomy→approval_policy,
  sandbox→sandbox_mode, network→network_access, MCP `[mcp_servers]` 변환.
  공식 확인된 키만 사용, 기존 파일은 병합 없이 `.new` 제안),
  `.codex/hooks.json`(SessionStart 대시보드, PreToolUse Bash|apply_patch
  보호 훅, Stop verify. deep merge로 사용자 훅 보존, 구조 충돌 시 `.new`.
  훅 경로는 git 루트 기준), `.agents/skills/`, 서비스별 `AGENTS.md`.
  Codex 에이전트/규칙 파일 형식은 공식 확인하지 못해 생성하지 않고
  AGENTS.md에 reviewer/전문가 역할을 기술한다.
- 보호 훅(`.claude/hooks/protect_paths.py`, 공통 위치)이 양쪽 입력을 모두
  처리한다: Claude Read/Edit/Write/NotebookEdit file_path와 Codex
  apply_patch 패치 본문의 파일 헤더, 양쪽 Bash. .env 차단은 양쪽에서 동작한다.
- Claude 생성물은 targets에 claude-code 포함 시 기존과 동일하다. both면
  양쪽 모두, 공통 파일은 한 벌만 만든다. codex만이면 CLAUDE.md·
  `.claude/settings.json`·`.claude/agents`·`.mcp.json`을 만들지 않는다.
  targets를 바꿔 재렌더하면 이전 호스트 잔존 파일은 자동 삭제하지 않고
  경고하며 doctor가 WARN을 낸다.
- 랄프 루프 `--agent claude|codex` 추가 (기본: seed targets 첫 항목,
  없으면 claude. codex는 `codex exec "<프롬프트>"`). `--agent-cmd` 직접
  지정이 우선한다.
- doctor가 targets별로 검사한다: AGENTS.md, config.toml TOML 파싱·매핑,
  hooks.json 파싱·훅 배선, CLAUDE/AGENTS 공통 본문 일치, policy 대조.
  한쪽만 선택했는데 다른 쪽 잔존 파일이 있으면 WARN이다.
- 한계: 실제 Codex/Claude 세션 실행은 미검증이다 (목·단위 테스트만).
  Codex 프로젝트 신뢰와 `/hooks` 훅 신뢰 승인이 있어야 훅이 동작한다.

### TDD 모드 (verification.tdd)

- 인터뷰 verification 라운드에서 TDD 모드를 묻는다:
  off / recommended(선권고) / required. seed `verification.tdd`에 기록하고
  validate 열거 검증, policy.json 기록, doctor 대조를 한다. 구버전 seed에
  없으면 off로 간주한다. 예제 seed는 recommended, init_seed 템플릿에도 포함.
- recommended: CLAUDE.md/AGENTS.md 가드레일·검증 절과 `.claude/rules`에
  테스트 선행 권고 문구, reviewer 점검 항목에 테스트 선행·실패 확인 기록
  확인을 포함하되 위반 시 경고 수준이다.
- required: 필수 규칙으로 쓰고, 테스트 선행 증거가 없으면 reviewer FAIL
  판정을 지시한다. 랄프 루프 프롬프트에도 단계(실패 테스트 작성→실패
  확인→최소 구현→통과→리팩터)와 기록 요구를 강제한다. verify.sh는 기존대로
  전체 테스트를 실행한다.
- off: TDD 문구를 생성하지 않는다 (기존 동작).
- 한계: 테스트 선행 여부는 사후 기계 검증이 완전하지 않아 커밋 순서·기록과
  reviewer 판정으로 보완한다.

## 0.9.0 — 2026-12-15

### HTML 대시보드 + 세션 시작 자동 최신화/열기

- `scripts/pm_report.py --html [경로]`(기본 `docs/pm-dashboard.html`,
  `--write`와 동시 사용 가능) 추가 (pm.mode basic/full). 단일 파일
  자급자족 HTML로 외부 CDN/폰트/이미지/스크립트 참조 없이 인라인 CSS와
  SVG/CSS 막대만 쓴다. 프로젝트명·생성 시각, 완료율 게이지(건수+우선순위
  가중), 상태별 색상 카드, 마일스톤별 진행 막대, 담당자별 표, 기한
  초과·임박·차단·미정 목록, 전체 REQ 표를 표시하고 빈 섹션은 '없음'으로
  적는다. 사용자 문자열은 전부 HTML 이스케이프하고, 상대 출력 경로는
  프로젝트 안이어야 한다 (밖이면 거부). 라이트/다크 모드
  (prefers-color-scheme)와 모바일 가로 스크롤을 지원한다.
  **생성 시점 기준이며 실시간이 아니다.**
- seed `pm.dashboard_on_start: update-open(기본, 선권고)|update|off` 추가.
  인터뷰 PM 모드 질문에서 함께 묻고, validate가 열거를 검증하며,
  `.harness/policy.json`에 기록해 doctor가 SessionStart 배선·생성
  스크립트와 대조한다. 구버전 seed에 없으면 `update-open` 기본값이라
  PM이 켜진 프로젝트는 재렌더 시 훅이 배선된다 (원하지 않으면
  `update`/`off`를 적고 재렌더).
- `update-open`/`update`면 프로젝트 `scripts/dashboard_on_start.py`를
  생성하고 `.claude/settings.json`에 SessionStart 훅으로 배선한다
  (기존 settings deep merge 규칙 유지, 다른 훅은 지우지 않음).
  세션 시작 시 대시보드를 재생성하고, `update-open`이면 플랫폼 열기
  명령(macOS `open`, Linux `xdg-open`, Windows `start`)으로 연다.
  헤드리스/원격(DISPLAY 없음, SSH, CI)에서는 열기를 건너뛰고 경로만
  출력한다. 원장이 없으면 조용히 건너뛰고, 어떤 실패도 세션 시작을
  막지 않게 항상 exit 0이다. `off`거나 pm.mode none이면 훅을 배선하지
  않는다. 매 세션 브라우저가 열리는 게 싫으면 `update`로 바꾸면 된다.

## 0.8.0 — 2026-12-15

### 요구사항 PM (선택, 파일 기반)

- 인터뷰에 새 차원을 만들지 않고 autonomy/team frontier 라운드에서 PM 모드를
  묻는다. 선권고는 `basic`이며, 모드 차이와 한계(파일 기반 보고, 실시간
  대시보드 아님)를 질문 시점에 고지한다.
- 모드: `none`(기본, 기존 동작) / `basic`(담당·기한·마일스톤·진행현황) /
  `full`(basic + 승인 게이트 + GitHub Issues 연동).
  seed에 `pm` 섹션 추가: `mode`, `report_path`(기본 `docs/pm-report.md`),
  `overdue_warn_days`(기본 3). 섹션이 없으면 `none`으로 취급돼 구버전 seed는
  기존 동작 그대로다. validate가 열거·타입·경로를 검증한다.
- PM 모드 결정 순서: spec-seed `pm.mode` > harness-seed `pm.mode`
  (render_specs의 `--harness-seed` 또는 프로젝트의 harness-seed.yaml) > `none`.
  `report_path`/`overdue_warn_days`는 spec-seed 값이 있으면 우선한다.
- spec-seed requirements 필드 확장: `owner`, `due`(YYYY-MM-DD),
  `milestone`, `estimate`(선택), `status`
  (`todo|in-progress|in-review|done|blocked`). 기존 priority/acceptance 유지,
  필드가 없으면 기존 동작이다. 날짜 형식·상태 열거·타입 오류는 거부한다.
  정책: basic/full에서 must 우선순위 REQ의 owner/due/milestone 누락은
  **경고만 하고 렌더는 진행**한다 (pm_report 미정 목록에 계속 표시).
- 작업 원장 연동: `render_specs --tasks`가 owner/due/milestone/priority/
  estimate/status를 tasks.yaml에 기록한다. 구버전 상태값 `pending`은 읽을 때
  `todo`로 매핑하고, 랄프 루프는 todo 항목만 집으며 PM 필드를 보존한다
  (in-progress/in-review는 건드리지 않음).
- 진행현황 보고: `pm.mode != none`이면 프로젝트 `scripts/pm_report.py`를
  생성한다 (render_harness/render_specs 모두). tasks.yaml/spec-seed/
  traceability를 읽어 상태별·담당자별·마일스톤별 건수, 완료율(건수 기준 +
  우선순위 가중 must=3/should=2/could=1), 기한 초과, 기한 임박
  (`overdue_warn_days` 이내), 차단, 담당/기한 미정 목록을 마크다운으로
  출력하고 `--json`, `--today`(기준일), `--write`(report_path 저장)를 지원한다.
- 변경 이력: render_specs가 `.harness/spec-snapshot.yaml`에 요구사항
  스냅샷을 저장한다 (이전 스냅샷은 `spec-snapshot.prev.yaml`로 보관).
  `pm_report.py --changes`가 추가/삭제/변경된 REQ(제목·우선순위·담당·기한·
  마일스톤·상태)를 표시하고, 스냅샷이 없으면 그 사실을 알린다.
- 승인 게이트(full): spec-seed `approval: {approver, approved_at, scope}`
  기록이 없으면 render_specs가 **거부**한다 (경고 아님).
  doctor는 PM 모드와 생성물 존재·모드 일치, full 승인 기록을 검사하고
  (구조 불일치는 FAIL), 기한 초과는 WARN으로만 알린다 (`--today` 지원).
- GitHub Issues 연동(full): 프로젝트 `scripts/sync_issues.py` 생성.
  REQ별 `gh issue create` 명령을 만들되 기본은 dry-run(명령만 출력)이고
  `--execute` 명시 시에만 실행한다. 라벨(REQ ID, `milestone:<이름>`),
  마일스톤, 담당자(GitHub 사용자명 형식일 때 `--assignee`)를 포함한다.
  생성된 이슈는 `.harness/issue-map.yaml`에 REQ→이슈 번호로 기록해
  중복 생성을 막는다. GitLab/Jira는 지원하지 않는다.
- 모드 변경 재렌더 시 생성 스크립트는 갱신되고, 모드를 낮추면 기존 생성
  스크립트는 자동 삭제 없이 경고 + doctor FAIL이다 (PR 자동화와 같은 규칙).
- 예제 seed의 `pm.mode`는 basic으로, 예제 spec-seed/tasks에
  owner/due/milestone/status 예시를 추가했다.
- 전제·한계 명시: 파일 기반이라 실시간 대시보드가 아니고, 보고는 원장을
  고친 뒤 다시 실행해야 최신이다. GitHub Issues 연동은 gh 인증과
  라벨/마일스톤 사전 생성이 필요하며, 실제 gh 이슈 생성 실환경은 미검증이고
  dry-run·목(mock) 검증만 했다.

## 0.7.0 — 2026-12-15

### PR 자동화 단계 (선택)

- 인터뷰에 새 차원을 만들지 않고 autonomy/team frontier 라운드에서 PR 자동화
  단계를 묻는다. 선권고는 `draft`이며, 단계 차이와 3단계(auto-merge)의 위험,
  전제(GitHub + `gh` CLI 필요, GitLab 미지원)를 질문 시점에 고지한다.
- 단계: `none`(0, 기본, 기존 동작) / `draft`(1: push + Draft PR, Ready·리뷰
  요청·머지는 사람) / `ready`(2: 일반 PR + 리뷰어(CODEOWNERS 또는 seed)·라벨 +
  CI 체크 대기 보고, 머지는 사람) / `auto-merge`(3: 2단계 + 체크 통과 시
  `gh pr merge --auto`).
- seed에 `pr` 섹션 추가: `automation`, `base_branch`(기본 `main`),
  `branch_prefix`(기본 `feature/`), `labels`, `reviewers`,
  `merge_method`(`squash|merge|rebase`, 기본 `squash`).
  섹션이 없으면 `none`으로 취급돼 구버전 seed는 기존 동작 그대로다.
- 3단계 게이트: `interview.risk_acceptance`에 `auto-merge` 항목과
  `interview.approver`가 둘 다 없으면 validate/render가 거부하며
  `--force`로도 우회할 수 없다.
- 렌더: `automation != none`이면 설정 내장·단계 표기된 `scripts/create_pr.py`를
  생성하고 `.harness/policy.json`에 pr 결정을 기록해 doctor가 대조한다.
  `none`이면 생성하지 않는다. 단계 변경 재렌더 시 생성 스크립트는 갱신되고,
  `none`으로 바꾸면 기존 생성 스크립트는 자동 삭제 없이 경고 + doctor FAIL이다.
- `create_pr.py`: `gh` 사용. `--dry-run`은 명령만 출력한다. 실제 실행 시
  gh 인증 확인, base 브랜치에서 거부, 더러운 작업 트리 거부
  (`--allow-dirty`로 명시 허용), push 후 PR 생성. 제목·본문은
  tasks.yaml/traceability 원장 우선, 없으면 커밋 메시지, 본문에 verify 결과
  자리(`--verify-result`). 2·3단계만 라벨/리뷰어 + `gh pr checks --watch`
  (실패 시 비정상 종료), 3단계만 자동 머지, 1단계는 리뷰어/체크/머지를 하지 않는다.
- 랄프 루프 `--pr` 옵션(기본 꺼짐, `--reviewer`와 함께 써야 함): 모든 작업
  완료 + verify + reviewer PASS 후 커밋까지 수행하고 `create_pr.py`를 호출한다.
- 예제 seed에 `pr` 섹션(`automation: draft`)을 추가해 예제 렌더에
  `create_pr.py`가 포함되게 했다.
- 전제·한계 명시: gh 인증과 push 권한이 필요하고, auto-merge는 레포 브랜치
  보호에서 auto-merge 허용이 필요할 수 있다. 실제 gh/PR 실환경은 미검증이며
  dry-run·목(mock) 검증만 했다.

## 0.6.0 — 2026-12-15

### P0 — 안전·게이트·비파괴 보장

- 게이트 강화: `interview.decisions`가 비어 있거나 permission/verification
  결정 근거(rationale)가 없으면 validate/render가 거부한다.
  샌드박스를 끄거나 deny_paths/deny_commands 중 하나라도 비우는 구성은 `interview.risk_acceptance`에
  위험 수용 사유가 명시돼야 한다.
  승인자·승인 시각·인터뷰 진행자를 `interview.approver`/`approved_at`/`interviewer`에 기록한다.
- README의 "우회 불가" 과장을 정정했다. clarity는 인터뷰 진행자의 자기채점이며,
  게이트는 ambiguity 재계산과 근거 기록 존재를 강제할 뿐 점수의 타당성을 보증하지 않는다.
- .new 제안 거부 절차: `render_harness.py --reject <상대경로>`로
  `.harness/rejected.yaml`에 경로와 제안 해시를 기록한다.
  같은 제안은 재렌더해도 다시 만들지 않고, 제안 내용이 바뀌면 다시 제안한다.
- settings.json deep merge: 기존 allow 목록·model 등 충돌하지 않는 설정을 보존하고,
  양립할 수 없는 충돌이 있을 때만 `.new`로 제안한다.
- 조건부 생성: `verification.verify_script: false`면 verify.sh를 만들지 않고
  Stop 훅도 배선하지 않는다. `verification.ci_gate: true`면
  `.github/workflows/harness-verify.yml`을 생성한다.
- managed settings: `team.managed_settings: true`면
  `.harness/managed-settings.json`과 배포 안내(`.harness/managed-settings.README.md`)를 생성한다.
  실제 조직 배포는 수동 작업이다.
- doctor 강화: manifest 부재 시 FAIL, manifest의 seed 해시와 현재 seed 대조,
  하위 폴더에서 실행하면 상위로 탐색해 프로젝트 루트를 찾는다.
- 입력 검증: seed 경로가 프로젝트 밖을 가리키면(경로 탈출) 거부하고,
  파일명이 되는 이름은 `^[a-z0-9][a-z0-9-]*$` 형식을 강제한다.

### P1 — 사용성·문서·배포

- 에이전트 `model_tier` 매핑(fast=haiku / standard=sonnet / deep=opus)과
  생성되는 에이전트·스킬 description의 "Use when ..." 발동 조건 표기.
- `.gitignore` 병합: 기존 줄을 보존하고 필요한 항목만 중복 없이 추가한다.
- 백업 보관: `.harness-backup/`은 최근 5개까지만 유지하고 오래된 백업은 정리한다.
- 업그레이드 절차 문서화: zip 교체 방법, 구버전 manifest의 재렌더 갱신,
  거부 기록 유지, 강화된 게이트에 걸리는 구버전 seed의 보완 방법.
- 병합 규칙과 거부 절차를 README·SKILL.md·references에 명시하고,
  seed 스키마에 신규 필드와 결정→산출물 반영 표를 추가했다.
- 예제 seed에 permission/verification 결정 근거와
  approver/approved_at/interviewer 예시를 추가해 강화된 게이트를 통과할 수 있게 했다.
- 트리거 평가(`evals/trigger-cases.yaml`)에 수동 세션 실행 절차와
  results 기록 양식을 명시했다.
- 한계 명시: Bash 변수 조립 등으로 보호 경로를 숨기는 우회는 훅이 잡지 못할 수 있고,
  실제 Claude Code에서의 스킬 트리거와 deny 규칙 의미론은 아직 검증되지 않았다.
- LICENSE(MIT) 추가. SKILL.md frontmatter에는 스킬 스펙에 없는 버전 필드를
  넣지 않고 본문에 버전을 표기한다.
