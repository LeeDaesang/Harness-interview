"""Python 최소 버전 검사.

하한 근거: 코드가 실제로 쓰는 가장 높은 요구는 shlex.join(3.8)이다.
그 외 capture_output/text(3.7), date.fromisoformat(3.7), f-string(3.6)이라
3.8이 실제 하한이다. tomllib(3.11)는 doctor가 선택적으로만 쓰고
없으면 정규식 폴백이 있어 하한을 올리지 않는다.
"""
import sys

MIN_PYTHON = (3, 8)


def python_version_problem(version_info=None):
    """미달이면 한국어 안내 문자열, 충족하면 None."""
    info = tuple(version_info) if version_info is not None else sys.version_info
    if tuple(info[:2]) >= MIN_PYTHON:
        return None
    current = ".".join(str(v) for v in info[:3])
    required = ".".join(str(v) for v in MIN_PYTHON)
    return (f"Python {required} 이상이 필요합니다 "
            f"(현재 Python {current}). Python을 업그레이드한 뒤 다시 실행하세요.")


def ensure_utf8_output():
    """stdout/stderr를 UTF-8로 재구성한다.

    Windows 기본 콘솔(cp949)에서는 em dash(—)·≤ 같은 문자가
    UnicodeEncodeError로 CLI를 죽인다. 한국어 출력이 남는 한 ASCII
    구분자로 바꾸는 것으로는 해결되지 않으므로 출력 인코딩 자체를
    UTF-8로 고정한다. 재구성 불가 스트림(캡처 등)은 조용히 넘긴다.
    """
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass


def ensure_python_version(version_info=None):
    """미달이면 traceback 없이 안내하고 종료 코드 2로 끝낸다.

    진입점 공통 처리로 UTF-8 출력 재구성도 함께 한다 (cp949 크래시 방지).
    """
    ensure_utf8_output()
    problem = python_version_problem(version_info)
    if problem:
        print(f"오류: {problem}", file=sys.stderr)
        raise SystemExit(2)


if __name__ == "__main__":
    ensure_utf8_output()
    problem = python_version_problem()
    print(problem or f"Python {sys.version_info[0]}.{sys.version_info[1]}."
          f"{sys.version_info[2]} — 최소 버전 "
          f"{MIN_PYTHON[0]}.{MIN_PYTHON[1]} 충족")
    raise SystemExit(2 if problem else 0)
