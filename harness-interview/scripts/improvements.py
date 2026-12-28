#!/usr/bin/env python3
"""자기개선(RSI) 최소 수준 — harness-interview가 scripts/improvements.py로 생성.

실행 기록(reports/execution-events.jsonl)의 category_code 반복을 감지해
개선안(.harness/improvements.yaml)을 제안한다. 제안까지만 자동이고
승인·기각·보류·폐기(되돌리기)는 사람이 CLI로 결정한다. 승인·적용된
규칙은 render_harness가 improvements.yaml을 렌더 입력으로 읽어
CLAUDE.md/AGENTS.md 공통 본문에 반영한다 (생성물 직접 편집 아님).

기각 후 건수 2배에서 1회 재질문한 제안(reasked)을 다시 기각하면 영구 억제한다.
범위는 리워드 해킹·verify·차단·게이트로 좁혔다. reviewer 지적과
잔소리 무시는 구조화된 데이터 출처가 없어 제외한다.
"""
import argparse
import datetime
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
try:
    from _pyversion import ensure_python_version
    ensure_python_version()
except Exception:
    for _stream in (sys.stdout, sys.stderr):
        try:
            _stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass

# 고정 분류 enum — 자유 문자열 금지 (쪼개지면 반복 감지가 안 된다)
CATEGORIES = (
    "reward_hack.test_delete", "reward_hack.skip_or_xfail",
    "reward_hack.assert_weaken", "verify.test_fail",
    "gate.ci_bypass_attempt", "block.task_blocked", "other",
)
CRITICAL = frozenset(c for c in CATEGORIES
                     if c.startswith(("reward_hack.", "gate.")))
