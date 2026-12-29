# 생성 규칙

## 원칙

1. **결정적 렌더 우선**: settings.json, hooks 배선, verify.sh, traceability.yaml은
   템플릿 + seed 값으로 렌더한다. 모델 자유 작성은 CLAUDE.md/AGENTS.md의 도메인 문구,
   에이전트/스킬 본문으로 제한한다.
2. **무덮어쓰기**: 기존 파일이 있으면 `<파일>.new`로 제안한다. 병합이 가능한
   파일(settings.json, .codex/hooks.json, .mcp.json, .gitignore)은 아래 병합 규칙대로 기존 내용을
   보존하며 병합을 시도하고, 양립할 수 없는 충돌이 있을 때만 `.new`로 제안한다.
   유일한 예외는 `.harness/manifest.yaml`로, 해시 기록이 목적이라 렌더마다
   직접 덮어쓴다 (파일 헤더에도 명시된다).
2-1. **게이트 검사**: render_harness.py는 clarity로 ambiguity를 재계산하고,
   `interview.decisions`의 permission/verification 근거와 위험 수용 기록
   (`interview.risk_acceptance`)까지 검사해 미달 시 렌더를 거부한다.
   `--force`는 명시적 강제 진행 전용이다. 단, clarity는 자기채점이라
   게이트가 점수의 타당성까지 보증하지는 않는다.
   예외로 PR 자동화 3단계(`pr.automation: auto-merge`)의 게이트는
   `--force`로도 우회할 수 없다: `interview.risk_acceptance`의
   `target: auto-merge` 구조화 항목, `interview.approver`, 승인 외부 증거
   `interview.approval_evidence`({type: git-commit|pr|codeowners, ref}) 중
   하나라도 없으면 validate/render가 거부한다 (1.5.0, 구버전 seed도 동일).
   요구사항 PM full 모드(`pm.mode: full`)는 spec-seed `approval` 기록과
   승인 외부 증거(spec `approval.evidence` 또는 harness-seed
   `interview.approval_evidence` 중 하나)가 없으면 render_specs가 거부한다.
   고위험(`project.risk: high|regulated|sensitive-data`)도 증거가 없으면
   거부하고, interviewer와 approver가 같으면 직무 분리 경고를 낸다.
   그 외 구성에서 `approval_evidence`가 없으면 WARN(doctor WARN)이다.
   증거 검사는 참조 형식에 더해 오프라인 실존 확인(git 커밋·CODEOWNERS 파일)을 한다 — PR 실존·승인 여부는 사람이 대조한다.
2-1-1. **YAML 입력 상한 (1.5.0)**: 모든 YAML 로딩 경로(validate/render/
   doctor/render_specs/req_check/ralph_loop, 생성 pm_report/sync_issues의
   내장 로더, create_pr 원장 리더·k8s 체커의 크기 검사)에 같은 상한을
   적용한다: 크기 1MiB, 중첩 깊이 64, 항목 수(앵커/별칭 확장 후)
   100,000개, 문자열 100,000자. 앵커/별칭 폭주(billion laughs)와 자기
   참조 앵커는 한국어 오류로 거부한다. PyYAML이 없으면 내장 최소 파서
   (`_yaml_lite`, 생성 스크립트는 내장 복사본)가 같은 상한을 적용한다.
   생성 스크립트 폴백 파서는 앵커/별칭/병합 키를 명시 거부한다.
2-2. **경로·이름 검증**: seed의 경로가 프로젝트 밖을 가리키면(경로 탈출) 거부하고,
   파일명이 되는 이름은 `^[a-z0-9][a-z0-9-]*$` 형식을 강제한다.
3. **dry-run 먼저**: 생성 파일 목록과 diff를 보여주고 승인 후 적용한다.
4. **최소 생성**: 검증 리뷰어(reviewer, 기본 포함)를 제외하고 seed에 없는 에이전트/스킬/MCP는 만들지 않는다.
   "있으면 좋을 것"은 제안 목록으로만 남긴다.

## 대상 호스트 (targets)

seed `targets` 목록(claude-code/codex/opencode(실험적 — 실세션 미검증) 조합,
both=[claude-code, codex], 선권고 both)이 호스트별 생성물을 정한다.
없으면 구버전 seed로 보고 claude-code만 생성한다.
빈 배열·알 수 없는 값·중복은 validate/render가 거부한다.

| 항목 | Claude Code | Codex | OpenCode |
|---|---|---|---|
| 지침 파일 | `CLAUDE.md` | `AGENTS.md` (공통 본문 동일, 호스트 절만 다름) | `AGENTS.md` (Codex와 공유, OpenCode 절 추가) |
| 설정 | `.claude/settings.json` (deep merge) | `.codex/config.toml` (병합 안 함, 다르면 `.new`) | `opencode.json` (병합 안 함, 다르면 `.new`) |
| 훅 배선 | settings.json hooks | `.codex/hooks.json` (deep merge, 사용자 훅 보존) | `.opencode/plugins/harness.js` 플러그인 |
| 스킬 경로 | `.claude/skills/` (전역 `~/.claude/skills/`) | `.agents/skills/` (전역 `~/.agents/skills/`) | `.opencode/skills/` (전역 `~/.config/opencode/skills/`) |
| 에이전트/규칙 | `.claude/agents/`, `.claude/rules/` | 파일 형식 미확인 — AGENTS.md 역할·규칙 절로 기술 | `.opencode/agents/` (mode: subagent), 규칙 파일은 미확인이라 본문 기술 |
| MCP | `.mcp.json` additive 병합 | config.toml `[mcp_servers.<name>]` command/args | opencode.json `mcp` local/remote |
| 파일 편집 훅 입력 | Edit/Write/Read/NotebookEdit/MultiEdit file_path, Grep/Glob 검색 | apply_patch 패치 본문 헤더 | 플러그인이 read/edit/write/bash/grep/glob를 변환해 위임 |
| 적용 전제 | — | 프로젝트 신뢰 + `/hooks` 훅 신뢰 승인 | 플러그인 로드 실세션 확인 (V1/V2 미검증) |

공통 파일(seed/policy/manifest/verify/pm/pr 스크립트)은 한 벌만 만든다.
공통 훅 스크립트 위치는 `.claude/hooks/`다 — codex/opencode만인
프로젝트에도 protect_paths.py/stop_verify.sh가 이 경로에 생기고
`.codex/hooks.json`과 OpenCode 플러그인이 가리킨다. targets를 바꿔 재렌더하면 이전 호스트 잔존 파일은 자동 삭제하지
않고 경고하며 doctor가 WARN을 낸다.

### AGENTS.md
- CLAUDE.md와 같은 공통 본문 함수에서 생성한다 (마커 구간이 바이트 단위로
  동일해야 하며 doctor가 대조한다). 호스트별 차이(설정 경로, 차단 강제 방식,
  에이전트 파일 유무, 신뢰 승인)는 호스트 절에만 적는다.
- reviewer/전문가 역할과 프리셋 규칙·가드레일을 본문에 포함한다. Codex
  에이전트/규칙 파일 형식은 공식 확인하지 못해 지어내지 않는다.

### .codex/config.toml
- 공식 확인된 키만 쓴다: `approval_policy`, `sandbox_mode`,
  `[sandbox_workspace_write] network_access`, `[mcp_servers.<name>]` command/args.
- 매핑: autonomy ask/gated→`on-request`, auto→`never` 단
  bypass_permissions=forbidden이면 `never`를 쓰지 않고 `on-request`로 제한.
  permission.sandbox 켜짐→`workspace-write`, 꺼짐→`danger-full-access`
  (꺼짐은 위험 수용 게이트가 전제). network deny→false, allow→true,
  ask→false + 주석 안내(ask를 표현할 확인된 키가 없음).
- MCP allowlist는 `[mcp_servers.<name>]`로 변환하고 context7 버전 핀을
  유지한다. url 방식은 변환하지 않고 주석+경고로 남긴다.
- 기존 config.toml은 병합하지 않는다. 내용이 다르면 덮어쓰지 않고
  `.codex/config.toml.new`로 제안한다 (TOML 병합이 어려워 정책을 명시).

