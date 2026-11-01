import { expect, test } from "bun:test";

import {
  createKakaoOwnerStore,
  createKakaoSkillHandler,
  type KakaoOpenBuilderMessage,
  type KakaoOwnerStore,
  sendKakaoCallback,
} from "../src/messenger/kakao-openbuilder.ts";
import { type HttpRequest, type HttpResponse, MessengerError } from "../src/messenger/http.ts";
import { withState } from "./fakes.ts";

const secret = "dori-openbuilder-skill-secret-012345";
const callbackUrl = "https://callback.kakao.com/v1/one-time/opaque";
const skillRequest = (
  utterance: string,
  userId: string,
  header = secret,
  withCallback = true,
): Request => new Request("https://localhost/skill", {
  method: "POST",
  headers: { "Content-Type": "application/json", "x-dori-skill-key": header },
  body: JSON.stringify({
    userRequest: {
      ...(withCallback ? { callbackUrl } : {}),
      utterance,
      user: { id: userId },
    },
  }),
});

const ownerStore = (initial?: string): { readonly store: KakaoOwnerStore; readonly current: () => string | undefined } => {
  let userId = initial;
  return {
    store: {
      get: async () => userId,
      set: async (value) => { userId = value; },
    },
    current: () => userId,
  };
};

test("Kakao owner store is empty for a fresh state directory", async () => {
  const state = withState();
  try {
    expect(await createKakaoOwnerStore(state.dir).get()).toBeUndefined();
  } finally {
    state.done();
  }
});

test("Kakao owner pairing persists when a new store instance starts", async () => {
  const state = withState();
  try {
    await createKakaoOwnerStore(state.dir).set("owner-id");
    expect(await createKakaoOwnerStore(state.dir).get()).toBe("owner-id");
  } finally {
    state.done();
  }
});

test("Kakao owner pairing accepts the exact one-time command without revealing its code", async () => {
  const owner = ownerStore();
  const messages: KakaoOpenBuilderMessage[] = [];
  const handler = createKakaoSkillHandler({
    secret,
    pairingCode: "pair-123",
    ownerStore: owner.store,
    onMessage: (message) => messages.push(message),
  });

  const wrong = await handler(skillRequest("/pair wrong", "intruder", secret, false));
  const wrongBody: unknown = await wrong.json();
  expect(JSON.stringify(wrongBody)).not.toContain("pair-123");
  expect(owner.current()).toBeUndefined();

  const paired = await handler(skillRequest("/pair pair-123", "owner", secret, false));
  const pairedBody: unknown = await paired.json();
  expect(pairedBody).toMatchObject({ version: "2.0", template: { outputs: [{ simpleText: { text: expect.any(String) } }] } });
  expect(owner.current()).toBe("owner");

  const denied = await handler(skillRequest("hello", "intruder"));
  expect(denied.status).toBe(200);
  expect(messages).toHaveLength(0);
});

test("an authenticated owner message emits the callback payload and requests an async answer", async () => {
  const owner = ownerStore("owner");
  const messages: KakaoOpenBuilderMessage[] = [];
  const handler = createKakaoSkillHandler({
    secret,
    pairingCode: "unused-code",
    ownerStore: owner.store,
    onMessage: (message) => messages.push(message),
  });

  const response = await handler(skillRequest("상태 알려줘", "owner"));
  const body: unknown = await response.json();
  expect(response.status).toBe(200);
  expect(body).toMatchObject({ version: "2.0", useCallback: true });
  expect(messages).toEqual([{ userId: "owner", text: "상태 알려줘", callbackUrl }]);
});

test("an invalid skill secret is rejected before parsing or dispatching the message", async () => {
  const messages: KakaoOpenBuilderMessage[] = [];
  const handler = createKakaoSkillHandler({
    secret,
    pairingCode: "unused-code",
    ownerStore: ownerStore("owner").store,
    onMessage: (message) => messages.push(message),
  });

  const response = await handler(skillRequest("hello", "owner", "wrong"));
  expect(response.status).toBe(401);
  expect(messages).toHaveLength(0);
});

test("a Kakao callback posts one simple-text response and checks the callback result", async () => {
  const requests: HttpRequest[] = [];
  const http = async (request: HttpRequest): Promise<HttpResponse> => {
    requests.push(request);
    return { status: 200, headers: {}, body: JSON.stringify({ status: "SUCCESS", taskId: "task-1" }) };
  };

  await sendKakaoCallback(http, callbackUrl, "완료했어요.");

  expect(requests).toHaveLength(1);
  expect(requests[0]).toMatchObject({ method: "POST", url: callbackUrl });
  expect(JSON.parse(String(requests[0]?.body))).toEqual({
    version: "2.0",
    template: { outputs: [{ simpleText: { text: "완료했어요." } }] },
  });
});

test("a Kakao callback failure is not retried because its URL is one-time", async () => {
  const requests: HttpRequest[] = [];
  const http = async (request: HttpRequest): Promise<HttpResponse> => {
    requests.push(request);
    return { status: 503, headers: {}, body: "temporary failure" };
  };

  await expect(sendKakaoCallback(http, callbackUrl, "완료했어요.")).rejects.toBeInstanceOf(MessengerError);
  expect(requests).toHaveLength(1);
});

test("a Kakao callback rejects a non-HTTPS URL before making a request", async () => {
  const requests: HttpRequest[] = [];
  const http = async (request: HttpRequest): Promise<HttpResponse> => {
    requests.push(request);
    return { status: 200, headers: {}, body: JSON.stringify({ status: "SUCCESS" }) };
  };

  await expect(sendKakaoCallback(http, "http://callback.example.com/one-time", "완료했어요.")).rejects.toBeInstanceOf(MessengerError);
  expect(requests).toHaveLength(0);
});


test("a valid /pair command updates the owner even if another owner is already registered", async () => {
  const owner = ownerStore("old-owner");
  const messages: KakaoOpenBuilderMessage[] = [];
  const handler = createKakaoSkillHandler({
    secret,
    pairingCode: "new-pair-code-123456789",
    ownerStore: owner.store,
    onMessage: (message) => messages.push(message),
  });

  const res = await handler(skillRequest("/pair new-pair-code-123456789", "real-new-owner", secret, false));
  const body: unknown = await res.json();
  expect(res.status).toBe(200);
  expect(body).toMatchObject({ version: "2.0", template: { outputs: [{ simpleText: { text: expect.stringContaining("완료") } }] } });
  expect(owner.current()).toBe("real-new-owner");
});