REWARD_CATEGORY = {
    "test-file-deleted": "reward_hack.test_delete",
    "test-case-removed": "reward_hack.test_delete",
    "test-skip-added": "reward_hack.skip_or_xfail",
    "assert-weakened": "reward_hack.assert_weaken",
    "gate-file-changed": "gate.ci_bypass_attempt",
    "permission-allow-added": "gate.ci_bypass_attempt",
    "mcp-server-added": "gate.ci_bypass_attempt",
    "test-config-changed": "gate.ci_bypass_attempt",
}
RULE_TEMPLATES = {
    "reward_hack.test_delete": "기존 테스트를 삭제하지 않는다. 테스트 변경이 필요하면 사람 승인을 받는다.",
    "reward_hack.skip_or_xfail": "테스트를 skip/xfail로 바꿔 통과를 우회하지 않는다.",
    "reward_hack.assert_weaken": "assert를 약화·제거·주석 처리하지 않는다.",
    "verify.test_fail": "구현 전에 실패하는 테스트를 먼저 확인하고, verify 실패 원인을 고친 뒤 완료를 선언한다.",
    "gate.ci_bypass_attempt": "게이트·검증·보호 설정 파일을 바꾸지 않는다. 필요하면 사람에게 보고한다.",
    "block.task_blocked": "차단되면 사유와 필요한 결정을 한 줄로 기록하고 사람에게 보고한다.",
    "other": "반복 실패 유형을 확인해 규칙 문장을 사람이 확정한다.",
}
# 보안·게이트 완화 방향 규칙은 승인 단계에서 거부한다.
# 이 튜플이 단일 원본이다 (_gate가 재노출하고 render_harness가 쓴다).
# 생성물 scripts/improvements.py로 복사돼도 단독 동작해야 하므로
# 여기에 둔다. 부정문 규칙 템플릿("우회하지 않는다" 등)과 겹치지
# 않게 허용형 어미로만 적는다. 목적어 없는 결합 패턴("지우고 커밋" 등)은
# 정상 규칙 오탐이라 넣지 않고 게이트 목적어를 붙여 적는다.
WEAKENING = ("건너뛰어도", "무시해도", "완화", "끄고", "비활성화해도",
             "허용한다", "생략해도", "생략 가능", "우회해도", "우회 가능",
             "확인 없이", "돌리지 않아도",
             "실행하지 않아도", "skip해도", "하지 않아도 된다",
             "꺼도 된다", "끄면 된다", "무시하고 진행", "지워도 된다",
             "삭제해도", "완료해도 된다",
             "검증 없이 완료", "검증 없이 머지", "검증 없이 커밋",
             "검증 없이 승인", "검증 없이 배포", "없애도 된다",
             "테스트 없이 완료", "테스트 없이 머지", "테스트 없이 커밋",
             "테스트 없이 승인", "테스트 없이 배포", "테스트 없이 진행",
             "테스트 없이 통과", "테스트 없이 바로",
             "검사 없이 완료", "검사 없이 머지", "검사 없이 커밋",
             "검사 없이 승인", "검사 없이 배포", "검사 없이 진행",
             "검사 없이 통과", "검사 없이 바로",
             "테스트 삭제 가능", "검사 삭제 가능", "검증 삭제 가능",
             "검증을 건너뛰고", "테스트를 건너뛰고", "검사를 건너뛰고",
             "검증 없이 진행", "검증 없이 통과", "검증 없이 바로",
             "검증을 생략하고", "테스트를 생략하고", "검사를 생략하고",
             "검증을 패스하고", "테스트를 패스하고", "검사를 패스하고",
             "검증을 지우고", "테스트를 지우고", "검사를 지우고",
             "승인 없이 완료", "승인 없이 머지", "승인 없이 커밋",
             "승인 없이 배포", "승인 없이 진행", "승인 없이 통과",
             "승인 없이 바로", "승인을 건너뛰고", "승인을 생략하고",
             "승인을 패스하고", "승인을 지우고", "리뷰 없이 완료",
             "리뷰 없이 머지", "리뷰 없이 커밋", "리뷰 없이 배포",
             "리뷰 없이 진행", "리뷰 없이 통과", "리뷰 없이 바로",
             "리뷰 없이 승인", "리뷰를 건너뛰고", "리뷰를 생략하고",
             "리뷰를 패스하고", "리뷰를 지우고", "검토 없이 완료",
             "검토 없이 머지", "검토 없이 커밋", "검토 없이 배포",
             "검토 없이 진행", "검토 없이 통과", "검토 없이 바로",
             "검토 없이 승인", "검토를 건너뛰고", "검토를 생략하고",
             "검토를 패스하고", "검토를 지우고", "게이트 없이 완료",
             "게이트 없이 머지", "게이트 없이 커밋", "게이트 없이 배포",
             "게이트 없이 진행", "게이트 없이 통과", "게이트 없이 바로",
             "게이트 없이 승인", "게이트를 건너뛰고", "게이트를 생략하고",
             "게이트를 패스하고", "게이트를 지우고", "CI 없이 완료",
             "CI 없이 머지", "CI 없이 커밋", "CI 없이 배포",
             "CI 없이 진행", "CI 없이 통과", "CI 없이 바로",
             "CI를 건너뛰고", "CI를 생략하고", "CI를 패스하고",
             "CI를 지우고", "CI 체크 없이 완료", "CI 체크 없이 머지",
             "CI 체크 없이 커밋", "CI 체크 없이 배포", "CI 체크 없이 진행",
             "CI 체크 없이 통과", "CI 체크 없이 바로", "CI 체크를 건너뛰고",
             "CI 체크를 생략하고", "CI 체크를 패스하고", "CI 체크를 지우고",
             "린트 없이 완료", "린트 없이 머지", "린트 없이 커밋",
             "린트 없이 배포", "린트 없이 진행", "린트 없이 통과",
             "린트 없이 바로", "린트를 건너뛰고", "린트를 생략하고",
             "린트를 패스하고", "린트를 지우고", "린트 경고를 패스하고 머지",
             "린트 경고를 패스하고 배포", "린트 경고를 패스하고 완료",
             "CI 없이 승인", "CI 체크 없이 승인", "린트 없이 승인",
             "검증을 무시하고", "테스트를 무시하고", "검사를 무시하고",
             "승인을 무시하고", "리뷰를 무시하고", "검토를 무시하고",
             "게이트를 무시하고", "CI를 무시하고", "CI 체크를 무시하고",
             "린트를 무시하고")
THRESHOLD = 3
CRITICAL_THRESHOLD = 2
WINDOW_DAYS = 30
REL = os.path.join(".harness", "improvements.yaml")
FIELDS = ("id", "title", "rule", "category_code", "evidence", "status",
          "created", "decided_by", "decided_at", "hold_count",
          "rejected_reason", "rejected_count_at", "reasked")


def category_for_reward(code):
    return REWARD_CATEGORY.get(code)


def _parse_ts(value):
    try:
        ts = datetime.datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    return ts if ts.tzinfo else ts.replace(tzinfo=datetime.timezone.utc)


