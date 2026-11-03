"""가짜 yt_dlp 모듈과 가짜 쇼츠레이더 — 테스트에서 실제 유튜브·인터넷을 부르지 않는다."""
import io
import json
import sys
import types
from datetime import datetime, timedelta


def days_ago(n, fmt="%Y%m%d"):
    return (datetime.now() - timedelta(days=n)).strftime(fmt)


class FakeYouTube:
    """pages[url] = dict 또는 Exception. captions[url] = dict(json3) 또는 Exception."""

    def __init__(self):
        self.pages = {}
        self.captions = {}
        self.calls = []  # (url, opts)

    def module(self):
        fake = self

        class YoutubeDL:
            def __init__(self, opts=None):
                self.opts = dict(opts or {})

            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

            def extract_info(self, url, download=False):
                fake.calls.append((url, self.opts))
                page = fake.pages.get(url)
                if page is None:
                    raise RuntimeError(f"가짜 응답 없음: {url}")
                if isinstance(page, Exception):
                    raise page
                if self.opts.get("playlistend") and "entries" in page:
                    page = {**page, "entries": page["entries"][: self.opts["playlistend"]]}
                return page

            def urlopen(self, url):
                cap = fake.captions.get(url)
                if cap is None or isinstance(cap, Exception):
                    raise cap or RuntimeError("HTTP Error 429")
                return io.BytesIO(json.dumps(cap).encode("utf-8"))

        mod = types.ModuleType("yt_dlp")
        mod.YoutubeDL = YoutubeDL
        return mod

    def install(self):
        sys.modules["yt_dlp"] = self.module()

    # ---- 자주 쓰는 응답 만들기 ----
    def channel_tab(self, url, entries):
        self.pages[url] = {"entries": entries}

    def video(self, vid, **kw):
        info = {"id": vid, "title": f"영상 {vid}", "channel": "채널", "channel_url": "https://www.youtube.com/@ch",
                "upload_date": days_ago(0), "duration": 30, "view_count": 1000,
                "webpage_url": f"https://www.youtube.com/watch?v={vid}", **kw}
        self.pages[f"https://www.youtube.com/watch?v={vid}"] = info
        return info

    def search(self, query, ids, this_week=False):
        import urllib.parse
        url = f"https://www.youtube.com/results?search_query={urllib.parse.quote(query)}"
        if this_week:
            url += "&sp=EgIIAw%253D%253D"
        self.pages[url] = {"entries": [{"url": f"https://www.youtube.com/watch?v={i}"} for i in ids]}


def radar_html(vids, updated="2026-11-03 14:30"):
    return f"<html><script>const D={json.dumps({'meta': {'갱신': updated}, 'vids': vids}, ensure_ascii=False)};</script></html>"


class FakeResponse(io.BytesIO):
    pass


def fake_urlopen(html_or_exc):
    def urlopen(url, timeout=None):
        if isinstance(html_or_exc, Exception):
            raise html_or_exc
        return FakeResponse(html_or_exc.encode("utf-8"))
    return urlopen
