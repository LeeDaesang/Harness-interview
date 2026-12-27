#!/usr/bin/env python3
"""코드 변경 영향 목록 표시 (자동 수정 없음, 목록만).

git diff 변경 파일을 SRS의 code_paths(관련 파일 경로 기록)로
역추적해 영향받는 요구사항을 보여 준다.

- 직접 영향: 변경 파일이 code_paths에 걸리는 SRS
  (파일 경로 정확 일치 또는 디렉터리 접두사)
- 의존 영향: 직접 영향 SRS에 depends_on으로 의존하는 SRS
  (전이적으로 따라간다)
- 기획 연결: source_requirements/planning_trace로 연결된 RFP 요구사항
  (RFP가 직접 걸리면 그 기획을 근거로 한 SRS도 포함)
- 연결 테스트: AC verification(TEST- ID)과 tests 선언 경로

영향 목록은 알려주기까지만 한다. 다른 코드·문서를 자동으로 바꾸지
않으며, 수정은 에이전트나 사람이 목록과 테스트 결과를 보고 한다.

한계: code_paths가 비어 있는 SRS는 변경이 닿아도 목록에 잡히지
않는다. 공유 라이브러리·공통 모듈을 통한 간접 의존도 code_paths에
적혀 있지 않으면 못 찾는다 — 그 영역은 연결 테스트 실행과
reviewer 독립 검증이 잡는다. 목록이 비었다고 영향이 없는 것이
아니다.

코드 지도(.harness/code-map.json, 기본 꺼짐·수동 생성)가 있고
최신이면 역방향 import 간선을 깊이 2까지 따라가 영향 SRS 후보를
"그래프 추론"으로 구분해 더한다. 지도가 낡았으면 추론 간선을
내지 않고 경고만 붙인다. 지도는 조언 전용이며 게이트·완료 판정
근거가 아니다.

usage: impact_check.py [--project-dir .] [--base HEAD]
                       [--spec-seed spec-seed.yaml] [--json]
                       [--files 변경파일 ...] [--contract IF-...] [--database DB-...]
목록 표시는 차단이 아니라서 발견 여부와 무관하게 exit 0,
잘못된 입력이면 exit 2.
"""
import argparse
import json
import os
import subprocess
import sys
import os as _os
sys.path.insert(0, _os.path.dirname(os.path.abspath(__file__)))
from _pyversion import ensure_python_version  # noqa: E402
ensure_python_version()

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _yaml_guard import load_yaml_file  # noqa: E402
import _spec_schema as schema  # noqa: E402

LIMIT = ("한계: code_paths가 비어 있는 SRS와, 공유 라이브러리 등을 통한 "
         "간접 의존은 이 목록에 잡히지 않습니다. 그 영역은 연결 테스트 "
         "실행과 reviewer 독립 검증이 잡습니다. 목록이 비었다고 영향이 "
         "없는 것이 아니며, 이 검사는 자동 수정을 하지 않고 목록만 "
         "보여 줍니다.")

VIA_LABELS = {"direct": "직접", "depends_on": "의존",
              "planning": "기획 연결", "graph": "그래프 추론",
              "contract": "계약 변경", "database": "DB 변경"}


class KoreanArgumentParser(argparse.ArgumentParser):
    def error(self, message):
        print(f"오류: 잘못된 인자입니다 ({message})", file=sys.stderr)
        self.print_usage(sys.stderr)
        sys.exit(2)


def _requirements(seed):
    if not isinstance(seed, dict):
        return []
    for key in ("requirements", "tasks"):
        value = seed.get(key)
        if isinstance(value, list):
            return [r for r in value
                    if isinstance(r, dict) and r.get("id")]
    return []


def _kind(req):
    # 종류 정규화는 _spec_schema 단일 기준 (product=기획 등).
    kind = schema.requirement_kind_of(req)
    return kind if kind in ("planning", "development") else "development"


def _refs(value):
    if isinstance(value, str):
        return [value.strip()] if value.strip() else []
    if isinstance(value, (list, tuple)):
        return [str(v).strip() for v in value if str(v).strip()]
    return []