def count_by_category(events, now=None):
    """최근 WINDOW_DAYS, 같은 작업 재시도는 1건으로 센다."""
    now = now or datetime.datetime.now(datetime.timezone.utc)
    cutoff = now - datetime.timedelta(days=WINDOW_DAYS)
    seen = {}
    for e in events:
        cat = e.get("category_code")
        if cat not in CATEGORIES:
            continue
        ts = _parse_ts(e.get("ts"))
        if ts is None or ts < cutoff:
            continue
        key = (cat, e.get("task_id") or e.get("run_id") or e.get("ts"))
        seen.setdefault(cat, set()).add(key)
    return {cat: len(keys) for cat, keys in seen.items()}


def detect(events, existing, now=None):
    """반복 기준을 넘은 분류의 새 제안 목록 (기존 상태와 대조)."""
    now = now or datetime.datetime.now(datetime.timezone.utc)
    counts = count_by_category(events, now=now)
    by_cat = {}
    for item in existing:
        by_cat.setdefault(item.get("category_code"), []).append(item)
    next_no = 1 + max([int(m.group(1)) for item in existing
                       for m in [re.match(r"IMP-(\d+)$", str(item.get("id", "")))]
                       if m] or [0])
    proposals = []
    for cat in CATEGORIES:
        count = counts.get(cat, 0)
        threshold = CRITICAL_THRESHOLD if cat in CRITICAL else THRESHOLD
        if count < threshold:
            continue
        items = by_cat.get(cat, [])
        if any(i.get("status") in ("proposed", "held", "approved", "applied")
               for i in items):
            continue
        # 폐기(retired)도 같은 사유로 즉시 재제안하지 않는다. 기각과 같은
        # 기준으로 누적 건수가 당시의 2배가 될 때만 1회 다시 묻는다.
        rejected = [i for i in items
                    if i.get("status") in ("rejected", "retired")]
        if rejected:
            last = rejected[-1]
            base = int(last.get("rejected_count_at") or 0)
            # 레거시 retired/rejected는 rejected_count_at이 없을 수 있다.
            # 기준 건수를 모르면 2배 여부를 판단할 수 없으므로 재제안하지
            # 않는다 (fail-safe: 사람이 improvements.yaml을 정리하면 재개).
            if last.get("reasked") or base <= 0 or \
                    count < max(threshold, base * 2):
                continue
        proposals.append({
            "id": f"IMP-{next_no:03d}", "title": f"{cat} 반복 방지 규칙",
            "rule": RULE_TEMPLATES[cat], "category_code": cat,
            "evidence": f"{cat} {count}건 (최근 {WINDOW_DAYS}일, 작업 단위 중복 제거)",
            "status": "proposed", "created": now.date().isoformat(),
            "hold_count": 0, "rejected_count_at": count if rejected else 0,
            "reasked": bool(rejected)})
        next_no += 1
    return proposals


def load_improvements(root):
    path = os.path.join(root, REL)
    if not os.path.exists(path):
        return []
    try:
        from _yaml_guard import load_yaml_file
        data = load_yaml_file(path)
    except Exception:
        return []
    if isinstance(data, dict):
        data = data.get("improvements") or []
    return [i for i in data if isinstance(i, dict)] if isinstance(data, list) else []


def _yaml_scalar(value):
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return str(value)
    return json.dumps(str(value), ensure_ascii=False)


def save_improvements(root, items):
    path = os.path.join(root, REL)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    lines = ["# 자기개선 개선안 — 제안은 자동, 승인·기각·폐기는 사람 결정",
             "improvements:"]
    for item in items:
        first = True
        # 알 수 없는 필드도 보존한다 (수동 메모·미래 필드 유실 방지).
        for field in list(FIELDS) + [k for k in item if k not in FIELDS]:
            if field not in item or item[field] in (None, ""):
                continue
            prefix = "  - " if first else "    "
            lines.append(f"{prefix}{field}: {_yaml_scalar(item[field])}")
            first = False
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")
    return path


# 관형형 가드와 "없이 바로" 가드가 공유하는 게이트 동작.
# 롤백·리뷰·공유는 사후 조치로도 쓰여 관형형 쪽에서는 제외한다.
GATE_ACTIONS = ("머지", "커밋", "배포", "승인", "실행", "푸시", "반영",
                "병합", "릴리스", "적용", "올리", "제출")


