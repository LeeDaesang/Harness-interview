#!/usr/bin/env python3
"""PR/MR 자동화 스크립트 템플릿 — harness-interview가 프로젝트 scripts/create_pr.py로 생성한다.

생성 시 PLATFORM_PROVIDER/PR_AUTOMATION/PR_CONFIG 자리에 seed 결정이 내장된다.
GitHub는 PR(gh), GitLab은 MR(glab)이다. 단계: draft(1)=push+Draft까지 /
ready(2)=리뷰어+라벨+CI 체크 대기 / auto-merge(3)=2단계+베이스 브랜치
보호(필수 승인·필수 체크) 확인 후 자동 머지. 각 단계는 상위 단계 동작을
절대 실행하지 않는다 (1단계에서 리뷰어 지정·체크 대기·머지 금지).
전제: 사용자 CLI 로그인(gh auth login / glab auth login) + push 권한.
토큰은 이 스크립트·seed·policy 어디에도 저장하지 않는다.
원장(tasks.yaml/traceability.yaml)과 CODEOWNERS는 줄 단위로만 가볍게
읽되, 파일 크기 상한 1MiB를 넘는 파일은 읽지 않고 건너뛴다 (YAML 입력
상한과 같은 기준 — 거대 파일로 인한 지연 방지).
기본 PR 본문에는 교차 리뷰 섹션이 항상 들어가며, 원장의
ralph_post_steps.cross_note가 있으면 자동으로 실리고 없으면
"미기록"으로 표시된다 (--cross-review로 명시 가능).
"""
import argparse
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import urllib.parse
from pathlib import Path
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
MIN_PYTHON = (3, 8)  # shlex.join 등 실제 하한
if sys.version_info[:2] < MIN_PYTHON:
    print(f"오류: Python 3.8 이상이 필요합니다 "
          f"(현재 Python {sys.version_info[0]}.{sys.version_info[1]}). "
          "Python을 업그레이드한 뒤 다시 실행하세요.", file=sys.stderr)
    raise SystemExit(2)

PLATFORM_PROVIDER = "__PLATFORM_PROVIDER__"
if PLATFORM_PROVIDER not in ("github", "gitlab"):
    PLATFORM_PROVIDER = "github"  # 템플릿 원본 직접 실행/구형 생성본
PR_AUTOMATION = "__PR_AUTOMATION__"
try:
    PR_CONFIG = json.loads(r"""__PR_CONFIG_JSON__""")
except Exception:  # 템플릿 원본을 직접 실행한 경우
    PR_CONFIG = {}
LEVELS = {"none": 0, "draft": 1, "ready": 2, "auto-merge": 3}
MAX_LEDGER_BYTES = 1024 * 1024  # YAML 입력 상한과 동일 (1MiB)
MAX_LEDGER_ENTRIES = 10000
LEVEL = LEVELS.get(PR_AUTOMATION, 0)


def run(cmd, capture=False):
    # Windows CreateProcess는 PATHEXT(.bat/.cmd)를 찾지 못하므로
    # 경로 구분자 없는 실행 파일명은 shutil.which로 실제 경로를 찾는다.
    if cmd and os.sep not in cmd[0] and not (os.altsep and os.altsep in cmd[0]):
        found = shutil.which(cmd[0])
        if found:
            cmd = [found, *cmd[1:]]
    return subprocess.run(cmd, capture_output=capture, text=True, encoding="utf-8")


def git_output(*args):
    r = run(["git", *args], capture=True)
    return r.stdout.strip() if r.returncode == 0 else ""


def codeowners_reviewers(root="."):
    """CODEOWNERS에서 소유자(@user, @org/team)를 중복 없이 뽑는다."""
    for rel in ("CODEOWNERS", ".github/CODEOWNERS", ".gitlab/CODEOWNERS", "docs/CODEOWNERS"):
        path = os.path.join(root, rel)
        if not os.path.exists(path):
            continue
        try:
            if os.path.getsize(path) > MAX_LEDGER_BYTES:
                continue  # 상한 초과 파일은 읽지 않는다
        except OSError:
            continue
        owners = []
        for line in Path(path).read_text(encoding="utf-8", errors="ignore").splitlines(True):
            line = line.split("#", 1)[0].strip()
            for token in line.split()[1:]:
                if token.startswith("@") and token[1:] not in owners:
                    owners.append(token[1:])
        return owners
    return []


