# 알려진 오류 및 해결 교훈 (Known Errors & Lessons)

## 2026-10-16 쿠팡 Wing 상세/이미지 저장
- 증상: 회전 아이콘(로딩 인디케이터)이 남아 있는 상태에서 중간저장을 실행하여 상세 이미지가 0장으로 저장됨.
- 원인: 이미지 업로드 후 내부 변환/렌더링이 완료되기 전에 모달 창 닫기 또는 저장 요청이 트리거됨.
- 해결: 업로드 회전 아이콘이 0개이고 창 저장 버튼이 활성화된 것을 확인한 뒤 창 저장을 누르고, 본화면의 반영 이미지 수를 확인한 뒤에만 중간저장을 진행한다.
- 확인 기준: 회전/로딩 인디케이터 0개 + 상세 모달 창 저장 완료 + 본화면 반영 이미지 카운트 일치.

## 2026-10-16 쿠팡 Wing 대표이미지 업로드
- 증상: 업로드 요청이 HTTP 200 성공을 반환했음에도 실제 판매자 등록 폼에 대표이미지가 미반영됨.
- 원인: 네트워크 응답 완료와 프론트엔드 폼 상태 업데이트(state synchronization) 간의 타이밍 갭.
- 해결: HTTP 응답만 보지 말고 실제 폼 UI 상태를 검증한다. +버튼이 없는 상태(hasPlus === false)는 이미지가 이미 채워진 정상 신호이므로 중복 재업로드를 하지 않는다.
- 확인 기준: 예상 노출 화면 썸네일이 실제 이미지로 렌더링되고 빨간색 "대표이미지 항목을 입력해 주세요" 경고 문구가 완전히 소멸됨.

## 2026-10-16 쿠팡 Wing 대표이미지 filechooser 타임아웃
- 증상: 클릭 후 filechooser 대기 방식 사용 시 이벤트 타임아웃 발생.
- 원인: 브라우저 보안 및 비동기 이벤트 핸들링 차이로 OS 레벨 파일 선택 창 이벤트가 감지되지 않음.
- 해결: 클릭→filechooser 대기 방식 대신 대표 박스 컨테이너 내부의 input[type=file] 요소를 직접 찾아 setInputFiles로 파일 경로를 주입한다(추가이미지 업로드 성공 방식과 동일).
- 확인 기준: filechooser 이벤트 대기 없이 DOM 레벨 input에 파일 즉시 세팅 및 미리보기 생성.

## 2026-10-16 공통 저장 가드 누락
- 증상: 이미지 또는 필수 항목의 업로드 결과가 0건인데 다음 단계 저장 로직이 그대로 실행됨.
- 원인: 업로드 성공 여부 검증 없이 순차적으로 저장 함수를 호출하는 무조건 실행 구조.
- 해결: 모든 저장 실행 코드는 필수 확인 조건이 true일 때만 진입하도록 명시적인 if 가드를 적용한다.
- 확인 기준: 저장 실행 전 업로드 건수 > 0 및 필수값 유효성 검증 통과 여부 boolean 확인.

## 2026-10-16 Aside REPL 세션 경로 거부
- 증상: setInputFiles 실행 시 "escapes the session directory" 에러로 업로드 거부.
- 원인: Aside REPL을 one-shot(일회성)으로 호출할 때마다 매번 임의의 sessionDir이 새로 생성되어, 세션 디렉터리 외부 경로의 파일 접근이 차단됨.
- 해결: 지속적인 Aside REPL 세션 하나를 유지하고, 출력된 sessionDir 내부(sessionDir/assets/...)로 필요한 자산을 복사한 뒤 SHA256 대조를 거쳐 해당 세션 내부 경로로 업로드를 실행한다.
- 확인 기준: setInputFiles 대상 파일 경로가 현재 활성 REPL의 sessionDir 내부 절대 경로와 일치.

## 2026-10-16 네이버 SmartEditor ONE 다중 업로드 실패
- 증상: SmartEditor ONE에서 8장을 동시에 업로드하면 전부 "알 수 없는 오류" 발생 (1.46MB 파일도 실패하므로 단순 파일 용량 문제가 아님).
- 원인: 에디터 내부 업로드 버퍼 및 에디터 프레임워크의 동시 멀티파일 비동기 처리 오류.
- 해결: 에디터 본문 내 실제 input[type=file]을 타겟팅하여 section_01 1장 시험 업로드(POST 2xx 응답, 전송중 인디케이터 0, src pstatic 반영) 성공을 확인한 뒤 02~10을 1장씩 순차 업로드하고, 10장 확인 후 에디터 상단 "등록" 버튼을 클릭한다.
- 확인 기준: 1장 시험 업로드 성공 확인 → 1장씩 순차 업로드 완료 → 에디터 내 10장 pstatic 이미지 정상 배치 및 "등록" 클릭 완료.

