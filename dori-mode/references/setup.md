# Setup

Run these once, in order. Stop and ask the owner wherever a step needs their choice or their hand.

## 1. herdr

herdr is the terminal multiplexer the Dori runs in. Every lane is a herdr tab, and herdr lets you read a pane, type into it and see which process runs there.

```sh
curl -fsSL https://herdr.dev/install.sh | sh
herdr integration install pi        # or the integration for the agent you run in
herdr --skill                       # load its skill unless it is already in your context
```

## 2. Messenger

Install agent-messenger (github.com/agent-messenger/agent-messenger) and read which platforms it supports. Ask the owner which one to use and wait for the answer.

agent-messenger wraps part of each platform. Read the platform's current bot API changelog and call the API directly for the rest:

- Telegram: stream a reply as it grows and show "Thinking…" with message drafts, send rich messages for tables and headings, and use topics in the private chat (turn on threaded mode in BotFather's mini app; there is no API for that switch).
- Discord: edit your own messages to grow them, and use threads.

### If the owner picks Telegram

1. In Telegram, use **@BotFather** to create a bot and keep the token private.
2. Store it locally with `agent-telegrambot auth set <token>`. The token is kept in Agent Messenger's local credential file; do not put it in `config.json` or a repository.
3. Start `dori inbound telegram`. On first run, it prints a one-time pairing command; send that command to the new bot in a private chat. Dori saves the resulting chat ID under `~/.dori/state` and accepts requests only from that private chat.
4. Reply to a source message with `dori send telegram --to <chat-id> --reply <message-id> --text <reply>`.

### If the owner picks KakaoTalk OpenBuilder

This route creates an official KakaoTalk Channel chatbot. It does not sign in to or automate the owner's personal Kakao account.

1. Create or choose a KakaoTalk Channel in [KakaoTalk Channel Admin Center](https://center-pf.kakao.com/), then create an OpenBuilder chatbot and connect the channel.
2. Run `dori inbound kakao`. It prints a one-time `KAKAO_OPENBUILDER_SECRET`, the required header name `x-dori-skill-key`, the local endpoint, and an owner pairing command. The secret is saved under `~/.dori/state`, not in the repository.
3. Expose the local endpoint over HTTPS. For a temporary test tunnel, run `cloudflared tunnel --url http://127.0.0.1:8787` and keep it running. Register the printed tunnel URL plus `/skill` as the OpenBuilder skill endpoint, and set the skill header `x-dori-skill-key` to the printed secret.
4. Connect the skill to the block that should receive owner messages, enable Callback on that block, set its waiting message, and deploy the bot. OpenBuilder's bot-test emulator does not validate the callback path; test through the deployed channel chat.
5. In the owner's KakaoTalk chat with the channel, send the exact `/pair <code>` printed by `dori inbound kakao`. Only that Kakao user ID is accepted afterward.
6. Run `dori send kakao --to <callbackUrl> --text <reply>` using the URL from the matching `INBOUND kakao` event. Callback URLs are single-use and short-lived, so send promptly; use Telegram for work that may outlast the callback window.

### If the owner picks Slack: user token or bot token

Ask which mode, give the trade-off as a short list, and wait for the choice:

- **User token**: the Dori acts as a real member of the workspace.
  - It needs a paid seat, which the owner pays for.
  - It reads everything that member can see.
  - It can keep a green online dot (`dori presence slack`).
- **Bot token**: the Dori is a Slack app.
  - There's no seat cost.
  - It only sees channels it is invited to, within the scopes the app was granted.
  - It shows as an app, not a person.

Record the choice. With a user token, set `DORI_SLACK_TOKEN` and `DORI_SLACK_COOKIE` (the `d` cookie from that member's browser session). With a bot token, set `DORI_SLACK_TOKEN` to the `xoxb-` token.

## 3. Bot

Finish every login in the browser. Create the bot with agent-messenger and finish its setup. Then give it its avatar: the default is `assets/dori-avatar.png` in this skill, and the owner can swap in any image.

- **Telegram**: @BotFather → `/setuserpic` → pick the bot → send the image.
- **Discord**: Developer Portal → your application → **General Information** → App Icon, and **Bot** → Icon.
- **Slack**:
  - bot token: the app's **Basic Information** → Display Information → App icon;
  - user token: the member's profile photo (`users.setPhoto`, or the profile page).

Greet the owner through the bot before doing anything else.

## 4. Scripts

```sh
cd skills/dori-mode/scripts && bun install && bun link    # puts `dori` on PATH
mkdir -p ~/.dori && cp ../references/config.example.json ~/.dori/config.json
```

Then edit `~/.dori/config.json`: at least `leadPane` (your own herdr pane, from `herdr pane current`), `laneWorkspace`, `defaultCwd`, and the two hooks if you want lane threads updated automatically. `references/scripts.md` explains every field.

## 5. Monitors

Arm these as persistent monitors in your own session:

| Monitor | Command | Filter |
|---|---|---|
| inbound messages | your messenger's watch command | new owner messages |
| done flow | `dori watch` | `^LANE_` |
| dead panes | `dori dead-panes --loop 3` | `^DEAD_PANE` |
| host guard | `dori guard --loop 1` | `^HOST_GUARD` |
| freshness | `dori freshness --loop 5` | `^(NUDGED\|POSTED\|NO-REPORT)` |
| Telegram inbound (Telegram only) | `dori inbound telegram` | `^(TELEGRAM_PAIRING_REQUIRED\|TELEGRAM_OWNER_PAIRED\|INBOUND)` |
| Kakao OpenBuilder inbound | `dori inbound kakao` | `^(KAKAO_OPENBUILDER_|KAKAO_PAIRING_REQUIRED\|INBOUND_READY\|INBOUND kakao)` |
| Kakao HTTPS tunnel | `cloudflared tunnel --url http://127.0.0.1:8787` | `https://.*trycloudflare.com` |
| Slack inbound (Slack only) | `dori inbound slack --loop 1` | `^INBOUND` |
| presence (optional) | `dori presence slack` or `dori presence discord` | `^PRESENCE_READY` |

## 6. First look around

Once the bot is live, explore the machine: running coding-agent sessions, the tools in use, recent logs. Write what you find into memory, and adopt any running lanes with `dori adopt`.