### .codex/hooks.json
- Claude Code와 같은 hooks.json 형태. SessionStart 잔소리
  (pm.nag_on_start 정책 동일), PreToolUse 보호 훅(Bash|apply_patch
  매처), Stop verify(verify_script 정책 동일)를 배선한다.
- 기존 파일은 deep merge로 사용자 훅을 보존하고 하네스 훅 그룹만 교체한다.
  파싱 실패/구조 충돌 시 `.new`로 제안한다.
- 훅 명령 경로는 git 루트 기준
  (`"$(git rev-parse --show-toplevel 2>/dev/null || pwd)"/...`)으로 만든다.
  Codex가 훅을 어느 cwd에서 실행하는지 공식 확인하지 못해 상대 경로에
  의존하지 않기 위해서다. git 레포가 아니면 현재 폴더로 폴백한다.
- 프로젝트 신뢰와 `/hooks` 훅 신뢰 승인이 있어야 동작한다. 승인 전에는
  보호 훅이 돌지 않으므로 생성 후 수동 작업으로 안내한다.

### opencode.json / .opencode/plugins/harness.js
- **OpenCode는 실험적 — 실세션 미검증**이다. 플러그인 로드(V1/V2)와
  도구 차단·session.created 잔소리/서버 자동 실행·session.idle verify가
  실제 OpenCode 세션에서 확인되기 전에는 Claude Code·Codex와 동등한
  호스트로 표기하지 않는다. **라벨 제거 조건**: 실제 OpenCode 세션에서
  `.env`·`.env.local` 읽기 차단과 session.created 대시보드 서버 자동
  실행이 확인되면 그때 실험적 표기를 제거한다.
- 공식 문서 확인 범위만 쓴다: 프로젝트 설정 `opencode.json`(V1 형식,
  V2는 마이그레이션 정규화로 읽음), permission 패턴 규칙(마지막 매칭
  규칙 우선이라 deny를 뒤에 둠), MCP `mcp` 아래 local(command 배열)/
  remote(url), 스킬 `.opencode/skills/<name>/SKILL.md`, 에이전트
  `.opencode/agents/<name>.md`(mode: subagent, 모델 고정 없음).
- 매핑: autonomy ask→edit/bash ask, gated→edit allow·bash ask,
  auto→bash allow(단 bypass forbidden이면 ask). deny_paths는 read/edit
  deny, 상태 파일은 edit deny, deny_commands는 bash deny(정확 일치와
  `명령 *` 둘 다), network는 webfetch/websearch와 전송 명령 bash
  ask/deny, external_directory는 ask. permission.sandbox 격리는
  OpenCode 설정으로 강제되지 않는다(policy에 sandbox_enforced: false).
- 기존 opencode.json은 병합하지 않는다. 다르면 `.new`로 제안한다.
- 플러그인은 V1(named export, tool.execute.before/event)과 V2(default
  export id+setup, ctx.tool.hook/event.subscribe)를 한 파일에 담는다.
  공식 문서는 V1 플러그인이 V2에서 실행되지 않는다고 밝히며, 이
  이중 export가 양쪽에서 로드되는지는 실세션 미검증이다. 도구 실행 전
  공통 protect_paths.py에 위임하고 차단 시 throw한다. session.created
  에서 잔소리와 대시보드 서버 자동 실행(--ensure-server, 브라우저
  열지 않음), session.idle에서 Stop verify를 돌린다. patch 도구 입력
  형식은 확인하지 못해 위임하지 않는다(edit permission이 폴백).

### 보호 훅 입력 형식 (호스트 공통)
- Claude: Read/Edit/Write/NotebookEdit/MultiEdit의 file_path(notebook_path), Grep/Glob 검색 경로·패턴, Bash command. 입력 형식이 깨지면 fail-closed로 차단한다.
- Codex: apply_patch의 tool_input.command 패치 본문에서
  `*** Add File:`/`Update File:`/`Delete File:`/`Move to:` 헤더 경로를
  추출해 검사하고, Bash는 Claude와 같은 규칙으로 검사한다.
- OpenCode: 플러그인이 read/edit/write/bash/grep/glob 입력을 공통
  형식으로 변환해 protect_paths.py에 위임한다. 보호 스크립트가 없으면
  fail-closed로 차단한다.
- .env* 차단은 모든 호스트에서 동작한다 (보호 훅은 .env.example/.env.sample/.env.template 허용).
  단 Claude settings deny는 `**/.env`·`**/.env.*` 패턴이라 예시 파일도
  settings 단계에서는 막힌다 — deny가 allow보다 우선해 예외를 되살릴 수
  없으므로 훅 허용과 범위가 다르다.
- Bash 검사는 명령 위치 기준이다 (1.5.0 보강): 따옴표/이스케이프 분할,
  서브셸·그룹·함수·케이스, 환경변수 경유(X=curl; $X, ${X}rl, curl${IFS}...),
  래퍼(sudo/env/command/exec/eval/timeout/nice/xargs/find -exec/busybox/
  setsid/컨테이너 exec 등), bash -c 안쪽, 셸 here-doc/here-string 본문,
  프로세스 치환 echo 리터럴, 인코딩 파이프(base64 -d | sh)까지 검사한다.
  echo/printf 인자, git commit/tag 메시지, which/command -v 조회, mycurl
  부분 문자열, cat here-doc 본문은 오탐이라 통과한다.
- git plumbing도 검사한다: `diff-tree`/`diff-index`/`diff-files`의 패치
  출력과 `cat-file`의 보호 파일 내용 출력(`--batch` 포함)은 차단하고,
  `--stat`/`--name-only`/경로 축소나 `cat-file -t`·일반 파일 조회 같은
  안전 형태는 허용한다.
- 훅 한계: 인터프리터 경유(python3 -c 등), 스크립트 파일 내용, 값을 알 수
  없는 변수/명령 치환 결과의 실행은 잡을 수 없다. 생성 훅 파일 상단에도
  한계를 명시한다. 결정적 차단은 settings deny와 샌드박스가 담당한다.

### TDD 모드 (verification.tdd)
- 선택 시점(v0.9.8): 하네스 구성 인터뷰에서 묻지 않는다. 기본값
  `recommended` + `verification.tdd_confirmed: false`로 렌더하고, 생성
  문서 가드레일·검증 절에 "구현 착수 전 확인 — TDD 모드 선택" 안내를
  넣는다. 요구사항·스펙 확정 후 첫 구현 착수 전에 off /
  recommended(선권고) / required를 물어 seed에 기록하고
  `tdd_confirmed: true`로 재렌더한다. 구버전 seed에 tdd 값이 있고
  tdd_confirmed가 없으면 확정으로 보고 안내를 넣지 않으며 다시 묻지
  않는다. doctor는 seed↔policy 일관성만 점검하고 확정을 강제하지 않는다.
- 구현 방식(implementation.mode)도 같은 게이트에서 TDD 선택과 함께
  묻는다. 구성 인터뷰에서는 묻지 않고 기본값 `interactive` +
  `implementation.mode_confirmed: false`로 렌더하며, 생성 문서
  가드레일·검증 절에 "구현 착수 전 확인 — 구현 방식 선택" 안내를
  넣는다. 선택지는 일반 구현(interactive, 선권고) / 랄프 루프 자율
  개발(ralph)이고, 랄프는 반복마다 에이전트를 새로 실행해 토큰 소모가
  훨씬 크다는 경고를 선택지 설명에 반드시 표시한다. 랄프를 고르면
  보고 주기도 그 자리에서 물어 `implementation.ralph_report_interval`
  (--report-every 값)에 기록하고, 시작 전 예상 토큰 소모·보고 주기·
  중단 방법을 안내해 진행 여부를 한 번 더 확인한다. 선택 후
  `mode_confirmed: true`로 재렌더한다. 기존 seed에 mode 값이 있고
  mode_confirmed가 없으면 확정으로 보고 다시 묻지 않는다. 확정된
  방식은 생성 문서 검증 절에 기록되며(랄프면 실행 명령과 토큰 경고
  포함), policy.json에도 남는다. 구버전 policy에 implementation이
  없어도 doctor는 불일치로 보지 않는다.