def ledger_entries(root="."):
    """tasks.yaml/traceability.yaml에서 (id, title, status) 목록을 가볍게 읽는다."""
    entries = []
    for name in ("tasks.yaml", "traceability.yaml"):
        path = os.path.join(root, name)
        if not os.path.exists(path):
            continue
        try:
            if os.path.getsize(path) > MAX_LEDGER_BYTES:
                continue  # 상한 초과 원장은 읽지 않는다 (제목은 인자/커밋으로)
        except OSError:
            continue
        current = {}
        for line in Path(path).read_text(encoding="utf-8", errors="ignore").splitlines(True):
            m = re.match(r"\s*-\s*id:\s*(\S+)", line)
            if m:
                if current.get("id"):
                    entries.append(current)
                current = {"id": m.group(1).strip("\"'")}
                continue
            m = re.match(r"\s+(title|status|cross_note):\s*(.+)", line)
            if m and current:
                current[m.group(1)] = m.group(2).strip().strip("\"'")[:500]
            if len(entries) >= MAX_LEDGER_ENTRIES:
                break
        if current.get("id"):
            entries.append(current)
        if entries:
            break
    return entries


def cross_review_text(args, entries):
    """PR 본문 교차 리뷰 줄: --cross-review 명시 > 원장 cross_note >
    미기록 표시. 미수행 사실이 조용히 빠지지 않게 기본값도 보인다."""
    explicit = getattr(args, "cross_review", None)
    if explicit:
        value = str(explicit).strip()
        if value in ("performed", "수행"):
            return "교차 리뷰 수행"
        if value in ("skipped", "미수행"):
            return "교차 리뷰 미수행"
        if value.startswith("skipped:"):
            reason = value.split(":", 1)[1].strip()
            return f"교차 리뷰 미수행 ({reason})" if reason \
                else "교차 리뷰 미수행"
        return value
    notes = [e["cross_note"] for e in entries if e.get("cross_note")]
    if notes:
        return notes[-1]
    return "미기록 — 교차 리뷰 수행/미수행 사유를 채우세요 " \
           "(--cross-review performed|skipped:<사유>)"


def resolve_title_body(args):
    """제목·본문: 인자 > SRS 원장 > 마지막 커밋 메시지 순."""
    entries = ledger_entries()
    done = [e for e in entries if e.get("status") == "done"] or entries
    title = args.title
    if not title and done:
        last = done[-1]
        title = f"{last['id']} {last.get('title', '')}".strip()
    if not title and not args.dry_run:
        title = git_output("log", "-1", "--pretty=%s")
    if not title:
        title = "<MR 제목>" if PLATFORM_PROVIDER == "gitlab" else "<PR 제목>"
    if args.body:
        body = args.body
    else:
        lines = ["## 변경 요약", ""]
        if done:
            for e in done:
                lines.append(f"- {e['id']} {e.get('title', '')}".rstrip())
        elif not args.dry_run:
            commit_body = git_output("log", "-1", "--pretty=%b")
            lines.append(commit_body or title)
        else:
            lines.append(title)
        lines += ["", "## 검증", "",
                  f"- verify 결과: {args.verify_result}",
                  "", "## 교차 리뷰", "",
                  f"- {cross_review_text(args, entries)}",
                  "", "## 비고", "",
                  f"- {'MR' if PLATFORM_PROVIDER == 'gitlab' else 'PR'} 자동화 단계: {PR_AUTOMATION} "
                  "(harness-interview 생성 스크립트)"]
        body = "\n".join(lines) + "\n"
    return title, body


