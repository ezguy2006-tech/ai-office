"""모든 파이썬 도구가 함께 쓰는 가장 기본적인 부분 (외부 패키지 없음)."""
import os
import re
import sys


def setup_stdout():
    """Windows 콘솔에서도 한국어·일본어가 깨지지 않게 UTF-8 로 맞춘다 (바꿀 수 없는 출력이면 그냥 둔다)."""
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass


def _secret_values():
    for k, v in os.environ.items():
        secret = k.startswith("IG_TOKEN_") or k == "GH_TOKEN" or ("GITHUB" in k and "TOKEN" in k)
        if secret and v and len(v) >= 8:
            yield v


def scrub(text):
    """메시지에 토큰이 섞여 나가지 않게 가린다.
    requests 연결 오류 메시지에는 access_token 이 든 URL 이 그대로 들어 있고, API 오류 메시지에도 토큰이 비칠 수 있다."""
    text = re.sub(r"(access_token=|token=)[^&\s'\"]+", r"\1***", str(text))
    for v in _secret_values():
        text = text.replace(v, "***")
    return text


def read_json(path, default):
    """JSON 파일을 읽는다. 없거나 깨졌거나(쓰다 꺼진 파일 등) 읽을 수 없으면 default 를 돌려준다."""
    import json
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def write_text_atomic(path, text):
    """임시 파일에 다 쓴 뒤 이름을 바꿔 덮어쓴다 — 쓰는 도중 꺼져도 원래 파일이 반쪽으로 깨지지 않는다."""
    tmp = path.with_name(f"{path.name}.tmp-{os.getpid()}")
    try:
        tmp.write_text(text, encoding="utf-8")
        os.replace(tmp, path)
    except BaseException:
        try:
            tmp.unlink()
        except OSError:
            pass
        raise
