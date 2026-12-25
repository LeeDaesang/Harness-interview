#!/usr/bin/env python3
"""코드 지도 최소 구현 (기본 꺼짐·수동 생성·조언 전용).

모듈·파일·import 관계만 기계적으로 뽑아 .harness/code-map.json에
기록한다. 사람이 generate를 실행한 프로젝트에만 생기며, 자동 생성·
자동 갱신은 없다. 지도는 조언용이다 — 게이트·완료 판정·차단 근거로
쓰지 않고, 수정 전에는 원본 파일을 직접 확인한다. code_paths를
자동으로 채우지도 않는다(후보 제안은 query 출력까지만).

언어 범위: Python(ast)·JS/TS(상대 경로 해석, 별칭은 미해석 표시)·
Java/Kotlin(패키지 단위 간선)만 import 간선을 만들고, 그 외 언어는
파일 목록만 기록한다. 호출 그래프·의미 요약은 없다.

낡음 검사: 생성 시점 HEAD SHA와 작업 트리 지문(열거 파일 내용 해시)을
기록하고, check/query/impact_check가 사용 시점에 지문을 다시 계산해
비교한다. 낡은 지도는 impact_check 추론 간선에 쓰지 않는다.
해석 커버리지(해석된 import 비율)를 함께 기록해 완전성 한계를
숫자로 보인다. 표준 라이브러리 import는 미해석으로 세지 않는다.

usage:
  code_map.py generate [--project-dir .]
  code_map.py check    [--project-dir .]   # 최신 exit 0, 낡음/없음 exit 1
  code_map.py query [파일|모듈|패키지] [--project-dir .] [--json]
"""
import argparse
import ast
import datetime
import hashlib
import json
import os
import re
import subprocess
import sys
import os as _os
sys.path.insert(0, _os.path.dirname(os.path.abspath(__file__)))
from _pyversion import ensure_python_version, ensure_utf8_output  # noqa: E402
ensure_python_version()
ensure_utf8_output()

SCHEMA_VERSION = 1
MAP_REL = ".harness/code-map.json"
MAX_FILES = 20000
MAX_PARSE_BYTES = 1024 * 1024

SKIP_DIRS = {".git", ".hg", ".svn", "node_modules", ".claude", ".codex",
             ".opencode",
             ".harness", ".harness-backup", "target", "build", "dist",
             "out", "vendor", "__pycache__", ".venv", "venv", "reports"}
SECRET_NAMES = {".env", "id_rsa", "id_ed25519", ".netrc", "credentials"}
SECRET_SUFFIXES = (".pem", ".key", ".p12", ".pfx")
BINARY_SUFFIXES = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico",
                   ".pdf", ".zip", ".gz", ".tar", ".jar", ".class",
                   ".so", ".dll", ".exe", ".bin", ".woff", ".woff2",
                   ".mp3", ".mp4", ".pyc"}