def recheck_policy(root="."):
    """실행 시점 재확인: seed/policy의 현재 단계·evidence·CI와 대조.

    단계 하향 후 잔존 스크립트(내장 단계가 옛 값)가 그대로 실행되는
    경로를 막는다. policy.json이 있으면 그 값을, harness-seed.yaml이
    있으면 pr.automation 표기를 함께 본다. 문제 목록 반환.
    """
    problems = []
    policy = None
    policy_path = os.path.join(root, ".harness", "policy.json")
    if os.path.exists(policy_path):
        try:
            with open(policy_path, encoding="utf-8") as f:
                policy = json.load(f)
        except Exception as e:
            problems.append(f".harness/policy.json을 읽을 수 없습니다 ({e})")
    if isinstance(policy, dict):
        current = (policy.get("pr") or {}).get("automation")
        if current != PR_AUTOMATION:
            problems.append(
                f"policy pr.automation={current}인데 이 스크립트는 "
                f"{PR_AUTOMATION} 단계로 생성됐습니다 (단계 하향 후 "
                "잔존 스크립트일 수 있습니다)")
        if LEVEL >= 2 and not (policy.get("verification") or {}).get(
                "ci_gate"):
            problems.append(
                "ready/auto-merge인데 policy verification.ci_gate가 "
                "꺼져 있습니다 (CI 체크 없이 진행할 수 없습니다)")
        policy_provider = (policy.get("platform") or {}).get("provider")
        if policy_provider and policy_provider != PLATFORM_PROVIDER:
            problems.append(
                f"policy platform.provider={policy_provider}인데 이 "
                f"스크립트는 {PLATFORM_PROVIDER}용으로 생성됐습니다")
        if LEVEL == 3 and not policy.get("approval_evidence"):
            problems.append(
                "auto-merge인데 policy approval_evidence가 없습니다")
    elif LEVEL == 3:
        problems.append(
            "auto-merge인데 .harness/policy.json이 없어 승인 증거를 "
            "재확인할 수 없습니다")
    seed_path = os.path.join(root, "harness-seed.yaml")
    if os.path.exists(seed_path):
        try:
            with open(seed_path, encoding="utf-8") as f:
                text = f.read(MAX_LEDGER_BYTES)
        except OSError:
            text = ""
        match = re.search(r"(?m)^pr:\s*\n(?:[ \t]+.*\n)*?[ \t]+automation:"
                          r"\s*([A-Za-z-]+)", text)
        provider_match = re.search(
            r"(?m)^platform:\s*\n(?:[ \t]+.*\n)*?[ \t]+provider:"
            r"\s*([A-Za-z-]+)", text) or re.search(
            r"(?m)^platform:\s*([A-Za-z-]+)\s*$", text)
        if provider_match and provider_match.group(1).lower() != \
                PLATFORM_PROVIDER:
            problems.append(
                f"harness-seed.yaml platform.provider="
                f"{provider_match.group(1)}인데 이 스크립트는 "
                f"{PLATFORM_PROVIDER}용으로 생성됐습니다")
        if match and match.group(1) != PR_AUTOMATION:
            problems.append(
                f"harness-seed.yaml pr.automation={match.group(1)}인데 "
                f"이 스크립트는 {PR_AUTOMATION} 단계로 생성됐습니다")
    return problems


def base_problem(args, level=None):
    """auto-merge에서 --base로 seed 결정과 다른 베이스를 지정하면 거부.

    보호 규칙을 확인한 베이스와 실제 머지 대상이 달라지는 경로를 막는다.
    """
    if (LEVEL if level is None else level) != 3:
        return []
    configured = PR_CONFIG.get("base_branch") or "main"
    if getattr(args, "base", None) and args.base != configured:
        return [f"auto-merge 베이스는 seed 결정({configured})으로 고정됩니다 "
                f"(--base {args.base} 거부). 바꾸려면 seed pr.base_branch를 "
                "고치고 재렌더하세요"]
    return []


