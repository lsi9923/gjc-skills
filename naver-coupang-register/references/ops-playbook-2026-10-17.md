# 운영 플레이북 (2026-10-17, Claude·agy 결정)

## 역할
- 머리: Claude(1번, 최종 판단), agy(2번, Argon일 때만 판단 질문).
- 꼬봉: OmO(브라우저 입력 단독), gjc(근거 찾기·부가 작업·스킬 기록, Muse 대신).
- Claude는 실행 지시를 OmO에게 직접 묶어서 보낸다. agy를 단순 전달자로 쓰지 않는다.
- OmO의 근거 질문(기록/원본/오류 목록)은 gjc에게 바로. 판단만 Claude(w1:p3).
- 사용자에게 물을 것은 답변 끝에 🟡 굵게.

## 시작 전 점검 — Aside(이전, 매 세션/재부팅 후)
1. Aside 메인 창 존재: `Get-Process Aside | ? MainWindowTitle`. 없으면 `Start-Process 'C:\Program Files\Aside\Application\Aside.exe'`.
2. 로그인 탭은 사용자에게 보이는 창에 연다: `Start-Process '...Aside.exe' -ArgumentList 'https://sell.smartstore.naver.com/','https://wing.coupang.com/'`. `aside repl openTab()`은 안 보이는 창이라 로그인용으로 쓰지 않는다.
3. 네이버는 '커머스 ID(이메일)' 로그인. '네이버 아이디로 새로 가입' 창이 뜨면 취소.
4. 로그인 확인은 사용자 답 또는 페이지 제목으로 검증한 뒤 OmO 시작.

## 작업 순서 (상품마다)
1. gjc: 근거 수집(원본 폴더 metadata/source/result, 1688·쿠팡 치수·소재, Maker 실브라우저 추출 `maker_ui.json`). 합성·임의 ID 금지.
2. Claude: 상품명·태그·검색어·고시·카테고리 확정(한 번에 표로).
3. OmO: 네이버 → 윙 순서로 입력, 임시/중간저장, 재오픈 확인. 막히면 1회 재시도 후 `[OmO 오류]`.
4. gjc: 다음 상품 근거를 OmO 입력과 동시에 준비.

## 속도 설계 — Aside(이전, 2026-10-18 Claude·agy 합의)
1. 상품별 `spec.json` 1개(확정값) → 마켓별 재사용 스크립트 `fill_naver.js`·`fill_wing.js`가 입력+임시/중간저장+저장 JSON 검증을 aside repl 한 번 호출로 끝낸다. 필드마다 repl 왕복 금지.
2. gjc 사전 수집에 윙 말단 카테고리 ID와 그 카테고리의 필수 옵션축 스키마(모델명/품번, 3축 여부)를 포함한다. 윙 입력은 DOM 클릭 대신 Vuex preFill 활용 가능.
3. 감사: 윙은 appData.drafts·draft GET JSON, 네이버는 판매자센터 세션 안의 임시저장 상세 XHR JSON(page.evaluate fetch). 외부 Commerce API는 임시저장 조회가 안 될 가능성이 높다.
4. 사용자 결정은 gjc가 전 상품의 윙 카테고리·필수 옵션축·브랜드 상태를 1차 스캔한 직후 한 번에 🟡로 묻는다.
5. gjc가 다음 상품 근거를 OmO 입력과 병렬로 준비.

## 판단 기본값 (묻지 말고 적용)
- 윙 카테고리: 검색 Top1~3 → 1회 다른 검색어 → 단계별 트리. 하위 섹션(옵션·고시)이 열려야 리프. 사용자 선호 경로(예: 의자커버)가 트리에 있으면 그쪽.
- 윙 필수 옵션축 '모델명/품번': 자체 코드·타사 번호 금지, Maker 칩+검색어 기반 서술형(예: '충전식 무선 미니 빗고데기').
- 근거 없는 고시값(사용자 지시 2026-10-17): 수치·날짜·인증번호 같은 사실값은 지어내지 않는다. 취급 주의사항처럼 문장형 필수칸은 빈칸으로 두지 말고, 확인된 사실(소재·자석·크기 등)에서 나오는 보수적 주의 문구를 바로 작성해 넣는다(묻지 않음).
- 브랜드 '추가하기'는 사용자 승인 후에만.
- 가격(사용자 지시 2026-10-18): 할인 표시는 항상 약 20%. 정상가 = 최종 판매가÷0.8을 100원 단위 올림. 네이버는 즉시할인을 '원' 단위(정상가−판매가)로 넣어 최종가를 정확히 맞춘다. 윙은 정상가/판매가에 같은 값.
- 인증: 사용자 지정(구매대행/대상 아님)을 따른다. 타사 KC 번호 금지.
- 윙 브랜드 심사 완료 전에는 '브랜드 없음' 체크 유지. 해제하면 노출상품명이 0/100으로 초기화·비활성되고 저장 목록 상품명도 공란이 되어 재오픈 식별이 막힌다. 승인 후 해제→끄롱마제 선택→노출상품명 재입력.
- 윙 고시: 값 입력 전에 상품군 드롭다운(주방용품·패션잡화 등)부터 바꾼다. 기본값(의류/선택하세요)에 입력 금지.
- 네이버 태그: Maker 상위 칩 중 제품 사실과 안 맞는 것(판고데기·의자양말 등)과 네이버가 거부하는 일반명사(고데기)는 빼고, 같은 .nvs-tag-chip 목록의 다음 순위 사실 일치 칩으로 채워 10개.

