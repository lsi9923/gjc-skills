---
name: kkrong-shorts
description: 끄롱마제 판매대에서 승인·임시저장된 상품으로 판매용 쇼츠(9:16, 15~20초)를 만든다. 상품 재료 가져오기 → 슬랙 #오피스 에이전트 분업(제목·해시태그·설명·고정댓글·썸네일·엔딩·자막 위치·BGM·대본) → 일레븐랩스 무작위 성우 녹음 → ffmpeg 렌더 → 완성 패키지 폴더. "쇼츠 만들어", "숏츠", "영상5/영상6", "판매 상품 쇼츠", "릴스·쓰레드·X·쿠팡 쇼츠용 영상" 요청에 쓴다. 옛 GUI 영상5.py/영상6.py(Python Project)를 대신한다.
---

# 끄롱마제 쇼츠 만들기

옛 프로그램 `C:\Users\imda0\Desktop\Python Project\영상5.py`·`영상6.py`(Tk GUI)는 더 쓰지 않는다(2026-12-17 사장님: "py 이제 안 쓰잖아"). 그 안의 쓸모 있는 것(성우 목록·제미나이 분석 프롬프트·일레븐랩스 호출)을 이 스킬과 `scripts/`로 옮겼다. 영상6.py의 `--cli` 는 필요할 때 제미나이 영상 분석에만 쓴다.

## 순서

1. **상품 재료** — `python -X utf8 scripts/shorts_products.py [--server 서버목록.json]`
   - 로컬 판매대 `C:\Users\imda0\tmp\pipeline\hub\coupon-automation.sqlite`를 **읽기만** 해서 승인(approved)·등록 완료(succeeded)·임시저장(seller_first_temp temp_saved) 상품을 후보별로 묶는다.
   - 나오는 것: 채널별 상품명, 상태, 옵션, 판매대 키워드(네이버 태그 + 쿠팡 검색어), 고시 사실(재질·크기·적용·구성·색상·모델), 1688 offer, 상세 작업 폴더(`%LOCALAPPDATA%\KkrongmajeAutomation\detail-jobs\<작업>\A\thumb*.png`, `Z:\doritem\shared\server\detail`).
   - 서울 판매대 목록은 슬랙 `@omp`(kk_listing_drafts)로 받아 `--server`로 합친다.
2. **슬랙 분업** — `C:\Users\imda0\tools\slack-claude\work_sunshade.py`를 틀로 상품만 바꿔 돌린다(본채널, 한 명씩 멘션·측정한 대기 후 1회 재호출, `내 결과:` 줄 추출).
   - ② 서치: omp 판매 상태 / 무스2 사실표·공급처 영상 위험 / 인스틴트 해시태그 / 피클2(+피클3) 비슷한 쇼츠 제목·설명 패턴
   - ③ 실행: 무스1 대본+제목 3안 / 피클2 설명란+고정댓글 / 닷츠 썸네일·엔딩·자막 위치·BGM 1곡
   - ④ 검수: 닷츠→대본, 코덱스 웹→닷츠·피클2 + 빠진 항목 점검 / ⑤ 보완 / ⑥ 진행자(클로드)가 렌더
   - 실측(2026-12-17): 무스1·인스틴트는 자주 무응답 → 대본은 닷츠 대체안, 해시태그는 피클2 것을 쓴다. 한 판 약 10분.