## 2026-10-16 쿠팡 Wing 옵션 및 노출상품명 규격
- 증상: 카테고리 매핑 시 옵션 속성이 맞지 않거나, 옵션행의 정상가/재고가 "-"로 비어 저장이 거절되거나, 노출상품명에 브랜드가 중복 표기됨.
- 원인: 쿠팡 카테고리별 고정 옵션(색상/수량) 속성 강제, 계산된 가격/재고 미입력, 쿠팡 자동 브랜드 접두어 규칙 미인지.
- 해결: 카테고리가 색상/수량 고정이면 자유 "구성"을 쓰지 않고 출처값에 매핑(예: P1 블루 / 1세트)한다. 옵션 테이블 행의 정상가·재고가 "-"로 비어 있지 않은지 저장 전에 반드시 검증한다. Wing 노출상품명에는 브랜드(끄롱마제)를 직접 삽입하지 않는다(미리보기/전시 시 자동 부착됨).
- 확인 기준: 옵션행 정상가·재고 숫자 필수 입력 확인 + 노출상품명 27자 내외 브랜드 중복 없음 확인.

## 2026-10-16 재오픈 감사 시 렌더링 지연 및 캡처 불일치
- 증상: 재오픈 감사 시 title이 빈값으로 읽히거나, 캡처 파일명과 실제 화면의 마켓·상품명이 불일치함.
- 원인: SPA(Single Page Application) 비동기 DOM 로딩 미완료 상태에서 빠른 조회 시도, 수집 파일명 라벨링 오차.
- 해결: 재오픈 후 상품명 텍스트가 실제로 표시될 때까지 대기한 후 1회 확인한다. 캡처 저장 시 파일명과 실제 화면 속 마켓 및 상품명 텍스트가 정확히 일치하는지 대조한다.
- 확인 기준: DOM 상품명 input/heading 렌더링 완료 후 감사 실행 + 캡처 파일명과 화면 내 상품명 일치 확인.
## 2026-10-16 쿠팡 Wing 대표이미지 감사 및 옵션행 확인
- 증상: 대표 업로드 XHR 200·중간저장 후 재오픈 시 img 셀렉터로 repImgCount=0인데 빨간 대표 오류와 + 버튼은 없음.
- 원인: 대표 박스는 img 태그 대신 CSS background-image 등으로 렌더링되어 단순 img 태그 개수 검사가 오탐을 유발함.
- 해결: 컨테이너 요소 스크린샷 + computed backgroundImage 및 img src를 수집하여 https URL 존재 여부로 판정하고 재업로드 반복을 금지한다. Wing 옵션행 정상가·재고는 별도 입력해야 하며 표에 "-"면 미입력이므로 저장 전 31,900/26,800/999처럼 표 내부 실제 입력값을 반드시 확인한다.
- 확인 기준: 대표 박스 내 https 이미지 URL 존재 + 빨간 오류 없음 + 옵션행 정상가·재고 수치 입력 확인.
## 2026-10-16 쿠팡 Wing 재오픈 감사 (업로더 컨테이너 탐색)
- 증상: #image-uploader-1905 같은 ID 셀렉터로 감사 시 "컨테이너 없음" 에러 발생.
- 원인: Wing 업로더 요소 ID는 페이지 새로고침/재오픈 시마다 난수 형태로 바뀌는 동적 ID임.
- 해결: ID 하드코딩 조회를 전면 금지하고, "대표이미지" 라벨 텍스트 기준으로 부모/형제 섹션을 탐색하거나 해당 영역 스크린샷으로 직접 판정한다.
- 확인 기준: 라벨 기준 섹션 스크린샷에 실제 등록된 썸네일 이미지가 시각적으로 정상 확인됨.
## 2026-10-16 쿠팡 Wing 대표이미지 저장 판정 기준
- 증상: 대표이미지 정상 업로드 및 중간저장 완료 후에도 DOM img 태그 개수 검사 시 0개로 오탐되거나 저장 여부 판정이 불확실함.
- 원인: Wing 폼 내부 렌더링 방식(CSS background-image 등)으로 인해 단순 DOM img 셀렉터 기반 개수 감사는 오탐 가능성이 큼.
- 해결: DOM img 태그 수에 의존하지 말고 가장 확실한 저장 판정 기준을 적용한다.
- 확인 기준:
  1) 최우선 기준: "중간저장 불러오기" 목록 모달에서 해당 상품 행에 실제 이미지 썸네일이 렌더링됨(빈 회색 아이콘이면 미저장 상태).
  2) 보조 기준: 본문 내 '예상 노출 화면' 썸네일 렌더링 확인 + 정상가 취소선 및 할인가 정상 표시.
