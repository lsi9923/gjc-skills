"""W-20261217-06 햇빛가리개 쇼츠: 닷츠 대본·썸네일·엔딩·자막 위치, BGM Open Road Discovery, 판매대 대표사진(글자 없는 것).

결과는 C:\\Users\\imda0\\Downloads\\끄롱마제_쇼츠\\<날짜>_햇빛가리개\\ 에: 영상, 썸네일, 제목·설명·고정댓글·해시태그, 기록.
목소리: --voice-dir 에 v1~v5.mp3(일레븐랩스)가 있으면 그것을, 없으면 Windows 한국어 음성.
"""
import json
import os
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

SCR = Path(r"D:\CodexRuntime\Temp\claude\C--Users-imda0\686aec85-952a-4b5f-96cf-8ad09573e27f\scratchpad")
SUN = SCR / "sun"
BGM = SCR / "bgm" / "tracks" / "01_Lifestyle_Brand" / "05_open_road_discovery.mp3"
OUTDIR = Path(__file__).resolve().parent / "shorts-out" / f"{datetime.now():%Y%m%d}_햇빛가리개"
FINAL = Path(os.environ["USERPROFILE"]) / "Downloads" / "끄롱마제_햇빛가리개_쇼츠.mp4"  # 다운로드엔 최종 영상 하나만
FONT = "C\\:/Windows/Fonts/NanumSquareB.ttf"
FPS = 30
# (사진, 자르기 x,y,w,h 또는 None, 초, 자막, 음성 줄 번호)
CUTS = [
    ("d_2.png", None, 2.2, "눈 오기 전에", 1),
    ("d_3.png", None, 3.0, "앞유리에 펼쳐요", 2),
    ("d_4.png", None, 3.0, "가장자리를 맞춰요", 3),
    ("e_3.png", (0, 235, 1000, 480), 3.0, "부착 위치 확인", 4),
    ("d_5.png", None, 4.8, "주차 중 앞유리 커버", 5),
    ("d.png", None, 2.2, "끄롱마제", None),
]
TITLE = ["눈 오기 전, 끄롱마제 앞유리 커버", "겨울 주차 준비: 앞유리 커버 펼치기", "주차한 차에 앞유리 커버 씌우는 법"]
DESCRIPTION = """눈·서리 내리기 전, 주차한 차량 앞유리에 씌워두는 커버입니다.
- 상품명: 끄롱마제 자동차 앞유리 자석 방설 햇빛가리개 (모델명 x201)
- 적용 규격: 앞유리 210×125cm 이내 승용차·SUV 공용
- 원단·부착: 190D 실버 코팅 원단 / 자석 부착 방식
- 용도: 방설·방서리(성에방지)·햇볕차단
- KC 인증: 대상 아님
#끄롱마제 #자동차앞유리커버 #성에방지커버 #방설커버 #차량용햇빛가리개 #겨울차량관리"""
PINNED = "주차 중 눈·서리·햇빛 차단에 쓰는 끄롱마제 앞유리 커버(x201, 앞유리 210×125cm 이내)입니다."
CHANNELS = ["쿠팡 쇼츠", "X", "인스타그램", "스레드"]  # 업로드는 완성 확인 뒤(사장님 2026-12-17)


def run(cmd):
    r = subprocess.run(cmd, capture_output=True, cwd=SUN)
    if r.returncode:
        raise SystemExit(r.stderr.decode("utf-8", "replace")[-1500:])


def dur(path):
    return float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                                capture_output=True, text=True).stdout or 0)


def heami(text, wav):
    Path(str(wav) + ".txt").write_text(text, encoding="utf-8")
    ps = ("Add-Type -AssemblyName System.Speech; $s=New-Object System.Speech.Synthesis.SpeechSynthesizer; "
          "$s.SelectVoice('Microsoft Heami Desktop'); $s.Rate=1; "
          f"$s.SetOutputToWaveFile('{wav}'); $s.Speak([IO.File]::ReadAllText('{wav}.txt',[Text.Encoding]::UTF8)); $s.Dispose()")
    run(["powershell", "-NoProfile", "-Command", ps])