- 교차 리뷰(implementation.cross_review: codex|off)도 같은 게이트에서
  구현 방식과 함께 묻는다. 선권고는 codex(로컬에 codex CLI가 있으면
  사용)이고 토큰 추가 소모와 실세션 미검증을 고지한다. 구성 시에는
  기본값 codex + cross_review_confirmed: false로 렌더하며 생성 문서
  가드레일·검증 절과 reviewer.md에 확인 안내를 넣는다. 확정 후
  codex면 생성 문서에 교차 리뷰 절차(codex exec -s read-only 또는
  codex review --uncommitted 읽기 전용, 수정 권한 없음, AGENTS.md/
  REVIEW.md와 스펙 기준 파일:줄·실패 시나리오·재현 테스트 리포트,
  P0/P1 수정-재리뷰 최대 2라운드(메인 세션 절차) 후 사람 확인,
  확정된 교차 리뷰 미수행 시 랄프는 pending 유지+비정상 종료·
  재실행 재시도, 메인 세션은 사람 확인 + PR 요약 미수행 표시)를
  기록한다. 랄프에서는 최종 커밋·PR 전에 확정된 경우
  자동 실행 1회만 하고(범위는 루프 시작 SHA 기준 diff) P0/P1이면
  PR을 열지 않는다. off면
  사용 안 함으로 기록한다. 구버전 policy에 cross_review 키가 없어도
  doctor는 기본값이면 불일치로 보지 않는다.
- 오케스트레이션(implementation.orchestration: sequential|external|off)도
  같은 게이트에서 함께 묻는다. 선권고는 sequential(순차 랄프)이고
  병렬 실행·외부 연동의 토큰 소모 경고를 고지한다. 구성 시에는
  기본값 sequential + orchestration_confirmed: false로 렌더하며 생성
  문서 가드레일·검증 절에 확인 안내를 넣는다. external 확정 시 생성
  문서에 외부 연동 계약(원본은 spec-seed·tasks.yaml 유지, verify 종료
  코드와 reviewer 판정이 완료 판정, fan-in 순차 통합, fan-in
  자동 merge 금지)을 기록한다. 구버전 policy에 orchestration 키가 없어도
  doctor는 기본값이면 불일치로 보지 않는다. 상세는
  `references/orchestration.md` 참고.
- `off`(구버전 seed 기본값): TDD 문구를 생성하지 않는다 (기존 동작).
- `recommended`(선권고): CLAUDE.md/AGENTS.md 가드레일·검증 절과
  `.claude/rules/guardrails.md`에 테스트 선행 권고 문구, reviewer 점검
  항목에 "테스트가 구현보다 먼저 작성됐는지, 실패 확인 기록이 있는지"를
  포함하되 위반 시 경고 수준이다.
- `required`: 위 문구를 필수 규칙으로 쓰고, reviewer 판정에서 테스트 선행
  증거(테스트 파일 변경이 구현과 함께/먼저, 실패→통과 기록)가 없으면 FAIL
  판정을 지시한다. 랄프 루프 프롬프트에도 단계(실패 테스트 작성→실패
  확인→최소 구현→통과→리팩터)와 각 단계 기록을 강제한다.
- verify.sh는 모드와 무관하게 기존대로 전체 테스트를 실행한다.
- 한계: 테스트 선행 여부는 사후에 기계적으로 완전 검증할 수 없다.
  커밋 순서·기록 기반 증거와 reviewer 판정으로 보완한다.

## 파일별 규칙

### CLAUDE.md
- 공통 본문(AGENTS.md와 동일) + Claude Code 호스트 절. 가드레일·프리셋 규칙은
  Codex와 같은 내용을 담기 위해 본문에 포함하고, `.claude/rules/`에도 같은
  목록을 경로 스코프 규칙으로 생성한다 (한쪽만 고치지 말고 seed에서 재생성).
- 포함: 프로젝트 목적, 빌드/테스트/검증 명령, 자율성 수준, 금지 사항 요약,
  traceability/ADR 위치, verify.sh가 단일 진입점이라는 선언.

### .claude/settings.json
- permissions.deny에 seed의 deny_paths/deny_commands 반영. .env 계열은
  `**/.env`·`**/.env.*` 패턴으로 `.env.local`·하위 폴더 `.env`까지
  Read/Edit/Write deny하고, sandbox filesystem denyRead에도 deny_paths와
  같은 패턴을 렌더한다. doctor가 패턴 반영을 검사한다(실제 강제는
  플랫폼/세션이 결정). `.env.example` 같은 예시 파일도 settings
  단계에서는 막힌다 — 보호 훅의 예시 허용과 범위가 다름을 안내한다.
- sandbox.enabled / autoAllowBashIfSandboxed를 **명시적으로** 적는다 (기본값에 의존 금지).
  sandbox를 끄거나 deny_paths/deny_commands 중 하나라도 비우는 seed는 `interview.risk_acceptance` 기록이 있어야 렌더된다.
- hooks: Stop 훅은 verify.sh를 timeout(기본 120초)으로 감싸고, 세션 종료를 막지 않는다
  (항상 exit 0, 결과는 한 줄 요약 + 로그 파일). 실제 게이트는 CI다.
  `verification.verify_script: false`면 verify.sh를 만들지 않고 Stop 훅도 배선하지 않는다.
- PreToolUse 훅은 보호 경로 차단을 담당한다 (exit 2).
- 기존 settings.json이 있으면 deep merge한다: 기존 allow 목록·model 등 seed와
  충돌하지 않는 설정은 보존하고 deny·sandbox·훅 배선을 병합한다.
  같은 키에 양립할 수 없는 값이 있어 병합이 불가능하면 원본을 유지하고 전체를 `.new`로 제안한다.

- 하네스 상태 파일(settings·settings.local.json·훅·verify.sh·
  .harness/policy.json·manifest.yaml·.mcp.json·.codex 설정·opencode.json)은
  보호 훅이 직접 편집과 셸 쓰기를 차단한다(읽기 허용). 변경은 seed를
  고쳐 재렌더하는 경로로만 한다.
- 보존 allow·MCP는 재렌더로 자동 승인되지 않는다 — 렌더 이후 새로
  생긴 항목은 사용자 승인 후 `--accept-preserved`로 재렌더할 때만
  보존 기록에 넣고, 모델이 승인 없이 이 플래그를 임의로 쓰지 않는다.
- `network: ask`는 호스트마다 다르게 표현된다 — Claude Code는
  WebFetch/WebSearch를 permissions `ask`로 두어 확인 후 허용하고
  전송 명령 직접 형태만 승인 요청이 걸리며 래퍼·복합 형태는 훅이
  차단한다. Codex는 ask를 표현할 확인된 키가 없어
  `network_access=false`로 차단 쪽으로 제한하고 config.toml 주석으로
  안내한다. "확인 후 허용"이 양쪽 공통 동작이 아님을 인터뷰에서 고지한다.

### .claude/rules/
- 경로 스코프(`paths:`)를 명시한 규칙만 만든다. 전역 규칙 남발 금지.

### .claude/agents/, .claude/skills/
- seed의 agents/skills 목록과 검증 리뷰어(reviewer, `verification.reviewer: false`면 제외)만 생성.
  리뷰어를 제외하면 가드레일의 완료 전 리뷰어 판정 규칙도 함께 제외한다.
  각 파일 frontmatter에 역할/트리거를 명확히 하고, description은 발동 조건을
  "Use when ..." 형태로 적는다.
- 서브에이전트와 reviewer의 기본 모델은 `model: inherit`다. 즉 사용자가
  현재 쓰는 모델을 상속한다. `cost.model_policy: tiered`의 티어 구분
  (fast=haiku / standard=sonnet / deep=opus)과
  `cost.verification_model_tier: standard|deep`의 검증 역할 상향은
  사용자가 지정한 모델보다 상위 모델을 쓸 수 있어, seed
  `cost.model_upgrade_approval`에 명시 승인 기록이 있을 때만
  frontmatter model에 반영한다. 승인 없으면 요청값을 유지한 채 실제
  생성값은 `model: inherit`로 되돌리고 경고를 낸다.
- 검증 상향 대상은 내장 reviewer와 `verification: true` 에이전트뿐이다.
  현재 모델이 낮은 모델이면 reviewer 품질이 떨어질 수 있음을 생성 문서에
  경고하되, 승인 없이 임의로 올리지 않는다. 구버전 `single`과
  model_policy 미지정도 현재 모델 상속이다.
