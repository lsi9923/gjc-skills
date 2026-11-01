---
name: computer-use-ko
description: "한국어 Computer Use alias. Use this skill when the user says 컴퓨터유즈, 컴퓨터 유즈, Computer Use, 화면 보고 클릭, 데스크톱 조작, 윈도우 앱 조작, 모니터 봐, 새 크롬창 조작, Chrome 창 클릭, 슬랙 화면 눌러, 버튼 눌러, GUI 조작, 마우스로 해, 키보드로 입력해 같은 한국어 요청. Routes Korean desktop automation requests to the Computer Use plugin workflow."
---

# Computer Use Korean Alias

한국어로 Windows 데스크톱이나 앱 화면 조작을 요청하면 이 스킬을 사용한다.

## Trigger Phrases

- `컴퓨터유즈 써`
- `컴퓨터 유즈로 해`
- `화면 보고 클릭해`
- `데스크톱 앱 조작해`
- `모니터 봐`
- `크롬창 눌러`
- `슬랙 화면에서 버튼 눌러`
- `마우스로 해`
- `키보드로 입력해`

## Workflow

1. Use the Computer Use plugin skill: `computer-use:computer-use`.
2. Open and follow its `SKILL.md` before Windows desktop automation.
3. First run the lightweight Computer Use connection check from that skill.
4. If Computer Use returns a native pipe/helper error, report the exact blocker and do not claim desktop automation succeeded.
5. Prefer Browser for ordinary web page automation; use Computer Use for actual Windows desktop app or visible external Chrome window manipulation.
6. For risky actions such as changing account/security settings, submitting forms, sending messages, installing software/extensions, deleting data, or entering sensitive data, follow the Computer Use confirmation policy.

