#!/usr/bin/env python3
"""k8s/VM 정적 정책 경량 체커 (helm lint·kustomize가 없어도 동작).

검사: :latest 태그(태그 없음=암묵 latest 포함), 퍼블릭 레지스트리 이미지,
      레지스트리 없는 암묵 docker.io 이미지, 평문 Secret,
      privileged: true, hostNetwork: true,
      컨테이너별 resources.limits 누락.
usage: check_k8s_policy.py [project-dir|manifest.yaml]  (위반 시 exit 1)
텍스트 기반 검사라 YAML을 파싱하지 않지만, 파일 크기 상한 1MiB를 넘는
매니페스트는 읽지 않고 상한 위반으로 보고한다 (YAML 입력 상한과 동일).
"""
import os
import re
import sys
import os as _os
sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
from _pyversion import ensure_python_version  # noqa: E402
ensure_python_version()

PUBLIC_REGISTRIES = ("docker.io/", "ghcr.io/", "quay.io/", "registry.k8s.io/", "gcr.io/",
                     "index.docker.io/", "registry-1.docker.io/")
SKIP_DIRS = {".git", "reports", "node_modules", ".claude", ".harness", ".harness-backup"}
MANIFEST_DIRS = {"k8s", "kubernetes", "helm", "charts", "manifests", "deploy", "deployment"}
CONTAINER_KEYS = ("containers", "initContainers", "ephemeralContainers")
MAX_YAML_BYTES = 1024 * 1024  # YAML 입력 상한과 동일 (1MiB)


def iter_yaml(root):
    if os.path.isfile(root):
        yield root
        return
    for dirpath, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        for name in sorted(files):
            if name.endswith((".yaml", ".yml")):
                yield os.path.join(dirpath, name)


def _image_problems(rel, lineno, raw_image):
    """이미지 문자열 하나에 대한 정책 위반 목록."""
    image = raw_image.strip().strip("\"'")
    if not image or "{{" in image or "$" in image:
        return []  # helm 템플릿/변수 치환은 정적으로 판단 불가
    problems = []
    name_part = image.split("@", 1)[0]
    has_digest = "@" in image
    # 태그: 마지막 '/' 뒤에 ':'가 있으면 태그 (레지스트리 포트와 구분)
    last_segment = name_part.rsplit("/", 1)[-1]
    tag = last_segment.rsplit(":", 1)[1] if ":" in last_segment else None
    if tag == "latest":
        problems.append(f"{rel}:{lineno} :latest 태그 사용: {image}")
    elif tag is None and not has_digest:
        problems.append(f"{rel}:{lineno} 이미지 태그 없음 (암묵 :latest): {image}")

    first = name_part.split("/", 1)[0]
    has_registry = "/" in name_part and ("." in first or ":" in first
                                         or first == "localhost")
    if not has_registry:
        problems.append(
            f"{rel}:{lineno} 레지스트리 없는 암묵 docker.io 이미지: {image} "
            "(사내 레지스트리를 명시하세요)")
    elif any(name_part.startswith(r) for r in PUBLIC_REGISTRIES):
        problems.append(f"{rel}:{lineno} 퍼블릭 레지스트리 이미지: {image} "
                        "(사내 레지스트리 사용)")
    return problems


def _container_blocks(lines):
    """(컨테이너 이름, 시작 줄번호, 블록 줄 목록) — containers: 항목별 분리."""
    blocks = []
    i = 0
    while i < len(lines):
        m = re.match(r"^(\s*)(?:-\s+)?(containers|initContainers|ephemeralContainers)\s*:\s*(.*)$",
                     lines[i])
        if not m or m.group(3).strip() not in ("",):
            i += 1
            continue
        key_indent = len(m.group(1)) + (2 if lines[i].lstrip().startswith("- ") else 0)
        # 첫 항목('- ')의 들여쓰기 찾기
        j = i + 1
        item_indent = None
        while j < len(lines):
            stripped = lines[j].strip()
            if not stripped or stripped.startswith("#"):
                j += 1
                continue
            indent = len(lines[j]) - len(lines[j].lstrip(" "))
            if indent <= key_indent and not stripped.startswith("- "):
                break
            if stripped.startswith("- ") or stripped == "-":
                item_indent = indent
            break
        if item_indent is None:
            i += 1
            continue
        # 항목별로 나누기
        current = None
        j = i + 1
        while j < len(lines):
            raw = lines[j]
            stripped = raw.strip()
            indent = len(raw) - len(raw.lstrip(" "))
            if stripped and not stripped.startswith("#"):
                if indent < item_indent:
                    break
                if indent == item_indent and (stripped.startswith("- ")
                                              or stripped == "-"):
                    if current:
                        blocks.append(current)
                    current = [j + 1, [raw]]
                    j += 1
                    continue
                if current is None:
                    break
            if current is not None:
                current[1].append(raw)
            j += 1
        if current:
            blocks.append(current)
        i = j
    result = []
    for start_line, block in blocks:
        name = None
        for raw in block:
            m = re.search(r"(?:^|\s-\s|\s)name\s*:\s*([^\s#]+)", raw)
            if m and "image" not in raw.split("name")[0][-10:]:
                name = m.group(1).strip("\"'")
                break
        result.append((name, start_line, block))
    return result