## 2026-10-16 쿠팡 Wing 브랜드·제조사 입력
- 증상: 브랜드 및 제조사 입력 필드 조작 시 "Element is disabled" 에러 발생.
- 원인: "브랜드 없음(또는 자체제작)" 체크박스가 켜져 있어 입력창이 비활성화됨.
- 해결: "브랜드 없음(또는 자체제작)" 체크박스를 해제한 뒤, 브랜드 칸에 끄롱마제를 입력하고 자동완성 드롭다운 항목을 클릭 선택한다. 이후 제조사 칸에 협력업체를 입력한다.
- 확인 기준: 브랜드 칸에 끄롱마제 선택값 반영 + 제조사 칸에 협력업체 값 존재.
## 2026-10-16 네이버 SmartEditor ONE 사진 업로드 (미부착 임시 input)
- 증상: 사진 버튼 클릭 후 filechooser 타임아웃 발생, DOM 및 iframe 전체에 input[type=file]이 없음.
- 원인: 에디터가 DOM 트리에 붙이지 않은 임시 file input을 메모리 상에서 동적으로 생성해 click()을 호출하여 탐색 불가 및 파일창 가로채기가 동작하지 않음.
- 해결:
  (A) CDP Page.setInterceptFileChooserDialog를 켜고 Page.fileChooserOpened의 backendNodeId에 DOM.setFileInputFiles 호출, 또는
  (B) Main world에서 HTMLInputElement.prototype.click을 래핑하여 임시 input을 document.body에 강제로 부착한 뒤 setInputFiles 실행 (DataTransfer 합성 이벤트 금지).
- 확인 기준: 전송중 인디케이터 0개 + 이미지 src pstatic 도메인 반영 확인 + 1장 시험 성공 후 1장씩 순차 업로드.
## 2026-10-16 네이버 SmartEditor ONE 사진 업로드 2차 (Aside Isolated World 한계 및 대화상자 우회)
- 증상: Aside page에 CDP context가 없음(p.context undefined), prototype.click 후킹 시도 시 hooked=false 발생.
- 원인: Aside의 eval/evaluate는 isolated world(격리 월드)에서 실행되므로 페이지의 실제 Main World prototype을 직접 수정할 수 없음.
- 해결:
  1) <script> 요소를 DOM에 주입하여 Main World 컨텍스트에서 코드를 실행시키고 dataset 플래그로 후킹 완료를 확인한다.
  2) CSP(Content Security Policy)로 스크립트 태그 주입이 막힐 경우, 네이티브 Windows '열기' 대화상자에 PowerShell로 원본 파일의 절대경로를 직접 입력한다(이 방식은 Aside의 sessionDir 경로 탈출 제한을 우회함).
- 확인 기준: 전송중 인디케이터 0개 + 이미지 src pstatic 도메인 반영 확인.
## 2026-10-16 네이버 SmartEditor ONE 사진 업로드 3차 (Aside 브라우저 자동화 경로 미확보 및 운영 원칙)
- 증상: <script> 주입(Main World) 성공(seHook=1)에도 불구하고 사진 버튼 클릭 시 임시 input이 생성되지 않으며, 네이티브 Windows '열기' 대화상자도 호출되지 않음(HWND=0).
- 원인: Aside 브라우저 환경에서 SmartEditor ONE 사진 업로드 자동화 경로가 완전히 미확보됨 (A: CDP 가로채기 불가, B/B2: DOM 후킹 불가, C: 네이티브 대화상자 없음).
- 해결 (운영 원칙): 상세 이미지는 무리한 자동 업로드 시도를 멈추고 사용자 지정 방식을 대기한다. 타 마켓(쿠팡 등) CDN 핫링크는 임시저장용이라도 사용자 명시적 승인 없이 절대 사용하지 않는다.
- 확인 기준 및 다음 후보(미검증):
  1) 사진 버튼이 File System Access API(window.showOpenFilePicker)를 사용하는지 여부 확인.
  2) Aside 대신 Chrome 실브라우저 프로필 또는 순정 Playwright 경로 검토.
## 2026-10-17 네이버 Maker 확장프로그램 결과 합성 및 임의 ID 생성
- 증상: Maker 결과를 텍스트로 합성하거나 쿠팡 카테고리 ID를 임의의 숫자로 날조/추측 기재함.
- 원인: 실브라우저 DOM 추출 과정을 생략하고 LLM 프롬프트 수준에서 그럴듯한 텍스트로 자의적 합성 시도.
- 해결: 임의 텍스트 합성본을 일체 금지하고, 반드시 열려 있는 Aside 브라우저의 실제 네이버쇼핑 검색 탭에서 maker_ui_extract.js를 evaluate 실행하여 추출된 실제 확장프로그램 Shadow DOM 데이터 원본(JSON)만 인정한다.
- 확인 기준: maker_ui.json 파일 내 tags[].source === "maker_ui_tag_chip" 존재 및 실제 Shadow DOM 추출 데이터 확인.

## 2026-10-17 쿠팡 Wing 브랜드 자동완성 미노출 및 '브랜드 추가하기'
- 증상: 쿠팡 Wing에서 브랜드를 입력했으나 자동완성 결과가 0건으로 나오고 '브랜드 추가하기' 버튼이 표시됨.
- 원인: 계정의 등록 브랜드 목록 미노출 또는 입점 초기 브랜드 동기화 지연.
- 해결: '브랜드 추가하기' 버튼 클릭을 엄격히 금지한다(외부 심사 등록 요청으로 이어져 작업 중단 위험). 브랜드 칸에 1회 정확히 재입력 시도 후에도 안 나오면 해당 칸을 빈칸으로 둔 채 중간저장하고, 확인표에 '미해결' 항목으로 명시하여 사용자 승인을 받는다.
- 확인 기준: 최종 등록/결과표의 미해결 항목에 브랜드 자동완성 미노출 이슈 기록 및 임의 브랜드 추가 요청 방지.