## 보고 규칙
- 저장 작업의 '완료'는 저장 후 JSON 재조회(윙 appData.drafts·draft GET, 네이버 tempService.getList)로 값이 맞을 때만. 저장 전 화면 확인은 완료가 아니다(2026-10-18 윙 가격 거짓 완료 사례).
- 실제 화면·파일로 확인한 것만 '완료'. 명령 성공 ≠ 사용자 화면 반영.
- 에이전트 보고와 결과 파일이 다르면 파일 기준으로 보고하고 차이를 밝힌다.

## 오류 재시도 (사용자 지시 2026-10-18)
- OmO 오류 → 자체 재시도 1회 → 실패 시 `[OmO 오류]`로 Claude에게 → Claude 수정안으로 재시도 → 또 실패하면 Claude가 다른 수정안을 내고 한 번 더. Claude 수정안 기준 최소 2회 시도 후에만 '사용자 수동'으로 넘긴다. Claude는 '1회 시도 후 종료' 지시를 내지 않는다.

## 감시
- Claude는 OmO 패널을 Monitor로 감시: 오류, 소켓 끊김, continuation cap, '질문 대기 + 작업 없음'.


## ego 브라우저 사용법 (신규 권장 표준)

1. **실행 환경 및 런타임**:
   - 실행기: `C:\Users\imda0\.local\share\ego\active_version_dir\ego-browser.exe` (또는 PATH의 `ego-browser`)
   - 스크립트 실행: `.mjs` 파일 작성 후 `ego-browser nodejs < script.mjs` 형태로 실행 (여러 줄 및 한글 안전).
2. **세션 및 TaskSpace 제어**:
   - 탭 관리: `await task.tabs()` (Aside의 `listBrowserTabs()` 대체).
   - 페이지 연결/생성: `await task.page("p1")` 또는 `await task.newPage()`.
   - 네비게이션: `await page.goto(url, { waitUntil: 'commit', timeout: 60000 })` 명시 필수.
3. **셀렉터 규칙 및 제약 해소**:
   - Aside에서 불가했던 semantic 셀렉터 전면 지원:
     - 텍스트 매칭: `text="정확한문자열"` (큰따옴표 인용형).
     - 역할 매칭: `loc=role:button[name="선택"]` (`name` 속성 필수).
     - CSS 매칭: `loc=css:... >> nth=0` (다중 매치 에러 방지를 위해 `>> nth=0` 지정).
   - `page.waitForTimeout(ms)` 지원됨.
4. **다이얼로그 및 로그인 처리**:
   - 로그인 필요 시: `await task.handOff()` 실행 후 사용자 직접 로그인 대기 -> 완료 시 `takeOverTaskSpace(id)`로 제어권 회수 (보이는 GUI 창 자동 활용).
   - 팝업/경고창: `await page.acceptDialog()` 또는 `await page.dismissDialog()`.
5. **성능 최적화**:
   - `page.snapshot()`은 10초대 소요되므로 남용 금지. 단순 값 조회/검증은 `page.evaluate()`(30~40ms)를 우선 사용.

## 윙 중간저장 초안 불러오기 — Aside(이전, 2026-10-17 P1·P2 성공 절차)
1. 윙 탭을 앞으로(bringToFront). 저장 목록에서 행 '선택'을 locator(getByRole button '선택')로 클릭. 텍스트 노드 핸들 클릭 금지.
2. 경고 '입력하신 정보는 저장되지 않습니다'는 네이티브 confirm이 아니라 formV2.js 커스텀 DOM 모달이다. 현재 폼이 수정된 상태일 때만 뜬다. 뜨면 `.alert-confirm` 버튼을 클릭(조건부). `page.once('dialog')`로는 안 눌린다. 이후 2.5초 대기.
   - 감사(읽기 전용)는 UI 대신 `appData.drafts` 또는 `GET /tenants/seller-web/vendor-inventory-draft/v2/draft-with-document-checksum?path=<초안ID>` 응답의 oSellerProduct로 정확히 한다.
