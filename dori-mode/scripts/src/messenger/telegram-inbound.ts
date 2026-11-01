import { randomBytes } from "node:crypto";
import { mkdir, rename } from "node:fs/promises";
import { dirname, join } from "node:path";
import { TelegramBotClient, TelegramBotCredentialManager, TelegramBotListener } from "agent-messenger/telegrambot";

import { MessengerError } from "./http.ts";

export type TelegramInboundMessage = {
  readonly chatId: string;
  readonly messageId: number;
  readonly userId: string;
  readonly text: string;
  readonly threadId?: number;
  readonly replyToMessageId?: number;
};

export const telegramBotToken = async (): Promise<string> => {
  const token = process.env.DORI_TELEGRAM_TOKEN ?? (await new TelegramBotCredentialManager().getCredentials())?.token;
  if (!token) throw new MessengerError("Telegram bot credentials are missing; configure them with agent-telegrambot auth set or DORI_TELEGRAM_TOKEN", 401, "missing_token");
  return token;
};

export const isTelegramPairCommand = (text: string, code: string, botUsername?: string): boolean =>
  text === `/pair ${code}` || Boolean(botUsername && text === `/pair@${botUsername} ${code}`);

export const acceptTelegramMessage = (
  message: { readonly chat: { readonly id: number | string; readonly type: string }; readonly from?: { readonly id: number | string; readonly is_bot?: boolean }; readonly text?: string },
  ownerChatId: string,
): boolean =>
  message.chat.type === "private" &&
  String(message.chat.id) === ownerChatId &&
  Boolean(message.from && !message.from.is_bot) &&
  Boolean(message.text?.trim());

const ownerFile = (stateDir: string): string => join(stateDir, "telegram-owner.json");

const readOwnerChatId = async (stateDir: string): Promise<string | undefined> => {
  const file = Bun.file(ownerFile(stateDir));
  if (!(await file.exists())) return undefined;
  const value = await file.json() as { chatId?: string };
  return value.chatId;
};

const writeOwnerChatId = async (stateDir: string, chatId: string): Promise<void> => {
  const path = ownerFile(stateDir);
  const temp = `${path}.${process.pid}.tmp`;
  await mkdir(dirname(path), { recursive: true });
  await Bun.write(temp, JSON.stringify({ chatId }));
  await rename(temp, path);
};

export const listenTelegram = async (
  stateDir: string,
  onMessage: (message: TelegramInboundMessage) => void,
): Promise<void> => {
  const client = await new TelegramBotClient().login({ token: await telegramBotToken() });
  const bot = await client.getMe();
  let ownerChatId = process.env.DORI_TELEGRAM_OWNER_ID?.trim() || await readOwnerChatId(stateDir);
  let pairingCode = ownerChatId ? undefined : randomBytes(16).toString("base64url");
  const botName = bot.username ? `@${bot.username}` : bot.first_name;
  if (pairingCode) console.log(`TELEGRAM_PAIRING_REQUIRED bot=${botName} command=/pair ${pairingCode}`);

  const listener = new TelegramBotListener(client, { allowedUpdates: ["message"] });
  listener.on("connected", () => console.log(`INBOUND_READY telegram bot=${botName}`));
  listener.on("message", async (message) => {
    const text = message.text?.trim() ?? "";
    if (message.chat.type !== "private" || !message.from || message.from.is_bot || !text) return;
    if (!ownerChatId) {
      if (!pairingCode || !isTelegramPairCommand(text, pairingCode, bot.username)) return;
      ownerChatId = String(message.chat.id);
      pairingCode = undefined;
      await writeOwnerChatId(stateDir, ownerChatId);
      console.log(`TELEGRAM_OWNER_PAIRED ${ownerChatId}`);
      await client.sendMessage(message.chat.id, "Dori is connected. Send your request here.");
      return;
    }
    if (!acceptTelegramMessage(message, ownerChatId)) return;
    onMessage({
      chatId: String(message.chat.id),
      messageId: message.message_id,
      userId: String(message.from.id),
      text,
      ...(message.message_thread_id ? { threadId: message.message_thread_id } : {}),
      ...(message.reply_to_message?.message_id ? { replyToMessageId: message.reply_to_message.message_id } : {}),
    });
  });
  listener.on("error", (error) => console.error(`TELEGRAM_LISTENER_ERROR ${error.message}`));
  await listener.start();
};