def auto_merge_preflight(base, runner=None):
    """브랜치 보호·필수 리뷰·필수 체크 확인. 문제 목록 반환.

    확인 불가(API 실패·파싱 실패·저장소 확인 불가)도 문제로 본다 —
    보호가 없으면 gh pr merge --auto가 사실상 즉시 머지이기 때문이다.
    """
    runner = runner or run
    if PLATFORM_PROVIDER == "gitlab":
        return _gitlab_auto_merge_preflight(base, runner)
    problems = []
    r = runner(["gh", "repo", "view", "--json", "nameWithOwner",
                "--jq", ".nameWithOwner"], capture=True)
    slug = (r.stdout or "").strip() if r.returncode == 0 else ""
    if not re.fullmatch(r"[\w.-]+/[\w.-]+", slug or ""):
        return ["auto-merge 사전 확인 불가: gh repo view로 저장소를 "
                "확인할 수 없습니다 (브랜치 보호 미확인 상태에서는 "
                "auto-merge를 실행하지 않습니다)"]
    api = f"repos/{slug}/branches/{urllib.parse.quote(base, safe='')}/protection"
    r = runner(["gh", "api", api], capture=True)
    if r.returncode != 0:
        return [f"auto-merge 사전 확인 실패: {base} 브랜치 보호를 "
                "확인할 수 없습니다 (보호 없음 또는 권한 부족). "
                "브랜치 보호를 설정한 뒤 다시 실행하세요"]
    try:
        protection = json.loads(r.stdout or "")
    except Exception:
        return ["auto-merge 사전 확인 실패: 브랜치 보호 응답을 "
                "해석할 수 없습니다"]
    if not isinstance(protection, dict):
        return ["auto-merge 사전 확인 실패: 브랜치 보호 응답 형식 오류"]
    reviews = protection.get("required_pull_request_reviews") or {}
    count = reviews.get("required_approving_review_count") or 0
    if not isinstance(count, int) or count < 1:
        problems.append(
            f"{base} 브랜치 보호에 필수 승인 리뷰가 없습니다 "
            "(required_approving_review_count >= 1 필요)")
    checks = protection.get("required_status_checks") or {}
    contexts = checks.get("contexts") or []
    check_list = checks.get("checks") or []
    if not contexts and not check_list:
        problems.append(
            f"{base} 브랜치 보호에 필수 상태 체크가 없습니다 "
            "(required_status_checks 필요)")
    return problems


def _gitlab_auto_merge_preflight(base, runner):
    """GitLab 보호 브랜치·필수 승인 확인. 확인 불가도 중단(fail-closed)."""
    quoted = urllib.parse.quote(base, safe="")
    r = runner(["glab", "api",
                f"projects/:id/protected_branches/{quoted}"],
               capture=True)
    if r.returncode != 0:
        return [f"auto-merge 사전 확인 실패: {base} 보호 브랜치를 "
                "확인할 수 없습니다 (보호 없음 또는 권한 부족). "
                "보호 브랜치를 설정한 뒤 다시 실행하세요"]
    try:
        protected = json.loads(r.stdout or "")
    except Exception:
        return ["auto-merge 사전 확인 실패: 보호 브랜치 응답을 "
                "해석할 수 없습니다"]
    if not isinstance(protected, dict) or not protected.get("name"):
        return ["auto-merge 사전 확인 실패: 보호 브랜치 응답 형식 오류"]
    r = runner(["glab", "api", "projects/:id/approval_rules"],
               capture=True)
    if r.returncode != 0:
        return ["auto-merge 사전 확인 실패: 승인 규칙(approval_rules)을 "
                "확인할 수 없습니다"]
    try:
        rules = json.loads(r.stdout or "")
    except Exception:
        return ["auto-merge 사전 확인 실패: 승인 규칙 응답을 "
                "해석할 수 없습니다"]
    if not isinstance(rules, list) or not any(
            isinstance(rule, dict)
            and isinstance(rule.get("approvals_required"), int)
            and rule["approvals_required"] >= 1 for rule in rules):
        return [f"{base}에 필수 승인 규칙이 없습니다 "
                "(approval_rules approvals_required >= 1 필요). "
                "파이프라인 성공만으로 자동 머지하지 않습니다"]
    return []