def _tests_of(req):
    """AC verification + tests 선언을 {id, path} 목록으로 합친다."""
    declared = {}
    value = req.get("tests")
    if isinstance(value, (str, dict)):
        value = [value]
    for item in value or []:
        if isinstance(item, dict):
            test_id = str(item.get("id") or "").strip()
            path = str(item.get("path") or "").strip()
            if test_id:
                declared[test_id] = path
            elif path:
                declared[path] = path
        elif str(item).strip():
            declared[str(item).strip()] = str(item).strip()
    out, seen = [], set()
    acs = schema.normalize_acceptance(req.get("acceptance"), req.get("id"))
    for ac in acs:
        for ref in ac.get("verification") or []:
            if ref in seen:
                continue
            seen.add(ref)
            out.append({"id": ref, "path": declared.get(ref, "")})
    for test_id, path in declared.items():
        if test_id not in seen:
            seen.add(test_id)
            out.append({"id": test_id, "path": path})
    return out


def analyze(changed_files, seed, code_map=None, contracts=None,
            database_tables=None):
    """변경 파일 목록과 spec-seed dict로 영향 목록을 만든다 (순수 함수)."""
    changed = []
    for path in changed_files or []:
        text = str(path).strip().replace("\\", "/")
        while text.startswith("./"):
            text = text[2:]
        if text and text not in changed:
            changed.append(text)
    reqs = _requirements(seed)
    by_id = {str(r["id"]): r for r in reqs}
    code_paths = {rid: schema.normalize_code_paths(r.get("code_paths"))
                  for rid, r in by_id.items()}
    without = sorted(rid for rid, paths in code_paths.items()
                     if not paths)

    impacted = {}

    def entry(req_id):
        if req_id not in impacted:
            req = by_id[req_id]
            impacted[req_id] = {
                "id": req_id,
                "title": str(req.get("title") or ""),
                "kind": _kind(req),
                "via": [],
                "matched_files": [],
                "inferred_files": [],
                "depends_on": [r for r in _refs(
                    req.get("depends_on") or req.get("dependencies"))
                    if r in by_id],
                "planning_sources": [r for r in schema.covers_of(req)
                                     if r in by_id],
                "modules": schema.modules_of(req),
                "planning_trace": str(req.get("planning_trace") or ""),
                "tests": _tests_of(req),
            }
        return impacted[req_id]

    def mark(req_id, via):
        item = entry(req_id)
        if via not in item["via"]:
            item["via"].append(via)

    matched_files = set()
    for req_id in sorted(by_id):
        hits = [f for f in changed
                if any(schema.code_path_matches(cp, f)
                       for cp in code_paths[req_id])]
        if hits:
            mark(req_id, "direct")
            entry(req_id)["matched_files"] = hits
            matched_files.update(hits)

    # 기획 연결: 영향 SRS의 기획 근거, 그리고 RFP가 직접
    # 걸렸으면 그 기획을 근거로 한 SRS까지.
    queue = list(impacted)
    seen = set(queue)
    while queue:
        req_id = queue.pop(0)
        req = by_id[req_id]
        linked = [r for r in schema.covers_of(req) if r in by_id]
        if _kind(req) == "planning":
            linked += [rid for rid, other in by_id.items()
                       if req_id in schema.covers_of(other)]
        for other_id in linked:
            mark(other_id, "planning")
            if other_id not in seen:
                seen.add(other_id)
                queue.append(other_id)

    # 의존 영향: 영향 SRS에 depends_on으로 의존하는 SRS를 전이 전파.
    dependents = {}
    for req_id, req in by_id.items():
        for dep in _refs(req.get("depends_on")
                         or req.get("dependencies")):
            if dep in by_id and dep != req_id:
                dependents.setdefault(dep, []).append(req_id)
    queue = list(impacted)
    seen = set(queue)
    while queue:
        req_id = queue.pop(0)
        for other_id in dependents.get(req_id, []):
            mark(other_id, "depends_on")
            if other_id not in seen:
                seen.add(other_id)
                queue.append(other_id)
                # 새로 들어온 SRS의 기획 근거도 함께 표시한다.
                for src in schema.covers_of(by_id[other_id]):
                    if src in by_id:
                        mark(src, "planning")

    # 그래프 추론: 최신 코드 지도가 있을 때만 역방향 import 간선을
    # 깊이 2까지 따라간다. 낡은 지도는 추론에 쓰지 않는다.
    code_map_info = {"present": False, "fresh": False, "warning": ""}
    if code_map:
        code_map_info = {
            "present": bool(code_map.get("present")),
            "fresh": bool(code_map.get("fresh")),
            "warning": str(code_map.get("warning") or ""),
            "coverage": code_map.get("coverage") or {},
        }
        data = code_map.get("data") or {}
        if code_map_info["present"] and code_map_info["fresh"]:
            reverse = {}
            package_files = {}
            for f in data.get("files", []):
                if isinstance(f, dict) and f.get("package"):
                    package_files.setdefault(f["package"], []).append(
                        f.get("path"))
            for edge in data.get("edges", []):
                if not isinstance(edge, dict) or not edge.get("resolved"):
                    continue
                src = edge.get("from")
                targets = []
                if edge.get("to"):
                    targets.append(edge["to"])
                if edge.get("to_package"):
                    targets.extend(package_files.get(edge["to_package"],
                                                     []))
                for target in targets:
                    if src and target and src != target:
                        reverse.setdefault(target, set()).add(src)
            frontier = set(changed)
            inferred = set()
            for _depth in range(2):
                nxt = set()
                for path in frontier:
                    nxt.update(reverse.get(path, set()))
                nxt -= inferred
                nxt -= set(changed)
                inferred.update(nxt)
                frontier = nxt
                if not frontier:
                    break
            for req_id in sorted(by_id):
                hits = sorted(
                    f for f in inferred
                    if any(schema.code_path_matches(cp, f)
                           for cp in code_paths[req_id]))
                if hits:
                    mark(req_id, "graph")
                    item = entry(req_id)
                    for hit in hits:
                        if hit not in item["inferred_files"]:
                            item["inferred_files"].append(hit)
                    for src in schema.covers_of(by_id[req_id]):
                        if src in by_id:
                            mark(src, "planning")

    # 계약 변경: --contract 지정 또는 계약 code_paths 변경 파일.
    contract_ids = [str(c).strip() for c in (contracts or [])
                    if str(c).strip()]
    interface_by_id = {i["id"]: i
                       for i in schema.normalize_interfaces(seed)
                       if i.get("id")}
    for if_id, item in interface_by_id.items():
        if if_id not in contract_ids and any(
                schema.code_path_matches(cp, f)
                for cp in item["code_paths"] for f in changed):
            contract_ids.append(if_id)
            matched_files.update(
                f for f in changed
                if any(schema.code_path_matches(cp, f)
                       for cp in item["code_paths"]))
    contract_results = []
    for if_id in contract_ids:
        item = interface_by_id.get(if_id)
        if not item:
            contract_results.append(
                {"id": if_id, "unknown": True, "srs": [], "rfp": [],
                 "bdd_scenarios": []})
            continue
        impact = schema.contract_impact(seed, [if_id])
        for rid in impact["srs"]:
            mark(rid, "contract")
            entry(rid).setdefault("contracts", [])
            if if_id not in entry(rid)["contracts"]:
                entry(rid)["contracts"].append(if_id)
        for rid in impact["rfp"]:
            mark(rid, "planning")
        contract_results.append({
            "id": if_id, "title": item["title"],
            "provider_module": item["provider_module"],
            "consumer_modules": item["consumer_modules"],
            "srs": impact["srs"], "rfp": impact["rfp"],
            "bdd_scenarios": impact["bdd_scenarios"]})

    # DB 변경: --database 지정 또는 테이블 code_paths·마이그레이션
    # 파일 변경. 영향 SRS는 테이블 srs·SRS database_tables·소유 모듈.
    table_ids = [str(c).strip() for c in (database_tables or [])
                 if str(c).strip()]
    table_by_id = {t["id"]: t for t in
                   schema.normalize_database(seed)["tables"]
                   if t.get("id")}
    for db_id, table in table_by_id.items():
        paths = list(table["code_paths"]) + [
            m["path"] for m in table["migrations"] if m["path"]]
        if db_id not in table_ids and any(
                schema.code_path_matches(cp, f)
                for cp in paths for f in changed):
            table_ids.append(db_id)
            matched_files.update(
                f for f in changed
                if any(schema.code_path_matches(cp, f)
                       for cp in paths))
    database_results = []
    for db_id in table_ids:
        table = table_by_id.get(db_id)
        if not table:
            database_results.append(
                {"id": db_id, "unknown": True, "srs": [], "rfp": []})
            continue
        impact = schema.database_impact(seed, [db_id])
        for rid in impact["srs"]:
            mark(rid, "database")
            entry(rid).setdefault("database_tables", [])
            if db_id not in entry(rid)["database_tables"]:
                entry(rid)["database_tables"].append(db_id)
        for rid in impact["rfp"]:
            mark(rid, "planning")
        database_results.append({
            "id": db_id, "name": table["name"],
            "owner_module": table["owner_module"],
            "srs": impact["srs"], "rfp": impact["rfp"],
            "code_paths": table["code_paths"],
            "migrations": [m["path"] for m in table["migrations"]]})
    order = {"direct": 0, "contract": 1, "database": 2,
             "depends_on": 3, "planning": 4, "graph": 5}
    items = sorted(
        impacted.values(),
        key=lambda i: (min(order[v] for v in i["via"]), i["id"]))
    return {
        "changed_files": changed,
        "impacted": items,
        "unmatched_files": [f for f in changed if f not in matched_files],
        "without_code_paths": without,
        "contracts": contract_results,
        "database_tables": database_results,
        "code_map": code_map_info,
        "limit": LIMIT,
    }


