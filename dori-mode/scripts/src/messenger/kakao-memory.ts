import { mkdir, rename } from "node:fs/promises";
import { dirname, join } from "node:path";

export type MessageTurn = {
  readonly role: "user" | "assistant";
  readonly content: string;
  readonly timestamp: number;
};

export type UserHistory = {
  readonly turns: MessageTurn[];
  readonly lastActive: number;
};

const MAX_TURNS = 10;
const IDLE_TTL_MS = 30 * 60 * 1_000; // 30 minutes
const MAX_CHARACTERS = 6_000;

export class ConversationMemory {
  private readonly histories = new Map<string, UserHistory>();
  private readonly filePath: string;

  constructor(stateDir: string) {
    this.filePath = join(stateDir, "kakao-memory.json");
  }

  async load(): Promise<void> {
    const file = Bun.file(this.filePath);
    if (!(await file.exists())) return;
    try {
      const data = (await file.json()) as Record<string, UserHistory>;
      const now = Date.now();
      for (const [userId, history] of Object.entries(data)) {
        if (now - history.lastActive < IDLE_TTL_MS) {
          this.histories.set(userId, history);
        }
      }
    } catch {
      // Ignore corrupt file and start fresh
    }
  }

  async save(): Promise<void> {
    const obj: Record<string, UserHistory> = {};
    for (const [userId, history] of this.histories.entries()) {
      obj[userId] = history;
    }
    const temp = `${this.filePath}.${process.pid}.tmp`;
    await mkdir(dirname(this.filePath), { recursive: true });
    await Bun.write(temp, JSON.stringify(obj, null, 2));
    await rename(temp, this.filePath);
  }

  getHistory(userId: string): MessageTurn[] {
    const h = this.histories.get(userId);
    if (!h) return [];
    if (Date.now() - h.lastActive > IDLE_TTL_MS) {
      this.histories.delete(userId);
      return [];
    }
    return h.turns;
  }

  async addTurn(userId: string, userText: string, assistantReply: string): Promise<void> {
    const now = Date.now();
    let h = this.histories.get(userId);
    if (!h || now - h.lastActive > IDLE_TTL_MS) {
      h = { turns: [], lastActive: now };
    }

    const turns = [...h.turns];
    turns.push({ role: "user", content: userText, timestamp: now });
    turns.push({ role: "assistant", content: assistantReply, timestamp: now });

    // Keep sliding window
    while (turns.length > MAX_TURNS * 2) {
      turns.shift();
    }

    this.histories.set(userId, { turns, lastActive: now });
    await this.save();
  }

  async clear(userId: string): Promise<void> {
    this.histories.delete(userId);
    await this.save();
  }

  formatForPrompt(userId: string): Array<{ role: "user" | "model"; parts: [{ text: string }] }> {
    const turns = this.getHistory(userId);
    let totalLength = 0;
    const formatted: Array<{ role: "user" | "model"; parts: [{ text: string }] }> = [];

    // Traverse from oldest to newest within budget
    for (const turn of turns) {
      totalLength += turn.content.length;
      if (totalLength > MAX_CHARACTERS) break;
      formatted.push({
        role: turn.role === "assistant" ? "model" : "user",
        parts: [{ text: turn.content }],
      });
    }
    return formatted;
  }
}