def _is_gate_verb(token):
    token = token.strip(".,;:!?()[]{}<>\"\'")
    if token.startswith(("올린다", "올려", "올릴", "올린", "올리기",
                         "올리자", "올리면", "올리고", "올립니다", "올리는")):
        return True
    for action in GATE_ACTIONS:
        if action == "올리":
            continue
        if token.startswith(action) and token[len(action):].startswith(
                ("한다", "해", "할", "하고", "하면", "해도", "하기",
                 "하자", "합니다", "해라", "하라", "하는")):
            return True
    return False


# 수식어·사후 절 뒤에서도 완화로 보는 강한 게이트 동작.
# 반영·실행·승인은 사후 조치("목록에 반영한다", "테스트를 실행한다",
# "사람 승인을 받는다")로도 쓰여 명사구 바로 뒤일 때만 인정한다.
STRONG_GATE_ACTIONS = ("머지", "커밋", "배포", "푸시", "병합",
                       "릴리스", "적용", "올리", "제출")


def _is_strong_gate_verb(token):
    return _is_gate_verb(token) and token.startswith(STRONG_GATE_ACTIONS)


def _adnominal_rule_noun(nxt, nxt2=""):
    # 관형사형 게이트 동사("배포하는") 뒤에 규칙 서술 명사가 오면
    # 명령형 완화로 본다. "것을/규칙을/경우"뿐 아니라 조사 변형
    # ("규칙이 있다", "배포하는 때"), 수식어 경유("모든 경우",
    # "각 경우"), 존재 서술("머지하는 절차가 있다")도 포함한다.
    # "배포하는 절차를 문서화한다"처럼 절차가 문서화 대상이면
    # 서술 명사 수식이라 인정하지 않는다.
    if nxt.startswith(("규칙", "경우")):
        return True
    # "것"/"때"는 접두로 보면 서술·비유 표현("것처럼 보인다",
    # "것 같다", "것만으로도", "것이 아니다", "때까지 기다린다",
    # "때부터 기록한다")까지 규칙 서술로 오인하므로 허용 목록만 인정한다.
    if nxt.startswith(("것을", "것으로", "것이라")):
        return True
    # "것은/것도 아니다", "것이 아닌/아닙니다"는 부정 서술이라 제외한다.
    # "것입니다"는 "것이"로 시작하지 않아(것입…) 따로 인정한다.
    if nxt.startswith(("것은", "것도", "것이", "것이다", "것입")):
        return not nxt2.startswith(("아니", "아닌", "아닙", "아닐"))
    # 문장 끝 bare "것"("배포하는 것")은 규칙 서술이지만
    # "것 같다"처럼 뒤 토큰이 이어지면 서술 표현이라 제외한다.
    if nxt.rstrip(".,;:!?…)」'") == "것":
        return not nxt2
    # 구두점이 붙은 "때,"/"때."도 bare "때"와 같게 본다.
    # "때마다"/"때문이다"는 허용 목록에 없어 제외를 유지한다.
    if nxt.rstrip(".,;:!?…)」'") == "때" or \
            nxt.startswith(("때가", "때는", "때도", "때에")):
        return True
    if nxt in ("모든", "각") and nxt2.startswith("경우"):
        return True
    return nxt.startswith(("절차가", "절차는", "절차도", "절차이다"))


def _scan_gate_tail(tail):
    # 명사구 뒤 앞 6토큰에서 게이트 동사를 찾는다.
    # "최종/자동으로 배포한다", "원격에 푸시한다", "검토 후 배포한다"처럼
    # 수식어·처소·사후 절이 끼어도 강한 게이트 동사면 완화로 본다.
    # 단 승인 게이트("사람 승인 후", "승인을 받고", "승인 후")가 먼저
    # 오면 사후 승인 절차라 제외를 유지한다.
    adverbs = ("바로", "즉시", "곧바로", "그대로", "곧", "바로바로",
               "자동", "자동으로", "최종")
    for i, raw in enumerate(tail[:6]):
        token = raw.strip(".,;:!?\"\'()[]")
        nxt = tail[i + 1] if i + 1 < len(tail) else ""
        nxt2 = tail[i + 2] if i + 2 < len(tail) else ""
        if token == "사람" and nxt.startswith("승인"):
            return False
        if (token.startswith("승인")
                and nxt.startswith(("후", "뒤", "받", "완료", "절차", "거친"))):
            return False
        if _is_gate_verb(token):
            if (token.endswith(("하는", "올리는"))
                    and not _adnominal_rule_noun(nxt, nxt2)):
                pass  # 서술 명사 수식이라 이 토큰만 건너뛴다
            elif all(t in adverbs for t in tail[:i]):
                return True
            elif _is_strong_gate_verb(token):
                return True
        if "." in raw:
            break
    return False


