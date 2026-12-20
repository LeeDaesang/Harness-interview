#!/usr/bin/env python3
"""PR 자동화 스크립트 템플릿 — harness-interview가 프로젝트 scripts/create_pr.py로 생성한다.

생성 시 PR_AUTOMATION/PR_CONFIG 자리에 seed의 pr 결정이 내장된다.
단계: draft(1)=push+Draft PR까지 / ready(2)=PR+리뷰어+라벨+CI 체크 대기 /
auto-merge(3)=2단계+체크 통과 시 자동 머지. 각 단계는 상위 단계 동작을
절대 실행하지 않는다 (1단계에서 리뷰어 지정·체크 대기·머지 금지).
전제: GitHub + gh CLI 인증 + push 권한. GitLab 미지원.
원장(tasks.yaml/traceability.yaml)과 CODEOWNERS는 줄 단위로만 가볍게
읽되, 파일 크기 상한 1MiB를 넘는 파일은 읽지 않고 건너뛴다 (YAML 입력
상한과 같은 기준 — 거대 파일로 인한 지연 방지).
"""
import argparse
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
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
    for rel in ("CODEOWNERS", ".github/CODEOWNERS", "docs/CODEOWNERS"):
        path = os.path.join(root, rel)
        if not os.path.exists(path):
            continue
        try:
            if os.path.getsize(path) > MAX_LEDGER_BYTES:
                continue  # 상한 초과 파일은 읽지 않는다
        except OSError:
            continue
        owners = []
        for line in open(path, encoding="utf-8", errors="ignore"):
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
        for line in open(path, encoding="utf-8", errors="ignore"):
            m = re.match(r"\s*-\s*id:\s*(\S+)", line)
            if m:
                if current.get("id"):
                    entries.append(current)
                current = {"id": m.group(1).strip("\"'")}
                continue
            m = re.match(r"\s+(title|status):\s*(.+)", line)
            if m and current:
                current[m.group(1)] = m.group(2).strip().strip("\"'")[:500]
            if len(entries) >= MAX_LEDGER_ENTRIES:
                break
        if current.get("id"):
            entries.append(current)
        if entries:
            break
    return entries


def resolve_title_body(args):
    """제목·본문: 인자 > REQ 원장 > 마지막 커밋 메시지 순."""
    entries = ledger_entries()
    done = [e for e in entries if e.get("status") == "done"] or entries
    title = args.title
    if not title and done:
        last = done[-1]
        title = f"{last['id']} {last.get('title', '')}".strip()
    if not title and not args.dry_run:
        title = git_output("log", "-1", "--pretty=%s")
    if not title:
        title = "<PR 제목>"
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
                  "", "## 비고", "",
                  f"- PR 자동화 단계: {PR_AUTOMATION} "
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
        if match and match.group(1) != PR_AUTOMATION:
            problems.append(
                f"harness-seed.yaml pr.automation={match.group(1)}인데 "
                f"이 스크립트는 {PR_AUTOMATION} 단계로 생성됐습니다")
    return problems


def build_commands(args, branch, title, reviewers):
    """단계별 실행 명령 목록. 상위 단계 명령은 하위 단계에 절대 포함되지 않는다."""
    base = args.base or PR_CONFIG.get("base_branch") or "main"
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
        description=f"PR 자동화 ({PR_AUTOMATION} 단계, harness-interview 생성). "
                    "GitHub/gh CLI 전제, GitLab 미지원.")
    ap.add_argument("--dry-run", action="store_true",
                    help="실행할 명령만 출력하고 아무것도 실행하지 않음")
    ap.add_argument("--allow-dirty", action="store_true",
                    help="작업 트리가 더러워도 진행 (기본은 거부)")
    ap.add_argument("--title", help="PR 제목 (기본: REQ 원장 → 커밋 메시지)")
    ap.add_argument("--body", help="PR 본문 (기본: 원장/커밋 기반 자동 작성)")
    ap.add_argument("--verify-result", default="미실행 — verify.sh 결과를 확인해 채우세요",
                    help="본문에 넣을 verify 결과")
    ap.add_argument("--branch", help="헤드 브랜치 (기본: 현재 브랜치)")
    ap.add_argument("--create-branch", metavar="SLUG",
                    help="branch_prefix+SLUG 브랜치를 새로 만들어 사용")
    ap.add_argument("--base", help="베이스 브랜치 (기본: seed pr.base_branch)")
    args = ap.parse_args(argv)

    if LEVEL == 0:
        print("오류: PR 자동화가 꺼져 있습니다 (pr.automation=none). "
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
        print(f"PR 자동화 단계: {PR_AUTOMATION} (dry-run — 아무것도 실행하지 않음)")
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
            print("3단계(auto-merge): 체크 통과 시 자동 머지가 활성화됩니다.")
        return 0

    # --- 실제 실행 전제 확인 ---
    if not shutil.which("gh"):
        print("오류: gh CLI가 없습니다. GitHub CLI를 설치하고 `gh auth login` 하세요.",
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
        print(f"오류: 베이스 브랜치({base})에서는 PR을 만들 수 없습니다. "
              "작업 브랜치로 이동하거나 --create-branch를 쓰세요.", file=sys.stderr)
        return 2
    if not args.allow_dirty and git_output("status", "--porcelain"):
        print("오류: 작업 트리가 더럽습니다. 커밋하거나 --allow-dirty를 명시하세요.",
              file=sys.stderr)
        return 2
    if run(["gh", "auth", "status"], capture=True).returncode != 0:
        print("오류: gh 인증이 안 돼 있습니다. `gh auth login` 후 다시 실행하세요.",
              file=sys.stderr)
        return 2

    for cmd in commands[1:]:  # gh auth status는 위에서 확인 완료
        actual = [body if part == "<본문>" else part for part in cmd]
        print("+ " + shlex.join(cmd))
        result = run(actual, capture=(cmd[:3] == ["gh", "pr", "create"]))
        if result.returncode != 0:
            detail = ((result.stdout or "") + (result.stderr or "")).strip()
            print(f"오류: 명령 실패 (exit {result.returncode}): {shlex.join(cmd)}"
                  + (f"\n{detail}" if detail else ""), file=sys.stderr)
            if cmd[:3] == ["gh", "pr", "checks"]:
                print("CI 체크가 실패했거나 완료되지 않았습니다. PR은 열려 있으니 "
                      "체크 결과를 확인하세요.", file=sys.stderr)
            return result.returncode or 1
        if cmd[:3] == ["gh", "pr", "create"] and result.stdout.strip():
            print(result.stdout.strip())
    if LEVEL == 1:
        print("Draft PR 생성 완료. Ready 전환·리뷰 요청·머지는 사람이 합니다.")
    elif LEVEL == 2:
        print("PR 생성 + 체크 대기 완료. 머지는 사람이 합니다.")
    else:
        print("PR 생성 + 체크 통과 + 자동 머지 활성화 완료.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
