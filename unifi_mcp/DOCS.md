# UniFi MCP Relay

Runs the community [UniFi Network MCP server](https://github.com/sirkirby/unifi-mcp) (v0.53.2) inside Home Assistant.
Two ways for Claude to reach it, chosen with `access_mode`:

- **tunnel** (default): the Cloudflared app forwards `https://unifi-mcp.<your domain>` to this app over Home Assistant's
  internal network. The server itself demands a bearer token (32+ characters). No host port is published.
- **relay**: the server stays on loopback and a relay dials out to your own Cloudflare Worker (`unifi-mcp-worker`).

```
tunnel: Claude ──HTTPS + Bearer──▶ Cloudflare ◀── Cloudflared app ──▶ this app ──▶ UCG Fiber
```

## 1. UniFi account (on the UCG Fiber)
1. UniFi OS → **Admins & Users** → **Create New Admin**.
2. Tick **Restrict to local access only**. Username e.g. `claude-mcp`, strong password, no 2FA.
3. Role: **Network → Site Admin** (or Full Management). For a look-only setup use **View Only** and set `read_only: true`.
4. Optional: Network → Settings → Control Plane → Integrations → **Create API Key** (used for a few extra features).

## 2. Token
Generate a random token of at least 32 characters (a password manager's generator, 64 letters and digits, is ideal).
You'll paste it in two places: this app and the Claude connector.

## 3. This app (tunnel mode)
| Option | Value |
|---|---|
| `access_mode` | `tunnel` |
| `public_hostname` | e.g. `unifi-mcp.yourdomain.com` |
| `http_auth_token` | the token from step 2 |
| `unifi_host` | UCG Fiber LAN IP, e.g. `192.168.1.1` |
| `unifi_username` / `unifi_password` | the local admin from step 1 |
| `unifi_api_key` | optional, from step 1.4 |
| `controller_type` | leave `proxy` (UniFi OS consoles) |
| `verify_ssl` / `ssl_fingerprint` | UCG uses a self-signed cert; leave `verify_ssl` off, optionally pin its SHA-256 fingerprint |
| `read_only` | `true` blocks every change; `false` allows changes after a preview |
| `require_preview_token` | keep `true`: a change only applies after Claude has shown you a preview of exactly that change |

Start it. The log should end with `Tunnel mode: point the Cloudflared app at http://80b1b93f-unifi-mcp:3000 …`.

## 4. Cloudflared app
Add the repository `https://github.com/brenner-tobias/ha-addons`, install **Cloudflared**, and in its configuration:
```yaml
external_hostname: ""          # leave empty unless you also want HA itself on your domain (you use Nabu Casa)
additional_hosts:
  - hostname: unifi-mcp.yourdomain.com
    service: http://80b1b93f-unifi-mcp:3000
```
Start it and follow the login link in its log once to authorise your Cloudflare account and pick the domain.
The app creates the tunnel and the DNS record.

## 5. Claude connector
Claude → Settings → Connectors → **Add custom connector**
- Server URL: `https://unifi-mcp.yourdomain.com/mcp`
- Name: `UniFi`
- Sign-in method: **No sign-in**
- **Add extra header** → `x-auth-token` = `<token>` (or `authorization` = `Bearer <token>` if your list offers it)

## Relay mode (alternative)
Set `access_mode: relay`, deploy the worker from a PC with Node.js 22+ (`npm install -g unifi-mcp-worker`,
`unifi-mcp-worker install`, `unifi-mcp-worker add-location`), fill `relay_url` and `relay_token`, and use
`<worker URL>/mcp` with `Bearer <agent token>` in the connector.

## Updating / rotating
- New server versions: bump `UNIFI_NETWORK_MCP_VERSION` / `UNIFI_MCP_RELAY_VERSION` in the Dockerfile and the app `version`.
- Leaked token: set a new `http_auth_token`, restart, and re-add the Claude connector with the new header.