3. **BGM** — 사장님 `Z:\BGM_500_LIBRARY_FINAL`(장르별 zip, 목록 `00_DOCUMENTS\BGM_500_INTEGRATED_CATALOG.csv`). 쇼츠 오프닝은 `01_Lifestyle_Brand` A팩(예: `05_open_road_discovery.mp3`). 필요한 곡만 `unzip`으로 꺼낸다. 목소리 밑 0.18, 끝 1.5초 페이드아웃.
4. **목소리** — `python -X utf8 scripts/shorts_voice.py <출력폴더> 줄1.txt 줄2.txt ... [--voice 이름]`
   - 영상5의 일레븐랩스 성우 13명(`scripts/shorts_voices.json`: 남 크리스·에릭·아담·안토니·브라이언·리암 / 여 레이첼·니콜·제시카·미미·릴리·사라·마틸다)에서 **무작위**, 바로 전 쇼츠와 같은 성우는 피한다. 2026-12-17 실측으로 쓸 수 있는 건 8명(크리스·아담·안토니·리암·제시카·릴리·사라·마틸다), 에릭·브라이언·미미는 계정에 없음(404), 레이첼·니콜은 무료 플랜 불가(402) — json의 `off`로 빼 둠.
   - 모델 eleven_v4 → v3 → multilingual_v2. 키는 `Python Project\config_v50.json`의 `eleven_key`에서만 읽고 출력하지 않는다. 키에 **Text to Speech 권한**이 켜져 있어야 한다(꺼져 있으면 401 `missing the permission text_to_speech`). 키 계정은 일레븐랩스 love71570895@gmail.com(구글 로그인). 권한·로그인은 사장님께 넘기지 말고 Aside(`aside --permission full-access …`)로 직접 고친다.
   - 일레븐랩스가 안 되면 Windows 한국어 음성(Heami)으로 대신하고 보고에 적는다.
5. **렌더** — `scripts/render_example_sunshade.py`를 상품에 맞게 복사해 컷(사진·자막·음성 줄)을 바꾼다. `--voice-dir <4번 출력폴더>`.
   - 1080×1920, 30fps. 사진은 위쪽(y 300~1300), 흐린 배경, 천천히 확대. 자막은 **왼쪽 중하단 x=100, y≈1360**(쇼츠 오른쪽 버튼·아래 설명란 피함), 한 줄 12자 이내.
   - 사진은 판매대 대표사진 중 글자 없는 컷. 확인 안 된 문구가 박힌 부분은 잘라낸다.
6. **완성본** — 다운로드 폴더에는 **최종 영상 하나만** `끄롱마제_<상품>_쇼츠.mp4`로 둔다(사장님 2026-12-17: 잡다한 것 널어 놓지 말 것).
   - 썸네일·제목 3안·설명란·고정댓글·기록.json 은 `C:\Users\imda0\tools\slack-claude\shorts-out\<YYYYMMDD>_<상품>\`에 보관, 누적 기록 `shorts-out\쇼츠_기록.jsonl`(재렌더 때 같은 작업 줄은 바꿔 쓴다).
7. **확인** — 프레임 띠(`ffmpeg -vf fps=1/2.2,scale=216:384,tile=9x1`)로 컷·자막을 눈으로 보고, `volumedetect`로 소리를 확인한 뒤 사장님께 보인다.
8. **업로드** — 쿠팡 쇼츠·X·인스타그램·스레드. **사장님이 완성본을 확인한 뒤에만** 올린다.

## 지킬 것 (사장님 지시)

- 산출물(설명란·고정댓글·제목·자막·기록)에는 사실만 넣는다. "사용권 보증 안 함", "가격 확정 전" 같은 안내·면책 문구를 임의로 넣지 않는다 — 위험은 채팅 보고로만(2026-12-17).
- 금액은 넣지 않아도 된다. 다른 브랜드·확인 안 된 효능·수치·"최저가/무조건" 금지.
- 공급처(1688) 영상은 허락 확인 전에는 쓰지 않고 판매대 대표사진으로 만든다. 1688은 에고로만, 판매대 1688 검색과 3분 이상 띄운다, 슬라이더는 풀지 않는다.
- 더우인 영상 참고 시: Aside + Tampermonkey로 받고, 중국어 자막은 `C:\Users\imda0\tools\slack-claude\remove_subs.py --method lama`(EasyOCR + LaMa)로 지운다.
- 판매대 DB·파일은 읽기만. API 키를 꺼내 출력하거나 다른 곳에 옮기지 않는다.
- 슬랙 답은 #오피스 본채널, 스레드 금지.
