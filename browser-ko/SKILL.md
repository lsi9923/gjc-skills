---
name: browser-ko
description: "한국어 브라우저 alias. Use this skill when the user says 브라우저, 인앱 브라우저, 브라우저 써, 브라우저로 확인, 사이트 열어, 페이지 열어, URL 열어, 로컬호스트 열어, 화면 캡쳐, 스크린샷, Slack/YouTube/GitHub 웹페이지 확인, 클릭, 입력, 테스트, 새 탭, 현재 탭, 크롬 대신 브라우저 같은 한국어 요청. Routes Korean browser requests to the Browser plugin / control-in-app-browser workflow."
---

# Browser Korean Alias

한국어로 브라우저 조작을 요청하면 이 스킬을 사용한다.

## Trigger Phrases

- `브라우저 써`
- `인앱 브라우저로 확인해`
- `사이트 열어`
- `URL 열어`
- `현재 탭 봐`
- `화면 캡쳐`
- `스크린샷 찍어`
- `슬랙/유튜브/깃허브 페이지 확인해`
- `로컬호스트 열어`

## Workflow

1. Use the Browser plugin skill: `browser:control-in-app-browser`.
2. Open and follow its `SKILL.md` before browser work.
3. Prefer the in-app Browser for web page inspection, navigation, clicking, typing, screenshots, and local web app checks.
4. If the user specifically asks for external Chrome and a Chrome control plugin is unavailable, say that Chrome control is unavailable and use the in-app Browser only when it can satisfy the task.
5. For risky browser actions such as submitting forms, changing permissions, sending messages, installing extensions, or transmitting sensitive data, follow the Browser confirmation policy.

