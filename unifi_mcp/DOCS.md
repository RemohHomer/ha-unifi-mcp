# UniFi MCP Relay

Runs the community [UniFi Network MCP server](https://github.com/sirkirby/unifi-mcp) (v0.53.2) and its relay
(v0.3.23) inside Home Assistant. The MCP server listens only on 127.0.0.1 inside the app. The relay dials out
to your own Cloudflare Worker, and Claude talks to that worker with a bearer token. No ports are opened on your network.

```
Claude ──HTTPS + Bearer──▶ your Cloudflare Worker ◀──outbound WebSocket── this app ──▶ UCG Fiber
```

## 1. UniFi account (on the UCG Fiber)
1. UniFi OS → **Admins & Users** → **Create New Admin**.
2. Tick **Restrict to local access only**. Username e.g. `claude-mcp`, strong password, no 2FA.
3. Role: **Network → Site Admin** (or Full Management). For a look-only setup use **View Only** and set `read_only: true`.
4. Optional: Network → Settings → Control Plane → Integrations → **Create API Key** (used for a few extra features).

## 2. Cloudflare Worker (one-off, from any PC with Node.js 22+)
```bash
npm install -g unifi-mcp-worker
unifi-mcp-worker install          # signs in to Cloudflare (free plan is fine) and deploys
unifi-mcp-worker add-location     # name it "Home"; prints the relay token once
```
Keep three values: the **worker URL** (`https://….workers.dev`), the **agent token**, and the **relay token**.

## 3. This app
Fill in the Configuration tab, then Start:

| Option | Value |
|---|---|
| `unifi_host` | UCG Fiber LAN IP, e.g. `192.168.1.1` |
| `unifi_username` / `unifi_password` | the local admin from step 1 |
| `unifi_api_key` | optional, from step 1.4 |
| `controller_type` | leave `proxy` (UniFi OS consoles) |
| `verify_ssl` / `ssl_fingerprint` | UCG uses a self-signed cert; leave `verify_ssl` off, optionally pin its SHA-256 fingerprint |
| `relay_url` | worker URL from step 2 |
| `relay_token` | relay token from step 2 |
| `location_name` | `Home` |
| `read_only` | `true` blocks every change; `false` allows changes after a preview |
| `require_preview_token` | keep `true`: a change only applies after Claude has shown you a preview of exactly that change |

Turn on **Watchdog** and **Start on boot**. The log should show `MCP server listening on 127.0.0.1:3000`
and the relay registering with the worker.

## 4. Claude connector
Claude → Settings → Connectors → **Add custom connector**
- Server URL: `https://<your-worker>.workers.dev/mcp`
- Name: `UniFi`
- Sign-in method: **No sign-in** (OAuth isn't used)
- **Add extra header** → `authorization` = `Bearer <agent token>` (include the word `Bearer` and a space)

## Updating / rotating
- New server versions: bump `UNIFI_NETWORK_MCP_VERSION` / `UNIFI_MCP_RELAY_VERSION` in the Dockerfile and the app `version`.
- Leaked token: `unifi-mcp-worker rotate-tokens`, then update the connector header and `relay_token`.