def _has_limits(block):
    """컨테이너 블록 안에 resources.limits가 실제로 있는지."""
    for idx, raw in enumerate(block):
        stripped = raw.strip()
        if stripped.startswith("#"):
            continue
        m = re.match(r"^(?:-\s+)?resources\s*:\s*(.*)$", stripped)
        if not m:
            continue
        inline = m.group(1).strip()
        if inline:
            return "limits" in inline and not re.search(r"limits\s*:\s*\{\s*\}", inline)
        res_indent = len(raw) - len(raw.lstrip(" "))
        for nidx, nxt in enumerate(block[idx + 1:], idx + 1):
            nstripped = nxt.strip()
            if not nstripped or nstripped.startswith("#"):
                continue
            nindent = len(nxt) - len(nxt.lstrip(" "))
            if nindent <= res_indent:
                break
            lm = re.match(r"^limits\s*:\s*(.*)$", nstripped)
            if lm:
                if lm.group(1).strip() not in ("", "{}"):
                    return True
                # limits: 아래에 cpu/memory 항목이 있는지
                for deeper in block[nidx + 1:]:
                    dstripped = deeper.strip()
                    if not dstripped or dstripped.startswith("#"):
                        continue
                    dindent = len(deeper) - len(deeper.lstrip(" "))
                    if dindent <= nindent:
                        break
                    return True
                return False
        return False
    return False


def check_file(path, rel):
    problems = []
    try:
        size = os.path.getsize(path)
    except OSError:
        size = 0
    if size > MAX_YAML_BYTES:
        return [f"{rel} YAML 입력 상한 초과: 파일 크기(바이트)이(가) "
                f"상한을 넘었습니다 (실제 {size}, 상한 {MAX_YAML_BYTES}). "
                "파일을 나누거나 내용을 줄인 뒤 다시 실행하세요."]
    with open(path, encoding="utf-8", errors="ignore") as f:
        text = f.read()
    in_manifest_dir = any(part in MANIFEST_DIRS for part in rel.split(os.sep))
    if not in_manifest_dir and "apiVersion:" not in text and "kind:" not in text:
        return problems
    lines = text.splitlines()
    for i, line in enumerate(lines, 1):
        stripped = line.strip()
        if stripped.startswith("#"):
            continue  # 주석 속 예시는 검사 제외
        m = re.search(r"(?:^|\s-\s|\s)image\s*:\s*(\S+)", stripped)
        if m:
            problems.extend(_image_problems(rel, i, m.group(1)))
        elif ":latest" in stripped and stripped.startswith("-"):
            problems.append(f"{rel}:{i} :latest 태그 사용")
        if re.match(r"(?:-\s+)?privileged\s*:\s*true\b", stripped, re.I):
            problems.append(f"{rel}:{i} privileged: true 사용 (특권 컨테이너 금지)")
        if re.match(r"(?:-\s+)?hostNetwork\s*:\s*true\b", stripped, re.I):
            problems.append(f"{rel}:{i} hostNetwork: true 사용 (호스트 네트워크 금지)")
        if re.match(r"(data|stringData):", stripped) and "kind: Secret" in text:
            problems.append(f"{rel}:{i} 평문 Secret 가능성 (Key Vault/외부 시크릿 연동 권장)")
    for name, start_line, block in _container_blocks(lines):
        if any("{{" in raw for raw in block) and not any(
                "resources" in raw for raw in block):
            continue  # 템플릿으로 resources를 주입하는 경우 정적 판단 보류
        if not _has_limits(block):
            label = f"컨테이너 '{name}'" if name else "컨테이너"
            problems.append(f"{rel}:{start_line} {label} resources.limits 누락")
    return problems


def check(root):
    problems = []
    base = root if os.path.isdir(root) else os.path.dirname(os.path.abspath(root))
    for path in iter_yaml(root):
        rel = os.path.relpath(path, base) if os.path.isdir(root) \
            else os.path.basename(path)
        problems.extend(check_file(path, rel))
    return problems


USAGE = """usage: check_k8s_policy.py [project-dir|manifest.yaml]
k8s/VM 매니페스트의 :latest 태그, 퍼블릭/암묵 docker.io 이미지, 평문 Secret,
privileged/hostNetwork, 컨테이너별 resources.limits 누락을 검사합니다.
위반이 있으면 exit 1, 없으면 exit 0, 잘못된 입력이면 exit 2."""


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if any(a in ("-h", "--help") for a in argv):
        print(USAGE)
        return 0
    if len(argv) > 1:
        print("오류: 인자가 너무 많습니다. 디렉터리(또는 파일) 하나만 지정하세요.",
              file=sys.stderr)
        print(USAGE, file=sys.stderr)
        return 2
    if argv and argv[0].startswith("-"):
        print(f"오류: 알 수 없는 옵션입니다: {argv[0]}", file=sys.stderr)
        print(USAGE, file=sys.stderr)
        return 2
    root = argv[0] if argv else "."
    if not os.path.exists(root):
        print(f"오류: 경로가 없습니다: {root}", file=sys.stderr)
        return 2
    try:
        problems = check(root)
    except OSError as e:
        print(f"오류: 파일을 읽을 수 없습니다: {e.filename or root} "
              f"({e.strerror or e})", file=sys.stderr)
        return 2
    for p in problems:
        print("POLICY", p)
    if problems:
        print(f"정책 위반 {len(problems)}건")
        return 1
    print("정책 검사 통과")
    return 0


if __name__ == "__main__":
    sys.exit(main())
