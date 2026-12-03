# Vodafone SMS API

A small HTTP service that sends SMS messages through **Vodafone Egypt Web2SMS (E'len)**.

Vodafone's own API needs XML, a signed hash and your account password on every request. This service does that for you. Any system — a website, a mobile backend, a CRM, a script — sends a simple JSON request with an API key, and the service forwards it to Vodafone.

```
Your system ──JSON + API key──▶ This service ──signed XML──▶ Vodafone ──▶ Phone
```

---

## Contents

1. [Quick start](#1-quick-start)
2. [Configuration (.env)](#2-configuration-env)
3. [Running the service](#3-running-the-service)
4. [Sending SMS](#4-sending-sms)
5. [Responses and errors](#5-responses-and-errors)
6. [Code examples](#6-code-examples)
7. [Managing API keys](#7-managing-api-keys)
8. [Going to production](#8-going-to-production)
9. [Troubleshooting](#9-troubleshooting)

---

## 1. Quick start

You need **Docker** installed, and a Vodafone Web2SMS account (Account ID, password, secret key and an approved sender name).

```bash
# 1. Create your settings file
cp .env.example .env

# 2. Generate an API key and paste it into API_KEYS in .env
python3 -c "import secrets; print(secrets.token_urlsafe(32))"

# 3. Fill in the VF_* values in .env (from Vodafone), then start
docker compose up -d --build

# 4. Check it is running
curl http://localhost:8000/health
# {"status":"ok"}

# 5. Send a test SMS (replace the key and the number)
curl -X POST http://localhost:8000/sms/send \
  -H "X-API-Key: YOUR_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"to": "01012345678", "text": "Hello from the SMS API"}'
```

---

## 2. Configuration (.env)

All settings live in the `.env` file next to `docker-compose.yml`. **Never commit `.env` or share it** — it holds your Vodafone password.

| Variable | Required | Description |
|---|---|---|
| `VF_ACCOUNT_ID` | Yes | Your Web2SMS account ID (from Vodafone). |
| `VF_PASSWORD` | Yes | Your Web2SMS account password. |
| `VF_SECRET_KEY` | Yes | The secret key Vodafone gave you for signing requests. |
| `VF_SENDER` | Yes | Your approved sender name (what the recipient sees as "from"). |
| `API_KEYS` | Yes | One or more keys your systems use to call this service, comma-separated. The service refuses to start if empty. |
| `ENABLE_DOCS` | No | `true` to turn on the interactive docs at `/docs` and `/redoc`. Default `false`. |
| `VF_URL` | No | Vodafone endpoint. Default `https://e3len.vodafone.com.eg/web2sms/sms/submit/`. |
| `VF_TIMEOUT_SECONDS` | No | How long to wait for Vodafone before giving up. Default `20`. |

Example `.env`:

```env
VF_ACCOUNT_ID=123456789
VF_PASSWORD=your-vodafone-password
VF_SECRET_KEY=your-vodafone-secret-key
VF_SENDER=MyCompany

API_KEYS=key-for-website,key-for-mobile-app
ENABLE_DOCS=false
```

After changing `.env`, restart the service: `docker compose up -d`.

---

## 3. Running the service

### With Docker Compose (recommended)

```bash
docker compose up -d --build    # start (rebuild after code changes)
docker compose logs -f          # watch logs
docker compose restart          # restart after editing .env
docker compose down             # stop
```

The service listens on port **8000**. To use another port, change `"8000:8000"` in `docker-compose.yml` to e.g. `"9000:8000"`.

### With plain Docker

```bash
docker build -t vodafone-sms-api .
docker run -d --name sms-api --env-file .env -p 8000:8000 --restart unless-stopped vodafone-sms-api
```

### Without Docker (for development)

Needs Python 3.12+.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --port 8000
```

### Interactive docs

Set `ENABLE_DOCS=true` in `.env`, restart, then open http://localhost:8000/docs. You can try every endpoint from the browser there (click **Authorize** and paste your API key). Keep it off in production.

---

## 4. Sending SMS

Every `/sms/...` request must include your key in a header:

```
X-API-Key: YOUR_API_KEY
Content-Type: application/json
```

### Phone number formats

Any of these work — they are all converted to `201012345678` before sending:

| You send | Sent to Vodafone as |
|---|---|
| `01012345678` | `201012345678` |
| `201012345678` | `201012345678` |
| `+201012345678` | `201012345678` |
| `00201012345678` | `201012345678` |
| `+20 101 234 5678` | `201012345678` |

Spaces, dashes and brackets are ignored.

### Message text

- 1 to 1000 characters.
- **Arabic and English** both work.
- Special characters (`< > & " '`) are safe to send as-is.

### `POST /sms/send` — send one SMS

**Request**

```json
{
  "to": "01012345678",
  "text": "Your verification code is 4821"
}
```

**Response — sent (HTTP 200)**

```json
{
  "success": true,
  "to": "201012345678",
  "result_status": "SUCCESS",
  "sms_status": "SUBMITTED",
  "sms_id": null,
  "description": null,
  "provider_http_status": 200
}
```

**Response — Vodafone refused it (HTTP 502)**

```json
{
  "detail": {
    "success": false,
    "to": "209999999999",
    "result_status": "INVALID_REQUEST",
    "sms_status": null,
    "sms_id": null,
    "description": "9009",
    "provider_http_status": 200
  }
}
```

### `POST /sms/send-bulk` — send several SMS in one call

Up to **100** messages per request. Each message can have a different number and text.

**Request**

```json
{
  "messages": [
    { "to": "01012345678", "text": "Hello Ahmed" },
    { "to": "01198765432", "text": "Hello Sara" }
  ]
}
```

**Response (always HTTP 200 — check `success` on each item)**

```json
[
  { "success": true,  "to": "201012345678", "result_status": "SUCCESS", "sms_status": "SUBMITTED", ... },
  { "success": false, "to": "201198765432", "result_status": "INVALID_REQUEST", "description": "9009", ... }
]
```

Items come back in the same order you sent them.

### `GET /health` — is the service up?

No API key needed. Returns `{"status": "ok"}`. Use it for uptime monitors and load balancers.

---

## 5. Responses and errors

### How to tell if an SMS was sent

The simplest rule: **check `success`**.

- `"success": true` → Vodafone accepted the message for delivery.
- `"success": false` → it was not sent. Look at `result_status` and `description` for the reason.

For `/sms/send` you can also just check the HTTP status: **200 = sent**, anything else = not sent.

> **Note:** `success: true` means Vodafone *accepted* the message (`sms_status: "SUBMITTED"`). It does not confirm the phone received it — Vodafone does not report delivery back through this API. In testing, messages usually arrive within seconds, but several messages sent quickly to the same number can arrive with a delay of a minute or more.

### HTTP status codes

| Code | Meaning | What to do |
|---|---|---|
| `200` | SMS accepted by Vodafone. | Nothing. |
| `401` | API key missing or wrong. | Check the `X-API-Key` header. |
| `422` | Your request is invalid (bad phone number, empty text, wrong JSON). The response says which field. | Fix the request. Do not retry as-is. |
| `502` | Vodafone refused the message or could not be reached. | Read `detail.result_status` / `detail.description`. Retry later if Vodafone was unreachable. |

### Response fields

| Field | Meaning |
|---|---|
| `success` | `true` if the SMS was accepted, `false` otherwise. |
| `to` | The number the SMS was sent to, after normalising. |
| `result_status` | Vodafone's overall result, e.g. `SUCCESS`, `INVALID_REQUEST`. |
| `sms_status` | Vodafone's status for the message, e.g. `SUBMITTED`. |
| `sms_id` | Message ID, if Vodafone returns one (currently it does not). |
| `description` | Vodafone's error code or message when something fails, e.g. `9009`. |
| `provider_http_status` | HTTP status Vodafone answered with. Empty if Vodafone could not be reached. |

### Known Vodafone results

| `result_status` | `description` | Meaning |
|---|---|---|
| `SUCCESS` (with `sms_status: SUBMITTED`) | — | Accepted for delivery. |
| `INVALID_REQUEST` | `9009` | Seen when sending to a number that does not exist. |

For the full list of Vodafone error codes, see the E'len Web2SMS API specification document from Vodafone.

---

## 6. Code examples

Replace `http://localhost:8000` with your server address and `YOUR_API_KEY` with your key.

### curl

```bash
curl -X POST http://localhost:8000/sms/send \
  -H "X-API-Key: YOUR_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"to": "01012345678", "text": "Hello"}'
```

### PHP

```php
<?php
$ch = curl_init('http://localhost:8000/sms/send');
curl_setopt_array($ch, [
    CURLOPT_POST => true,
    CURLOPT_RETURNTRANSFER => true,
    CURLOPT_HTTPHEADER => [
        'X-API-Key: YOUR_API_KEY',
        'Content-Type: application/json',
    ],
    CURLOPT_POSTFIELDS => json_encode([
        'to' => '01012345678',
        'text' => 'Hello',
    ]),
]);
$body = json_decode(curl_exec($ch), true);
$code = curl_getinfo($ch, CURLINFO_HTTP_CODE);
curl_close($ch);

if ($code === 200 && $body['success']) {
    echo "Sent\n";
} else {
    echo "Failed: " . json_encode($body) . "\n";
}
```

### Laravel

```php
use Illuminate\Support\Facades\Http;

$response = Http::withHeaders(['X-API-Key' => config('services.sms.key')])
    ->post(config('services.sms.url') . '/sms/send', [
        'to' => '01012345678',
        'text' => 'Hello',
    ]);

if ($response->ok() && $response->json('success')) {
    // sent
}
```

### JavaScript / Node.js

```js
const res = await fetch("http://localhost:8000/sms/send", {
  method: "POST",
  headers: {
    "X-API-Key": "YOUR_API_KEY",
    "Content-Type": "application/json",
  },
  body: JSON.stringify({ to: "01012345678", text: "Hello" }),
});
const data = await res.json();

if (res.ok && data.success) {
  console.log("Sent");
} else {
  console.error("Failed", data);
}
```

> Call this from your **backend**, never from browser code — the API key would be visible to anyone.

### Python

```python
import requests

r = requests.post(
    "http://localhost:8000/sms/send",
    headers={"X-API-Key": "YOUR_API_KEY"},
    json={"to": "01012345678", "text": "Hello"},
    timeout=30,
)
data = r.json()
print("Sent" if r.ok and data["success"] else f"Failed: {data}")
```

---

## 7. Managing API keys

- Give **each system its own key** (website, mobile app, CRM…). Then you can block one system without affecting the others.
- Generate a key:
  ```bash
  python3 -c "import secrets; print(secrets.token_urlsafe(32))"
  ```
- Add it to `API_KEYS`, separated by commas:
  ```env
  API_KEYS=key-for-website,key-for-mobile-app,key-for-crm
  ```
- **To revoke a key**, delete it from `API_KEYS` and restart (`docker compose up -d`).
- If a key leaks, replace it the same way.

---

## 8. Going to production

1. **Use HTTPS.** Put the service behind a reverse proxy (Nginx, Caddy, Traefik, or your cloud load balancer) with a TLS certificate. Without HTTPS, API keys travel in plain text.
2. **Keep docs off.** Leave `ENABLE_DOCS=false`.
3. **Vodafone IP whitelist.** Vodafone may only accept requests from approved IP addresses. If sending fails from the server but worked locally, ask Vodafone to whitelist the server's public IP.
4. **Don't expose port 8000 publicly** if the proxy runs on the same machine — bind it to localhost in `docker-compose.yml`: `"127.0.0.1:8000:8000"`.
5. **Protect `.env`**: `chmod 600 .env`, and never put it in git or in the Docker image (it is already excluded by `.gitignore` and `.dockerignore`).

Minimal Caddy example (gets HTTPS certificates automatically):

```
sms.example.com {
    reverse_proxy 127.0.0.1:8000
}
```

---

## 9. Troubleshooting

| Problem | Likely cause / fix |
|---|---|
| Service won't start: `API_KEYS is empty` | Add at least one key to `API_KEYS` in `.env`. |
| Service won't start: `Field required` for a `VF_` variable | A Vodafone setting is missing from `.env`. |
| `401 Invalid or missing API key` | Header must be exactly `X-API-Key`. Check for spaces or a key you removed. |
| `422` with `invalid phone number` | Number has letters or wrong length. Use e.g. `01012345678`. |
| `502` with `provider unreachable` | Server can't reach Vodafone: check internet/firewall, or Vodafone is down. Retry later. |
| `502` with `INVALID_REQUEST` | Vodafone rejected it: check the number, sender name, and credentials. See the error code in `description`. |
| Every request fails from the server but works on your laptop | Server IP is not whitelisted at Vodafone. |
| `success: true` but SMS arrives late | Normal when many messages go to the same number quickly; Vodafone queues them. |
| `/docs` returns 404 | Docs are off. Set `ENABLE_DOCS=true` and restart. |

See what the service is doing:

```bash
docker compose logs -f
```

Every send is logged with the number and result. When Vodafone refuses a message, its full response is logged too (your password is never logged).

---

## Project structure

```
app/
  main.py        API endpoints, API key check, phone number handling
  vodafone.py    Talks to Vodafone: builds and signs the request, reads the reply
  config.py      Reads settings from .env
Dockerfile
docker-compose.yml
requirements.txt
.env.example     Template for .env
```
