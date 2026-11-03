"""인아용 a계정 깃허브 주제 대기열 도구 (insta-cardnews\\topics_a_github.json).

  python tools/github_queue.py list
  python tools/github_queue.py check 3          # GitHub API 사실 + README 앞부분 + 최상위 파일 목록 (안전 확인용)
  python tools/github_queue.py approve 3 --code-checked --tried no --note "확인한 내용"
                                                # ★팀장 결재 '승인' 뒤에만. 사용자가 시킨 경우에만 실행
  python tools/github_queue.py exclude 3 --note "이유"
  python tools/github_queue.py screenshot 3 "C:\\...\\shot.png"

승인 조건: 라이선스 있음 + 코드(설치 스크립트·주요 실행 파일) 직접 확인 + 팀장 결재 승인.
auto_post 는 status=승인 이고 safety.code_checked=true 인 것만 게시한다.
"""
import argparse
import json
import sys
import urllib.request
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
INSTA = Path(r"C:\Users\ezguy\Downloads\클로드\insta-cardnews")
sys.path.insert(0, str(INSTA))
import github_topics as gt  # noqa: E402


def find(items, tid):
    for t in items:
        if t["id"] == tid:
            return t
    sys.exit(f"#{tid} 없음")


p = argparse.ArgumentParser()
sub = p.add_subparsers(dest="cmd", required=True)
sub.add_parser("list")
c = sub.add_parser("check"); c.add_argument("id", type=int)
a = sub.add_parser("approve"); a.add_argument("id", type=int); a.add_argument("--code-checked", action="store_true")
a.add_argument("--tried", choices=["yes", "no"], required=True); a.add_argument("--note", required=True)
e = sub.add_parser("exclude"); e.add_argument("id", type=int); e.add_argument("--note", required=True)
s = sub.add_parser("screenshot"); s.add_argument("id", type=int); s.add_argument("path")
args = p.parse_args()

items = gt.load()
if args.cmd == "list":
    for t in items:
        print(f"#{t['id']} [{t['status']}] {t['repo']} · ★{t['facts'].get('stars')} · {t['facts'].get('license')} · "
              f"코드확인 {t['safety'].get('code_checked')} · 써봄 {t['safety'].get('tried')} · {t['cover_title']}")
elif args.cmd == "check":
    t = find(items, args.id)
    facts = gt.repo_facts(t["repo"])
    print(json.dumps(facts, ensure_ascii=False, indent=2))
    req = urllib.request.Request(f"https://api.github.com/repos/{t['repo']}/contents", headers=gt.UA)
    files = json.loads(urllib.request.urlopen(req, timeout=20).read())
    print("\n최상위 파일:", ", ".join(f"{x['name']}{'/' if x['type'] == 'dir' else ''}" for x in files))
    print("\nREADME 앞부분:\n" + gt.readme(t["repo"])[:3000])
    print("\n※ 설치 스크립트(install.sh, setup.*, package.json scripts 등)와 주요 실행 파일은 WebFetch 로 raw 파일을 직접 열어 확인할 것")
elif args.cmd == "approve":
    if not args.code_checked:
        sys.exit("--code-checked 없이 승인할 수 없습니다 (코드를 직접 확인했다는 표시)")
    t = find(items, args.id)
    if not t["facts"].get("license"):
        sys.exit("라이선스가 없어 승인할 수 없습니다")
    t["status"] = "승인"
    t["safety"].update({"code_checked": True, "tried": args.tried == "yes", "note": args.note})
    gt.save(items)
    print(f"#{t['id']} {t['repo']} 승인 — 다음 a계정 게시 때 자동으로 올라갑니다")
elif args.cmd == "exclude":
    t = find(items, args.id)
    t["status"] = "제외"
    t["safety"]["note"] = args.note
    gt.save(items)
    print(f"#{t['id']} 제외")
elif args.cmd == "screenshot":
    t = find(items, args.id)
    if not Path(args.path).exists():
        sys.exit("파일이 없습니다")
    t["screenshot"] = args.path
    gt.save(items)
    print(f"#{t['id']} 스크린샷 등록")
