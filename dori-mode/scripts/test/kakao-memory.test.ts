import { expect, test } from "bun:test";
import { ConversationMemory } from "../src/messenger/kakao-memory.ts";
import { withState } from "./fakes.ts";

test("ConversationMemory stores turns and preserves order", async () => {
  const state = withState();
  try {
    const mem = new ConversationMemory(state.dir);
    await mem.addTurn("user1", "안녕", "반가워");
    await mem.addTurn("user1", "내 이름은 철수야", "기억할게 철수야");

    const history = mem.getHistory("user1");
    expect(history).toHaveLength(4);
    expect(history[0]?.content).toBe("안녕");
    expect(history[1]?.content).toBe("반가워");
    expect(history[2]?.content).toBe("내 이름은 철수야");
    expect(history[3]?.content).toBe("기억할게 철수야");

    const formatted = mem.formatForPrompt("user1");
    expect(formatted).toHaveLength(4);
    expect(formatted[0]?.role).toBe("user");
    expect(formatted[1]?.role).toBe("model");
  } finally {
    state.done();
  }
});

test("ConversationMemory persists across instances and respects clear", async () => {
  const state = withState();
  try {
    const mem1 = new ConversationMemory(state.dir);
    await mem1.addTurn("user2", "첫 질문", "첫 대답");

    const mem2 = new ConversationMemory(state.dir);
    await mem2.load();
    expect(mem2.getHistory("user2")).toHaveLength(2);

    await mem2.clear("user2");
    expect(mem2.getHistory("user2")).toHaveLength(0);

    const mem3 = new ConversationMemory(state.dir);
    await mem3.load();
    expect(mem3.getHistory("user2")).toHaveLength(0);
  } finally {
    state.done();
  }
});