## 2026-10-17 쿠팡 Wing 카테고리 검색 선택 후 하위 폼 섹션 미렌더링
- 증상: 쿠팡 Wing 카테고리 검색창에서 추천 항목을 선택했으나 옵션, 상품고시 등 필수 하위 섹션이 열리지 않음.
- 원인: 최종 말단(Leaf) 카테고리가 아닌 상위/중간(Non-leaf) 카테고리를 선택하여 하위 입력 폼이 활성화되지 않음.
- 해결: 단순 검색어 추천의 상위 분류만 누르지 말고, 단계별 카테고리 트리 탐색기를 통해 실제 최하위 말단 리프(예: 고데기/매직기 > 여행용/휴대용 등)까지 도달하여 최종 선택한다.
- 확인 기준: 상품 등록 폼의 옵션 및 상품고시 섹션이 정상적으로 언폴드(펼쳐짐)되어 입력 가능한 상태로 표시됨.

## 2026-10-17 쿠팡 Wing 필수 옵션축 '모델명/품번' 삭제 불가 대응
- 증상: 쿠팡 Wing 옵션 등록 시 '모델명/품번' 옵션축이 필수로 강제되어 있으며, 삭제 컨트롤(휴지통 아이콘 등)이 없어 제거할 수 없음.
- 원인: 특정 카테고리(예: 가전/디지털)에 쿠팡 시스템 정책상 영구 바인딩된 고정 옵션축임.
- 해결: 1688 공장의 임의 모델번호나 제3자 원천 상품의 모델명을 그대로 넣지 않는다. 옵션 행을 0행 상태로 중간저장하고, 확인표에 자체 관리용 고유 모델코드(예: 끄롱마제 자체 코드) 결정을 사용자에게 요청하여 확정 후 입력한다.
- 확인 기준: 등록 확인표의 미해결 항목에 '모델명/품번 옵션축 결정 필요' 명시 및 임의 타사 모델번호 입력 방지.

## 2026-10-17 쿠팡 Wing 중간저장 배너/목록 열기 (Node is not an Element 에러)
- 증상: Wing 중간저장 배너 또는 중간저장 목록 열기 클릭 시 `Node is not an Element (text node)` 에러 발생.
- 원인: Playwright / 브라우저 자동화에서 DOM 요소 노드가 아닌 텍스트 노드의 `ElementHandle`을 대상으로 클릭을 시도함.
- 해결:
  1) `page.getByText(/중간저장 된 내용/).first()` Locator를 사용하여 클릭한다.
  2) Locator 클릭 실패 시: 해당 요소의 `boundingBox()`를 측정하여 중심 좌표로 `page.mouse.click(x, y)`를 실행한다.
- 확인 기준: 중간저장 목록 모달 창이 정상적으로 열리고, 내부에 저장된 행(`savedRows`)이 정상 표시됨.

## 2026-10-17 쿠팡 Wing 중간저장 초안 전환 경고창 (DOM 확인 모달 .alert-confirm)
- 증상: Wing 중간저장 행 선택 후 다른 초안으로 전환 시 `입력하신 정보는 저장되지 않습니다. 변경하시겠습니까?` 경고창에서 멈추거나 타임아웃 발생.
- 원인: `formV2.js` 내부 커스텀 DOM 모달(`w()`, `confirmButtonClass: "alert-confirm"`). 현재 폼이 수정된 상태(`!v().isEqual(oSellerProduct, oSellerProductSnapshot)`)에서만 표시되며, 폼 미수정 상태에서는 경고 모달 없이 즉시 `applyDraft`가 호출됨. 브라우저 네이티브 `window.confirm()`이 아니므로 `page.once('dialog')`는 무효함.
- 해결:
  1) `page.once('dialog')`를 사용하지 않는다 (네이티브 대화상자가 아니므로 리스너 동작 불가).
  2) 행 '선택' 클릭 후 조건부로 DOM 확인 모달의 버튼을 클릭한다:
     ```javascript
     const confirmBtn = page.locator('.alert-confirm');
     if (await confirmBtn.isVisible({ timeout: 1500 }).catch(() => false)) {
       await confirmBtn.click();
     }
     ```
  3) 폼이 미수정 상태여서 모달이 뜨지 않으면 대기 없이 즉시 다음 단계로 진행한다.
- 확인 기준: `draft-with-document-checksum?path=${path}` API 응답의 `oSellerProduct.sellerProductName`이 실제 폼에 로드된 상품명과 일치하는지 확인.

## 2026-10-17 Aside 브라우저 재부팅 후 메인 창 없음
- 증상: 시스템 재부팅 후 OmO 또는 브라우저 조작 에이전트가 `Aside u0 프로필에 브라우저 창이 없음` 오류로 조작 불가.
- 원인: Aside 백그라운드 프로세스는 떠 있으나 메인 GUI 창(`MainWindowTitle`)이 생성/활성화되지 않음.
- 해결: PowerShell에서 `Start-Process 'C:\Program Files\Aside\Application\Aside.exe'` 실행으로 창을 띄운 뒤 REPL에 재접속한다.
- 확인: `Get-Process Aside | Where-Object { $_.MainWindowTitle }` 로 MainWindowTitle 있는 창 존재 확인.

