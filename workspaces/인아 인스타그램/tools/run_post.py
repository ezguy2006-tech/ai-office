"""auto_post.py를 insta-cardnews 폴더에서 실행하기 위한 래퍼.
사용법: python -X utf8 tools/run_post.py <a|b|c>
"""
import os
import sys

INSTA_DIR = r"C:\Users\ezguy\Downloads\클로드\insta-cardnews"

os.chdir(INSTA_DIR)
sys.path.insert(0, INSTA_DIR)
sys.argv = ["auto_post.py", sys.argv[1]]

with open(os.path.join(INSTA_DIR, "auto_post.py"), encoding="utf-8") as f:
    code = f.read()
exec(compile(code, os.path.join(INSTA_DIR, "auto_post.py"), "exec"), {"__name__": "__main__"})