def format_note(result):
    """reviewer 프롬프트에 붙이는 한 문단 요약."""
    if not result["impacted"]:
        return (" 영향 목록 검사(impact_check): code_paths 기준으로 "
                "잡힌 영향 SRS가 없다. code_paths가 비어 있거나 간접 "
                "의존이면 못 잡으므로, 목록이 비었다고 영향이 없다고 "
                "판정하지 마라.")
    bits = []
    for contract in result.get("contracts") or []:
        print(f"\n## 계약 {contract['id']} {contract.get('title') or ''}")
        if contract.get("unknown"):
            print("- 알 수 없는 계약 ID입니다 (interfaces에 없음)")
            continue
        print(f"- 흐름: {contract.get('provider_module')} → "
              f"{contract['id']} → "
              f"{', '.join(contract.get('consumer_modules') or [])}")
        print("- 영향 SRS: "
              + (", ".join(contract.get("srs") or []) or "없음"))
        print("- 연결 RFP: "
              + (", ".join(contract.get("rfp") or []) or "없음"))
        scenarios = contract.get("bdd_scenarios") or []
        print("- 연결 BDD 시나리오: "
              + (", ".join(f"{s['id']}({s['req_id']})"
                           for s in scenarios) or "없음"))
    for item in result["impacted"]:
        via = "/".join(VIA_LABELS[v] for v in item["via"])
        tests = ", ".join(t["id"] for t in item["tests"])
        bits.append(f"{item['id']}({via}"
                    + (f", 테스트 {tests}" if tests else "") + ")")
    contract_bits = []
    for contract in result.get("contracts") or []:
        scenarios = ", ".join(s["id"] for s in
                              contract.get("bdd_scenarios") or [])
        contract_bits.append(
            f"계약 {contract['id']} 영향 SRS "
            f"{', '.join(contract.get('srs') or []) or '없음'}"
            + (f", BDD 시나리오 {scenarios}" if scenarios else ""))
    database_bits = []
    for table in result.get("database_tables") or []:
        database_bits.append(
            f"DB 테이블 {table['id']}({table.get('name') or ''}) "
            f"영향 SRS {', '.join(table.get('srs') or []) or '없음'}")
    note = (" 영향 목록 검사(impact_check, 자동 수정 없음 — 목록만): "
            + ", ".join(bits)
            + (". " + "; ".join(contract_bits) if contract_bits else "")
            + (". " + "; ".join(database_bits) if database_bits else "")
            + ". 이 SRS들의 수용 기준과 연결 테스트가 이번 변경으로 "
              "깨지지 않았는지 직접 확인하라. code_paths 밖 간접 의존은 "
              "목록에 없으므로 diff를 직접 읽어 보완하라.")
    code_map = result.get("code_map") or {}
    if code_map.get("present") and not code_map.get("fresh"):
        note += (" 코드 지도가 낡아 그래프 추론은 하지 않았다"
                 "(재생성 후 다시 확인).")
    elif any("graph" in i["via"] for i in result["impacted"]):
        note += (" 그래프 추론으로 오른 SRS는 코드 지도 간선 기반 "
                 "후보이니 원본을 직접 확인하라.")
    return note