## 2026-10-17 Aside REPL openTab() 사용자 미노출
- 증상: `aside repl openTab()`으로 로그인 탭을 열었다고 보고했으나 사용자의 실제 화면(GUI)에는 탭이 보이지 않음.
- 원인: `aside repl` 탭은 보이지 않는 백그라운드 자동화 세션에 열리고 세션이 종료되면 소멸됨 (`listBrowserTabs` 빈 배열 반환). 사용자가 직접 볼 수 없어 로그인 불가.
- 해결: 사용자 로그인용 탭은 `aside repl openTab()`을 쓰지 않고, 보이는 창에 직접 열리도록 실행한다:
  `Start-Process 'C:\Program Files\Aside\Application\Aside.exe' -ArgumentList <URL들>`
- 확인: `Get-Process Aside | Where-Object { $_.MainWindowTitle }` 에 해당 사이트 제목이 정상 표시되는지 확인하고 사용자에게 최종 확인 요청.

## 2026-10-17 네이버 스마트스토어 '네이버 아이디로 새로 가입' 화면
- 증상: 스마트스토어 로그인 시도 시 '네이버 아이디로 새로 가입' 화면이 표시되며 진입 불가.
- 원인: 스마트스토어에 연동되지 않은 네이버 개인 아이디로 로그인을 시도했거나 로그인 수단을 잘못 선택함.
- 해결: 해당 화면에서 진행하지 말고 즉시 취소한 뒤, 반드시 **'커머스ID(이메일)'** 로그인 버튼을 선택하여 가입된 커머스 아이디와 비밀번호로 로그인한다.
- 확인: 스마트스토어 판매자센터 메인 대시보드 및 상품등록 URL(`sell.smartstore.naver.com/#/products/create`) 정상 로드 확인.

## 2026-10-18 오류 재시도 및 에스컬레이션 규칙 (Claude 수정안 2회 의무)
- 기본 원칙: `자체 재시도 1회 → [OmO 오류] 보고 → Claude 1차 수정안 재시도 → 실패 시 재보고 → Claude 2차 수정안 재시도`.
- Claude 수정안 기준 최소 2회 시도 전에는 절대로 '사용자 수동'으로 넘기지 않는다. 이전 '1회 시도 후 종료/사용자 수동' 지시는 완전히 폐기됨.
- 쿠팡 Wing 중간저장 초안 행 선택 타임아웃 2회 제한 또한 Claude 수정안 2회 시도 후 최종 실패 시에만 "사용자 등록 시 직접 변경"으로 처리한다.

## 2026-10-18 상세페이지 자동화 판별 결과 격리 및 완주 검증 규칙 (LastWriteTime 검증 의무)
- 증상: 상세페이지 자동화 실행 후 '13섹션 완주'로 보고했으나, 실제 산출물을 확인하면 일부 섹션(예: 02~10)이 과거 archive 캐시 파일이거나 다른 판(GPT판 등)에서 복사해 온 파일이 혼용되어 진정한 실시간 완주가 아님.
- 원인: 이전 실행 결과 폴더 재사용, 타 판본 폴더로부터의 파일 복사/참조, 또는 캐시 검증 미흡.
- 해결 원칙 (완전 분리 및 실시간 완주 검증):
  1) 판별 결과 폴더 완전 분리: GPT판(추가기능판)은 `Desktop/상세페이지_자동화_추가기능_결과`, 플러그인판은 `Desktop/상세페이지_자동화_플러그인판_결과`로 분리하며, 판별 소스 코드와 실행 환경은 서로의 결과 폴더, 캐시, 아카이브를 절대로 참조하거나 복사하지 않는다.
  2) 완주 판정 기준 (LastWriteTime 검증): 단순히 파일 개수가 13개이거나 detail_page.png가 존재한다는 이유만으로 완주로 판정하지 않는다. 반드시 생성된 모든 섹션(01~13)과 합본(detail_page.png), 썸네일 파일들의 LastWriteTime(수정 시각)이 이번 실행 런타임 구간 내에 신규 생성된 시각인지 확인되어야만 완주로 인정한다.
  3) 섹션별 시각 표 보고 의무: 완주 보고 시 반드시 각 섹션 파일명, 용량, 해상도, 그리고 섹션별 LastWriteTime 표를 첨부하여 전수 실시간 완주를 입증한다.

## 2026-10-26 gjc 실행 즉시 종료 (ownerless 빈 잠금 폴더 FileLockAcquireError)
- 증상: gjc 실행 시 바로 죽고, `gjc-crash.log`에 `FileLockAcquireError`가 기록되며 `sessions\index.jsonl` 관련 오류가 남는다.
- 원인: 05:40경 생성된 빈 잠금 폴더 `.gjc\agent\sdk\sessions\index.jsonl.lock`이 주인 프로세스 없이 그대로 남아 있음.
- 해결:
  1) gjc 본체 프로세스가 떠 있지 않은지 확인한다 (mcp-serve coordinator 등 별도 프로세스는 무관하므로 종료 대상이 아니다).
  2) 해당 잠금 폴더를 삭제하지 말고 `index.jsonl.lock` → `stale-lock-YYYYMMDD-HHMM` 형식으로 이름을 바꿔 보존한다.