- 이름은 `^[a-z0-9][a-z0-9-]*$` 형식을 따라야 한다.
- 생성 후 트리거 평가(의도한 상황에서 발동하는지)를 최소 1회 확인한다.

### .mcp.json
- allowlist가 비어 있으면 생성하지 않는다.
- 기존 파일이 있으면 additive 병합, 기존 서버 삭제/변경 금지.
  동일 이름 다른 설정은 기존을 유지하고 충돌을 policy에 기록한다.
- `mcp.registry`(사내 미러 https URL, 자격증명·쿼리·프래그먼트 금지)가
  있으면 npx 서버 args 앞에 `--registry=<url>`을 반영한다 (Claude
  `.mcp.json`과 Codex config.toml 양쪽, 서버별 `--registry` 명시 존중).
  policy.json `mcp.registry`에 기록하고 doctor가 설정에서 빠졌는지
  대조한다. registry가 없으면 렌더/doctor가 npx 자동 설치·무결성
  미검증을 경고한다 (버전 핀만으로 공급망 무결성이 보장되지 않는다).

### verify.sh / CI 게이트
- `verification.verify_script: false`면 verify.sh를 생성하지 않고 Stop 훅도 배선하지 않는다.
- `verification.ci_gate: true`면 `.github/workflows/harness-verify.yml`을 생성한다.
  이 워크플로는 verify.sh를 호출하므로 `verify_script: true`와 함께 쓰는 것을 권장한다.
- 테스트 + lint + (있으면) 계약 검사를 순서대로 실행하는 단일 진입점.
- 실패 시 어느 단계에서 실패했는지 한 줄로 출력하고 non-zero exit.
- 로컬 Stop 훅과 CI가 **같은 스크립트**를 호출한다.
- 실행이 끝나면 결과·시각·커밋을 `.harness/last-verify.json`에 남긴다
  (EXIT trap, best-effort — 기록 실패가 결과를 바꾸지 않고 `.harness`가
  symlink면 건너뛴다. `.gitignore` 등록, Stop 훅 변경 서명에서 제외).
  검증 탭 신선도 표시의 기준이며 기록이 없으면 "기록 없음"이다.
- lint/test 명령이 비어 있고 프리셋 검사도 없거나, 명령이 공허하면
  (`true`, `echo ...`, `pytest || true`, `exit 0; pytest`,
  `pytest || cd .` 같은 항상 통과 꼬리·변형) verify.sh가
  실패(exit 1)하도록 생성해 공허한 게이트를 거부한다. seed에 실제 명령을
  채워 재렌더해야 한다. Gradle `-x test` 제외 명령은 테스트를 포함하는
  상위 태스크로 세지 않으며, 파이프 실패를 놓치지 않게 pipefail을 켠다.

### PR/MR 자동화 (`scripts/create_pr.py`, `.harness/policy.json`)

`platform.provider`(github|gitlab|none, 없으면 github)가 연계 대상이다. GitHub는 `gh` PR + `.github/workflows/harness-verify.yml`, GitLab은 `glab` MR + `.gitlab-ci.yml`(MR 파이프라인 규칙 포함), none은 PR/MR 자동화·PM full 이슈·CI 게이트와 함께 쓰면 거부된다. 계정 연결은 사용자 CLI 로그인(`gh/glab auth login`)만 쓰고 토큰은 seed·policy·생성물에 저장하지 않는다. 기존 CI 파일이 사용자 파일이면 덮어쓰지 않고 `.new`로 제안하며, 플랫폼을 바꿔 남은 반대쪽 생성 CI는 자동 삭제하지 않고 렌더 경고·doctor FAIL로 알린다.

seed `pr` 섹션(`automation`/`base_branch`/`branch_prefix`/`labels`/`reviewers`/
`merge_method`)이 결정한다. `pr` 섹션이 없거나 `automation: none`이면 기존 동작
그대로이며 생성 스크립트를 만들지 않는다. 기본값: `automation: none`,
`base_branch: main`, `branch_prefix: feature/`, `labels: []`, `reviewers: []`,
`merge_method: squash`(`squash|merge|rebase`).

| 단계 | `pr.automation` | 생성·자동 수행 | 하지 않는 것 |
|---|---|---|---|
| 0 | `none` (기본) | 없음. `scripts/create_pr.py` 미생성 (기존 동작) | push·PR·리뷰 요청·머지 전부 사람 몫 |
| 1 | `draft` | `create_pr.py` 생성. 실행 시 push + Draft PR 생성 | Ready 전환·리뷰 요청·머지는 사람. 리뷰어 지정·체크 대기·머지는 절대 하지 않음 |
| 2 | `ready` | 1단계 생성물 + 실행 시 일반 PR, 리뷰어(CODEOWNERS 또는 seed `reviewers`)·라벨 지정, `gh pr checks --watch`로 CI 체크 대기 후 결과 보고 | 머지는 사람 |
| 3 | `auto-merge` | 2단계 전부 + 체크 통과 시 `gh pr merge --auto` (`merge_method` 적용) | —. 단, `risk_acceptance`의 `target: auto-merge` 구조화 항목과 `interview.approver` 없으면 validate/render 거부 (`--force` 우회 불가) |

렌더 규칙:

- `automation != none`이면 프로젝트 `scripts/create_pr.py`를 생성한다.
  seed의 pr 설정을 스크립트에 내장하고 단계를 표기한다. 설정을 바꾸려면
  스크립트를 직접 편집하지 말고 seed를 바꿔 재렌더한다.
- 렌더마다 `.harness/policy.json`에 pr 결정을 기록하고, doctor가 seed 결정,
  policy 기록, `create_pr.py`의 존재·단계를 대조한다.
- 단계를 바꿔 재렌더하면 생성 스크립트는 새 설정으로 갱신된다.
  `none`으로 바꾸면 기존 생성 스크립트를 자동 삭제하지 않는다: 렌더가 경고하고
  doctor가 FAIL을 낸다. 파일을 수동으로 지우고 재렌더해야 해소된다.

`create_pr.py` 실행 규칙 (`gh` CLI 사용, GitHub 전제, GitLab은 platform.provider로 선택):

- `--dry-run`은 실행하지 않고 실행될 명령만 출력한다.
- 실제 실행 시 `gh` 인증을 확인한다. base 브랜치(`base_branch`)에서는 거부하고,
  작업 트리가 더러우면 거부한다 (`--allow-dirty`로 명시 허용한 경우만 진행).
- push 후 PR을 생성한다. 제목·본문은 `tasks.yaml`/traceability 원장을 우선 쓰고
  없으면 커밋 메시지를 쓴다. 본문에는 verify 결과 자리가 있으며
  `--verify-result`로 결과를 채울 수 있다.
- 라벨/리뷰어 지정과 체크 대기(`gh pr checks --watch`)는 2·3단계만 한다.
  체크 실패 시 비정상 종료(non-zero)한다.
- 자동 머지(`gh pr merge --auto`)는 3단계만 한다.
  1단계는 리뷰어 지정·체크 대기·머지를 절대 하지 않는다.
- 3단계는 실행 전에 베이스 브랜치 보호·필수 승인 리뷰·필수 체크를
  `gh api`로 확인해 미충족·확인 불가면 push 전에 중단한다. `--base`로
  seed 결정과 다른 베이스를 지정할 수 없다.
- 전제: `gh` 인증, 레포 push 권한. auto-merge는 레포 브랜치 보호 설정에서
  auto-merge 허용이 필요할 수 있다. 실제 gh/PR 실환경은 미검증이며
  dry-run·목(mock) 검증만 했다는 점을 사용자에게 숨기지 않는다.
- 랄프 루프 프롬프트 전달: 기본 stdin(codex `exec -`, claude `-p` stdin 읽기) + `HARNESS_PROMPT_FILE` 임시 파일 이중 경로. Windows `.cmd`의 `%*` 여러 줄 잘림을 피하기 위함이며 `--prompt-mode file|argv`로 바꿀 수 있다. 스크립트는 Python 3.8 이상이 필요하다.
- 랄프 루프 연동: `ralph_loop.py --pr`(기본 꺼짐, `--reviewer`와 함께 써야 함)은
  모든 작업 완료 + verify 통과 + reviewer PASS 후 커밋까지 수행하고
  생성된 `create_pr.py`를 호출한다. `automation: none`이면 호출할 스크립트가 없으므로
  PR 자동화를 켠 seed로 먼저 렌더해야 한다.