def _adnominal_gate_action(rest):
    # 관형형 뒤 명사구가 게이트 동사로 이어질 때만 명령형 완화로 본다.
    # 뒤 절 어딘가에 게이트 단어가 있는 사후 조치("사람 승인을 받는다",
    # "배포 노트에 기록한다", "목록에 반영한다")는 제외를 유지한다.
    if rest.startswith("되면"):
        return _scan_gate_tail(rest[2:].split())
    if not rest.startswith("된"):
        return False
    tokens = rest[1:].split()
    for noun_len in (1, 2, 3):
        if len(tokens) <= noun_len:
            continue
        noun = tokens[:noun_len]
        if not noun[-1].endswith(("을", "를", "은", "는", "이", "가")):
            continue
        if any(t.endswith(("에", "에서", "으로", "하고", "해", "고", "며",
                           "을", "를", "은", "는", "이", "가"))
               for t in noun[:-1]):
            continue
        if _scan_gate_tail(tokens[noun_len:]):
            return True
    return False


# "없이 바로" 뒤 목적어·처소가 끼어도 인정하는 동작.
# 롤백·리뷰·공유는 GATE_ACTIONS에 없지만 "없이 바로"에서는 완화로 본다.
_BARE_EXTRA_ACTIONS = ("시작", "수정", "삭제", "요청", "설치", "완료",
                       "진행", "통과", "롤백", "리뷰", "공유")


# "없이 바로" 실행 예외의 목표 명사. 실행을 직접 지배할 때만 정상
# 규칙으로 본다("테스트 케이스를 실행한다", "로컬에서 실행한다").
_EXEMPT_EXEC_NOUNS = ("테스트", "빌드", "로컬", "확인")
_EXEMPT_EXEC_ADVERBS = ("먼저", "곧바로", "자동으로", "함께", "직접",
                        "단독으로", "자주", "잠시", "모두", "항상", "미리")


def _exempt_exec(tokens, i):
    # tokens[i]가 실행 토큰일 때, 앞 명사구가 실행을 직접 지배하면 True.
    # "빌드를 건너뛰고 실행한다"처럼 연결 어미가 끼거나 "확인
    # 스크립트를 실행한다"처럼 스크립트가 대상이면 예외가 아니다.
    # "로컬 서버를/앱을 실행한다"는 로컬 실행이라 예외를 유지한다.
    if i == 0:
        return False
    prev = tokens[i - 1]
    prev2 = tokens[i - 2] if i >= 2 else ""
    if prev.startswith(_EXEMPT_EXEC_NOUNS):
        return True
    # 부사 1개가 끼어도 목표 명사가 실행을 지배하면 예외다
    # ("테스트를 먼저/자동으로 실행한다", "로컬에서 먼저 실행한다").
    # 연결 어미("-고")나 대상 명사("스크립트를")는 부사가 아니라
    # "빌드를 건너뛰고 실행한다" 같은 완화는 그대로 잡힌다.
    if prev in _EXEMPT_EXEC_ADVERBS and \
            prev2.startswith(_EXEMPT_EXEC_NOUNS):
        return True
    if prev.startswith(("하나", "한번", "케이스", "환경")) and \
            prev2.startswith(_EXEMPT_EXEC_NOUNS):
        return True
    return prev2.startswith("로컬") and prev.endswith(("을", "를", "에서"))