def build_commands(args, branch, title, reviewers):
    """단계별 실행 명령 목록. 상위 단계 명령은 하위 단계에 절대 포함되지 않는다."""
    base = args.base or PR_CONFIG.get("base_branch") or "main"
    if PLATFORM_PROVIDER == "gitlab":
        cmds = [["glab", "auth", "status"]]
        if args.create_branch:
            cmds.append(["git", "checkout", "-b", branch])
        cmds.append(["git", "push", "-u", "origin", branch])
        create = ["glab", "mr", "create", "--source-branch", branch,
                  "--target-branch", base, "--title", title,
                  "--description", "<본문>", "--yes"]
        if LEVEL == 1:
            create.append("--draft")
        if LEVEL >= 2:
            for label in PR_CONFIG.get("labels") or []:
                create += ["--label", label]
            for reviewer in reviewers:
                create += ["--reviewer", reviewer.lstrip("@")]
        cmds.append(create)
        if LEVEL >= 2:
            cmds.append(["glab", "ci", "status", "--branch", branch])
        if LEVEL == 3:
            merge = ["glab", "mr", "merge", branch, "--auto-merge",
                     "--yes"]
            method = PR_CONFIG.get("merge_method") or "squash"
            if method == "squash":
                merge.append("--squash")
            elif method == "rebase":
                merge.append("--rebase")
            cmds.append(merge)
        return cmds
    cmds = [["gh", "auth", "status"]]
    if args.create_branch:
        cmds.append(["git", "checkout", "-b", branch])
    cmds.append(["git", "push", "-u", "origin", branch])
    create = ["gh", "pr", "create", "--base", base, "--head", branch,
              "--title", title, "--body", "<본문>"]
    if LEVEL == 1:
        create.append("--draft")
    if LEVEL >= 2:
        for label in PR_CONFIG.get("labels") or []:
            create += ["--label", label]
        for reviewer in reviewers:
            create += ["--reviewer", reviewer]
    cmds.append(create)
    if LEVEL >= 2:
        cmds.append(["gh", "pr", "checks", branch, "--watch"])
    if LEVEL == 3:
        method = PR_CONFIG.get("merge_method") or "squash"
        cmds.append(["gh", "pr", "merge", branch, "--auto", f"--{method}"])
    return cmds