def main():
    voice_dir = Path(sys.argv[sys.argv.index("--voice-dir") + 1]) if "--voice-dir" in sys.argv else None
    lines = {i: (SUN / f"l{i}.txt").read_text(encoding="utf-8") for i in range(1, 6)}
    OUTDIR.mkdir(parents=True, exist_ok=True)
    parts, voice_kind = [], "windows-heami"
    for i, (img, crop, length, caption, line) in enumerate(CUTS):
        (SUN / f"cap{i}.txt").write_text(caption, encoding="utf-8")
        audio = None
        if line:
            el = voice_dir / f"v{line}.mp3" if voice_dir else None
            if el and el.exists():
                audio, voice_kind = el, "elevenlabs"
            else:
                audio = SUN / f"h{line}.wav"
                heami(lines[line], audio)
            length = max(length, round(dur(audio) + 0.3, 2))
        frames = int(length * FPS)
        cut = f"crop={crop[2]}:{crop[3]}:{crop[0]}:{crop[1]}," if crop else ""
        ending = i == len(CUTS) - 1
        # 사진은 위쪽(y 300~1300), 자막은 그 아래 왼쪽(x 100~): 쇼츠 오른쪽 버튼·아래 설명란을 피한다(닷츠 안).
        filt = (f"[0]{cut}split[a][b];[a]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,"
                f"boxblur=30:3,eq=brightness=-0.2[bg];[b]scale=1000:1000:force_original_aspect_ratio=decrease,"
                f"pad=1000:1000:(ow-iw)/2:(oh-ih)/2:color=black@0,"
                f"zoompan=z='1+0.06*on/{frames}':x='(iw-iw/zoom)/2':y='(ih-ih/zoom)/2':d={frames}:s=1000x1000:fps={FPS}[fg];"
                f"[bg][fg]overlay=40:300:shortest=1,")
        if ending:
            filt += (f"drawtext=fontfile='{FONT}':textfile='cap{i}.txt':fontsize=96:fontcolor=white:borderw=6:"
                     f"bordercolor=black@0.8:x=100:y=1360,format=yuv420p[v]")
        else:
            filt += (f"drawtext=fontfile='{FONT}':textfile='cap{i}.txt':fontsize={88 if i == 0 else 74}:fontcolor=white:"
                     f"borderw=5:bordercolor=black@0.9:box=1:boxcolor=black@0.35:boxborderw=22:x=100:y=1360,format=yuv420p[v]")
        part = SUN / f"p{i}.mp4"
        cmd = ["ffmpeg", "-y", "-loglevel", "error", "-loop", "1", "-t", str(length), "-i", img]
        if audio:
            cmd += ["-i", str(audio), "-filter_complex", filt + f";[1]apad=whole_dur={length}[au]", "-map", "[v]", "-map", "[au]"]
        else:
            cmd += ["-f", "lavfi", "-t", str(length), "-i", "anullsrc=r=44100:cl=stereo",
                    "-filter_complex", filt, "-map", "[v]", "-map", "1:a"]
        run(cmd + ["-t", str(length), "-r", str(FPS), "-c:v", "libx264", "-crf", "20", "-preset", "medium",
                   "-c:a", "aac", "-b:a", "160k", "-ar", "44100", part.name])
        parts.append(part.name)
    (SUN / "list.txt").write_text("".join(f"file '{p}'\n" for p in parts), encoding="utf-8")
    run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", "list.txt", "-c", "copy", "joined.mp4"])
    total = dur(SUN / "joined.mp4")
    video = OUTDIR / "햇빛가리개_쇼츠.mp4"
    # BGM은 목소리 밑으로(0.18), 끝 1.5초 페이드아웃.
    run(["ffmpeg", "-y", "-loglevel", "error", "-i", "joined.mp4", "-i", str(BGM), "-filter_complex",
         f"[1:a]atrim=0:{total},volume=0.18,afade=t=out:st={total - 1.5:.2f}:d=1.5[b];"
         "[0:a][b]amix=inputs=2:duration=first:normalize=0[a]",
         "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", str(video)])
    # 썸네일: 첫 장면 사진 + 큰 글자 '눈 오기 전에'(닷츠 안).
    (SUN / "thumb_text.txt").write_text("눈 오기 전에", encoding="utf-8")
    run(["ffmpeg", "-y", "-loglevel", "error", "-i", "d_2.png", "-vf",
         "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,"
         f"drawtext=fontfile='{FONT}':textfile='thumb_text.txt':fontsize=150:fontcolor=white:borderw=10:"
         "bordercolor=black@0.85:x=70:y=170", "-frames:v", "1", str(OUTDIR / "썸네일.png")])
    (OUTDIR / "제목_3안.txt").write_text("\n".join(TITLE), encoding="utf-8")
    (OUTDIR / "설명란.txt").write_text(DESCRIPTION, encoding="utf-8")
    (OUTDIR / "고정댓글.txt").write_text(PINNED, encoding="utf-8")
    record = {"at": datetime.now().isoformat(timespec="seconds"), "work": "W-20261217-06",
              "product": "끄롱마제 자동차 앞유리 자석 방설 햇빛가리개", "candidate": "8934cc77",
              "video": str(video), "seconds": round(dur(video), 2), "voice": voice_kind,
              "bgm": "BGM500-01-05 Open Road Discovery (Z:\\BGM_500_LIBRARY_FINAL)",
              "images": "판매대 상세 작업 df943310·e6fa4e01 대표사진", "uploaded": False,
              "channels": CHANNELS, "open": ["일레븐랩스 키(sk_) 교체 후 목소리"]}
    (OUTDIR / "기록.json").write_text(json.dumps(record, ensure_ascii=False, indent=1), encoding="utf-8")
    shutil.copy2(video, FINAL)
    with (OUTDIR.parent / "쇼츠_기록.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")
    print(json.dumps({"video": str(video), "seconds": record["seconds"], "voice": voice_kind}, ensure_ascii=False))


if __name__ == "__main__":
    main()
