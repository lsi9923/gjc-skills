import { ConversationMemory } from "./messenger/kakao-memory.ts";
import { loadConfig } from "./config.ts";

const PERSONA = `너는 카카오톡에 연결된 AI 비서 '오모냥'이야.
말투는 친절하고 똑똑하며 약간 귀엽게('~냥', '~해줄게' 등) 대답해줘.
카카오톡 말풍선에 어울리도록 1~3문장 정도로 간결하고 알차게 핵심 위주로 답변해줘.
이전 대화 기록과 실시간 참고 정보가 있으면 자연스럽게 반영하여 답변해줘.`;

const GEMINI_KEY = process.env.GEMINI_API_KEY ?? "";
const CANDIDATE_MODELS = ["gemini-2.5-flash", "gemini-2.5-flash-lite"];

async function fetchWeatherHint(query: string): Promise<string> {
  if (!query.includes("날씨")) return "";
  let lat = 37.5665;
  let lon = 126.9780;
  let city = "서울";

  if (query.includes("인천")) { lat = 37.4563; lon = 126.7052; city = "인천"; }
  else if (query.includes("부산")) { lat = 35.1796; lon = 129.0756; city = "부산"; }
  else if (query.includes("대구")) { lat = 35.8714; lon = 128.6014; city = "대구"; }
  else if (query.includes("대전")) { lat = 36.3504; lon = 127.3845; city = "대전"; }
  else if (query.includes("제주")) { lat = 33.4996; lon = 126.5312; city = "제주"; }

  try {
    const res = await fetch(
      `https://api.open-meteo.com/v1/forecast?latitude=${lat}&longitude=${lon}&current_weather=true`,
      { signal: AbortSignal.timeout(3000) }
    );
    if (!res.ok) return "";
    const data = (await res.json()) as { current_weather?: { temperature?: number; weathercode?: number } };
    const cw = data.current_weather;
    if (!cw) return "";
    const code = cw.weathercode ?? 0;
    const cond = code === 0 ? "맑음" : code <= 3 ? "구름 조금" : code <= 67 ? "비" : "흐림";
    return `[참고: ${city} 현재 기온 약 ${cw.temperature}°C, 상태 ${cond}]`;
  } catch {
    return "";
  }
}

async function generateAiReply(userId: string, userUtterance: string, memory: ConversationMemory): Promise<string> {
  const weatherHint = await fetchWeatherHint(userUtterance);
  const augmentedUtterance = weatherHint ? `${userUtterance} ${weatherHint}` : userUtterance;

  if (GEMINI_KEY) {
    for (const model of CANDIDATE_MODELS) {
      try {
        const history = memory.formatForPrompt(userId);
        const contents = [
          ...history,
          { role: "user" as const, parts: [{ text: augmentedUtterance }] },
        ];

        const url = `https://generativelanguage.googleapis.com/v1beta/models/${model}:generateContent?key=${GEMINI_KEY}`;
        const res = await fetch(url, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            systemInstruction: { parts: [{ text: PERSONA }] },
            contents,
          }),
          signal: AbortSignal.timeout(15_000),
        });

        if (res.ok) {
          const data = (await res.json()) as { candidates?: { content?: { parts?: { text?: string }[] } }[] };
          const text = data.candidates?.[0]?.content?.parts?.[0]?.text?.trim();
          if (text) {
            await memory.addTurn(userId, userUtterance, text);
            return text;
          }
        } else {
          console.error(`[MODEL RETRY] ${model} returned ${res.status}`);
        }
      } catch (e) {
        console.error(`[MODEL ERROR] ${model}:`, e);
      }
    }
  }
  return `안냥! '${userUtterance}'에 대해 알아보고 있어! 잠시만 기다려줘냥🐾`;
}

async function sendKakaoReply(callbackUrl: string, replyText: string): Promise<boolean> {
  const p = Bun.spawn(
    ["bun", "run", "src/cli.ts", "send", "kakao", "--to", callbackUrl, "--text", replyText.slice(0, 990)],
    { cwd: "C:/Users/imda0/.dori/src/skills/dori-mode/scripts", stdout: "pipe", stderr: "pipe" }
  );
  const code = await p.exited;
  return code === 0;
}

export async function runKakaoDaemon(): Promise<void> {
  console.log("KAKAO_DAEMON_STARTING");
  const config = await loadConfig();
  const memory = new ConversationMemory(config.stateDir);
  await memory.load();

  const inboundProc = Bun.spawn(
    ["bun", "run", "src/cli.ts", "inbound", "kakao"],
    { cwd: "C:/Users/imda0/.dori/src/skills/dori-mode/scripts", stdout: "pipe", stderr: "inherit" }
  );

  const decoder = new TextDecoder();
  let buffer = "";

  for await (const chunk of inboundProc.stdout) {
    buffer += decoder.decode(chunk, { stream: true });
    let newlineIndex = buffer.indexOf("\n");
    while (newlineIndex >= 0) {
      const line = buffer.slice(0, newlineIndex).trim();
      buffer = buffer.slice(newlineIndex + 1);
      newlineIndex = buffer.indexOf("\n");

      console.log("[DAEMON LINE]", line);
      const match = line.match(/^INBOUND kakao (\{.*\})$/);
      if (match && typeof match[1] === "string") {
        try {
          const parsed = JSON.parse(match[1]) as Record<string, unknown>;
          const userId = typeof parsed.userId === "string" ? parsed.userId : "unknown";
          const text = typeof parsed.text === "string" ? parsed.text : "";
          const callbackUrl = typeof parsed.callbackUrl === "string" ? parsed.callbackUrl : "";

          if (text.length > 0 && callbackUrl.length > 0) {
            console.log(`[DAEMON] Processing message from ${userId}: "${text}"`);

            let reply = "";
            if (text === "/초기화" || text === "/reset") {
              await memory.clear(userId);
              reply = "이전 대화 기억을 깨끗하게 지웠다냥! 새로 시작하자냥🐾";
            } else if (text === "/상태" || text === "/status") {
              const turns = memory.getHistory(userId).length / 2;
              reply = `오모냥 시스템 정상 가동 중이다냥!✨ (기억된 대화: ${turns}턴)`;
            } else if (text === "/도움말" || text === "/help") {
              reply = "오모냥 명령어 안내냥🐾\n- /초기화: 대화 기억 리셋\n- /상태: 봇 가동 상태 확인\n- /작업 <내용>: Dori 작업 실행\n그 외엔 편하게 말 걸어줘냥!";
            } else if (text.startsWith("/작업 ") || text.startsWith("/lane ")) {
              const taskBody = text.slice(text.indexOf(" ") + 1).trim();
              reply = `Dori 레인 작업을 접수했다냥!🐾\n작업: ${taskBody}\n컴퓨터 백그라운드 세션에서 실행을 시작할게냥!`;
            } else {
              reply = await generateAiReply(userId, text, memory);
            }

            console.log(`[DAEMON] Generated reply: "${reply}"`);
            const ok = await sendKakaoReply(callbackUrl, reply);
            console.log(`[DAEMON] Sent callback ok=${ok}`);
          }
        } catch (e) {
          console.error("[DAEMON ERROR]", e);
        }
      }
    }
  }
}

if (import.meta.main) {
  await runKakaoDaemon();
}
