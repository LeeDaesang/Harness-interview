#!/usr/bin/env python3
"""Phase 0 자동 스캔: 레포 신호를 탐지해 인터뷰 초깃값을 제안한다.

usage: scan_repo.py [project-dir] [--json]
탐지: 스택/빌드 파일(루트 + services/apps/packages 등 하위, 최대 깊이 제한),
k8s·helm·compose, 기존 .claude 하네스, CI, 계약/문서.
출력: 사람이 읽는 요약 + seed에 넣을 제안값 (presets 포함).
각 탐지에는 confidence(HIGH/MEDIUM/LOW)가 붙는다:
  HIGH   = 파일/의존성 증거로 확정 (빌드 파일, spring-boot 의존성, 기존 하네스, CI)
  MEDIUM = 정황 추정 (매니페스트 있는 k8s→private-aks, compose→vm-onprem, 서비스 다수→multi)
  LOW    = 신호가 약하거나 없음 (빈 k8s/ 디렉터리, blank-pm, single)
라우팅: HIGH는 근거와 함께 기본값 적용, MEDIUM은 인터뷰 확인 질문, LOW는 보류.

주의: build.gradle/pom.xml만으로는 spring으로 확정하지 않는다. 의존성 문자열
(spring-boot, org.springframework 등)이 있을 때만 spring HIGH이고, 없으면
java/gradle·java/maven 스택으로만 보고한다. 빈 k8s/ 디렉터리만으로도
private-aks를 확정하지 않는다 (매니페스트 yaml/Chart.yaml 증거 필요).
"""
import json
import os
import re
import sys
import os as _os
sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
from _pyversion import ensure_python_version  # noqa: E402
ensure_python_version()

# (파일명, 언어, 빌드 도구, 빌드 명령, 테스트 명령)
SIGNALS = [
    ("build.gradle", "java", "gradle", "./gradlew build", "./gradlew test"),
    ("build.gradle.kts", "kotlin", "gradle", "./gradlew build", "./gradlew test"),
    ("pom.xml", "java", "maven", "mvn package", "mvn test"),
    ("pyproject.toml", "python", "pip", "", "pytest"),
    ("requirements.txt", "python", "pip", "", "pytest"),
    ("package.json", "javascript", "npm", "npm run build", "npm test"),
    ("go.mod", "go", "go", "go build ./...", "go test ./..."),
    ("Cargo.toml", "rust", "cargo", "cargo build", "cargo test"),
]
SIGNAL_BY_NAME = {s[0]: s for s in SIGNALS}
MAX_DEPTH = 4  # 루트 기준 상대 깊이 상한 (services/order/pom.xml = 깊이 2)
SKIP_DIRS = {".git", ".hg", ".svn", "node_modules", ".claude", ".harness",
             ".harness-backup", "target", "build", "dist", "out", "vendor",
             "__pycache__", ".venv", "venv", ".gradle", ".idea"}
SERVICE_BASES = ("services", "apps", "packages", "modules")
# 루트 바로 아래에 있어도 개별 프로젝트로 보지 않는 폴더
NON_PROJECT_DIRS = {"docs", "doc", "tests", "test", "scripts", "src", "lib",
                    "examples", "example", "fixtures", "assets", "static",
                    "public", "tools", "config", "deploy", "k8s", "helm",
                    "charts", "manifests", "contracts"}
WRITTEN_FILES = ("README.md", "README.rst", "README.txt", "CLAUDE.md",
                 "AGENTS.md", "harness-seed.yaml", "spec-seed.yaml",
                 "docs/requirements.md", "docs/srs.md",
                 "docs/architecture.md", "docs/adr")
K8S_DIRS = ("k8s", "kubernetes", "helm", "charts", "manifests", "deploy", "deployment")

SPRING_EVIDENCE = re.compile(
    r"spring-boot|org\.springframework|springframework|"
    r"kotlin\.plugin\.spring|kotlin-spring|spring-boot-starter", re.I)
PYTHON_FRAMEWORKS = [("fastapi", "fastapi"), ("django", "django"),
                     ("flask", "flask"), ("sqlalchemy", "sqlalchemy")]