3. 로드 직후 옵션·검색어·고시 아코디언이 접혀 있어 빈칸(0개)처럼 보인다. 반드시 펼친 뒤 값을 읽는다. 펼치기 전 판정 금지.
4. 등록상품명(판매자관리용)·카테고리 경로로 어떤 초안인지 확인한 뒤 수정.
- 내부 동작(gjc 조사, `C:/Users/imda0/tmp/wing-draft-load-research.md`): '선택' → `GET /draft-with-document-checksum?path=<초안ID>` → Vuex `commit('preFill', oSellerProduct)`. URL 파라미터 로드는 없음. 목록 첫 열은 displayProductName(노출상품명)이라 비면 공란으로 보이지만 sellerProductName은 남아 있다.
- 초안 ID는 중간저장할 때마다 새로 바뀐다(이전 ID GET=404). 저장 후에는 appData.drafts에서 새 ID를 다시 읽는다. 아래 ID는 22:33~22:37 저장 전 값이라 이미 무효: P1 1792216557692, P2 1792205752642, P3 1792215531587, P4 1792194851299.
- 저장 목록 첫 열이 공란인 초안(P3·P4)은 카테고리·저장시각으로 고른 뒤 4번에서 반드시 확인.

## 실패 대응 방식 (사용자 지시 2026-10-19)
- OmO·gjc가 막히면 Claude·agy가 보고와 증거를 보고 원인을 정해 '원인 + 순서대로 할 단계 + 성공 확인 기준'을 한 번에 보낸다. 애매한 수정안·같은 말 반복·머리가 직접 브라우저 조작 금지.
- 새 방식(예: 자동 입력 스크립트)이 계속 실패하면 패치를 이어 붙이지 말고 이미 성공한 방식(화면 단계 입력)으로 바로 되돌린다.
- 네이버 상품등록 화면을 열면 '이전에 작성하던 내용이 존재합니다' 대화상자가 먼저 뜬다. '취소'부터 누른다.
- 네이버는 카테고리를 확정해야 고시·태그·브랜드 칸이 생긴다. 카테고리 → 고시 섹션 펼침 → 검색설정 섹션 펼침 순서.

- Aside(이전) repl: getByRole/getByLabel 미지원('Role selector not found'). 섹션 filter + CSS로 찾는다. 네이버 판매가 칸은 #prd_price2 (type=tel) — input 타입 목록에 tel 포함.
- Aside(이전): locator.getByText·filter 정규식도 미지원. CSS+문자열 filter만. 네이버 고시 상품군 클릭은 고시 섹션 locator 안에서만(카테고리 영역 텍스트와 겹쳐 카테고리가 바뀌는 사고 있었음).

## ego 사용법 (전환 준비, 라이브 폼 미검증)
1. 사용 직전 `ego-browser skill` 출력의 `[ego-browser:skill] end of guide` 확인. Windows에서 PATH가 갱신되지 않았다면 `C:/Users/imda0/.local/share/ego/active_version_dir/ego-browser.exe`를 사용한다. 이전 Aside 프로필 세션·확장은 ego 프로필로 자동 이동하지 않는다. Maker 확장 UI가 없으면 `maker_helper_extract_ego.mjs`는 `available:false`를 반환한다.
2. 한 상품 작업에는 TaskSpace 하나를 계속 사용하고 `task.page("p1")` 등 이미 확인된 라벨로 Page를 얻는다. 새 로그인 창을 숨겨 열지 말고 `task.handOff()` 후 사용자가 로그인하면 같은 공간으로 복귀한다. 다른 에이전트의 TaskSpace·탭을 건드리지 않는다.
3. Windows PowerShell에서 한글이 포함된 코드는 UTF-8 `.mjs` 파일을 만든 뒤 `ego-browser nodejs -e "await import('file:///C:/절대경로/작업.mjs')"`로 실행한다. `cmd`는 `ego-browser nodejs < C:\절대경로\작업.mjs`를 쓸 수 있다. 파일 작업과 로그인 준비는 브라우저 접근 승인과 별개다.
4. `fill_naver_ego.mjs`의 `fillNaverEgo({ page, spec, save: false, makerTags })`, `fill_wing_ego.mjs`의 `fillWingEgo({ page, spec, save: false })`를 가져온다. 둘 다 기존 검증/입력 로직을 `ego_page_adapter.js`로 연결한다. 실제 저장은 요청된 작업에 한해서만 `save:true`, 판매등록/상품등록 최종 버튼은 호출하지 않는다. 결과 `errors`와 `diff`, 저장 후 서버 JSON 재조회가 완료 기준이다.
5. 처음 폼으로 이동할 때만 `openNaverForm(page)` / `openWingForm(page)`가 `goto(..., { waitUntil: "commit", timeout: 60000 })`를 호출한다. `loc=role:button[name="선택"]`, `text="정확한문구"`, `loc=css:선택자 >> nth=0` 규칙을 따른다. `page.locator()`/`getByRole()`을 Ego Page에 직접 호출하지 않는다. 한 화면에서 필요한 정보만 수집하며 `snapshot()` 남용을 피한다.
6. 이 어댑터는 아직 로그인된 Ego 판매자 폼에서 검증하지 않았다. 첫 실사용 때에는 저장 없이(`save:false`) 매칭·가격·카테고리·고시 결과를 확인하고 오류가 나면 원본 Aside 스크립트로 무작정 재실행하지 않는다. Wing 초안 로드는 DOM 경고 모달 `.alert-confirm`을 조건부 처리하고, 초안 ID가 바뀌므로 저장 후 `appData.drafts`와 draft GET을 대조한다.