def main(argv=None):
    ap = argparse.ArgumentParser(
        description=f"{'MR' if PLATFORM_PROVIDER == 'gitlab' else 'PR'} 자동화 ({PR_AUTOMATION} 단계, harness-interview 생성). "
                    "사용자 CLI 로그인 전제, 토큰 미저장.")
    ap.add_argument("--dry-run", action="store_true",
                    help="실행할 명령만 출력하고 아무것도 실행하지 않음")
    ap.add_argument("--allow-dirty", action="store_true",
                    help="작업 트리가 더러워도 진행 (기본은 거부)")
    ap.add_argument("--title", help="PR/MR 제목 (기본: SRS 원장 → 커밋 메시지)")
    ap.add_argument("--body", help="PR/MR 본문 (기본: 원장/커밋 기반 자동 작성)")
    ap.add_argument("--verify-result", default="미실행 — verify.sh 결과를 확인해 채우세요",
                    help="본문에 넣을 verify 결과")
    ap.add_argument("--cross-review", default=None,
                    metavar="performed|skipped:<사유>",
                    help="본문 교차 리뷰 섹션 값 (기본: 원장 "
                         "cross_note 자동 연동, 없으면 미기록 표시)")
    ap.add_argument("--branch", help="헤드 브랜치 (기본: 현재 브랜치)")
    ap.add_argument("--create-branch", metavar="SLUG",
                    help="branch_prefix+SLUG 브랜치를 새로 만들어 사용")
    ap.add_argument("--base", help="베이스 브랜치 (기본: seed pr.base_branch)")
    args = ap.parse_args(argv)

    if LEVEL == 0:
        print("오류: PR/MR 자동화가 꺼져 있습니다 (pr.automation=none). "
              "seed에서 단계를 정하고 재렌더하세요.", file=sys.stderr)
        return 2

    problems = recheck_policy()
    if problems:
        for problem in problems:
            print(f"오류: 실행 시점 재확인 실패: {problem}", file=sys.stderr)
        print("seed/policy 현재 결정과 스크립트 내장 단계가 다릅니다. "
              "재렌더해 스크립트를 현재 단계로 다시 생성하세요.",
              file=sys.stderr)
        return 2

    base_problems = base_problem(args)
    if base_problems:
        for problem in base_problems:
            print(f"오류: {problem}", file=sys.stderr)
        return 2

    prefix = PR_CONFIG.get("branch_prefix") or "feature/"
    if args.create_branch:
        branch = args.create_branch
        if not branch.startswith(prefix):
            branch = prefix + branch
    else:
        branch = args.branch or ("<현재-브랜치>" if args.dry_run
                                  else git_output("rev-parse", "--abbrev-ref", "HEAD"))
    reviewers = []
    if LEVEL >= 2:
        reviewers = list(PR_CONFIG.get("reviewers") or []) or codeowners_reviewers()
    title, body = resolve_title_body(args)
    commands = build_commands(args, branch, title, reviewers)

    if args.dry_run:
        print(f"{'MR' if PLATFORM_PROVIDER == 'gitlab' else 'PR'} 자동화 단계: {PR_AUTOMATION} (dry-run — 아무것도 실행하지 않음)")
        print(f"제목: {title}")
        print("본문:")
        print(body)
        print("실행할 명령:")
        for cmd in commands:
            print("  " + shlex.join(cmd))
        if LEVEL == 1:
            print("1단계(draft): Ready 전환·리뷰 요청·머지는 사람이 합니다.")
        elif LEVEL == 2:
            print("2단계(ready): 머지는 사람이 합니다.")
        else:
            print("3단계(auto-merge): 실행 시 베이스 브랜치 보호·필수 리뷰·"
                  "필수 체크를 먼저 확인하고, 미충족·확인 불가면 중단합니다.")
        return 0

    # --- 실제 실행 전제 확인 ---
    cli = "glab" if PLATFORM_PROVIDER == "gitlab" else "gh"
    if not shutil.which(cli):
        print(f"오류: {cli} CLI가 없습니다. 설치하고 `{cli} auth login` 하세요.",
              file=sys.stderr)
        return 2
    if not shutil.which("git"):
        print("오류: git이 없습니다.", file=sys.stderr)
        return 2
    base = args.base or PR_CONFIG.get("base_branch") or "main"
    if not branch or branch == "HEAD":
        print("오류: 현재 브랜치를 확인할 수 없습니다 (detached HEAD?).", file=sys.stderr)
        return 2
    if branch == base and not args.create_branch:
        print(f"오류: 베이스 브랜치({base})에서는 PR/MR을 만들 수 없습니다. "
              "작업 브랜치로 이동하거나 --create-branch를 쓰세요.", file=sys.stderr)
        return 2
    if not args.allow_dirty and git_output("status", "--porcelain"):
        print("오류: 작업 트리가 더럽습니다. 커밋하거나 --allow-dirty를 명시하세요.",
              file=sys.stderr)
        return 2
    if run([cli, "auth", "status"], capture=True).returncode != 0:
        print(f"오류: {cli} 인증이 안 돼 있습니다. `{cli} auth login` 후 다시 실행하세요.",
              file=sys.stderr)
        return 2

    if LEVEL == 3:
        preflight = auto_merge_preflight(base)
        if preflight:
            for problem in preflight:
                print(f"오류: {problem}", file=sys.stderr)
            return 2

    for cmd in commands[1:]:  # auth status는 위에서 확인 완료
        actual = [body if part == "<본문>" else part for part in cmd]
        print("+ " + shlex.join(cmd))
        result = run(actual, capture=(cmd[1:3] in (["pr", "create"], ["mr", "create"])))
        if result.returncode != 0:
            detail = ((result.stdout or "") + (result.stderr or "")).strip()
            print(f"오류: 명령 실패 (exit {result.returncode}): {shlex.join(cmd)}"
                  + (f"\n{detail}" if detail else ""), file=sys.stderr)
            if cmd[1:3] in (["pr", "checks"], ["ci", "status"]):
                print("CI 체크가 실패했거나 완료되지 않았습니다. PR/MR은 열려 있으니 "
                      "체크 결과를 확인하세요.", file=sys.stderr)
            return result.returncode or 1
        if cmd[1:3] in (["pr", "create"], ["mr", "create"]) and result.stdout.strip():
            print(result.stdout.strip())
    if LEVEL == 1:
        print(f"Draft {'MR' if PLATFORM_PROVIDER == 'gitlab' else 'PR'} 생성 완료. Ready 전환·리뷰 요청·머지는 사람이 합니다.")
    elif LEVEL == 2:
        print(f"{'MR' if PLATFORM_PROVIDER == 'gitlab' else 'PR'} 생성 + 체크 대기 완료. 머지는 사람이 합니다.")
    else:
        print(f"{'MR' if PLATFORM_PROVIDER == 'gitlab' else 'PR'} 생성 + 체크 통과 + 자동 머지 활성화 완료.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