NODE_FRAMEWORKS = [('"next"', "nextjs"), ('"react"', "react"),
                   ('"@nestjs/core"', "nestjs"), ('"express"', "express"),
                   ('"vue"', "vue"), ('"@angular/core"', "angular"),
                   ('"typescript"', "typescript")]


def exists(root, *names):
    return any(os.path.exists(os.path.join(root, n)) for n in names)


def _read_limited(path, limit=512_000):
    try:
        with open(path, encoding="utf-8", errors="ignore") as f:
            return f.read(limit)
    except OSError:
        return ""


def _walk_limited(root, max_depth=MAX_DEPTH):
    """(상대경로, 파일명 집합, 하위 디렉터리명) 을 깊이 제한으로 순회한다."""
    for dirpath, dirs, files in os.walk(root):
        rel = os.path.relpath(dirpath, root)
        depth = 0 if rel == "." else rel.count(os.sep) + 1
        dirs[:] = sorted(d for d in dirs
                         if d not in SKIP_DIRS and not d.startswith(".git"))
        if depth >= max_depth:
            dirs[:] = []
        yield ("" if rel == "." else rel.replace(os.sep, "/")), set(files), list(dirs)


def _find_signal_files(root):
    """신호 파일을 (깊이, 신호 순서, 상대경로) 순으로 정렬해 반환한다."""
    found = []
    for rel_dir, files, _dirs in _walk_limited(root):
        for fname in files:
            if fname in SIGNAL_BY_NAME:
                rel = f"{rel_dir}/{fname}" if rel_dir else fname
                depth = rel.count("/")
                order = [s[0] for s in SIGNALS].index(fname)
                found.append((depth, order, rel, fname))
    return sorted(found)


def _k8s_evidence(root):
    """(매니페스트 증거 경로 목록, 빈 디렉터리만 있는지) 반환."""
    evidence = []
    empty_dirs = []
    for rel_dir, files, _dirs in _walk_limited(root):
        parts = rel_dir.split("/") if rel_dir else []
        in_k8s_dir = any(p in K8S_DIRS for p in parts)
        for fname in sorted(files):
            rel = f"{rel_dir}/{fname}" if rel_dir else fname
            if fname in ("Chart.yaml", "Chart.yml"):
                evidence.append(rel)
            elif fname.endswith((".yaml", ".yml")) and (
                    in_k8s_dir or rel_dir == ""):
                text = _read_limited(os.path.join(root, rel), 64_000)
                if re.search(r"^\s*apiVersion\s*:", text, re.M) and \
                        re.search(r"^\s*kind\s*:", text, re.M):
                    evidence.append(rel)
    for name in K8S_DIRS:
        path = os.path.join(root, name)
        if os.path.isdir(path) and not evidence:
            # 매니페스트 증거 없이 디렉터리만 있는 경우 (빈 디렉터리 포함)
            empty_dirs.append(name + "/")
    return evidence, empty_dirs


