"""
오늘 18:30 a 계정 깃허브 후보 모의 점검 (읽기 전용).
github.com/trending 과 GitHub API 만 조회하고 큐 저장·LLM 호출·게시는 하지 않는다.
"""
import sys

INSTA_DIR = r"C:\Users\ezguy\Downloads\클로드\insta-cardnews"
sys.path.insert(0, INSTA_DIR)
import github_topics as gt  # noqa: E402


def main():
    known = {t["repo"].lower() for t in gt.load()}
    cands = gt.trending()
    print("트렌딩 저장소 수:", len(cands))
    accepted = 0
    for c in cands:
        if accepted >= gt.ADD_PER_RUN:
            break
        repo = c["repo"]
        if repo.lower() in known:
            print(f"  - {repo}: 이미 큐에 있음, 건너뜀")
            continue
        try:
            f = gt.repo_facts(repo)
        except Exception as e:
            print(f"  - {repo}: API 오류 {str(e)[:60]}")
            continue
        if not f.get("license") or f.get("archived"):
            print(f"  - {repo}: 라이선스 없음/보관됨 -> 탈락")
            continue
        text = gt.readme(repo) or ""
        hay = f"{repo} {f.get('description', '')} {c.get('desc', '')} {text[:3000]}"
        b = gt.BLOCK_WORDS.search(hay)
        if b:
            print(f"  - {repo}: 보안·공격 필터 탈락 (단어 '{b.group(0)}')")
            continue
        if not gt.AI_WORDS.search(f"{repo} {f.get('description', '')} {c.get('desc', '')}"):
            print(f"  - {repo}: AI 관련 아님 -> 탈락")
            continue
        accepted += 1
        auto = (f.get("stars") or 0) >= gt.AUTO_MIN_STARS
        print(f"  OK {repo} stars={f.get('stars')} {f.get('license')} {'자동승인' if auto else '후보'} | {(f.get('description') or '')[:110]}")
    print("통과한 후보 수:", accepted)


if __name__ == "__main__":
    main()