PY_SUFFIXES = {".py"}
JS_SUFFIXES = {".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".mts", ".cts"}
JAVA_SUFFIXES = {".java", ".kt", ".kts"}
LANG_BY_SUFFIX = {}
for _s in PY_SUFFIXES:
    LANG_BY_SUFFIX[_s] = "python"
for _s in JS_SUFFIXES:
    LANG_BY_SUFFIX[_s] = "javascript"
for _s in JAVA_SUFFIXES:
    LANG_BY_SUFFIX[_s] = "java"

# sys.stdlib_module_names는 3.10+라 3.8 하한용 최소 목록을 둔다.
_STDLIB_FALLBACK = {
    "os", "sys", "re", "json", "ast", "io", "abc", "enum", "math",
    "time", "datetime", "pathlib", "typing", "collections", "itertools",
    "functools", "hashlib", "subprocess", "argparse", "unittest",
    "logging", "threading", "asyncio", "urllib", "http", "socket",
    "sqlite3", "csv", "random", "string", "textwrap", "shutil",
    "tempfile", "glob", "struct", "dataclasses", "contextlib",
    "traceback", "warnings", "copy", "operator", "heapq", "bisect",
    "queue", "multiprocessing", "concurrent", "xml", "html", "email",
    "base64", "uuid", "decimal", "fractions", "statistics", "inspect",
    "importlib", "pkgutil", "platform", "signal", "errno", "stat",
    "fnmatch", "zipfile", "tarfile", "gzip", "zlib", "pickle", "shelve",
    "dbm", "configparser", "secrets", "ssl", "ftplib", "smtplib",
    "poplib", "imaplib", "telnetlib", "webbrowser", "ctypes", "array",
    "codecs", "locale", "gettext", "calendar", "zoneinfo", "graphlib",
}
STDLIB = set(getattr(sys, "stdlib_module_names", ()) or _STDLIB_FALLBACK)
JAVA_STDLIB_PREFIXES = ("java.", "javax.", "jdk.", "sun.", "kotlin.",
                        "kotlinx.coroutines")


class KoreanArgumentParser(argparse.ArgumentParser):
    def error(self, message):
        print(f"오류: 잘못된 인자입니다 ({message})", file=sys.stderr)
        self.print_usage(sys.stderr)
        sys.exit(2)


def _is_secret(rel):
    name = rel.rsplit("/", 1)[-1].lower()
    return (name in SECRET_NAMES or name.startswith(".env.")
            or name.startswith("id_rsa") or name.startswith("id_ed25519")
            or name.endswith(SECRET_SUFFIXES))


def _git(root, *args):
    try:
        return subprocess.run(["git", *args], cwd=root, capture_output=True,
                              text=True, encoding="utf-8", errors="replace")
    except OSError:
        return None


def head_sha(root):
    result = _git(root, "rev-parse", "HEAD")
    if result is not None and result.returncode == 0:
        return result.stdout.strip() or None
    return None


def enumerate_files(root):
    """지도에 넣을 상대 경로 목록 (gitignore 존중, 비밀·벤더·심링크 제외)."""
    paths = None
    result = _git(root, "ls-files", "--cached", "--others",
                  "--exclude-standard", "-z")
    if result is not None and result.returncode == 0:
        paths = [p for p in result.stdout.split("\0") if p.strip()]
    if paths is None:
        paths = []
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = sorted(
                d for d in dirnames
                if d not in SKIP_DIRS
                and not os.path.islink(os.path.join(dirpath, d)))
            for name in sorted(filenames):
                rel = os.path.relpath(os.path.join(dirpath, name), root)
                paths.append(rel.replace(os.sep, "/"))
    out = []
    root_real = os.path.realpath(root)
    for rel in paths:
        rel = rel.replace("\\", "/").strip()
        while rel.startswith("./"):
            rel = rel[2:]
        if not rel or rel == MAP_REL:
            continue
        parts = rel.split("/")
        if any(p in SKIP_DIRS for p in parts[:-1]):
            continue
        if _is_secret(rel):
            continue
        if os.path.splitext(rel)[1].lower() in BINARY_SUFFIXES:
            continue
        full = os.path.join(root, *parts)
        if os.path.islink(full) or not os.path.isfile(full):
            continue
        if os.path.commonpath([root_real, os.path.realpath(full)]) != root_real:
            continue
        out.append(rel)
        if len(out) >= MAX_FILES:
            break
    return sorted(set(out))


def _read_bytes(root, rel):
    try:
        with open(os.path.join(root, *rel.split("/")), "rb") as f:
            return f.read()
    except OSError:
        return None


def worktree_fingerprint(root, files=None):
    """열거 파일의 (경로, 내용 해시) 전체 해시. dirty 변경도 잡는다."""
    if files is None:
        files = enumerate_files(root)
    digest = hashlib.sha256()
    for rel in files:
        data = _read_bytes(root, rel)
        file_hash = hashlib.sha256(data or b"").hexdigest()
        digest.update(rel.encode("utf-8"))
        digest.update(b"\0")
        digest.update(file_hash.encode("ascii"))
        digest.update(b"\n")
    return digest.hexdigest()


# ------------------------------------------------------------------ 파서

def _python_module_name(rel):
    path = rel[:-3] if rel.endswith(".py") else rel
    parts = path.split("/")
    if parts and parts[0] == "src":
        parts = parts[1:]
    if parts and parts[-1] == "__init__":
        parts = parts[:-1]
    return ".".join(parts)


def _python_edges(rel, text, module_index):
    edges = []
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return edges
    package = _python_module_name(rel)
    if not rel.endswith("/__init__.py") and "." in package:
        package = package.rsplit(".", 1)[0]
    elif not rel.endswith("/__init__.py"):
        package = ""

    def add(spec, dotted):
        if not dotted:
            return
        top = dotted.split(".")[0]
        target = None
        candidate = dotted
        while candidate:
            if candidate in module_index:
                target = module_index[candidate]
                break
            candidate = candidate.rpartition(".")[0]
        if target is None and top in STDLIB:
            return  # 표준 라이브러리는 미해석으로 세지 않는다
        edges.append({"from": rel, "to": target, "spec": spec,
                      "lang": "python", "resolved": target is not None})

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                add(alias.name, alias.name)
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                base_parts = package.split(".") if package else []
                keep = len(base_parts) - (node.level - 1)
                base = ".".join(base_parts[:max(keep, 0)])
                dotted = ".".join(p for p in (base, node.module or "") if p)
                spec = "." * node.level + (node.module or "")
            else:
                dotted = node.module or ""
                spec = dotted
            add(spec, dotted)
            for alias in node.names:
                if alias.name != "*":
                    add(spec, ".".join(p for p in (dotted, alias.name) if p))
    return edges


_JS_PATTERNS = [
    re.compile(r"""\bimport\s+(?:[^'"]*?\sfrom\s*)?['"]([^'"]+)['"]"""),
    re.compile(r"""\bexport\s+[^'"]*?\sfrom\s*['"]([^'"]+)['"]"""),
    re.compile(r"""\brequire\s*\(\s*['"]([^'"]+)['"]\s*\)"""),
    re.compile(r"""\bimport\s*\(\s*['"]([^'"]+)['"]\s*\)"""),
]
_JS_EXTS = (".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".mts",
            ".cts", ".json")


def _strip_js_comments(text):
    out, i, n = [], 0, len(text)
    quote = None
    while i < n:
        ch = text[i]
        if quote:
            out.append(ch)
            if ch == "\\" and i + 1 < n:
                out.append(text[i + 1])
                i += 2
                continue
            if ch == quote:
                quote = None
            i += 1
            continue
        if ch in ("'", '"', "`"):
            quote = ch
            out.append(ch)
            i += 1
        elif text.startswith("//", i):
            end = text.find("\n", i)
            i = n if end < 0 else end
        elif text.startswith("/*", i):
            end = text.find("*/", i + 2)
            i = n if end < 0 else end + 2
        else:
            out.append(ch)
            i += 1
    return "".join(out)


def _js_edges(rel, text, file_set):
    edges, seen = [], set()
    cleaned = _strip_js_comments(text)
    base_dir = rel.rsplit("/", 1)[0] if "/" in rel else ""
    for pattern in _JS_PATTERNS:
        for match in pattern.finditer(cleaned):
            spec = match.group(1)
            if spec in seen:
                continue
            seen.add(spec)
            target = None
            if spec.startswith(("./", "../")):
                joined = os.path.normpath(
                    os.path.join(base_dir, spec)).replace(os.sep, "/")
                candidates = [joined] + [joined + ext for ext in _JS_EXTS] \
                    + [joined + "/index" + ext for ext in _JS_EXTS]
                for candidate in candidates:
                    if candidate in file_set:
                        target = candidate
                        break
            edges.append({"from": rel, "to": target, "spec": spec,
                          "lang": "javascript",
                          "resolved": target is not None})
    return edges


_JAVA_PACKAGE = re.compile(r"(?m)^\s*package\s+([\w.]+)\s*;?")
_JAVA_IMPORT = re.compile(r"(?m)^\s*import\s+(?:static\s+)?([\w.]+(?:\.\*)?)\s*;?")


def _java_package(text):
    match = _JAVA_PACKAGE.search(text)
    return match.group(1) if match else ""


def _java_edges(rel, text, known_packages):
    edges = []
    own = _java_package(text)
    for match in _JAVA_IMPORT.finditer(text):
        spec = match.group(1)
        if spec.startswith(JAVA_STDLIB_PREFIXES):
            continue
        candidate = spec[:-2] if spec.endswith(".*") else spec
        target_pkg = None
        probe = candidate
        while probe:
            if probe in known_packages:
                target_pkg = probe
                break
            probe = probe.rpartition(".")[0]
        edges.append({"from": rel, "to": None, "spec": spec,
                      "lang": "java", "resolved": target_pkg is not None,
                      "from_package": own, "to_package": target_pkg})
    return edges


# ------------------------------------------------------------------ 생성

def build_map(root):
    files = enumerate_files(root)
    file_set = set(files)
    contents = {}
    for rel in files:
        data = _read_bytes(root, rel)
        if data is None or len(data) > MAX_PARSE_BYTES:
            contents[rel] = None
        else:
            contents[rel] = data.decode("utf-8", errors="replace")

    module_index = {}
    for rel in files:
        if rel.endswith(".py"):
            name = _python_module_name(rel)
            if name:
                module_index.setdefault(name, rel)
    java_packages = {}
    for rel in files:
        if os.path.splitext(rel)[1].lower() in JAVA_SUFFIXES \
                and contents.get(rel):
            pkg = _java_package(contents[rel])
            if pkg:
                java_packages.setdefault(pkg, []).append(rel)

    file_entries, edges = [], []
    for rel in files:
        suffix = os.path.splitext(rel)[1].lower()
        lang = LANG_BY_SUFFIX.get(suffix, "other")
        entry = {"path": rel, "lang": lang}
        text = contents.get(rel)
        if lang == "python":
            entry["module"] = _python_module_name(rel)
            if text:
                edges.extend(_python_edges(rel, text, module_index))
        elif lang == "javascript":
            if text:
                edges.extend(_js_edges(rel, text, file_set))
        elif lang == "java":
            entry["package"] = _java_package(text) if text else ""
            if text:
                edges.extend(_java_edges(rel, text, set(java_packages)))
        file_entries.append(entry)

    # 같은 (from, to, spec) 중복 간선 제거
    unique, seen = [], set()
    for edge in edges:
        key = (edge["from"], edge["to"], edge["spec"],
               edge.get("to_package"))
        if key not in seen:
            seen.add(key)
            unique.append(edge)
    edges = sorted(unique, key=lambda e: (e["from"], e["spec"]))

    modules = {}
    for name, rel in sorted(module_index.items()):
        modules.setdefault(name, {"name": name, "kind": "python",
                                  "files": []})["files"].append(rel)
    for pkg, rels in sorted(java_packages.items()):
        modules.setdefault(pkg, {"name": pkg, "kind": "java-package",
                                 "files": []})["files"].extend(sorted(rels))

    resolved = sum(1 for e in edges if e["resolved"])
    total = len(edges)
    return {
        "schema_version": SCHEMA_VERSION,
        "generated_at": datetime.datetime.now(
            datetime.timezone.utc).isoformat(timespec="seconds"),
        "head_sha": head_sha(root),
        "worktree_fingerprint": worktree_fingerprint(root, files),
        "advisory": "조언 전용 지도입니다. 게이트·완료 판정 근거로 쓰지 "
                    "말고 수정 전 원본 파일을 확인하세요.",
        "files": file_entries,
        "modules": sorted(modules.values(), key=lambda m: m["name"]),
        "edges": edges,
        "coverage": {
            "total": total,
            "resolved": resolved,
            "unresolved": total - resolved,
            "ratio": round(resolved / total, 4) if total else 1.0,
        },
    }


def _ensure_gitignore(root):
    dest = os.path.join(root, ".gitignore")
    existing = ""
    if os.path.isfile(dest) and not os.path.islink(dest):
        with open(dest, encoding="utf-8", errors="ignore") as f:
            existing = f.read()
    if MAP_REL in {line.strip() for line in existing.splitlines()}:
        return False
    addition = ""
    if existing and not existing.endswith("\n"):
        addition += "\n"
    addition += MAP_REL + "\n"
    with open(dest, "a", encoding="utf-8", newline="\n") as f:
        f.write(addition)
    return True


def generate(root):
    harness_dir = os.path.join(root, ".harness")
    if os.path.islink(harness_dir):
        raise ValueError(".harness가 심링크입니다. 지도를 만들지 않습니다.")
    os.makedirs(harness_dir, exist_ok=True)
    _ensure_gitignore(root)
    data = build_map(root)
    dest = os.path.join(root, *MAP_REL.split("/"))
    tmp = dest + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
        f.write("\n")
    os.replace(tmp, dest)
    return data


def load_map(root):
    """(지도 dict 또는 None, 오류 문자열 또는 None)."""
    dest = os.path.join(root, *MAP_REL.split("/"))
    if os.path.islink(dest) or not os.path.isfile(dest):
        return None, ("코드 지도가 없습니다 (기본 꺼짐 — 필요하면 "
                      "code_map.py generate로 수동 생성)")
    try:
        with open(dest, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError) as exc:
        return None, f"코드 지도를 읽을 수 없습니다: {exc}"
    if not isinstance(data, dict) \
            or data.get("schema_version") != SCHEMA_VERSION \
            or not isinstance(data.get("edges"), list) \
            or not isinstance(data.get("files"), list):
        return None, "코드 지도 스키마가 맞지 않습니다 (재생성 필요)"
    return data, None


def freshness(root, data=None):
    """(최신 여부, 사유). 지도 없으면 (False, 사유)."""
    if data is None:
        data, error = load_map(root)
        if data is None:
            return False, error
    if data.get("head_sha") != head_sha(root):
        return False, "HEAD가 바뀌어 코드 지도가 낡았습니다 (재생성 필요)"
    if data.get("worktree_fingerprint") != worktree_fingerprint(root):
        return False, "작업 트리가 바뀌어 코드 지도가 낡았습니다 (재생성 필요)"
    return True, "코드 지도 최신"


def query(root, target=None):
    data, error = load_map(root)
    if data is None:
        return None, error
    fresh, reason = freshness(root, data)
    result = {"target": target, "fresh": fresh, "freshness": reason,
              "coverage": data.get("coverage", {}),
              "generated_at": data.get("generated_at"),
              "advisory": data.get("advisory", "")}
    if not target:
        result["summary"] = {
            "files": len(data["files"]),
            "modules": len(data.get("modules", [])),
            "edges": len(data["edges"]),
        }
        return result, None
    target = target.replace("\\", "/")
    module_files = set()
    for module in data.get("modules", []):
        if module.get("name") == target:
            module_files.update(module.get("files", []))
    outgoing, incoming = [], []
    for edge in data["edges"]:
        if edge["from"] == target or edge["from"] in module_files \
                or edge.get("from_package") == target:
            outgoing.append(edge)
        if edge.get("to") == target or edge.get("to") in module_files \
                or edge.get("to_package") == target:
            incoming.append(edge)
    result["outgoing"] = outgoing
    result["incoming"] = incoming
    return result, None


def main(argv=None):
    parser = KoreanArgumentParser(
        prog="code_map.py",
        description="코드 지도 최소 구현 (기본 꺼짐·수동 생성·조언 전용). "
                    "게이트·완료 판정 근거로 쓰지 마세요.")
    sub = parser.add_subparsers(dest="command")
    for name, help_text in (
            ("generate", "지도를 수동 생성 (.harness/code-map.json)"),
            ("check", "낡음 검사 (최신 exit 0, 낡음/없음 exit 1)"),
            ("query", "파일·모듈·패키지의 import 관계 질의")):
        child = sub.add_parser(name, help=help_text)
        child.add_argument("--project-dir", default=".")
        if name == "query":
            child.add_argument("target", nargs="?", default=None)
            child.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if not args.command:
        parser.print_usage(sys.stderr)
        return 2
    root = os.path.abspath(args.project_dir)
    if not os.path.isdir(root):
        print(f"오류: 프로젝트 폴더가 없습니다: {root}", file=sys.stderr)
        return 2
    if args.command == "generate":
        try:
            data = generate(root)
        except (OSError, ValueError) as exc:
            print(f"오류: 코드 지도를 만들 수 없습니다: {exc}",
                  file=sys.stderr)
            return 2
        cov = data["coverage"]
        print(f"코드 지도 생성: {MAP_REL} (파일 {len(data['files'])}개, "
              f"간선 {len(data['edges'])}개, 해석 커버리지 "
              f"{cov['resolved']}/{cov['total']})")
        print("조언 전용입니다. 게이트·완료 판정 근거로 쓰지 말고 "
              "수정 전 원본을 확인하세요. 커밋하지 않습니다(gitignore).")
        return 0
    if args.command == "check":
        fresh, reason = freshness(root)
        print(reason)
        return 0 if fresh else 1
    result, error = query(root, args.target)
    if result is None:
        print(f"오류: {error}", file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    if not result["fresh"]:
        print(f"경고: {result['freshness']}")
    cov = result["coverage"]
    print(f"코드 지도 (생성 {result['generated_at']}, 해석 커버리지 "
          f"{cov.get('resolved', 0)}/{cov.get('total', 0)}) — 조언 전용, "
          "수정 전 원본 확인")
    if "summary" in result:
        s = result["summary"]
        print(f"파일 {s['files']}개, 모듈 {s['modules']}개, "
              f"간선 {s['edges']}개")
        return 0
    print(f"\n## {result['target']}가 import하는 것")
    for edge in result["outgoing"]:
        dest = edge.get("to") or edge.get("to_package") or "(미해석)"
        print(f"- {edge['spec']} → {dest}")
    if not result["outgoing"]:
        print("- 없음")
    print(f"\n## {result['target']}를 import하는 것")
    for edge in result["incoming"]:
        print(f"- {edge['from']} ({edge['spec']})")
    if not result["incoming"]:
        print("- 없음")
    return 0


if __name__ == "__main__":
    sys.exit(main())
