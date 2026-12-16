# Vobiz Google ADK agent

A [Google Agent Development Kit](https://google.github.io/adk-docs/) (ADK) agent that answers questions about your Vobiz account with Gemini and the Vobiz MCP Server.

Ask it "What is my Vobiz account balance?" or "List my phone numbers" in `adk web`, `adk run` or your own Python code. Or call it on the phone: it answers inbound calls and can place outbound ones ([phone agent](#phone-agent-inbound-and-outbound-calls)).

## How it works

```
 you ──> adk web / adk run / Runner
            │
            ▼
      vobiz_agent (LlmAgent, Gemini)
            │  McpToolset (tool_filter = read-only set)
            ▼  stdio
      npx -y @vobiz/mcp@1.4.3   (Vobiz MCP Server, local process)
            │  HTTPS, X-Auth-ID / X-Auth-Token
            ▼
      Vobiz REST API  (api.vobiz.ai)
```

- `vobiz_agent/agent.py` defines `root_agent`, the agent ADK loads.
- ADK's `McpToolset` starts the Vobiz MCP Server with `npx` the first time the agent needs its tools.
- `tool_filter` limits the agent to 20 read-only tools by default. The server also keeps calls, messages and account changes off unless you opt in.
- `vobiz_agent/config.py` turns environment variables into the toolset settings.

## Prerequisites

- Python 3.11 or newer and [uv](https://docs.astral.sh/uv/).
- Node.js 22.9 or newer (`npx` runs the Vobiz MCP Server).
- A Gemini API key from [Google AI Studio](https://aistudio.google.com/apikey).
- Your Vobiz **Auth ID** and **Auth Token** from the overview page of the [Vobiz console](https://console.vobiz.ai).

## Quickstart

```bash
git clone https://github.com/vobiz-ai/Vobiz-Google-ADK-Agent.git
cd Vobiz-Google-ADK-Agent
uv sync
cp .env.example .env    # then fill in GOOGLE_API_KEY, VOBIZ_AUTH_ID, VOBIZ_AUTH_TOKEN
```

Chat in the browser. Open http://127.0.0.1:8000 and pick **vobiz_agent**:

```bash
uv run adk web
```

Or ask one question in the terminal:

```bash
uv run adk run vobiz_agent "What is my Vobiz account balance?"
```

Or leave out the question to chat interactively. To call the agent from your own code, see `scripts/ask.py`:

```bash
uv run python scripts/ask.py "List my phone numbers"
```

The first run downloads `@vobiz/mcp`, so it can take a few seconds longer. More ideas are in [`prompts.md`](prompts.md).

## Configuration

ADK loads `.env` from the repository root. Variables already set in your shell win over `.env` when you run `scripts/ask.py`.

| Variable | Required | Default | What it does |
|---|---|---|---|
| `GOOGLE_API_KEY` | Yes, for Gemini | none | Gemini API key. |
| `VOBIZ_AUTH_ID` | Yes | none | Your Vobiz Auth ID (`MA_...`, or `SA_...` for a sub-account). |
| `VOBIZ_AUTH_TOKEN` | Yes | none | Your Vobiz Auth Token. |
| `VOBIZ_ADK_MODEL` | No | `gemini-3.5-flash` | Model for the chat and phone agents. See [Use another model](#use-another-model). |
| `VOBIZ_ADK_TOOLS` | No | read-only set | Tools the agent may use: empty for the default set, `all`, or a comma-separated list. |
| `VOBIZ_MCP_URL` | No | none | Connect to a Vobiz MCP Server over Streamable HTTP instead of starting it with `npx`. |
| `VOBIZ_MCP_TIMEOUT` | No | `60` | Seconds to wait for the server to start and answer. |
| `VOBIZ_ENABLE_CALLS` | No | `false` | Let the server place and control calls. |
| `VOBIZ_ENABLE_MESSAGING` | No | `false` | Let the server send messages. |
| `VOBIZ_ENABLE_PROVISIONING` | No | `false` | Let the server change numbers, trunks, applications and sub-accounts. |

Every other `VOBIZ_*` variable is passed to the Vobiz MCP Server as is. The [MCP Server docs](https://www.vobiz.ai/docs/resources/vobiz-mcp) list them all.

## Use another model

Gemini works out of the box. ADK reaches other providers through LiteLLM:

```bash
uv sync --extra litellm
```

Then set the model and that provider's key in `.env`:

| Provider | `VOBIZ_ADK_MODEL` | Key variable |
|---|---|---|
| Gemini (default) | `gemini-3.5-flash` | `GOOGLE_API_KEY` |
| OpenAI | `openai/gpt-4.1-mini` | `OPENAI_API_KEY` |
| Anthropic | `anthropic/<model-name>` | `ANTHROPIC_API_KEY` |

Any `provider/model` name that LiteLLM supports works the same way.

## Choose the tools

By default the agent gets these read-only tools:

`get_account_details`, `get_account_balance`, `get_concurrency`, `list_transactions`, `list_phone_numbers`, `get_phone_number_details`, `get_number_health`, `search_available_numbers`, `list_call_records`, `get_call_details`, `list_live_calls`, `get_call_status`, `list_recordings`, `list_applications`, `get_application`, `list_sip_trunks`, `get_sip_trunk`, `list_sip_endpoints`, `list_vobiz_skills`, `get_vobiz_skill`.

To widen the set, set `VOBIZ_ADK_TOOLS`:

```bash
# Exactly these tools
VOBIZ_ADK_TOOLS=get_account_balance,list_phone_numbers,make_call,get_call_status

# Every tool the server offers (106 in @vobiz/mcp 1.4.3)
VOBIZ_ADK_TOOLS=all
```

To change the default for everyone using your copy, edit `DEFAULT_TOOLS` in `vobiz_agent/config.py`. Fewer tools also means a shorter prompt and better tool choices by the model.

## Let the agent place calls

> [!WARNING]
> Calls and messages reach real people and are billed to your Vobiz account. Start with an allowlist of your own numbers.

Two switches must both be on:

1. The tool is in the agent's set, for example `VOBIZ_ADK_TOOLS=get_account_balance,make_call,get_call_status,list_live_calls,end_call`.
2. The server allows it: `VOBIZ_ENABLE_CALLS=true` (or `VOBIZ_ENABLE_MESSAGING=true`, `VOBIZ_ENABLE_PROVISIONING=true`).

Add guardrails in `.env`. The Vobiz MCP Server enforces them, whatever the model asks for:

| Variable | Example | Effect |
|---|---|---|
| `VOBIZ_ALLOWED_DESTINATIONS` | `+919999999999` | Only these numbers (E.164, comma-separated) can be called. |
| `VOBIZ_ALLOWED_COUNTRY_CODES` | `91` | Only these country codes can be called. |
| `VOBIZ_MAX_CALLS_PER_HOUR` | `5` | Hourly call cap. |
| `VOBIZ_MAX_CALL_DURATION_SEC` | `120` | Longest allowed call. |
| `VOBIZ_DEFAULT_ANSWER_URL` | `https://your-host.example/answer` | VobizXML URL used when a call is answered. |

The agent's instruction tells it to repeat the exact number and wait for your yes before acting. The server also asks the model to confirm each call or account change explicitly.

## Phone agent: inbound and outbound calls

The same ADK agent can talk on real phone calls. `uv run vobiz-phone-agent` starts a small FastAPI webhook server. It turns each thing the caller says into one agent turn, using VobizXML.

```
caller ──phone──> Vobiz ──POST /voice/answer──> phone agent ──> <Gather inputType="speech"> greeting
                    │                                │
                    │  caller speaks; Vobiz posts    │
                    └──POST /voice/turn (Speech)───> ADK Runner (session = CallUUID)
                                                     │   └─ Vobiz MCP tools (read-only)
                    <──<Speak>answer</Speak><Gather>─┘
                    ...until "goodbye" or the turn limit: <Hangup/>
              ──POST /voice/hangup──> forget the call
```

| Route | What it does |
|---|---|
| `POST /voice/answer` | The Vobiz answer URL. Speaks the greeting inside `<Gather inputType="speech">`, with a `<Redirect>` back to itself to re-prompt when there is no input. |
| `POST /voice/turn` | The Gather action. Reads `Speech` and `CallUUID`, runs one agent turn, and speaks the reply inside the next `<Gather>`. Hangs up when the caller says goodbye or after `VOBIZ_PHONE_MAX_TURNS` turns. |
| `POST /voice/hangup` | The hangup URL. Clears the conversation for that call. |

The phone agent keeps its replies to one or two spoken sentences, with no markdown. Each call has its own memory, an ADK session keyed by `CallUUID`. Memory is in-process: one server instance, lost on restart.

### Run it

1. Start a tunnel to get a public https URL, for example `cloudflared tunnel --url http://localhost:8080`.
2. Start the agent with that URL:

   ```bash
   PUBLIC_URL=https://<your-tunnel-host> uv run vobiz-phone-agent
   ```

3. **Inbound:** in the [Vobiz console](https://console.vobiz.ai), create an application ([guide](https://www.vobiz.ai/docs/platform/voice/applications)). Set **Answer URL** to `POST <PUBLIC_URL>/voice/answer` and **Hangup URL** to `POST <PUBLIC_URL>/voice/hangup`, then attach your Vobiz number. Call that number.
4. **Outbound:** let the agent call a phone you own. The helper uses the MCP `make_call` tool with `answer_url=<PUBLIC_URL>/voice/answer`. Without `--yes` it only prints what it would do:

   ```bash
   VOBIZ_ENABLE_CALLS=true VOBIZ_ALLOWED_DESTINATIONS=TO_NUMBER \
     uv run vobiz-phone-call --from FROM_NUMBER --to TO_NUMBER --yes
   ```

[`docs/LIVE-CALL-TEST.md`](docs/LIVE-CALL-TEST.md) walks through the whole test, with the log lines to expect.

### Phone settings

| Variable | Default | What it does |
|---|---|---|
| `PUBLIC_URL` | none (required) | Public https URL of this server. Used in the XML and to verify signatures. |
| `PORT` / `HOST` | `8080` / `127.0.0.1` | Where the server listens. |
| `VOBIZ_WEBHOOK_SIGNATURE` | `require` | `require` rejects requests without a valid `X-Vobiz-Signature-V3`. Use `off` only for local curl tests. |
| `VOBIZ_PHONE_TOOLS` | `get_account_balance,list_phone_numbers,list_vobiz_skills,get_vobiz_skill` | Read-only tools the phone agent may use, or `none`. |
| `VOBIZ_PHONE_ALLOWED_CALLERS` | anyone | E.164 numbers allowed to talk to the agent. Others hear a short message, then the call ends. |
| `VOBIZ_PHONE_LANGUAGE` / `VOBIZ_PHONE_VOICE` | `en-US` / `WOMAN` | Speech recognition and text-to-speech language, and the voice. |
| `VOBIZ_PHONE_GREETING` | "Hi, this is the Vobiz assistant..." | First thing the caller hears. |
| `VOBIZ_PHONE_MAX_TURNS` | `8` | The agent hangs up after this many turns. |
| `VOBIZ_PHONE_TIMEOUT` | `15` | Gather `executionTimeout`: seconds to wait for speech (5-60). |

### Safety

> [!WARNING]
> Phone calls are real and billed, including the speech recognition on every turn. Inbound callers are anonymous.

- **The phone agent is always read-only.** Its MCP server runs with `VOBIZ_ENABLE_CALLS`, `VOBIZ_ENABLE_MESSAGING` and `VOBIZ_ENABLE_PROVISIONING` forced to `false`. Whatever a caller says can't place calls, send messages or change your account.
- **Anyone who calls your number hears the answers.** By default that includes your balance. Set `VOBIZ_PHONE_ALLOWED_CALLERS` to your own numbers, or `VOBIZ_PHONE_TOOLS=none` for an assistant with no account access.
- **Webhooks are verified.** Each request must carry a valid `X-Vobiz-Signature-V3`: an HMAC-SHA256 of `PUBLIC_URL` + path and the nonce, keyed with your Auth Token ([how it works](https://www.vobiz.ai/docs/concepts/validating-callbacks)). Nonce replay is not tracked. Add that if you deploy this beyond a demo.
- **Outbound calls are opt-in.** `vobiz-phone-call` refuses to dial unless `VOBIZ_ENABLE_CALLS=true` and the number is in `VOBIZ_ALLOWED_DESTINATIONS`. It adds your `PUBLIC_URL` host to `VOBIZ_ALLOWED_URL_HOSTS` for that call only. The server's other guardrails, such as the hourly call cap, still apply.
- **Keep turns fast.** Vobiz waits for `/voice/turn` while the model runs. A fast model and a short tool list keep the silence short.

## Run the Vobiz MCP Server over HTTP

For deployments where starting `npx` next to the agent is not convenient, such as Cloud Run, run the Vobiz MCP Server as its own service and point the agent at its URL.

Start the server in single-account Streamable HTTP mode:

```bash
export VOBIZ_AUTH_ID=MA_XXXXXXXX VOBIZ_AUTH_TOKEN=YOUR_AUTH_TOKEN
export VOBIZ_HTTP_SECRET=$(node -e "console.log(require('crypto').randomBytes(24).toString('hex'))")
npx -y @vobiz/mcp@1.4.3 http
```

Then set this in the agent's `.env`:

```bash
VOBIZ_MCP_URL=http://127.0.0.1:3000/mcp/YOUR_VOBIZ_HTTP_SECRET
```

`vobiz_agent/config.py` then uses ADK's `StreamableHTTPConnectionParams` instead of `StdioConnectionParams`. The tool filter works the same way.

Keep in mind:

- The secret is part of the URL. Anyone with the URL can use your Vobiz account, so store it as a secret.
- `VOBIZ_HTTP_SECRET` must be 32-128 characters of `A-Z`, `a-z`, `0-9`, `_` or `-`.
- The server listens on `127.0.0.1:3000`. In a container, set `HOST=0.0.0.0` and `PORT` to the port your platform expects.
- Over HTTP the server is read-only unless you also set `VOBIZ_REMOTE_ALLOW_CALLS=true`.
- The hosted connector at `https://mcp.vobiz.ai/mcp` uses an interactive OAuth sign-in. It is built for chat apps, so use your own HTTP server for an ADK agent. See the [MCP Server docs](https://www.vobiz.ai/docs/resources/vobiz-mcp).

## Tests

```bash
uv run ruff check . && uv run ruff format --check .
uv run pytest            # offline: no credentials, network or model key needed
uv run pytest -m smoke   # live, read-only: needs VOBIZ_AUTH_ID and VOBIZ_AUTH_TOKEN
```

The offline tests post fake Vobiz webhooks to the phone routes and check the XML, the signature check and the per-call memory. The smoke tests start the real Vobiz MCP Server, run one ADK turn that calls `get_account_balance` (once directly and once through `/voice/turn`), and check the result. A scripted model stands in for Gemini, so it needs no Gemini key. With `VOBIZ_MCP_URL` set, it tests the HTTP connection instead.

## Troubleshooting

| Symptom | Fix |
|---|---|
| `npx: command not found` or the server fails to start | Install Node.js 22.9 or newer and check `node --version`. |
| `Failed to create MCP session` or a timeout on the first run | `npx` is still downloading the package. Raise `VOBIZ_MCP_TIMEOUT`, or download it first with `npm cache add @vobiz/mcp@1.4.3`. |
| A tool returns `missing_credentials` | Check `VOBIZ_AUTH_ID` and `VOBIZ_AUTH_TOKEN` in `.env`. Copy them again from the [Vobiz console](https://console.vobiz.ai). |
| `401` or `unauthorized` from a Vobiz tool | The Auth ID and Auth Token don't match. Check you copied the token for the same account. |
| `403 PERMISSION_DENIED` or `API key not valid` from Gemini | Check `GOOGLE_API_KEY`, and that the Gemini API is enabled for the key's project. Or [use another model](#use-another-model). |
| `404` for the model | Your key can't use that model. Set `VOBIZ_ADK_MODEL` to one it can, for example `gemini-2.5-flash`. |
| The agent says a tool is disabled or refused | That's the safe default. See [Let the agent place calls](#let-the-agent-place-calls). |
| The agent doesn't know a tool exists | Add it to `VOBIZ_ADK_TOOLS`. |

## Links

- [Vobiz MCP Server](https://www.vobiz.ai/docs/resources/vobiz-mcp) and its [source](https://github.com/vobiz-ai/Vobiz-MCP-Server)
- [Vobiz Agent Skills](https://www.vobiz.ai/docs/resources/skills)
- [Validating Vobiz webhooks](https://www.vobiz.ai/docs/concepts/validating-callbacks)
- [Gather XML element](https://www.vobiz.ai/docs/xml/gather)
- [Vobiz API authentication](https://www.vobiz.ai/docs/api-reference/authentication)
- [Vobiz console](https://console.vobiz.ai)
- [Google ADK docs](https://google.github.io/adk-docs/)

## License

MIT. See [LICENSE](LICENSE).