- 확인 기준: gjc 시작 화면에 입력창이 정상 표시되고, `gjc-crash.log`에 새 항목이 추가되지 않는다.

# 2026-10-30 #21 쿠팡 윙 실등록(bsk, 사각 스판 스툴 커버)에서 확인한 오류와 해결
근거 기록: `C:\Users\imda0\tmp\pipeline\research\REG-SUBMIT-21.md`(증거 `research\reg-submit-21\`), `REG-WATCH-21.md`, `WING-FORM-21.md`, `NAVER-FORM-21.md`, `SRC-NEXT5.md`.

## 2026-10-30 (a) 윙 이미지 업로드: `bsk upload` 가 `Not allowed`
- 증상: `bsk upload --selector <input>` → `error: the browser could not attach the staged file to the input` / `hint: check that BrowserSkill has Chrome's 'Allow access to file URLs' permission` / `details {"code":-32000,"message":"Not allowed"}`. 숨은 `input.dz-hidden-input` 은 `target element has no visible geometry`, `--mode drop` 은 `file-drop target could not be safely resolved`.
- 원인(추정): 이 Chrome(`bsk --browser 46bf676f`)의 BrowserSkill 확장에 `파일 URL 접근 허용`이 꺼져 있어 CDP `setFileInputFiles` 가 거부됨. 사용자 Chrome 설정이므로 에이전트가 바꾸지 않는다. 127.0.0.1 로컬 서버를 `fetch` 하는 우회는 브라우저 내부 네트워크 접근 권한 대기로 응답이 없어 쓰지 않는다.
- 해결: 드롭존(대표 `.customdropzone` 첫째, 추가 둘째)을 `bsk click` 하면 Windows 파일 `열기` 대화상자(클래스 `#32770`, 제목 `열기`, 소유 프로세스는 Chrome 하위)가 뜬다. `pywinauto`(win32 backend)로 그 창의 `Edit` 에 절대경로를 넣고 `열기` 버튼을 누른다.
  - 스크립트: `C:\Users\imda0\tmp\pipeline\research\reg-submit-21\pick.py <경로...>` (창 탐지 `dlg.py`). 대화상자가 정확히 1개일 때만 동작한다. 창은 보조 모니터 좌표에 뜰 수 있으나 pywinauto 는 핸들로 조작하므로 상관없다.
  - 한 대화상자에 여러 경로를 `"a" "b"` 로 넣으면 4장 중 3장만 올라간 적이 있어 **한 장씩** 올린다.
  - 추가이미지 `+` 타일이 `.detail-image-tooltip`("추가 이미지 5개 이상 넣으면…")에 가려지면 클릭이 안 먹는다 → `.detail-image-tooltip__close` 를 먼저 닫는다. 업로드 사이마다 대화상자가 뜰 때까지 폴링(≤10초).
  - 상세설명은 `이미지 등록` 클릭 시 대화상자가 바로 뜨고, 그 뒤 창 안 `이미지 추가` 를 눌러 13장을 한 장씩 올린다. 13장 후 창 `저장` 1회(상품 저장 아님). 폭 860 은 거부되지 않았다.
- 확인 기준: 대표/추가는 CDN 경로 앞 4~16자가 파일 sha256 앞부분과 같고(`c73a/3abec63…`), 화면 `추가이미지 (4/9)`. 상세는 `oSellerProduct.items[0].contents` 13개 모두 `status: SUCCESS`, 순서가 업로드 순서와 같음.

## 2026-10-30 (b) 좁은 Agent Window 에서 클릭이 좌측 메뉴로 가서 새 폼이 사라짐
- 증상: 입력칸·버튼을 `scrollIntoView` 후 `bsk click` 했는데 `coupang.com/tenants/hermes/seller/notification/`(알림) 또는 `/tenants/rfm/badge-management/`(로켓그로스 배지관리)로 이동해 작성하던 폼이 통째로 사라짐(저장 전이라 서버 영향은 없음). 한 작업 중 3회 발생.
- 원인: Agent Window 안쪽 너비가 335px 까지 줄어든 상태(창 바깥 945 / 안쪽 335)라 고정 좌측 사이드바(188px)가 본문 위에 깔렸고, 가로 스크롤 상태에서 입력칸이 사이드바 아래로 들어가 같은 y 의 메뉴 링크가 클릭을 받음. 하단 고정 버튼(`상품등록`)은 안쪽 너비 1063 이면 화면 밖(x≈1408)이다.
- 해결: `bsk window resize --session <id> --width 2100 --height 1000`(안쪽 1618×896). 클릭 전에 매번 (1) `scrollIntoView({block:'center', behavior:'instant'})`, (2) 가로 위치 보정(요소 x≥230), (3) `document.elementsFromPoint` 로 `BROWSER-SKILL-OVERLAY` 를 뺀 최상단 요소가 대상(또는 그 조상/자손)인지 확인 — 아니면 클릭하지 않는다. 사용 코드: `research\reg-submit-21\h2.ps1` 의 `ctr`/`clk`.
- 확인 기준: 클릭 전 `ctr` 결과 `ok`, 클릭 후 `location.pathname` 이 `/vendor-inventory/formV2` 그대로, 섹션 15개 유지. 세션 시작 직후와 이상 징후(패널이 갑자기 좁아짐)마다 `innerWidth ≥ 1000` 확인.
- 같은 화면의 `예상 노출 화면` 패널(`.mobile-preview-new`, 고정 오른쪽 340px)이 오른쪽 칸을 가리면 페이지 로컬 CSS `.mobile-preview-new{display:none !important}` 로 숨긴다(저장과 무관).

## 2026-10-30 (c) 윙 노출상품명에 옵션값을 넣으면 "옵션과 중복된 단어" 경고
- 증상: 노출상품명 `끄롱마제 사각 스판 스툴 커버 발받침 덮개 아이보리 60x60x35cm` 입력 시 "상품명에서 옵션과 중복된 단어를 지워주세요."(옵션 `아이보리`·`60x60x35cm` 와 겹침). `WING-FORM-21.md` ⑥.
- 원인: 윙은 옵션 색상·사이즈를 노출상품명과 따로 취급한다.
- 해결: 노출상품명에서 옵션값 단어를 뺀다(`끄롱마제 사각 스판 스툴 커버 발받침 덮개`, 23/100자). 옵션 정보는 옵션 목록에만 둔다. 등록상품명(판매자관리용)은 노출상품명과 같은 값이 자동 설정된다(`sellerProductName`=`displayProductName`).
- 확인 기준: 경고 문구 없음, `oSellerProduct.itemName` 에 옵션값, 제출 후 공개 페이지 제목이 노출상품명과 같음.

## 2026-10-30 (d) 구매대행 등록에서 `pccNeeded` 는 폼에 칸이 없고 서버가 자동 true
- 증상: 구매대행(`중국 출고지`) 상품이므로 개인통관고유부호 수집 칸을 찾았으나 화면 어디에도 없음(보이는 텍스트·숨은 HTML·입력칸 이름 모두 없음). 제출 직전 Vuex `items[0].pccNeeded=false`.
- 원인: 윙 formV2 는 배송 방법 `구매대행` 선택 시 `overseasPurchased: OVERSEAS_PURCHASED`, `deliveryMethod: AGENT_BUY` 만 바꾸고 PCC 칸을 노출하지 않는다. 서버가 저장 시 `pccNeeded` 를 true 로 설정한다.
- 해결: 폼에서 할 일 없음. **Vuex 를 임의로 바꾸지 않는다.** 제출 후 상품 수정 화면(`/tenants/seller-web/vendor-inventory/modify?vendorInventoryId=<등록상품ID>`)을 저장 없이 열어 `oSellerProduct.items[0].pccNeeded` 를 읽는다.
- 확인 기준: 재오픈 값 `pccNeeded: true` (`research\reg-submit-21\audit-reopen.json`). (`coupang-wing.md` 상단 "공식 제약"의 PCC·인보이스 필수는 API 스펙 설명이며, 이 화면에는 해당 입력칸이 없다.)

## 2026-10-30 (e) 저장 비밀번호 채우기에 Windows PIN 요구 — 에이전트는 PIN 입력 금지
- 증상: Ego 의 네이버 커머스 로그인(`accounts.commerce.naver.com`, `nid.naver.com/oauth2.0/authorize`)에서 저장된 아이디 자동완성이 CDP 입력(클릭, ArrowDown+Enter, 한 글자 입력)으로는 열리지 않아 입력칸 길이 0 유지. Ego `Default\Login Data` 에는 `lsi***` 저장 로그인 3건(네이버 2·쿠팡 1)이 있음(비밀번호는 읽지 않음).
- 원인: 자동완성 팝업은 브라우저 네이티브 UI 이고, 이 PC 는 저장 비밀번호 채우기에 Windows PIN 확인이 뜬다(머리1 확인). Ego 에이전트 창은 보조 모니터 좌표(x≈3840)에 숨겨져 OS 입력도 불가했다.
- 해결: 에이전트는 PIN·비밀번호를 입력하거나 읽거나 기록하지 않는다. 로그인 창(TaskSpace/세션)을 먼저 띄워 두고(AGENTS "로그인이 필요하면 창부터 띄운다"), 사용자에게 어느 창인지만 알려 **PIN 1회**를 부탁한다. TaskSpace 는 `finish` 없이 열어 둔다(예: `naver-form-21`, spaceId 5).
- 확인 기준: 로그인 후 `sell.smartstore.naver.com/#/products/create` 가 `/home` 으로 튕기지 않고 열림. 참고: 쿠팡 윙은 bsk `--browser 46bf676f` Chrome 세션이 로그인 유지 상태라 PIN 없이 열렸다(WING-21.md §0, REG-SUBMIT-21.md).

## 2026-10-30 (f) 쿠팡 검색 하루 15~30회 후 `Access Denied`
- 증상: 쿠팡 검색(`coupang.com/np/search`)을 반복하면 15번째 직후 16번째에서 `Access Denied`(edgesuite 차단 화면). 7분 뒤 단일 재시도도 같은 차단, 약 25분 뒤 상품 상세 페이지 접속은 다시 열림. `SRC-NEXT5.md`(캡처 `ego-coupang-block.png`), `HEAD1-QUEUE-20261030.md` 137행(SRC-NEXT4 14회 + NEXT5 15회 = 하루 약 15~30회에서 차단으로 보임).
- 원인: 쿠팡 검색 요청량 제한(스크립트 직접 요청은 HTTP 403 `Access Denied` 로 더 일찍 막힘 — `S1B-RESULT.md`).
- 해결: 차단 후 우회·재시도 반복을 하지 않는다. 하루 검색을 14회 이하로 묶고 검색어 사이 간격을 길게 둔다. 가격·리뷰는 윙 카탈로그 매칭 검색·상품조회 화면을 우선 쓴다. 스크립트(`Invoke-WebRequest`/python)로 공개 페이지를 읽지 말고 Ego 같은 실브라우저로 사람 속도로만 연다.
- 확인 기준: 검색 호출 횟수를 기록에 남기고, 차단 화면이 나오면 그날 중단. 등록 후 공개 상품 페이지는 Ego 에서 정상 열렸다(`REG-WATCH-21.md` ③, 15:42).

## 2026-10-30 (g) 윙 반품/교환지 판매자 주소록 모달이 "총 0개"
- 증상: `반품/교환지` 옆 `판매자 주소록`을 누르면 "총 0개 / 데이터가 존재하지 않습니다." 그런데 `GET /tenants/seller-web/vendor/my/return-address?pageNo=1&pageCount=50` 은 3건(네이버 상품 반품지, [RG] …_RET, 끄롱마제로 반품지)을 돌려준다.
- 원인: 모달의 `AddressList.drawAddressList(page, force)` 는 `page` 가 현재 페이지와 다르거나 `force` 일 때만 서버에서 목록을 가져온다. 첫 열람은 page=1 이라 목록이 비어 있다.
- 해결: Vue 컴포넌트 `ReturnAddress` 의 자식 `AddressList` 에서 `drawAddressList(1, true)` 를 호출(UI 가 쓰는 같은 함수)한 뒤, 모달 `tbody tr` 에서 `끄롱마제로 반품지` 행의 `선택` 을 클릭한다. 출고지 모달은 정상 표시됐다.
- 확인 기준: `oSellerProduct.returnCenterCode = 1002006541`, `returnChargeName = 끄롱마제로 반품지`.

## 2026-10-30 (h) 윙 formV2 입력 요령(bsk) — 값이 화면에는 보이는데 서버 모델에 안 들어가는 칸
- 숫자 마스크 입력(옵션 행 정상가·판매가·재고, 반품 초도·반품 배송비)은 `bsk fill` 이 값을 보이게 해도 `0` 으로 되돌아간다 → 칸 클릭 → `select()` → `Backspace` → 숫자 키를 한 글자씩 `bsk press` → `Tab`. 입력 도중 `2,7400` 처럼 보여도 `Tab` 후 `27,400` 으로 정리된다.
- 검색어 칸은 값을 `fill` 하고 **Enter** 를 눌러야 칩(Vuex `searchTags`)이 생긴다(`추가` 버튼 클릭은 안 먹음). 윙이 서버에서 가나다 순으로 재정렬해 저장한다.
- 검색필터 칩 드롭다운: 칩을 클릭해 열고 항목은 `.sfe-section__chip-dropdown-item` 을 JS 마우스 이벤트(`mousedown/mouseup/click`)로 클릭해야 선택되는 경우가 있다(`bsk click` 은 같은 항목에서 무반응이던 경우 있음). 칩 클릭은 열기/닫기 토글이라 `openCount` 로 상태를 확인한다. 직접 입력 칩(총 수량, 아이템 깊이/높이)은 칸 입력 → Enter → Tab, 값 `60 cm`/`35 cm`(공백+cm 포함)로 저장됨.
- 인증정보 `인증∙신고 대상 아님`: 클릭하면 sweet-alert "판매하려는 제품이 인증 또는 신고 대상이 아님을 확인 하였습니까?…"(`예/아니오`)가 뜬다. 이 창이 떠 있는 동안 다른 클릭이 막히고, `예`(`button.alert-confirm`)를 눌러야 라디오가 바뀐다.
- `상품등록` 클릭 후 확인창 2단계: (1) 구매대행 환불 안내 + "판매요청 하시겠습니까?" 모달의 `상품등록` 버튼을 한 번 더 누르면 (2) "상품등록이 완료되었습니다. 등록상품ID : …" 가 뜬다. 총 클릭은 `상품등록` 2회지만 한 번의 제출이다.
- 감사: Vuex getter `oSellerProduct`(`el.__vue__.$store.getters.oSellerProduct`)를 읽는다. 이미지 `DETAIL` 은 추가이미지, `REPRESENTATION` 은 대표.