- 리워드 해킹 검사: 랄프 루프는 반복 전후 프로젝트 스냅샷을
  `reward_hack_check.py` 로직으로 비교해 테스트 삭제·skip·assert 약화와
  통과 기준 파일(verify.sh·harness-seed.yaml·spec-seed.yaml·
  .harness/policy.json·훅/설정) 변경을 P1로 막고 완료 처리하지 않는다.
  하드코딩·예외 삼키기·TODO/stub은 경고로 기록해 reviewer 프롬프트에
  전달한다. 생성 reviewer.md 점검 절은 작업 시작 SHA나 PR base를
  `--base`로 명시해 실행하게 한다(base를 모르면 기본 실행만으로
  통과 판정 금지, 미확인 분리).
- 영향 목록 검사: REQ 선택 필드 `code_paths`(관련 파일 경로, 디렉터리
  접두사는 끝 슬래시)는 tasks·스냅샷·SRS·대시보드 상세에 전파된다.
  `impact_check.py`가 git diff 변경 파일을 역추적해 직접 영향 REQ,
  depends_on 연결 REQ, RFP 요구사항(source_requirements/planning_trace),
  AC verification 연결 테스트를 목록으로만 보여 준다(자동 수정·차단
  없음). 랄프 루프는 반복 전후 변경 파일로 목록을 만들어 로그와
  reviewer 프롬프트에 전달하고, 생성 reviewer.md에도 영향 목록 확인
  절이 들어간다. code_paths가 비었거나 간접 의존(공유 라이브러리 등)
  이면 잡히지 않는 한계를 함께 고지한다. req_check는 code_paths
  경로 형식을 P2로 보고, `--project-dir`를 주면 AC verification이
  가리키는 tests[].path와 code_paths의 파일 실재도 P2로 검사한다
  (차단 아님). render_specs 재검사는 프로젝트 폴더를 아니까 자동으로
  돌려 P2를 WARN으로 출력한다. done인데 지문 일치 증거 레코드·CI 연결 PR이
  없으면 증거 없음(P2)이다. 증거는 `HARNESS_EVIDENCE_SRS=<ID> ./verify.sh`로
  남기고(레코드는 gitignore된 reports/evidence.jsonl 로컬 전용), 대시보드
  증거 표시는 후단계다.
- 코드 지도: 기본 꺼짐·수동 생성·조언 전용이라 생성물이 아니다.
  `scripts/code_map.py generate`를 사람이 실행한 프로젝트에만
  `.harness/code-map.json`이 생기고 gitignore에 들어간다(렌더
  gitignore 항목에도 포함). 모듈·파일·import만 기계 추출하고
  (Python·JS/TS·Java/Kotlin 간선, Java/Kotlin 패키지 단위, 그 외
  파일 목록만) 호출 그래프·의미 요약·자동 갱신·대시보드 탭은 없다.
  낡음은 HEAD SHA+작업 트리 지문으로 자가 검사하고, 낡은 지도는
  impact_check 추론 간선에 쓰지 않는다(경고만). 최신 지도면 깊이 2
  역방향 간선의 영향 REQ 후보를 "그래프 추론"으로 구분 표시한다.
  doctor는 지도 있을 때만 낡음·손상 WARN, 잔소리는 지도 있을 때만
  포인터 한 줄을 알린다. 게이트·완료 판정 근거 사용과 code_paths
  자동 채움은 금지한다. 선택 기록은 seed `interview.code_map_tool`
  (unset|none 기본 꺼짐|builtin|spannercg)와
  `code_map_tool_name`이며 state·policy에 동기화된다.
  `spannercg`를 고른 프로젝트의 생성 규칙(CLAUDE.md/AGENTS.md 공통
  본문 "코드 지도 (조언 전용)" 절)에는 용도(호출 경로·영향 범위·
  다중 저장소 조회, 큰 브라운필드에 적합), 다운로드·설치 안내
  (npm `@google-cloud/spannercg` 버전 핀·Node.js 22.16+, 팀 공용
  Spanner Enterprise+gcloud 인증+CI 동기화 / 로컬 Docker Spanner
  Omni), 설치 확인 후 참고·없으면 내장 폴백, 조언 전용이라 게이트
  증거로 안 씀, 낡음 주의, `--store-source` 기본 끔·비밀 파일 제외
  확인이 들어간다. 하네스는 SpannerCG를 동봉·자동 설치·인덱싱하지
  않으며 MCP 설정도 자동 생성하지 않는다.

### 요구사항 PM (`scripts/pm_report.py`, `scripts/nag_on_start.py`, `scripts/sync_issues.py`, `.harness/policy.json`)

seed `pm` 섹션(`mode`/`report_path`/`overdue_warn_days`/
`dashboard_server`/`nag_on_start`)이 결정한다. `pm` 섹션이 없거나
`mode: none`이면 기존 동작 그대로이며 생성 스크립트를 만들지 않는다.
기본값: `mode: none`, `report_path: docs/pm-report.md`,
`overdue_warn_days: 3`, `dashboard_server: auto`.
대시보드 세션 시작 자동 최신화/브라우저 열기는 v0.9.7에서 제거됐다.
인터뷰에서 로컬 서버 자동 실행(auto 선권고/off)을 PM 모드와 함께
묻고, 구버전 seed/policy의 `pm.dashboard_on_start`·
`dashboard_on_start_consent`는 읽되 무시하고 경고 후 정리하게 한다
(policy에 다시 기록하지 않음). 기존 프로젝트의
`scripts/dashboard_on_start.py` 생성본과 SessionStart 배선 잔존은
재렌더가 감지해 경고하고(하네스 배선은 병합으로 제거, 스크립트는 자동
삭제하지 않음) doctor가 FAIL로 표시한다.
`nag_on_start`(off/summary/detail, 선권고 summary, 구버전 seed 기본
summary)는 텍스트 출력만이라 동의 게이트가 필요 없다.

PM 모드 결정 순서: spec-seed `pm.mode` > harness-seed `pm.mode`
(render_specs의 `--harness-seed` 또는 프로젝트의 harness-seed.yaml) > `none`.
`report_path`/`overdue_warn_days`는 spec-seed 값이 있으면 우선한다.

| 모드 | 생성·자동 수행 | 하지 않는 것 |
|---|---|---|
| `none` (기본) | 없음. PM 스크립트 미생성 (기존 동작) | 담당·기한 추적 전부 사람 몫 |
| `basic` (선권고) | `pm_report.py` 생성. REQ 담당·기한·마일스톤·상태 기록, 진행현황 보고, HTML 대시보드(에이전트 탭 포함), 로컬 서버(dashboard_server=auto면 세션 시작 자동 실행) | 정적 파일은 생성 시점 스냅샷. 실시간은 서버 접속의 에이전트 탭·개요 요약뿐. 원장 갱신은 파일로 |
| `full` | basic 전부 + 승인 게이트 + `sync_issues.py` 생성 | 이슈 실제 생성은 `--execute` 명시 시에만 |

요구사항 필드 (spec-seed `requirements`, 전부 선택):

- `owner`, `due`(YYYY-MM-DD), `milestone`, `estimate`(숫자 또는 문자열),
  `status`(`todo|in-progress|in-review|done|blocked`).
  기존 priority/acceptance 유지, 필드가 없으면 기존 동작이다.
  acceptance는 v0.10.0 구조화 AC 목록이 기본형이며 구형 문자열도
  정규화 호환한다. `bdd` 판정과 정책·지표·예외 ID 항목도 tasks·
  스냅샷·대시보드까지 전파한다.
- 날짜 형식·상태 열거·타입 오류는 render_specs가 거부한다.
  구버전 상태값 `pending`은 읽을 때 `todo`로 매핑한다.
- 정책: basic/full에서 must 우선순위 REQ의 owner/due/milestone 누락은
  **경고만 하고 렌더는 진행**한다. 누락은 pm_report 미정 목록에 표시된다.
- `render_specs --tasks`는 PM 필드를 tasks.yaml에 함께 기록한다.
  랄프 루프는 todo 항목만 집고(in-progress/in-review는 건드리지 않음)
  PM 필드를 보존하며, 저장 시 pending을 todo로 기록한다.

