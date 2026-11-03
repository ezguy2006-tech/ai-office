"""auto_post.py를 insta-cardnews 폴더에서 실행하기 위한 래퍼.
사용법: python -X utf8 tools/run_post.py <a|b|c>
"""
import os
import re
import sys
import traceback

INSTA_DIR = r"C:\Users\ezguy\Downloads\클로드\insta-cardnews"
ACCOUNTS = ("a", "b", "c")


def scrub(text):
    """auto_post 가 오류로 끝날 때 traceback 에 토큰이 찍히지 않게 가린다"""
    text = re.sub(r"(access_token=)[^&\s'\"]+", r"\1***", str(text))
    for k, v in os.environ.items():
        if k.startswith("IG_TOKEN_") and v and len(v) >= 8:
            text = text.replace(v, "***")
    return text


def main(argv=None, insta_dir=INSTA_DIR):
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 1 or argv[0] not in ACCOUNTS:
        sys.exit("사용법: python -X utf8 tools/run_post.py <a|b|c>")
    script = os.path.join(insta_dir, "auto_post.py")
    if not os.path.isfile(script):
        sys.exit(f"auto_post.py 를 찾지 못했습니다: {script}")

    os.chdir(insta_dir)
    sys.path.insert(0, insta_dir)
    sys.argv = ["auto_post.py", argv[0]]

    with open(script, encoding="utf-8") as f:
        code = f.read()
    try:
        exec(compile(code, script, "exec"), {"__name__": "__main__"})
    except SystemExit as e:
        if isinstance(e.code, str):
            sys.exit(scrub(e.code))
        raise
    except BaseException:
        # 오류 내용은 그대로 보여 주되 토큰 값만 가린다
        sys.stderr.write(scrub(traceback.format_exc()))
        sys.exit(1)


if __name__ == "__main__":
    main()