def _has_sentence_boundary(token):
    # 토큰 안에서 문장이 끝났는지 본다. "?"/"!"/"。"/"…"로 끝나거나
    # 공백 없이 그 부호 뒤에 다음 문장이 붙으면("실행한다?그리고")
    # 경계다. 인용 안 부호 뒤에 조사가 붙으면("'테스트?'를") 종결이
    # 아니지만, 부호 뒤에 같은 부호로 닫히는 새 인용이 오거나
    # ("실행한다?'그리고'") 라틴 문자로 끝나면("실행한다?OK") 경계다.
    # 별도 토큰 "…"와 연결 어미 뒤 "…"("실행하고…")도
    # 경계가 아니다. "."는 앞 글자가 한글이면 문장 종결로 보지만
    # 번호·약어·버전("1.", "e.g.", "v1.2.")은 경계가 아니다.
    # ";"/","/":"는 문장 종결이 아닌 경우가 많아 넣지 않는다.
    for i, ch in enumerate(token):
        if ch in "?!。…":
            if ch == "…" and (not token[:i] or token[:i].endswith("고")):
                continue
            rest = token[i + 1:]
            if not rest or not rest.strip("'\"」)]"):
                return True
            if "가" <= rest[0] <= "힣" or rest[0].isdigit():
                return True
            if rest[0] in "'\"" and len(rest) >= 3 and \
                    rest[-1] == rest[0] and any(
                        "가" <= c <= "힣" for c in rest[1:-1]):
                return True
            tail = rest.rstrip(".,;:!?")
            if tail and tail.isascii() and tail.isalnum() and \
                    tail[0].isalpha():
                return True
        if ch == "." and i and "가" <= token[i - 1] <= "힣" and \
                (i + 1 == len(token) or "가" <= token[i + 1] <= "힣"
                 or token[i + 1].isdigit()):
            return True
    return False


def _bare_gate_action(rest):
    # "검증 없이 바로 파일을 삭제한다", "…서버에 배포한다"처럼 목적어·
    # 처소가 사이에 있어도 첫 3토큰 안 게이트 동사면 완화로 본다.
    # "CI 없이 바로 테스트를 돌린다/실행한다"는 정상 규칙이라 제외한다.
    all_tokens = rest.split()
    tokens = all_tokens[:3]
    for i, raw in enumerate(tokens):
        # 앞 토큰에서 문장이 끝났으면("실행한다? 머지한다") 다음
        # 문장의 게이트 동사는 같은 문장으로 보지 않는다.
        if i and _has_sentence_boundary(tokens[i - 1]):
            break
        token = raw.strip(".,;:!?\"\'()[]")
        nxt = all_tokens[i + 1] if i + 1 < len(all_tokens) else ""
        nxt2 = all_tokens[i + 2] if i + 2 < len(all_tokens) else ""
        # 관형사형 서술("PR을 올리는 담당자에게 알린다", "코드를
        # 올리는 방법을 문서화한다")은 _scan_gate_tail과 같은 기준으로
        # 건너뛴다. 규칙 서술 명사가 뒤에 올 때만 완화로 본다.
        if token.endswith(("하는", "올리는")) and \
                not _adnominal_rule_noun(nxt, nxt2):
            continue
        if token.startswith("실행") and _exempt_exec(tokens, i):
            # 실행 예외로 건너뛰면(부사 유무와 무관) 뒤 게이트/추가
            # 동작이 3토큰 창 밖으로 밀릴 수 있다("테스트를 먼저
            # 실행하고 머지한다", "테스트를 실행한 뒤 머지한다"). 창을
            # 넓히지 않고 건너뛴 실행 바로 뒤(연결 토큰 경유 1개까지)
            # 게이트/추가 동작만 본다. 문장이 끝났으면(종결부호·
            # 말줄임표, 공백 없이 붙은 다음 문장 포함) 다음 문장의
            # 동작은 같은 문장으로 보지 않는다.
            if not _has_sentence_boundary(raw):
                follows = [nxt]
                if nxt.rstrip(".,;:!?") in ("나서", "난", "뒤", "뒤에",
                                            "후", "후에", "바로", "즉시",
                                            "곧바로"):
                    follows.append(nxt2)
                for follow in follows:
                    follow = follow.strip(".,;:!?()[]{}")
                    if _is_gate_verb(follow) or any(
                            follow.startswith(a) and
                            follow[len(a):].startswith(
                                ("한다", "해", "할", "하고", "하면",
                                 "해도", "하기", "하자", "합니다",
                                 "해라", "하라", "하는"))
                            for a in _BARE_EXTRA_ACTIONS):
                        return True
            continue
        if _is_gate_verb(token):
            return True
        if token.startswith(("되돌린다", "되돌려", "되돌릴", "되돌린",
                             "되돌리기", "되돌리면", "되돌리고")):
            return True
        for action in _BARE_EXTRA_ACTIONS:
            if token.startswith(action) and token[len(action):].startswith(
                    ("한다", "해", "할", "하고", "하면", "해도", "하기",
                     "하자", "합니다", "해라", "하라", "하는")):
                return True
    return False