렌더 규칙:

- `mode != none`이면 프로젝트 `scripts/pm_report.py`를, `full`이면
  `scripts/sync_issues.py`도 생성한다 (render_harness/render_specs 모두).
  서브에이전트 선택 연동 훅(`.claude/hooks/execution_event.py`)은
  기본 생성하지 않는다(다이어트). 구버전 생성본이 남아 있으면 자동
  삭제 없이 WARN만 내고, 수동 배선은 재렌더가 걷어내지 않는다.
  `nag_on_start != off`이면 `scripts/nag_on_start.py`도
  생성하고, render_harness가 호스트별 SessionStart 훅으로 배선한다
  (Claude: `.claude/settings.json`, Codex: `.codex/hooks.json`,
  OpenCode: 플러그인 session.created. deep merge
  규칙 유지, 다른 훅은 지우지 않음).
  `dashboard_server == auto`(기본)면 같은 SessionStart에
  `pm_report.py --ensure-server` 훅도 배선한다. `off`거나
  `mode: none`이면 해당 훅을 배선하지 않는다 (기존 하네스 훅 그룹은
  재렌더 시 교체·제거된다).
  seed의 pm 설정을 스크립트에 내장하고 모드를 표기한다. 설정을 바꾸려면
  스크립트를 직접 편집하지 말고 seed를 바꿔 재렌더한다.
- 렌더마다 `.harness/policy.json`에 pm 결정을 기록하고, doctor가 seed 결정,
  policy 기록, 생성 스크립트의 존재·모드를 대조한다.
- 모드를 바꿔 재렌더하면 생성 스크립트는 새 설정으로 갱신된다.
  모드를 낮추면 기존 생성 스크립트를 자동 삭제하지 않는다: 렌더가 경고하고
  doctor가 FAIL을 낸다. 파일을 수동으로 지우고 재렌더해야 해소된다.
- render_specs는 `.harness/spec-snapshot.yaml`에 요구사항 스냅샷을 저장하고
  이전 스냅샷을 `spec-snapshot.prev.yaml`로 보관한다 (dry-run이면 저장 안 함).

`pm_report.py` 실행 규칙 (파일 기반. 정적 파일은 생성 시점 스냅샷, 실시간은 `--serve` 서버 접속의 에이전트 탭·개요 요약뿐):

- tasks.yaml(상태 원본)/spec-seed.yaml(요구사항 원본)/traceability.yaml을
  읽어 (담당·기한 등 PM 필드는 spec-seed가, 상태는 작업 원장이 우선) 상태별·담당자별·마일스톤별 건수, 완료율(건수 + 우선순위 가중
  must=3/should=2/could=1), 기한 초과, 기한 임박(overdue_warn_days 이내),
  차단, 담당/기한 미정 목록을 마크다운으로 출력한다. 현재 진행 단계
  (state `stage` 기록만, 없으면 기록 없음 — 추정 안 함)·요구사항 구현
  진척율(완료/전체)·에이전트 상태(실행 이벤트 원장 기준 작업 중/대기/
  완료/차단, 맡은 요구사항, 마지막 이벤트 시각, 이벤트 없으면 기록
  없음)도 함께 싣는다.
- `--json` JSON 출력, `--today YYYY-MM-DD` 기준일 지정,
  `--write` report_path 저장, `--output PATH` 지정 경로 저장.
- `--html [경로]`(기본 `docs/pm-dashboard.html`, `--write`와 동시 사용 가능)는
  단일 파일 자급자족 HTML 대시보드를 만든다: 외부 CDN/폰트/이미지/스크립트
  참조 금지, 인라인 CSS/JS만 사용 (React/Tailwind CDN 금지, 같은 시각
  언어를 인라인으로 구현). 개요/요구사항/데이터베이스/검증/변경이력/에이전트 탭으로 나누고
  (기본 개요, 키보드 접근 가능) 개요에 현재 진행 단계·구현 진척율
  요약·에이전트 상태 요약과 오늘 할 일을 보여주고 요약 숫자는
  4개만 둔다. 단계·에이전트 기록이 없으면 기록 없음으로
  표시하고 추정하지 않는다. 무채색
  위주에 강조색 1개, 상태 표시 외 장식 색·그라데이션·과한 둥근 모서리·
  두꺼운 그림자·이모지 금지, 숫자는 tabular-nums, 빈 상태·스켈레톤·
  긴 텍스트 말줄임을 포함한다. 요구사항 탭은 전체 목록·담당자
  필터·상세, 데이터베이스 탭은 ERD와 테이블 상세
  (DB 기록 없으면 숨김), 개요 탭 진척율 상세는 상태별 건수·담당자별 진척율·
  마일스톤 남은 가중치·잔여 일수·차단 기간(완료율 요약 중복 제외), 검증 탭은 마지막 verify
  실행 신선도(기록 없음/7일 초과 오래됨 경고)와 verify·게이트·리워드
  해킹 검사 기록(없으면 기록 없음), REQ별 검증 상태(done 증거 없음
  표시 포함)와 관계 그래프(REQ·마일스톤·담당자 노드와 소속·담당·
  파생(derived_from 중 실제 REQ ID와 일치하는 것만) 엣지)를 인라인
  SVG로 함께 보여준다 (결정적 열 배치, 드래그·확대/축소·검색·타입 필터·
  호버 강조·선택 상세, 연결 없는 REQ는 추적 끊김으로 구분, 노드
  400개 상한 초과 시 잘라내고 경고, JS 꺼짐 시 그래프는 표시되고
  상호작용만 비활성). 에이전트 탭은 에이전트별 상태 표(맡은
  요구사항·마지막 이벤트)와 `reports/execution-events.jsonl` 원장의
  오피스(상태별 내장 캐릭터 GIF — 눈 차등: 작업 중 크게 뜬 눈+땀·대기 처진 눈꺼풀로 졸음·완료 웃는 눈+반짝임·차단 굵은 X자 눈+떨림, 클릭 시 담당 요구사항·상태·마지막 이벤트·최근 활동 상세 팝업)/에이전트 카드/타임라인으로
  보여주고 선택 시 작업·상태·마지막 이벤트·시도 횟수·경과를 표시한다.
  모든 탭(개요·요구사항·데이터베이스·검증·변경이력·에이전트)에서 REQ 행/노드를 선택하면 같은 상세 패널이 열려 제목·종류(기획/개발)·상태·담당·기한·마일스톤·수용 기준·연결된 기획/SRS·문서/PR 링크·차단 사유 등 원장에 있는 필드만 보여준다 (없는 필드는 표시하지 않음). 키보드(Enter/Space)로 열고 닫기 버튼·Esc로 닫으며, 상세 본문은 서버 렌더링 시 이스케이프한다.
  REQ 선택 필드 `links{doc,pr}`/`blocked_since`/`blocked_reason`/
  `tests`/`verify`/`tdd_evidence`는 없으면 표시하지 않으며 기존 파일과
  호환된다. 사용자 문자열은 전부 HTML 이스케이프하고, 링크는 http(s)와
  상대 경로만 허용한다. 출력 경로는 실경로 기준 프로젝트 안이어야 한다
  (밖 symlink면 거부). 라이트/다크 모드와 모바일 가로 스크롤을 지원한다.
- 구 대시보드 자동 열기 스크립트/훅은 생성하지 않는다. 구버전 잔존
  (`scripts/dashboard_on_start.py`·SessionStart 배선)은 재렌더/doctor가
  감지해 안내한다 (자동 삭제 금지).