def _git(root, *args):
    return subprocess.run(["git", *args], cwd=root, capture_output=True,
                          text=True, encoding="utf-8", errors="replace")


def git_changed_files(root, base):
    """git base 대비 변경 파일 목록 (이름 변경은 양쪽 모두). git 아니면 None."""
    if _git(root, "rev-parse", "--git-dir").returncode != 0:
        return None
    diff = _git(root, "diff", "--name-status", base)
    if diff.returncode != 0:
        return None
    paths = []
    for line in diff.stdout.splitlines():
        parts = line.split("\t")
        paths.extend(p for p in parts[1:] if p.strip())
    status = _git(root, "status", "--porcelain=v1", "-z")
    if status.returncode == 0:
        for entry in status.stdout.split("\0"):
            if entry.startswith("?? "):
                paths.append(entry[3:])
    return paths


def load_seed(root, spec_seed=None):
    """spec-seed.yaml(우선) 또는 tasks.yaml을 읽는다. 없으면 (None, 경로)."""
    candidates = [spec_seed] if spec_seed else [
        os.path.join(root, "spec-seed.yaml"),
        os.path.join(root, "tasks.yaml")]
    for path in candidates:
        if path and os.path.isfile(path):
            return load_yaml_file(path), path
    return None, candidates[0]


