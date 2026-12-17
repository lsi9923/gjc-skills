"""쇼츠 목소리: 영상5의 일레븐랩스 성우 13명(shorts_voices.json) 중 무작위로 하나 골라 대사 줄마다 녹음한다.

- 바로 전 쇼츠와 같은 성우는 피한다(shorts_voice_last.json). --voice 이름으로 고정할 수도 있다.
- 모델: eleven_v4 → eleven_v3 → eleven_multilingual_v2 (v3 계열은 language_code=ko, stability 0.5).
- 키: 영상 프로그램 설정(Python Project\\config_v50.json의 eleven_key). 키 값은 출력하지 않는다.

  python shorts_voice.py 출력폴더 줄1.txt 줄2.txt ... [--voice 에릭]
  → 출력폴더/v1.mp3 ... 와 voice.json(고른 성우)
"""
import json
import random
import sys
from pathlib import Path

import requests

HERE = Path(__file__).parent
VOICES = json.loads((HERE / "shorts_voices.json").read_text(encoding="utf-8"))
LAST = HERE / "shorts_voice_last.json"
CONFIG = Path(r"C:\Users\imda0\Desktop\Python Project\config_v50.json")
MODELS = ["eleven_v4", "eleven_v3", "eleven_multilingual_v2"]


def pick(name=None):
    if name:
        return next(v for v in VOICES if v["name"] == name)
    last = json.loads(LAST.read_text(encoding="utf-8")).get("name") if LAST.exists() else None
    choice = random.choice([v for v in VOICES if v["name"] != last and not v.get("off")])  # off: 404·무료 플랜 불가(2026-12-17 실측)
    LAST.write_text(json.dumps({"name": choice["name"]}, ensure_ascii=False), encoding="utf-8")
    return choice


def speak(key, voice_id, text, out):
    errors = []
    for model in MODELS:
        body = {"text": text, "model_id": model, "voice_settings": {"stability": 0.45, "similarity_boost": 0.75}}
        if model in ("eleven_v4", "eleven_v3"):
            body.update(voice_settings={"stability": 0.5, "similarity_boost": 0.75}, language_code="ko")
        r = requests.post(f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}", json=body,
                          headers={"xi-api-key": key, "Content-Type": "application/json"}, timeout=60)
        if r.status_code == 200:
            out.write_bytes(r.content)
            return model
        errors.append(f"{model} {r.status_code} {r.text[:160]}")
        if r.status_code in (401, 403):
            break  # 키·권한 문제는 다른 모델로 바꿔도 같다
    raise SystemExit("녹음 실패: " + " | ".join(errors))


def main():
    args = sys.argv[1:]
    name = None
    if "--voice" in args:
        i = args.index("--voice")
        name = args[i + 1]
        del args[i:i + 2]
    outdir, lines = Path(args[0]), [Path(a) for a in args[1:]]
    outdir.mkdir(parents=True, exist_ok=True)
    key = json.loads(CONFIG.read_text(encoding="utf-8")).get("eleven_key", "")
    voice = pick(name)
    used = None
    for n, line in enumerate(lines, 1):
        used = speak(key, voice["voice_id"], line.read_text(encoding="utf-8").strip(), outdir / f"v{n}.mp3")
    (outdir / "voice.json").write_text(json.dumps({**voice, "model": used}, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({"voice": voice["name"], "gender": voice["gender"], "style": voice["style"], "model": used},
                     ensure_ascii=False))


if __name__ == "__main__":
    main()