- `--serve [--port N]`(기본 8765, 0이면 빈 포트 자동)는 별도
  대시보드가 아니라 같은 대시보드를 로컬 서버
  프로세스 하나로 `127.0.0.1`에만 바인딩한다. 주소만 출력하고
  브라우저를 자동으로 열지 않으며 수동 실행 종료는 Ctrl+C다.
  요청 Host가 `127.0.0.1`·`localhost`·`::1` 중 하나가 아니면 403으로
  거부해 DNS 리바인딩을 막는다.
  `pm.dashboard_server: auto`(기본)면 SessionStart 훅이
  `--ensure-server`로 서버를 자동 실행해 주소를 출력한다. 신원
  (`/api/health`의 프로젝트 식별자·pid·포트와
  `.harness/dashboard-server.json`)이 확인된 서버가 이미 떠 있으면
  중복 실행하지 않고, 다른 프로젝트/프로그램이 기본 포트를 쓰면
  실제 bind 시도로 다음 포트를 찾는다. `off`면 자동 실행하지 않는다.
  `--server-status`로 상태·주소·pid를 보고, `--stop-server`는 신원이
  확인된 이 프로젝트 서버만 종료한다. `GET /`는 현재 파일 상태로 다시
  렌더링하고 에이전트 탭·개요 요약은 `/api/execution-events`를
  2초마다 polling한다. 그 외 경로는 전부 404이며 디렉터리 목록·파일
  서빙은 없다. `--html`/`--write`/`--output`/`--json`과 동시 사용은
  거부한다. pm.mode=none이면 pm_report.py가 없어 서버도 없다.
- 실행 이벤트 원장 `reports/execution-events.jsonl`: 랄프 루프가
  작업 시작·시도 종료·verify·reviewer·교차 리뷰·blocked·게이트
  실패·PR 단계를 기록한다. 필드는 시각·run_id·에이전트 역할/라벨·
  task_id·연결 REQ·이벤트·상태·시도·짧은 메시지뿐이며 프롬프트
  본문·비밀·파일 내용은 기록하지 않는다. reports/ 관례대로
  gitignore·커밋 제외, 2MiB 초과 시 최근 2,000줄만 유지, 표시는
  최근 500건. 프로젝트 밖 symlink면 랄프는 거부하고 대시보드·서버는
  읽지 않는다. 이벤트 문자열은 정적 HTML에서 이스케이프하고
  실시간 렌더링에서는 textContent로만 넣는다 (XSS 방지).
- 일반 세션 서브에이전트 선택 연동: Claude Code와 Codex 모두 공식
  `SubagentStart`/`SubagentStop` 훅이 있으나 기본 배선하지 않는다.
  사용자가 템플릿으로 `.claude/hooks/execution_event.py`를 수동
  생성해 직접 배선하면
  agent_type과 시작/종료만 원장에 기록된다 (응답 본문·트랜스크립트
  경로·원본 세션 ID 미기록, agent_type 빈 내부 헬퍼 제외, 항상
  exit 0). 랄프 에이전트는 별도 CLI 세션이라 이 훅과 무관하게
  랄프가 직접 기록한다. 실제 세션 표시는 미검증이다.
- `nag_on_start.py`(SessionStart 훅): 기존 원장(tasks.yaml/spec-seed.yaml)을
  재사용해 기한 초과·장기 차단(3일 이상)·담당 미정·기한 임박
  (overdue_warn_days 이내)을 상기시킨다. summary는 건수와 가장 오래된
  항목·다음 행동 한 줄, detail은 항목 목록까지 출력한다. 해당 항목이
  없거나 원장이 없으면 무출력이며, 실패해도 항상 exit 0이다. 대시보드는
  화면, 잔소리는 텍스트 요약으로 역할을 나눈다. 끄려면 seed
  `pm.nag_on_start`를 `off`로 바꾸고 재렌더한다.
- `--changes`는 스냅샷 대비 추가/삭제/변경된 REQ(제목·우선순위·담당·기한·
  마일스톤·상태와 수용 기준·정책 규칙·예외 변경)를 표시한다. 내용
  필드(acceptance/policy_rules/exceptions)는 본문이 아니라 건수+해시
  요약으로 비교하고, 구 스냅샷에 없던 필드는 거짓 변경으로 보지 않는다.
  스냅샷이 없으면 그 사실을 알린다.
  재렌더 전이면 미반영 변경을, 재렌더 후이면 마지막 렌더의 변경을 보여준다.
- 정적 파일은 원장을 고친 뒤 다시 생성해야 최신 상태가 보인다.
  서버 접속에서는 에이전트 탭·개요 요약만 실시간이고 다른 탭은 새로고침 시
  최신화된다. 외부 서비스 상시 연동이 아니다.

승인 게이트와 `sync_issues.py` 실행 규칙 (full 모드):

- spec-seed `approval: {approver, approved_at, scope}` 기록이 없으면
  render_specs가 거부한다 (경고 아님). 승인 외부 증거(spec
  `approval.evidence` 또는 harness-seed `interview.approval_evidence` 중
  하나)도 없으면 거부한다. doctor도 full 승인 기록과 외부 증거를 검사한다
  (구조 불일치는 FAIL, 기한 초과는 WARN).
- `sync_issues.py`는 REQ별 `gh issue create`(GitHub) 또는 `glab issue create`(GitLab) 명령을 만들되 기본은
  dry-run(명령만 출력)이고 `--execute` 명시 시에만 실행한다.
  라벨(REQ ID, `milestone:<이름>`), 마일스톤, 담당자(owner가 사용자명 형식일 때 `--assignee`)를 포함한다.
- 생성된 이슈는 `.harness/issue-map.yaml`에 REQ→이슈 번호로 기록해
  중복 생성을 막는다. 실행 중 실패하면 거기까지 기록하고 중단한다.
- 전제: GitHub + `gh` CLI 인증, 라벨/마일스톤 사전 생성.
  Jira 미지원. 실제 gh 이슈 생성 실환경은 미검증이며
  dry-run·목(mock) 검증만 했다는 점을 사용자에게 숨기지 않는다.

### traceability.yaml
- REQ ID → 설계 문서 → 코드 경로 → 테스트 경로 연결 원장.
- 빈 원장(`requirements: []`)만 생성한다. REQ 행은 자동 등록하지 않으며
  사람이 design/code/tests 연결을 직접 채운다. spec-seed REQ와 원장 행이
  어긋나면 doctor가 WARN, req_check가 P2로 알린다.
- frontmatter가 원본이고 이 파일은 생성/검증 대상이라는 원칙을 헤더에 명시.

### docs/adr/README.md
- `traceability.enabled`일 때 `traceability.adr_dir`(기본 `docs/adr`) 아래에
  결정 기록 시작점으로 생성한다. ADR 본문은 사람이 작성한다.

### .claude/hooks/precompact_handoff.py
- Claude Code 대상일 때만 생성하고 PreCompact 훅으로 배선한다.
  컨텍스트 압축 전에 작업 상태를 `.harness/handoff.md`에 남긴다.
  공통 보호 훅·Stop verify와 달리 Codex/OpenCode 전용 프로젝트에는 만들지 않는다.

### reports/.gitkeep
- `verification.verify_script`가 켜져 verify.sh와 Stop verify 훅을 만들 때
  함께 생성한다. Stop 훅 로그 폴더(`reports/`)를 저장소에 남기기 위한 빈 파일이다.

## MSA 상위 하네스

- topology.kind가 multi-repo-msa면: 공통 정책 seed를 상위에서 한 번 확정하고,
  서비스별 하네스는 상속 + override로 렌더한다.
- 계약 변경 승인 게이트(파괴적 변경 = 제공자+영향받는 소비자 전원,
  호환 변경 = 제공자+소비자 1)는 생성되는 CLAUDE.md에 한 줄로 언급한다.
  contracts/README 자체는 생성하지 않으므로, 승인 게이트 운영 규칙은 팀이 별도로 둔다.

## 구현 메모 (현행)

- deny_paths는 Read/Edit/Write 모두 차단하고, PreToolUse 훅(`.claude/hooks/protect_paths.py`)이 이중으로 막는다.
  훅은 fail-closed다: 입력 JSON 파싱 실패 시 통과시키지 않고 exit 2로 차단한다.
  Bash 검사는 경계 검사로 `.envrc` 같은 정상 파일은 막지 않고 `.env.local`은 막으며,
  서브셸·eval/exec·timeout·변수 경유·인코딩 파이프·here-doc 우회까지
  검사한다 (1.5.0). 다만 인터프리터 경유·스크립트 파일 내용·알 수 없는
  치환 결과 실행은 못 잡는다 (결정적 차단은 settings deny와 샌드박스 담당).
  이 한계는 사용자에게 숨기지 않는다.
  실제 Claude Code에서의 deny 규칙 의미론과 스킬 트리거 동작은 아직 검증되지 않았다.