def load_code_map_arg(root):
    """지도 존재·신선도를 확인해 analyze용 인자를 만든다.

    지도가 없으면 present=False(침묵), 낡았거나 깨졌으면 fresh=False와
    경고를 돌려 추론 간선을 내지 않게 한다.
    """
    arg = {"present": False, "fresh": False, "warning": ""}
    map_path = os.path.join(root, ".harness", "code-map.json")
    if not (os.path.isfile(map_path) or os.path.islink(map_path)):
        return arg
    try:
        import code_map as _code_map
        data, error = _code_map.load_map(root)
        if data is None:
            return {"present": True, "fresh": False,
                    "warning": error or "코드 지도 손상"}
        fresh, reason = _code_map.freshness(root, data)
        return {"present": True, "fresh": fresh,
                "warning": "" if fresh else reason,
                "coverage": data.get("coverage") or {},
                "data": data if fresh else None}
    except Exception as exc:  # 지도 문제는 영향 목록을 막지 않는다
        return {"present": True, "fresh": False,
                "warning": f"코드 지도를 확인할 수 없습니다: {exc}"}


def main(argv=None):
    parser = KoreanArgumentParser(
        prog="impact_check.py",
        description="코드 변경 영향 목록 표시 (자동 수정 없음). " + LIMIT)
    parser.add_argument("--project-dir", default=".")
    parser.add_argument("--base", default="HEAD",
                        help="비교 기준 git ref (기본 HEAD)")
    parser.add_argument("--spec-seed", default=None,
                        help="spec-seed.yaml 경로 (기본: 프로젝트의 "
                             "spec-seed.yaml, 없으면 tasks.yaml)")
    parser.add_argument("--files", nargs="*", default=None,
                        help="변경 파일을 직접 지정 (git diff 대신 사용)")
    parser.add_argument("--contract", nargs="*", default=None,
                        help="변경된 인터페이스 계약 ID (예: IF-001). "
                             "영향 SRS와 연결 BDD 시나리오를 추적한다")
    parser.add_argument("--database", nargs="*", default=None,
                        help="변경된 DB 테이블 ID (예: DB-001). "
                             "영향 SRS와 연결 RFP를 추적한다")
    parser.add_argument("--json", action="store_true", help="JSON으로 출력")
    args = parser.parse_args(argv)
    root = os.path.abspath(args.project_dir)
    if not os.path.isdir(root):
        print(f"오류: 프로젝트 폴더가 없습니다: {root}", file=sys.stderr)
        return 2
    try:
        seed, seed_path = load_seed(root, args.spec_seed)
    except Exception as exc:  # yaml 상한·파싱 오류는 입력 오류로
        print(f"오류: spec-seed를 읽을 수 없습니다: {exc}",
              file=sys.stderr)
        return 2
    if seed is None:
        print("오류: spec-seed.yaml이 없습니다 (tasks.yaml도 없음). "
              "SRS에 code_paths를 기록한 spec-seed.yaml이 있어야 "
              "영향 목록을 만들 수 있습니다.", file=sys.stderr)
        return 2
    if args.files is not None:
        changed = args.files
    else:
        changed = git_changed_files(root, args.base)
        if changed is None:
            print("오류: git 저장소가 아니거나 base ref를 읽을 수 "
                  f"없습니다: {args.base} (--files로 변경 파일을 직접 "
                  "지정할 수 있습니다)", file=sys.stderr)
            return 2
    code_map_arg = load_code_map_arg(root)
    result = analyze(changed, seed, code_map=code_map_arg,
                     contracts=args.contract,
                     database_tables=args.database)
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    print("# 영향 목록 검사")
    print(f"\n{LIMIT}\n")
    print(f"변경 파일 {len(result['changed_files'])}건, "
          f"영향 SRS {len(result['impacted'])}건")
    code_map_info = result.get("code_map") or {}
    if code_map_info.get("present") and not code_map_info.get("fresh"):
        print(f"경고: {code_map_info.get('warning')} — 그래프 추론은 "
              "하지 않았습니다.")
    elif code_map_info.get("present"):
        cov = code_map_info.get("coverage") or {}
        print(f"코드 지도 최신 (해석 커버리지 {cov.get('resolved', 0)}/"
              f"{cov.get('total', 0)}) — 그래프 추론은 조언용 후보입니다.")
    for contract in result.get("contracts") or []:
        print(f"\n## 계약 {contract['id']} {contract.get('title') or ''}")
        if contract.get("unknown"):
            print("- 알 수 없는 계약 ID입니다 (interfaces에 없음)")
            continue
        print(f"- 흐름: {contract.get('provider_module')} → "
              f"{contract['id']} → "
              f"{', '.join(contract.get('consumer_modules') or [])}")
        print("- 영향 SRS: "
              + (", ".join(contract.get("srs") or []) or "없음"))
        print("- 연결 RFP: "
              + (", ".join(contract.get("rfp") or []) or "없음"))
        scenarios = contract.get("bdd_scenarios") or []
        print("- 연결 BDD 시나리오: "
              + (", ".join(f"{s['id']}({s['req_id']})"
                           for s in scenarios) or "없음"))
    for table in result.get("database_tables") or []:
        print(f"\n## DB 테이블 {table['id']} {table.get('name') or ''}")
        if table.get("unknown"):
            print("- 알 수 없는 테이블 ID입니다 (database.tables에 없음)")
            continue
        print(f"- 소유 모듈: {table.get('owner_module') or ''}")
        print("- 영향 SRS: "
              + (", ".join(table.get("srs") or []) or "없음"))
        print("- 연결 RFP: "
              + (", ".join(table.get("rfp") or []) or "없음"))
        print("- 코드 경로: "
              + (", ".join(table.get("code_paths") or []) or "없음"))
        print("- 마이그레이션: "
              + (", ".join(table.get("migrations") or []) or "없음"))
    for item in result["impacted"]:
        via = "/".join(VIA_LABELS[v] for v in item["via"])
        print(f"\n## {item['id']} {item['title']} [{via}]")
        if item["matched_files"]:
            print(f"- 변경 파일: {', '.join(item['matched_files'])}")
        if item.get("inferred_files"):
            print("- 그래프 추론 파일: "
                  + ", ".join(item["inferred_files"]))
        if item["depends_on"]:
            print(f"- depends_on: {', '.join(item['depends_on'])}")
        if item["planning_sources"]:
            print("- 기획 근거: "
                  + ", ".join(item["planning_sources"]))
        if item["planning_trace"]:
            print(f"- planning_trace: {item['planning_trace']}")
        if item["tests"]:
            print("- 연결 테스트: " + ", ".join(
                t["id"] + (f" ({t['path']})" if t["path"] else "")
                for t in item["tests"]))
    if result["unmatched_files"]:
        print("\n## 어떤 SRS의 code_paths에도 안 걸린 변경 파일")
        for path in result["unmatched_files"]:
            print(f"- {path}")
        print("code_paths 기록이 빠진 SRS가 있는지 확인하세요.")
    if result["without_code_paths"]:
        print("\ncode_paths가 비어 있어 영향 추적이 안 되는 SRS: "
              + ", ".join(result["without_code_paths"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
