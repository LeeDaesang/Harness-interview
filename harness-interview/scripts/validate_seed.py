#!/usr/bin/env python3
"""harness-seed.yaml 검증: 모호성 게이트 + 타입/열거 + 결정 기록 + 위험 수용."""
import argparse
import os
import sys
import os as _os
sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
from _pyversion import ensure_python_version  # noqa: E402
ensure_python_version()

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from _gate import (GATE, HARNESS_DIM_MIN as DIM_MIN, HARNESS_WEIGHTS as WEIGHTS,
                   SeedError, evaluate, load_seed, validate_seed_structure)


def main(path):
    try:
        seed = load_seed(path)
    except SeedError as e:
        print(f"ERROR: {e}")
        return 1

    errors, warnings = validate_seed_structure(seed)

    interview = seed.get("interview") if isinstance(seed.get("interview"), dict) else {}
    ambiguity, gate_errors, gate_warnings = evaluate(
        interview.get("clarity"), WEIGHTS, DIM_MIN, interview.get("open_questions"))
    errors += gate_errors
    warnings += gate_warnings
    if ambiguity is not None:
        declared = interview.get("ambiguity")
        if isinstance(declared, (int, float)) and not isinstance(declared, bool) \
                and abs(declared - ambiguity) > 0.02:
            warnings.append(f"선언 ambiguity({declared})와 계산값({ambiguity:.2f}) 불일치 — 계산값이 기준입니다")
        print(f"ambiguity = {ambiguity:.2f} (gate ≤ {GATE}, clarity로 재계산)")

    for w in warnings:
        print("WARN:", w)
    if errors:
        for e in errors:
            print("ERROR:", e)
        print(f"seed 검증 실패: 오류 {len(errors)}건 — 위 항목을 고친 뒤 다시 검사하세요.")
        return 1
    print("seed 검증 통과 — 생성 단계로 진행할 수 있습니다.")
    return 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser(
        description="harness-seed.yaml 검증 (모호성 게이트 + 타입/열거 + 결정 기록 + 위험 수용)")
    ap.add_argument("seed", help="검사할 harness-seed.yaml 경로")
    args = ap.parse_args()
    sys.exit(main(args.seed))