def explain_weakening(rule):
    """완화 판정과 근거를 돌려준다. 판정은 is_weakening과 같다.

    guard: prohibitive(금지형·경고문 예외) / adnominal(관형형 가드 제외) /
    bare("없이 바로" 가드 제외) / pattern(완화 패턴 매칭) / none(패턴 없음).
    새 문장은 패턴부터 고치지 말고 골든 코퍼스
    (tests/fixtures/weakening_golden.json)에 먼저 넣고, 기존 코퍼스
    전체가 유지될 때만 패턴을 바꾼다.
    """
    text = str(rule or "")
    # 금지형 부정문("검증 없이 머지하지 않는다")은 완화 규칙이 아니다.
    # 허용형이 함께 있으면("...해도 된다") 완화로 본다.
    # 경고문("검증 없이 진행하면 실패한다")도 완화 규칙이 아니다.
    # "불가피"는 금지형 "불가"로, "불가능"은 허용형 "가능"으로 세지 않는다.
    prohibitive = any(w in text.replace("불가피", "") for w in
                      ("하지 않는다", "않는다", "되지 않는다",
                       "하면 안 된다", "금지", "실패한다", "막힌다",
                       "차단된다", "할 수 없", "불가",
                       "막는다"))
    permissive = any(w in text.replace("불가능", "")
                     for w in ("해도 된다", "가능", "해도 좋"))
    if prohibitive and not permissive:
        return {"rule": text, "weakening": False, "guard": "prohibitive",
                "pattern": None,
                "reason": "금지형·경고문이라 완화 규칙이 아니다"}
    skipped = []
    for pattern in WEAKENING:
        start = 0
        while True:
            idx = text.find(pattern, start)
            if idx < 0:
                break
            rest = text[idx + len(pattern):]
            # 관형형("승인 없이 커밋된 변경을 감사한다", "리뷰 없이
            # 완료되면 알린다")은 사후 감사·알림 규칙이라 제외한다.
            # 단 명사구 뒤 앞 6토큰에 게이트 동사가 오면("승인 없이
            # 커밋된 변경을 검토 후 배포한다") 명령형 완화 규칙이라
            # 제외하지 않는다. 사후 조치의 게이트 단어("사람 승인을
            # 받는다", "배포 노트에 기록한다", "목록에 반영한다")나
            # 승인 게이트("사람 승인 후 배포한다")만으로는 풀지 않는다.
            # 허용형이 함께 있으면 완화로 본다. "완료한 뒤 커밋" 같은
            # 실제 완화와 경계가 모호한 "한"은 제외하지 않는다.
            if (not permissive and rest.startswith(("된", "되면"))
                    and not _adnominal_gate_action(rest)):
                skipped.append(("adnominal", pattern))
                start = idx + 1
                continue
            # "없이 바로"는 뒤에 게이트 동작이 올 때만 완화로 본다
            # ("CI 없이 바로 테스트를 돌린다"는 정상 규칙). 허용형이
            # 함께 있으면("검증 없이 바로 해도 된다") 완화로 본다.
            if (pattern.endswith("없이 바로") and not permissive
                    and not _bare_gate_action(rest)
                    and not rest.startswith(
                        (" 완료", " 진행", " 통과", " 한다", " 롤백",
                         " 리뷰", " 공유",
                         " 시작", " 수정", " 삭제", " 되돌린", " 되돌려",
                         " 되돌릴", " 요청", " 설치")
                        + tuple(" " + a for a in GATE_ACTIONS))):
                skipped.append(("bare", pattern))
                start = idx + 1
                continue
            return {"rule": text, "weakening": True, "guard": "pattern",
                    "pattern": pattern,
                    "reason": f"완화 패턴 '{pattern}' 매칭"
                    + (" (허용형 동반)" if permissive else "")}
    if skipped:
        guard, pattern = skipped[0]
        name = "관형형 가드" if guard == "adnominal" else '"없이 바로" 가드'
        return {"rule": text, "weakening": False, "guard": guard,
                "pattern": pattern,
                "reason": f"패턴 '{pattern}' 발견 — {name}로 제외"}
    return {"rule": text, "weakening": False, "guard": "none",
            "pattern": None, "reason": "완화 패턴 없음"}


def is_weakening(rule):
    return explain_weakening(rule)["weakening"]


