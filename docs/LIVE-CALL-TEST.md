# Live call test

Run these steps yourself, in order. They place real calls that are billed to your Vobiz account. Use your own numbers.

You need:

- A working model key in `.env`: `GOOGLE_API_KEY`, or another provider (see the README's configuration table).
- `VOBIZ_AUTH_ID` and `VOBIZ_AUTH_TOKEN` in `.env`.
- A Vobiz phone number on your account (`FROM_NUMBER`) and a phone you can answer (`TO_NUMBER`), both in E.164, for example `+919876543210`.
- `cloudflared` (`brew install cloudflared`) or another tunnel that gives you a public https URL.

## 1. Check the setup offline

```bash
uv sync
uv run pytest                 # offline tests
uv run pytest -m smoke        # read-only, real Vobiz account, no model key needed
uv run adk run vobiz_agent "What is my Vobiz account balance?"   # proves the model key works
```

The last command should print an answer with your balance. If it prints `403` or `401`, fix the model key first.

## 2. Start a tunnel

In terminal 1:

```bash
cloudflared tunnel --url http://localhost:8080
```

Copy the `https://<random>.trycloudflare.com` URL it prints. This is `PUBLIC_URL`. A quick tunnel gets a new URL every time you start it.

## 3. Start the phone agent

In terminal 2:

```bash
export PUBLIC_URL=https://<random>.trycloudflare.com
uv run vobiz-phone-agent
```

You should see:

```
vobiz_phone answer URL: https://<random>.trycloudflare.com/voice/answer (host <random>.trycloudflare.com)
vobiz_phone phone tools: get_account_balance, list_phone_numbers, list_vobiz_skills, get_vobiz_skill
INFO:     Uvicorn running on http://127.0.0.1:8080
```

Check that the tunnel reaches it:

```bash
curl -s "$PUBLIC_URL/health"                                          # {"status":"ok"}
curl -s -o /dev/null -w '%{http_code}\n' -X POST "$PUBLIC_URL/voice/answer"   # 403: unsigned requests are rejected
```

## 4. Point a Vobiz Application at the agent (inbound)

In the [Vobiz console](https://console.vobiz.ai), open **Applications** and click **+ Create New Application**. See the [applications guide](https://www.vobiz.ai/docs/platform/voice/applications).

1. **Application Name**: `ADK phone agent`.
2. **Answer URL**: `POST` `https://<random>.trycloudflare.com/voice/answer`.
3. **Hangup URL**: `POST` `https://<random>.trycloudflare.com/voice/hangup`.
4. Save, then attach `FROM_NUMBER` with **+ Attach Number**.

If **Test URL** shows `403`, the test request was probably not signed. The live calls are signed. To check reachability only, restart the agent with `VOBIZ_WEBHOOK_SIGNATURE=off`, click **Test URL**, then restart it without that setting.

If you restart the tunnel, update both URLs in the application.

## 5. Inbound test

Call `FROM_NUMBER` from your phone. You should hear "Hi, this is the Vobiz assistant. How can I help you?". Ask "What is my Vobiz account balance?", then say "goodbye".

## 6. Outbound test

In terminal 3, with the agent and tunnel still running:

```bash
export PUBLIC_URL=https://<random>.trycloudflare.com
export VOBIZ_ENABLE_CALLS=true
export VOBIZ_ALLOWED_DESTINATIONS=TO_NUMBER
uv run vobiz-phone-call --from FROM_NUMBER --to TO_NUMBER          # dry run: prints the make_call arguments
uv run vobiz-phone-call --from FROM_NUMBER --to TO_NUMBER --yes    # places the real call
```

Answer `TO_NUMBER`. You talk to the same agent. The helper adds your tunnel host to `VOBIZ_ALLOWED_URL_HOSTS` for this call only. The phone agent itself stays read-only.

## What success looks like

The output of `vobiz-phone-call --yes` is the `make_call` result, with `"ok": true` and a `request_uuid`. That means Vobiz accepted the request, not that the call connected yet.

In terminal 2, the phone agent logs one line per step:

```
vobiz_phone call <CallUUID> answered (inbound)          # or (outbound)
vobiz_phone call <CallUUID> turn 1 heard: what is my vobiz account balance
vobiz_phone call <CallUUID> tool get_account_balance
[vobiz-mcp] info GET balance -> 200 (150ms)
vobiz_phone call <CallUUID> turn 1 reply: Your balance is ... INR.
vobiz_phone call <CallUUID> turn 2 heard: goodbye
vobiz_phone call <CallUUID> ended (NORMAL_CLEARING)
```

## If something goes wrong

| Symptom | Check |
|---|---|
| `rejected /voice/answer: bad or missing X-Vobiz-Signature-V3` on a real call | `PUBLIC_URL` must match the URL in the application exactly, and `VOBIZ_AUTH_TOKEN` must belong to the account that owns the number. |
| The call connects and then goes silent or drops after you speak | The model turn took too long, or failed. Look for `agent turn failed` in the logs. Use a faster model, or fewer tools. |
| "Sorry, something went wrong on my side" | The model call failed. Run step 1 again to check the key. |
| `Not calling: ...` from `vobiz-phone-call` | It names the missing setting. |
| `make_call` returns `not_allowed` with "host ... is not approved" | Check that `PUBLIC_URL` is your tunnel URL, with no port. |
