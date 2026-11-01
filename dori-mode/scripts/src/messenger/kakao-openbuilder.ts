import { randomBytes, timingSafeEqual } from "node:crypto";
import { mkdir, rename } from "node:fs/promises";
import { dirname, join } from "node:path";
import { z } from "zod";

import { guardText, type Http, MessengerError } from "./http.ts";

const SecretSchema = z.string().min(32);
const OwnerFileSchema = z.object({ userId: z.string().min(1) });
const CallbackUrlSchema = z.url().refine((value) => {
  const url = new URL(value);
  return url.protocol === "https:" && url.hostname !== "localhost" && !url.username && !url.password;
});
const PayloadSchema = z.object({
  userRequest: z.object({
    callbackUrl: CallbackUrlSchema.optional(),
    utterance: z.string().trim().min(1).max(1_000),
    user: z.object({ id: z.string().min(1) }),
  }).loose(),
}).loose();
const CallbackResultSchema = z.object({
  status: z.enum(["SUCCESS", "FAIL", "ERROR"]),
  message: z.string().optional(),
});

export const KAKAO_SKILL_HEADER = "x-dori-skill-key";

export type KakaoOpenBuilderMessage = {
  readonly userId: string;
  readonly text: string;
  readonly callbackUrl: string;
};

export type KakaoOwnerStore = {
  get(): Promise<string | undefined>;
  set(userId: string): Promise<void>;
};

export const createKakaoOwnerStore = (stateDir: string): KakaoOwnerStore => {
  const path = join(stateDir, "kakao-openbuilder-owner.json");
  return {
    async get() {
      const file = Bun.file(path);
      if (!(await file.exists())) return undefined;
      const value: unknown = await file.json();
      return OwnerFileSchema.parse(value).userId;
    },
    async set(userId) {
      const temp = `${path}.${process.pid}.tmp`;
      await mkdir(dirname(path), { recursive: true });
      await Bun.write(temp, JSON.stringify({ userId }));
      await rename(temp, path);
    },
  };
};

export const ensureKakaoSkillSecret = async (
  stateDir: string,
): Promise<{ readonly secret: string; readonly created: boolean }> => {
  const configured = process.env.DORI_KAKAO_SKILL_SECRET?.trim();
  if (configured) return { secret: SecretSchema.parse(configured), created: false };

  const path = join(stateDir, "kakao-openbuilder-secret.json");
  const file = Bun.file(path);
  if (await file.exists()) {
    const value: unknown = await file.json();
    return { secret: SecretSchema.parse(value), created: false };
  }

  const secret = randomBytes(32).toString("base64url");
  const temp = `${path}.${process.pid}.tmp`;
  await mkdir(dirname(path), { recursive: true });
  await Bun.write(temp, JSON.stringify(secret));
  await rename(temp, path);
  return { secret, created: true };
};

export const newKakaoPairingCode = (): string => randomBytes(9).toString("base64url");

const json = (body: unknown, status = 200): Response =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json; charset=utf-8" } });

const textReply = (text: string): Response => json({
  version: "2.0",
  template: { outputs: [{ simpleText: { text } }] },
});

const callbackReply = (): Response => json({
  version: "2.0",
  useCallback: true,
  data: { text: "요청을 받았어요. 답을 준비하고 있어요." },
});

const sameSecret = (expected: string, actual: string | null): boolean => {
  if (!actual) return false;
  const expectedBytes = Buffer.from(expected);
  const actualBytes = Buffer.from(actual);
  return expectedBytes.length === actualBytes.length && timingSafeEqual(expectedBytes, actualBytes);
};

export const createKakaoSkillHandler = (options: {
  readonly secret: string;
  readonly pairingCode: string;
  readonly ownerStore: KakaoOwnerStore;
  readonly onMessage: (message: KakaoOpenBuilderMessage) => void;
}): ((request: Request) => Promise<Response>) => async (request) => {
  const url = new URL(request.url);
  if (request.method === "GET" && url.pathname === "/health") return json({ status: "ok" });
  if (url.pathname !== "/skill") return json({ error: "not found" }, 404);
  if (request.method !== "POST") return json({ error: "method not allowed" }, 405);
  if (!sameSecret(options.secret, request.headers.get(KAKAO_SKILL_HEADER))) return json({ error: "unauthorized" }, 401);

  let raw: unknown;
  try {
    raw = JSON.parse(await request.text());
  } catch (error) {
    if (error instanceof SyntaxError) return json({ error: "invalid JSON" }, 400);
    throw error;
  }
  const payload = PayloadSchema.safeParse(raw);
  if (!payload.success) return json({ error: "invalid Kakao skill payload" }, 400);

  const { callbackUrl, utterance, user } = payload.data.userRequest;
  // 1. If valid /pair command arrives, set/update owner immediately
  if (utterance.startsWith("/pair ")) {
    const inputCode = utterance.slice(6).trim();
    if (sameSecret(options.pairingCode, inputCode)) {
      await options.ownerStore.set(user.id);
      console.log(`KAKAO_OWNER_PAIRED ${user.id}`);
      return textReply("오모냥 연결을 완료했어요! 이제 이 채팅방에서 무엇이든 편하게 물어보세요냥🐾");
    }
  }

  const ownerId = await options.ownerStore.get();
  if (!ownerId) {
    return textReply("오너 연결을 기다리고 있어요. 오모냥 관리자에게 연결 명령을 확인해 주세요.");
  }
  if (ownerId !== user.id) {
    console.log(`REJECT kakao user=${user.id} text=${JSON.stringify(utterance.slice(0, 50))}`);
    return textReply("이 오모냥은 연결된 사용자만 사용할 수 있어요.");
  }
  if (!callbackUrl) return textReply("비동기 답변 설정이 아직 연결되지 않았어요. 오픈빌더 콜백 설정을 확인해 주세요.");

  options.onMessage({ userId: user.id, text: utterance, callbackUrl });
  return callbackReply();
};

export const sendKakaoCallback = async (http: Http, callbackUrl: string, text: string): Promise<void> => {
  const validUrl = CallbackUrlSchema.safeParse(callbackUrl);
  if (!validUrl.success) throw new MessengerError("Kakao callback URL is not valid", 400, "invalid_callback_url");
  const content = guardText(text);
  if (!content.trim() || content.length > 1_000) {
    throw new MessengerError("Kakao callback text must contain 1 to 1000 characters", 400, "invalid_message");
  }

  const response = await http({
    method: "POST",
    url: validUrl.data,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      version: "2.0",
      template: { outputs: [{ simpleText: { text: content } }] },
    }),
  });
  if (response.status < 200 || response.status >= 300) {
    throw new MessengerError(`Kakao callback failed: ${response.status} ${response.body.slice(0, 160)}`, response.status, "callback_failed");
  }

  let raw: unknown;
  try {
    raw = JSON.parse(response.body);
  } catch (error) {
    if (error instanceof SyntaxError) throw new MessengerError("Kakao callback returned invalid JSON", 502, "invalid_callback_response");
    throw error;
  }
  const result = CallbackResultSchema.safeParse(raw);
  if (!result.success) throw new MessengerError("Kakao callback returned an invalid response", 502, "invalid_callback_response");
  if (result.data.status !== "SUCCESS") {
    throw new MessengerError(`Kakao callback ${result.data.status}: ${result.data.message ?? "no details"}`, 502, "callback_rejected");
  }
};
