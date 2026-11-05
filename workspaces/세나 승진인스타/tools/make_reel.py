"""승진 릴스 제작기 — 컷별 승진 사진(나노바나나) → 타입캐스트 나레이션 → 움직임(켄번스)+자막 합성.

사용법:
  python tools/make_reel.py reels/2026-10-25_보일러/reel.json            # 전체 (이미 만든 단계는 건너뜀)
  python tools/make_reel.py reels/2026-10-25_보일러/reel.json --only video   # 합성만 다시

reel.json:
  {"title": "...", "series": "승진이의 생활정보",
   "cuts": [{"narration": "...", "caption": "1줄\\n2줄", "scene": "표정+포즈+장소 (한국어)", "motion": "영어 움직임 설명"}]}

- 사진: insta-cardnews 의 GeminiSession(제미나이 웹, 로그인된 전용 크롬)과 photo_pipeline.IMAGE_PROMPT(승진 얼굴 고정 규칙)를 그대로 쓴다.
- 목소리: voice.md 확정값 (Minju, happy 1.2, 속도 1.15). 키는 clip-auto\\.env 에서 typecast_tts 가 읽는다.
- 출력: reel.json 옆에 images/, audio/, reel.mp4
- ★팀장 결재가 있어야 돈다: 결재/ 에 이 reel.json 의 '승인' 기록이 있고, 승인 뒤로 reel.json 이 바뀌지 않았어야 한다.
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "shared"))  # 저장소의 shared/ (공통 코드)
from common import setup_stdout  # noqa: E402

INSTA = Path(r"C:\Users\ezguy\Downloads\클로드\insta-cardnews")
WORKAUTO = Path(r"C:\Users\ezguy\Downloads\클로드\업무자동화")
FONT_SRC = Path(r"C:\Users\ezguy\Downloads\안티정치\Pretendard-Bold.otf")
FONT_BLACK_SRC = Path(r"C:\Users\ezguy\Downloads\안티정치\Pretendard-Black.otf")

VOICE = {"voice_id": "tc_6731b36bd944a485bc4070fd", "emotion": "happy", "intensity": 1.2, "tempo": 1.15}
W, H, FPS = 1080, 1920, 30


def run(cmd):
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    except FileNotFoundError:
        raise RuntimeError(f"실행 파일을 찾지 못했습니다: {cmd[0]} — 설치되어 있고 PATH 에 있는지 확인하세요") from None
    if r.returncode != 0:
        raise RuntimeError(f"명령 실패: {' '.join(map(str, cmd[:6]))}...\n{r.stderr[-1500:]}")
    return r.stdout


def duration(path):
    # 이 PC에는 ffprobe 가 없어서 wav 는 wave 모듈로, 그 밖은 ffmpeg -i 출력에서 길이를 읽는다
    if str(path).lower().endswith(".wav"):
        import wave
        with wave.open(str(path)) as w:
            return w.getnframes() / w.getframerate()
    try:
        r = subprocess.run(["ffmpeg", "-i", str(path)], capture_output=True, text=True, encoding="utf-8", errors="replace")
    except FileNotFoundError:
        raise RuntimeError("ffmpeg 를 찾지 못했습니다 — ffmpeg 를 설치하고 PATH 에 추가하세요") from None
    found = re.search(r"Duration: (\d+):(\d+):([\d.]+)", r.stderr)
    if not found:
        raise RuntimeError(f"파일 길이를 읽지 못했습니다(비어 있거나 깨진 파일일 수 있음): {path}")
    h, m, s = found.groups()
    return int(h) * 3600 + int(m) * 60 + float(s)


def make_images(reel, base):
    out = base / "images"
    out.mkdir(exist_ok=True)
    todo = [(i, c) for i, c in enumerate(reel["cuts"], 1) if not (out / f"cut{i}.jpg").exists()]
    if not todo:
        print("사진: 이미 있음, 건너뜀")
        return
    cwd = os.getcwd()
    os.chdir(INSTA)  # 크롬 프로필·캐릭터 경로가 이 폴더 기준이다
    sys.path.insert(0, str(INSTA))
    try:
        from gemini_web import GeminiSession
        from photo_pipeline import IMAGE_PROMPT
        character = json.loads((INSTA / "config.json").read_text(encoding="utf-8")).get("character_desc", "")
        ref = str(INSTA / "character" / "reference.jpg")
        with GeminiSession() as g:
            for i, c in todo:
                scene = f"{c['scene']} (pose/motion idea: {c.get('motion', '')})"
                for attempt in range(2):
                    try:
                        g.new_chat()
                        g.ask_image(IMAGE_PROMPT.format(character=character, scene=scene), str(out / f"cut{i}.jpg"), ref_image=ref)
                        print(f"사진 {i}/{len(reel['cuts'])} 완료")
                        break
                    except Exception as e:
                        print(f"사진 {i} 실패({attempt + 1}회): {str(e)[:150]}")
                        if attempt == 1:
                            raise
    finally:
        os.chdir(cwd)


def make_audio(reel, base):
    out = base / "audio"
    out.mkdir(exist_ok=True)
    sys.path.insert(0, str(WORKAUTO))
    cwd = os.getcwd()
    os.chdir(WORKAUTO)
    try:
        import typecast_tts as t
        for i, c in enumerate(reel["cuts"], 1):
            p = out / f"cut{i}.wav"
            if p.exists():
                continue
            audio, _ = t._post(t.API_TTS, {
                "voice_id": VOICE["voice_id"], "text": c["narration"], "model": t.MODEL,
                "prompt": {"emotion_preset": VOICE["emotion"], "emotion_intensity": VOICE["intensity"]},
                "output": {"audio_format": "wav", "audio_tempo": VOICE["tempo"]}})
            p.write_bytes(audio)
            print(f"나레이션 {i} 완료 ({duration(p):.1f}초)")
    finally:
        os.chdir(cwd)


def make_video(reel, base, work):
    # ffmpeg 필터에 한글 경로가 들어가면 깨지므로 글꼴·자막 텍스트는 영문 경로 작업 폴더로 복사한다
    for f in (FONT_SRC, FONT_BLACK_SRC):
        if not f.exists():
            raise RuntimeError(f"글꼴 파일이 없습니다: {f}")
    missing = [str(base / d / f"cut{i}.{ext}") for i in range(1, len(reel["cuts"]) + 1)
               for d, ext in (("images", "jpg"), ("audio", "wav")) if not (base / d / f"cut{i}.{ext}").exists()]
    if missing:
        raise RuntimeError("합성에 필요한 파일이 없습니다 (사진·나레이션을 먼저 만드세요):\n  " + "\n  ".join(missing[:6])
                           + ("\n  ..." if len(missing) > 6 else ""))
    work.mkdir(parents=True, exist_ok=True)
    font = work / "font.otf"
    font_black = work / "font_black.otf"
    shutil.copy(FONT_SRC, font)
    shutil.copy(FONT_BLACK_SRC, font_black)
    ff = lambda p: str(p).replace("\\", "/").replace(":", "\\:")

    parts = []
    n = len(reel["cuts"])
    for i, c in enumerate(reel["cuts"], 1):
        img = base / "images" / f"cut{i}.jpg"
        wav = base / "audio" / f"cut{i}.wav"
        dur = duration(wav) + (0.9 if i == n else 0.35)
        frames = int(dur * FPS)
        # newline="" — 윈도우 줄바꿈(\r\n)이 들어가면 drawtext 가 빈 줄을 하나 더 그린다
        (work / f"cap{i}.txt").write_text(c["caption"].replace("\\n", "\n"), encoding="utf-8", newline="")
        # 화면 구성: 위쪽 = 승진 사진(나노바나나가 아래에 남기는 빈 띠와 반짝이 표시를 잘라 낸 위 76%),
        #           아래쪽 = 같은 사진을 흐리고 어둡게 깐 자막 칸.
        # 켄번스: 컷마다 확대 방향을 바꿔 정지 화면처럼 보이지 않게 한다
        FG_H = 1180  # 2026-10-27: 자막/CTA 칸이 릴스 플랫폼 UI(캡션·계정명·우측 아이콘 열)에 가려지는 걸
                     # 피하려고 1460→1180으로 줄임. 아래 캡션 블록이 y≈1416에서 끝나 y=1440 아래를
                     # 유지(ig-reel 스킬 안전영역 기준 y<=1440). (아래 결재 기록 참고)
        zin = i % 2 == 1
        z = f"min(1+0.08*on/{frames},1.08)" if zin else f"max(1.08-0.08*on/{frames},1.0)"
        x = "iw/2-(iw/zoom/2)" if i % 3 else f"(iw-iw/zoom)*on/{frames}"
        vf = (f"crop=iw:ih*0.76:0:0,split[a][b];"
              f"[b]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},boxblur=28:2,eq=brightness=-0.32[bg];"
              f"[a]scale={W*2}:{FG_H*2},zoompan=z='{z}':x='{x}':y='ih/2-(ih/zoom/2)':d={frames}:s={W}x{FG_H}:fps={FPS}[fg];"
              f"[bg][fg]overlay=0:0:shortest=0,"
              f"drawtext=fontfile='{ff(font_black)}':textfile='{ff(work / f'cap{i}.txt')}':fontsize=82:fontcolor=white:"
              f"borderw=5:bordercolor=black@0.9:line_spacing=22:text_align=center:x=(w-text_w)/2:y={FG_H + 50}")
        if i == 1 and reel.get("series"):
            (work / "series.txt").write_text(reel["series"], encoding="utf-8")
            vf += (f",drawtext=fontfile='{ff(font)}':textfile='{ff(work / 'series.txt')}':fontsize=44:fontcolor=white:"
                   f"box=1:boxcolor=black@0.45:boxborderw=18:x=(w-text_w)/2:y=260")  # 2026-10-27: 170→260, 상단 안전영역(y>=230) 확보
        part = work / f"part{i}.mp4"
        run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(img), "-i", str(wav),
             "-filter_complex", f"[0:v]{vf}[v];[1:a]apad=pad_dur=1,atrim=0:{dur:.3f},aresample=48000[a]",
             "-map", "[v]", "-map", "[a]", "-t", f"{dur:.3f}", "-c:v", "libx264", "-pix_fmt", "yuv420p",
             "-preset", "medium", "-crf", "20", "-c:a", "aac", "-b:a", "160k", str(part)])
        parts.append(part)
        print(f"컷 {i} 합성 ({dur:.1f}초)")

    lst = work / "list.txt"
    lst.write_text("".join(f"file '{p.as_posix()}'\n" for p in parts), encoding="utf-8")
    tmp = work / "reel.mp4"
    run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(lst),
         "-af", "loudnorm=I=-14:TP=-1.0:LRA=11", "-c:v", "copy", "-c:a", "aac", "-b:a", "160k", str(tmp)])
    final = base / "reel.mp4"
    shutil.copy(tmp, final)
    print(f"완성: {final} ({duration(final):.1f}초)")


def approved(reel_path):
    """팀장 결재 확인: 결재/ 기록 중 '승인'이고, 그 기록에 이 reel.json 이 들어 있고, 승인 뒤로 파일이 안 바뀌었어야 한다."""
    ws = Path(__file__).resolve().parent.parent
    rel = reel_path.relative_to(ws).as_posix()
    now_mtime = reel_path.stat().st_mtime * 1000
    for f in sorted((ws / "결재").glob("*.json"), reverse=True) if (ws / "결재").exists() else []:
        try:
            rec = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue  # 깨진 결재 기록은 건너뛴다 (승인으로 인정하지도 않는다)
        if not isinstance(rec, dict):
            continue
        for item in rec.get("files") or []:
            if isinstance(item, dict) and item.get("path") == rel:
                if rec.get("decision") != "승인":
                    return False, f"가장 최근 결재가 '{rec.get('decision')}'입니다 ({f.name}). 고칠 점: {rec.get('fix', '')}"
                if now_mtime > item.get("mtime", 0) + 1000:
                    return False, f"승인({f.name}) 뒤에 reel.json 이 바뀌었습니다. 다시 결재를 받아야 합니다."
                return True, f"{rec.get('by')} 팀장 승인 ({f.name})"
    return False, "이 reel.json 에 대한 팀장 결재 기록이 없습니다. 기획·대본을 먼저 결재 올려야 합니다."


def load_reel(reel_path):
    """reel.json 을 읽고 모양을 검사한다 (cuts 가 없거나 narration·caption 이 빠져 있으면 중간에 KeyError 로 멈추므로 먼저 알린다)."""
    try:
        reel = json.loads(reel_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise SystemExit(f"reel.json 을 읽지 못했습니다: {e}")
    cuts = reel.get("cuts") if isinstance(reel, dict) else None
    if not isinstance(cuts, list) or not cuts:
        raise SystemExit("reel.json 에 cuts(컷 목록)가 없습니다")
    for i, c in enumerate(cuts, 1):
        if not isinstance(c, dict) or not all(isinstance(c.get(k), str) and c.get(k).strip() for k in ("narration", "caption")):
            raise SystemExit(f"컷 {i} 에 narration(나레이션)·caption(자막)이 없습니다")
    return reel


def main(argv=None):
    setup_stdout()
    p = argparse.ArgumentParser()
    p.add_argument("reel_json")
    p.add_argument("--only", choices=["images", "audio", "video"])
    p.add_argument("--work", default=str(Path(os.environ.get("TEMP", "C:/Temp")) / "sena_reel_work"))
    a = p.parse_args(argv)
    reel_path = Path(a.reel_json).resolve()
    if not reel_path.exists():
        raise SystemExit(f"reel.json 이 없습니다: {reel_path}")
    ok, why = approved(reel_path)
    print(f"결재 확인: {why}")
    if not ok:
        print("영상 제작을 멈춥니다 - 팀장 결재 승인 후에 다시 실행하세요.")
        sys.exit(1)
    reel = load_reel(reel_path)
    base = reel_path.parent
    try:
        if a.only in (None, "images"):
            make_images(reel, base)
        if a.only in (None, "audio"):
            make_audio(reel, base)
        if a.only in (None, "video"):
            make_video(reel, base, Path(a.work))
    except RuntimeError as e:
        raise SystemExit(f"중단: {e}")


if __name__ == "__main__":
    main()