- Stop 훅은 `.claude/hooks/stop_verify.sh`가 담당한다: `reports/`를 먼저 만들고,
  변경 서명(git status+diff를 hashlib로 해시; git이 없으면 파일 크기/mtime)이 같으면 verify를 건너뛰며, timeout은 python3로 걸어
  GNU timeout 없는 macOS에서도 동작한다.
- `.mcp.json`은 기존 항목을 보존하는 additive 병합이다.
- MSA면 서비스별 override를 렌더한다 (Claude: `CLAUDE.md`+`.claude/settings.json`, Codex/OpenCode: `AGENTS.md`).
- `presets`(private-aks/spring/python/vm-onprem/blank-pm, 복수 가능)가 있으면 해당 규칙 파일과
  실행 스킬 본문을 함께 생성한다.
- 스크립트는 PyYAML이 없으면 내장 최소 파서로 동작한다. 어느 경로든 YAML
  입력 상한(크기 1MiB/깊이 64/항목 100,000/문자열 100,000자, 앵커 폭주
  포함)이 적용된다 (`_yaml_guard.py`, 생성 스크립트는 내장 복사본).

- PreCompact 훅은 압축 전에 `.harness/handoff.md`에 작업 상태를 남긴다.
- 렌더 시 `.harness/manifest.yaml`에 적용된 파일 해시와 미적용 `.new` 제안(pending)을
  기록하고, doctor가 드리프트·미적용 제안·메타데이터 예산(description 총 8,000자)과
  컨텍스트 린트(지침 파일 CLAUDE.md/AGENTS.md 300줄·rules/스킬 200줄 상한
  초과와 깨진 내부 링크, WARN)를 보고한다. 상한은 생성물 실측보다 여유
  있어 생성물이 자기 린트에 걸리지 않는다. `.mcp.json`은 additive
  병합이라 드리프트 검사에서 제외한다.
- `--diff`는 충돌 파일의 unified diff를 보여주고, 적용 시 원본을
  `.harness-backup/<시각>/`에 백업한다. 백업은 최근 5개까지만 유지하고 오래된 것은 정리한다.
- manifest에는 seed 해시도 기록한다. doctor는 manifest 부재 시 FAIL을 내고,
  seed 해시가 현재 seed와 다르면 재렌더가 필요하다고 보고한다.
  doctor는 하위 폴더에서 실행해도 상위로 탐색해 프로젝트 루트를 찾는다.
- 프리셋 규칙에는 `paths:` 스코프를 걸어 관련 작업에서만 로드되게 한다.
- AKS/VM 프리셋이면 정책 체커(`scripts/check_k8s_policy.py`)를 복사해 verify.sh에 연결한다.

### .gitignore
- 하네스 산출물 중 제외가 필요한 항목을 기존 `.gitignore`에 줄 단위로 병합한다.
  기존 줄은 보존하고, 이미 있는 항목은 중복 추가하지 않는다.
  파일이 없으면 새로 만든다. 제외 항목에는 비밀 파일 `.env*`(예시
  `!.env.example`·`!.env.sample`·`!.env.template`만 예외로 되살림,
  순서 중요)와 대시보드 서버 상태·로그
  (`.harness/dashboard-server.json`·`.harness/dashboard-server.log`)가
  들어간다.

### managed settings (조직 배포)
- `team.managed_settings: true`면 `.harness/managed-settings.json`과
  `.harness/managed-settings.README.md`(배포 안내)를 생성한다.
- 실제 조직 배포는 관리자 권한이 필요한 수동 작업이다. 렌더러가 배포하지 않으며,
  완료 보고에 남은 수동 작업으로 남긴다.

## 병합 규칙 요약

| 대상 | 방식 | 충돌 시 |
|---|---|---|
| `.claude/settings.json` | deep merge (기존 allow·model 보존) | 양립 불가한 키가 있으면 원본 유지 + `.new` 제안 |
| `.codex/hooks.json` | deep merge (사용자 훅 보존, 하네스 훅 교체) | 파싱 실패/구조 충돌 시 원본 유지 + `.new` 제안 |
| `.codex/config.toml` | 병합 안 함 | 내용이 다르면 원본 유지 + `.new` 제안 |
| `.mcp.json` | additive 병합 (기존 서버 보존) | 기존 항목은 삭제·변경하지 않음 |
| `.gitignore` | 줄 단위 병합 (기존 줄 보존, 중복 없음) | — |
| 그 외 파일 | 내용이 다르면 `.new` 제안 | 원본 유지 |
| `.harness/manifest.yaml` | 렌더마다 직접 갱신 (유일한 예외) | 구버전 manifest도 재렌더 시 새 형식으로 갱신 |
| `.harness/rejected.yaml` | 거부 기록 유지 | 재렌더·업그레이드에도 보존 |
| `scripts/create_pr.py` | 생성 스크립트. 단계·설정 변경 재렌더 시 새 seed 설정으로 갱신 | `automation: none` 전환 시 자동 삭제 없이 경고 + doctor FAIL (수동 삭제) |
| `scripts/pm_report.py`, `scripts/sync_issues.py`, `scripts/nag_on_start.py` | 생성 스크립트. 모드·설정 변경 재렌더 시 새 seed 설정으로 갱신 | 모드 하향 전환 시 자동 삭제 없이 경고 + doctor FAIL (수동 삭제) |
| `.harness/policy.json` | targets·codex/opencode 매핑·tdd·pr·pm 결정 기록, 렌더마다 갱신 (doctor 대조용) | — |
| `.harness/spec-snapshot.yaml` | render_specs가 저장하는 요구사항 기준선 (이전본은 `.prev` 보관) | pm_report --changes 비교 기준 |

## .new 제안 거부 절차

적용하지 않을 제안은 기록 없이 지우지 않는다. 지우기만 하면 다음 렌더에서 다시 생긴다.

```bash
python3 scripts/render_harness.py harness-seed.yaml --project-dir . --reject <상대경로>
```

- `.harness/rejected.yaml`에 경로와 제안 내용의 해시를 기록한다.
  경로는 프로젝트 루트 기준 상대경로이며, 프로젝트 밖 경로는 거부된다.
- 재렌더 시 같은 해시의 제안은 다시 만들지 않는다.
  seed 변경으로 제안 내용이 달라지면 해시가 달라져 다시 제안된다.
- 거부를 되돌리려면 `.harness/rejected.yaml`에서 해당 항목을 지우고 재렌더한다.
- doctor는 거부 기록된 제안을 미적용 제안으로 세지 않는다.


## 기획/개발 요구사항 구분 (0.9.6)

- REQ `requirement_kind`는 `planning`(기획) 또는 `development`(개발)다.
  필드가 없는 기존 REQ는 개발 요구사항으로 취급한다.
- 기획에서 도출한 SRS는 `source_requirements`에 근거 RFP 요구사항 ID
  목록을 기록하고 `derived_from`에도 같은 ID를 남긴다. 렌더 산출물
  (요구사항/SRS/tasks/스냅샷)과 대시보드 그래프에 종류와 연결이 전파된다.
- `req_check.py`는 대응 SRS가 없는 RFP 요구사항, 근거 없는 SRS,
  잘못된 종류/연결 ID를 결정적으로 검사한다.
- 철학: SDD 스펙 정의 → RFP → SRS 서브 태스크 → 인터페이스 계약(개발 전, 주고받는 지점만) → BDD 검증 → TDD 개발. 작은 프로젝트는 계약 생략, 쉬운 모드는 용어 없이 묻고 기록만 매핑.
- RFP-SRS-인터페이스 계약-BDD: RFP 요구사항이 RFP, SRS가 SRS
  서브 태스크(covers N:M, modules, 담당·공정율)다. 최상위
  interfaces가 제공 모듈→계약→사용 모듈과 연산·이벤트별
  요청·응답·오류를 정의하고, BDD 시나리오(AC interfaces 연결)가
  계약을 검증한다. BDD 자체가 인터페이스 정의는 아니다.
  계약 변경 시 impact_check.py --contract IF-...로 영향 SRS와
  연결 BDD 시나리오를 확인한다. 성공 목표·기준은 SRS마다
  `success_goal`+`success_criteria`(SC-, verification 포함)로 적고
  제안은 `origin: proposed`·`[제안]`으로 표시한다.