def scan(root, _project_depth=0):
    found = {"presets": [], "languages": [], "frameworks": [], "build_tools": [],
             "build_cmd": "", "test_cmd": "",
             "existing_harness": [], "ci": [], "topology_hint": "single",
             "services": [], "projects": [], "multi_project": False,
             "has_written": False, "route": "intent-to-spec",
             "written_docs": [], "evidence": [], "detections": [],
             "confidence": {}}

    def detect(kind, value, confidence, evidence):
        found["detections"].append(
            {"kind": kind, "value": value, "confidence": confidence, "evidence": evidence})
        rank = {"LOW": 0, "MEDIUM": 1, "HIGH": 2}
        key = f"{kind}:{value}"
        if rank[confidence] > rank.get(found["confidence"].get(key), -1):
            found["confidence"][key] = confidence

    def add_unique(key, value):
        if value and value not in found[key]:
            found[key].append(value)

    # --- 스택 신호 (루트 + 하위) --------------------------------------
    spring_evidence = []
    python_evidence = []
    for _depth, _order, rel, fname in _find_signal_files(root):
        _f, lang, tool, build, test = SIGNAL_BY_NAME[fname]
        found["evidence"].append(rel)
        detect("language", lang, "HIGH", rel)
        add_unique("languages", lang)
        add_unique("build_tools", tool)
        detect("build_tool", tool, "HIGH", rel)
        if not found["build_cmd"] and build:
            found["build_cmd"] = build
            detect("build_cmd", build, "MEDIUM", rel + " (표준 명령 추정)")
        if not found["test_cmd"] and test:
            found["test_cmd"] = test
            detect("test_cmd", test, "MEDIUM", rel + " (표준 명령 추정)")

        text = _read_limited(os.path.join(root, rel))
        if fname in ("build.gradle", "build.gradle.kts", "pom.xml"):
            # 버전 카탈로그(gradle/libs.versions.toml)도 의존성 증거로 본다
            catalog = os.path.join(root, os.path.dirname(rel),
                                   "gradle", "libs.versions.toml")
            if os.path.isfile(catalog):
                text += "\n" + _read_limited(catalog)
            if SPRING_EVIDENCE.search(text):
                spring_evidence.append(rel)
            else:
                stack = f"{lang}/{tool}"
                detect("stack", stack, "HIGH",
                       rel + " (spring 의존성 증거 없음 — 순수 Java/Kotlin으로만 보고)")
        elif fname in ("pyproject.toml", "requirements.txt"):
            python_evidence.append(rel)
            for needle, framework in PYTHON_FRAMEWORKS:
                if re.search(r"(?i)(?<![\w-])" + re.escape(needle) + r"(?![\w-])", text):
                    add_unique("frameworks", framework)
                    detect("framework", framework, "HIGH", rel)
        elif fname == "package.json":
            for needle, framework in NODE_FRAMEWORKS:
                if needle in text:
                    add_unique("frameworks", framework)
                    detect("framework", framework, "HIGH", rel)
                    if framework == "typescript":
                        add_unique("languages", "typescript")

    if spring_evidence:
        add_unique("presets", "spring")
        add_unique("frameworks", "spring-boot")
        detect("preset", "spring", "HIGH",
               ", ".join(spring_evidence) + " (spring-boot 등 의존성 증거)")
        detect("framework", "spring-boot", "HIGH", ", ".join(spring_evidence))
    if python_evidence:
        add_unique("presets", "python")
        detect("preset", "python", "HIGH", ", ".join(python_evidence))

    # --- k8s / compose --------------------------------------------------
    k8s_evidence, empty_k8s_dirs = _k8s_evidence(root)
    if k8s_evidence:
        add_unique("presets", "private-aks")
        found["evidence"].append("k8s 매니페스트: " + ", ".join(k8s_evidence[:5]))
        detect("preset", "private-aks", "MEDIUM",
               ", ".join(k8s_evidence[:5]) + " (매니페스트 존재, private 여부는 확인 필요)")
    elif empty_k8s_dirs:
        # 빈 디렉터리만으로는 확정 금지: presets에 넣지 않고 LOW로만 보고
        detect("preset", "private-aks", "LOW",
               ", ".join(empty_k8s_dirs) + " 디렉터리만 있음 (매니페스트 증거 없음, 보류)")
    if exists(root, "docker-compose.yml", "docker-compose.yaml",
              "compose.yml", "compose.yaml"):
        add_unique("presets", "vm-onprem")
        found["evidence"].append("docker-compose")
        detect("preset", "vm-onprem", "MEDIUM", "docker-compose (VM 배포 여부는 확인 필요)")

    # --- 기존 하네스 / CI / 스펙 문서 -----------------------------------
    for rel in ("CLAUDE.md", "AGENTS.md", ".claude/settings.json", ".claude/agents",
                ".claude/skills", ".claude/rules", ".mcp.json",
                ".codex/config.toml", ".codex/hooks.json", ".agents/skills",
                "opencode.json", ".opencode/plugins/harness.js",
                ".opencode/skills", ".opencode/agents",
                "verify.sh", "harness-seed.yaml", "traceability.yaml"):
        if exists(root, rel):
            found["existing_harness"].append(rel)
            detect("existing_harness", rel, "HIGH", rel)
    for rel, ci in ((".github/workflows", "github-actions"),
                    (".gitlab-ci.yml", "gitlab-ci"),
                    ("Jenkinsfile", "jenkins"),
                    ("azure-pipelines.yml", "azure-pipelines"),
                    ("azure-pipelines.yaml", "azure-pipelines")):
        if exists(root, rel):
            add_unique("ci", ci)
            detect("ci", ci, "HIGH", rel)
    for rel in ("docs/requirements.md", "docs/srs.md", "docs/architecture.md",
                "spec-seed.yaml", "docs/adr"):
        if exists(root, rel):
            found.setdefault("spec_docs", []).append(rel)
            detect("spec_doc", rel, "HIGH", rel + " (존재만 확정, 내용은 audit_spec으로 확인)")
    if exists(root, "contracts"):
        found["evidence"].append("contracts/")
        detect("contracts", "contracts/", "HIGH", "contracts/")

    for rel in WRITTEN_FILES:
        if exists(root, rel) and rel not in found["written_docs"]:
            found["written_docs"].append(rel)
    found["has_written"] = bool(found["evidence"] or found.get("spec_docs")
                                 or found["existing_harness"] or found["ci"]
                                 or found["written_docs"])
    # 작성된 것(소스·문서·기존 하네스)이 있으면 읽어서 구성하고,
    # 아무것도 없으면 의도 파악부터 스펙 정의까지 인터뷰로 진행한다.
    found["route"] = "read-existing" if found["has_written"] else "intent-to-spec"

    # --- 서비스 후보 -----------------------------------------------------
    services = []
    for base in SERVICE_BASES:
        path = os.path.join(root, base)
        if not os.path.isdir(path):
            continue
        for name in sorted(os.listdir(path)):
            sub = os.path.join(path, name)
            if not os.path.isdir(sub) or name in SKIP_DIRS:
                continue
            # 빌드 파일이 있는 하위 디렉터리를 서비스 후보로 우선한다
            has_signal = any(
                fname in SIGNAL_BY_NAME
                for _rd, files, _d in _walk_limited(sub, max_depth=2)
                for fname in files)
            services.append((f"{base}/{name}", has_signal))
    signal_services = [s for s, has in services if has]
    chosen = signal_services if signal_services else [s for s, _h in services]
    found["services"] = chosen
    for svc in chosen:
        detect("service", svc, "HIGH" if svc in signal_services else "MEDIUM",
               svc + (" (빌드 파일 있음)" if svc in signal_services
                      else " (디렉터리만 있음)"))
    if len(chosen) >= 2:
        found["topology_hint"] = "multi-service"
        detect("topology", "multi-service", "MEDIUM",
               f"서비스 후보 {len(chosen)}개 (MSA/모노레포 구분은 확인 필요)")
    else:
        detect("topology", "single", "LOW", "서비스 디렉터리 신호 없음 (기본 제안)")

    # --- 멀티 프로젝트 후보 (프로젝트별 개별 구성) ------------------------
    if _project_depth == 0:
        # 빈 서비스 폴더도 새 프로젝트 후보(의도 인터뷰 경로)라 전부 넣는다
        candidates = [s for s, _has in services]
        try:
            top_names = sorted(os.listdir(root))
        except OSError:
            top_names = []
        for name in top_names:
            sub = os.path.join(root, name)
            if (not os.path.isdir(sub) or name in SKIP_DIRS
                    or name in NON_PROJECT_DIRS or name in SERVICE_BASES
                    or name.startswith(".")):
                continue
            strong = os.path.exists(os.path.join(sub, ".git")) or any(
                exists(sub, rel) for rel in
                ("harness-seed.yaml", "spec-seed.yaml",
                 "docs/requirements.md", "docs/srs.md",
                 "docs/architecture.md")) or any(
                fname in SIGNAL_BY_NAME
                for _rd, files, _d in _walk_limited(sub, max_depth=2)
                for fname in files)
            if strong and name not in candidates:
                candidates.append(name)
        for rel in sorted(candidates):
            sub_scan = scan(os.path.join(root, rel), _project_depth=1)
            found["projects"].append({
                "name": os.path.basename(rel), "path": rel,
                "languages": sub_scan["languages"],
                "frameworks": sub_scan["frameworks"],
                "build_tools": sub_scan["build_tools"],
                "build_cmd": sub_scan["build_cmd"],
                "test_cmd": sub_scan["test_cmd"],
                "presets": sub_scan["presets"], "ci": sub_scan["ci"],
                "existing_harness": sub_scan["existing_harness"],
                "spec_docs": sub_scan.get("spec_docs", []),
                "written_docs": sub_scan["written_docs"],
                "has_written": sub_scan["has_written"],
                "route": sub_scan["route"]})
        found["multi_project"] = len(found["projects"]) >= 2
        if found["multi_project"]:
            if found["topology_hint"] == "single":
                found["topology_hint"] = "multi-project"
            detect("topology", "multi-project", "MEDIUM",
                   "프로젝트 후보 %d개 (%s) — 프로젝트별 개별 구성인지 "
                   "루트 공통 구성인지 인터뷰 확인" % (
                       len(found["projects"]),
                       ", ".join(p["path"] for p in found["projects"])))

    if not found["presets"]:
        detect("preset", "blank-pm", "LOW", "스택 신호 없음 (기본 제안)")
    found["presets"] = sorted(set(found["presets"]))
    return found