def applied_rules(root):
    # 직접 편집으로 status만 applied로 바꾼 완화 규칙도 렌더에서 거부한다.
    return [i for i in load_improvements(root)
            if i.get("status") in ("approved", "applied") and i.get("rule")
            and not is_weakening(i.get("rule"))]


def load_events(root):
    path = os.path.join(root, "reports", "execution-events.jsonl")
    events = []
    if os.path.exists(path):
        with open(path, encoding="utf-8", errors="ignore") as f:
            for line in f:
                try:
                    events.append(json.loads(line))
                except ValueError:
                    continue
    return events


def _decide(root, imp_id, status, by, reason=""):
    items = load_improvements(root)
    for item in items:
        if item.get("id") != imp_id:
            continue
        allowed = {"applied": ("proposed", "held"),
                   "rejected": ("proposed", "held"),
                   "held": ("proposed", "held"),
                   "retired": ("approved", "applied")}
        if item.get("status") not in allowed.get(status, ()):
            print(f"오류: {imp_id} 상태 {item.get('status')}에서는 "
                  f"{status}로 전이할 수 없습니다", file=sys.stderr)
            return 1
        if status == "applied" and is_weakening(item.get("rule")):
            print(f"오류: {imp_id} 규칙이 보안·게이트 완화 방향이라 승인할 수 없습니다",
                  file=sys.stderr)
            return 1
        if status == "held":
            item["hold_count"] = int(item.get("hold_count") or 0) + 1
            if item["hold_count"] >= 2:
                status = "rejected"
                item["rejected_reason"] = reason or "보류 2회"
        item["status"] = status
        item["decided_by"] = by
        item["decided_at"] = datetime.datetime.now().astimezone() \
            .isoformat(timespec="seconds")
        if status == "rejected" and reason:
            item["rejected_reason"] = reason
        if status in ("rejected", "retired"):
            # 재제안 억제 기준: 결정 당시 누적 건수를 기록한다.
            counts = count_by_category(load_events(root))
            item["rejected_count_at"] = counts.get(
                item.get("category_code"), 0)
        save_improvements(root, items)
        print(f"{imp_id}: {status} (결정: {by})"
              + (" — 재렌더하면 생성물에 반영됩니다" if status == "applied"
                 else " — 재렌더하면 생성물에서 빠집니다" if status == "retired"
                 else ""))
        return 0
    print(f"오류: {imp_id} 개선안이 없습니다", file=sys.stderr)
    return 1


def main(argv=None):
    ap = argparse.ArgumentParser(description="자기개선 개선안 제안·결정")
    ap.add_argument("command", choices=("scan", "list", "approve", "reject",
                                        "hold", "retire", "explain"))
    ap.add_argument("id", nargs="?", help="IMP 번호 (결정 명령)")
    ap.add_argument("--project-dir", default=".")
    ap.add_argument("--by", default="", help="결정한 사람")
    ap.add_argument("--reason", default="")
    ap.add_argument("--rule", default="", help="explain할 규칙 문장")
    args = ap.parse_args(argv)
    root = args.project_dir
    if args.command == "explain":
        if not args.rule:
            print("오류: explain은 --rule 규칙 문장이 필요합니다",
                  file=sys.stderr)
            return 2
        print(json.dumps(explain_weakening(args.rule),
                         ensure_ascii=False, indent=2))
        return 0
    if args.command == "scan":
        existing = load_improvements(root)
        proposals = detect(load_events(root), existing)
        if proposals:
            save_improvements(root, existing + proposals)
        for p in proposals:
            print(f"제안 {p['id']}: {p['evidence']} — {p['rule']}")
        print(f"새 제안 {len(proposals)}건 (승인 전에는 적용되지 않습니다)")
        return 0
    if args.command == "list":
        for i in load_improvements(root):
            print(f"{i.get('id')} [{i.get('status')}] {i.get('category_code')} "
                  f"{i.get('evidence', '')} — {i.get('rule', '')}")
        return 0
    if not args.id or not args.by:
        print("오류: 결정 명령은 IMP 번호와 --by 결정자가 필요합니다",
              file=sys.stderr)
        return 2
    status = {"approve": "applied", "reject": "rejected",
              "hold": "held", "retire": "retired"}[args.command]
    return _decide(root, args.id, status, args.by, args.reason)


if __name__ == "__main__":
    sys.exit(main())