USAGE = """usage: scan_repo.py [project-dir] [--json]
레포 신호(루트 + services/apps/packages 등 하위와 루트 바로 아래
프로젝트 폴더, 최대 깊이 4)를 탐지해 프로젝트별 언어·문서·테스트
방식과 진행 경로(read-existing/intent-to-spec)를 함께 출력해
인터뷰 초깃값과 탐지별 confidence(HIGH/MEDIUM/LOW)를 출력합니다.
HIGH=파일/의존성 증거로 확정, MEDIUM=정황 추정(인터뷰 확인), LOW=약한 신호(보류).
build.gradle/pom.xml만으로는 spring으로 확정하지 않고, 빈 k8s/만으로도
private-aks를 확정하지 않습니다."""


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if any(a in ("-h", "--help") for a in argv):
        print(USAGE)
        return 0
    unknown = [a for a in argv if a.startswith("-") and a != "--json"]
    if unknown:
        print(f"오류: 알 수 없는 옵션입니다: {', '.join(unknown)}", file=sys.stderr)
        print(USAGE, file=sys.stderr)
        return 2
    args = [a for a in argv if a != "--json"]
    if len(args) > 1:
        print("오류: 프로젝트 디렉터리는 하나만 지정하세요.", file=sys.stderr)
        print(USAGE, file=sys.stderr)
        return 2
    root = args[0] if args else "."
    if not os.path.exists(root):
        print(f"오류: 디렉터리가 없습니다: {root}", file=sys.stderr)
        return 2
    if not os.path.isdir(root):
        print(f"오류: 디렉터리가 아닙니다: {root}", file=sys.stderr)
        return 2
    try:
        result = scan(root)
    except OSError as e:
        print(f"오류: 스캔 중 파일을 읽을 수 없습니다: {e.filename or root} "
              f"({e.strerror or e})", file=sys.stderr)
        return 2
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    print("=== Phase 0 스캔 결과 ===")
    print("근거:", ", ".join(result["evidence"]) or "없음 (백지 프로젝트로 보임)")
    print("제안 presets:", result["presets"] or ["blank-pm"])
    print("언어:", result["languages"] or "미탐지")
    print("프레임워크:", result["frameworks"] or "미탐지")
    print("빌드/테스트:", result["build_cmd"] or "-", "/", result["test_cmd"] or "-")
    print("토폴로지 힌트:", result["topology_hint"], result.get("services", ""))
    print("진행 경로:", result["route"],
          "(작성된 것을 읽어서 구성)" if result["route"] == "read-existing"
          else "(의도 파악부터 스펙 정의까지 인터뷰)")
    if result.get("projects"):
        print("프로젝트 후보 (프로젝트별 개별 구성 대상):")
        for p in result["projects"]:
            print(f"  - {p['path']}: 언어={p['languages'] or '미탐지'} "
                  f"테스트={p['test_cmd'] or '-'} 경로={p['route']}")
    print("기존 하네스:", result["existing_harness"] or "없음")
    print("CI:", result["ci"] or "없음")
    print("스펙 문서:", result.get("spec_docs") or "없음 (Phase 0.5에서 스펙 인터뷰 여부 확인)")
    print("\n탐지별 confidence (HIGH=기본값 적용 / MEDIUM=인터뷰 확인 / LOW=보류):")
    for d in result["detections"]:
        print(f"  [{d['confidence']:6s}] {d['kind']}={d['value']} — 근거: {d['evidence']}")
    print("\n인터뷰에서는 HIGH 탐지값을 확인만 받고, MEDIUM은 확인 질문으로, 결정이 필요한 것만 질문하세요.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
