"""Start the UniFi Network MCP server on loopback and the relay that links it to the Cloudflare worker.

The MCP HTTP endpoint has no auth, so it only ever listens on 127.0.0.1 inside this container.
The relay dials out to the worker; nothing listens on the LAN.
"""
import json
import os
import signal
import socket
import subprocess
import sys
import time

OPTIONS = "/data/options.json"
MCP_PORT = 3000
# Supervisor names app containers <repo-slug>-<app-slug> on the hassio network.
INTERNAL_HOST = os.environ.get("HOSTNAME", "80b1b93f-unifi-mcp")


def log(msg):
    print(f"[unifi_mcp] {msg}", flush=True)


def load_options(path):
    with open(path) as f:
        return json.load(f)


def build_env(opts):
    env = dict(os.environ)
    mode = opts.get("access_mode") or "relay"
    required = ["unifi_host", "unifi_username", "unifi_password"]
    required += ["public_hostname", "http_auth_token"] if mode == "tunnel" else ["relay_url", "relay_token"]
    missing = [k for k in required if not str(opts.get(k) or "").strip()]
    if missing:
        log("Missing required options: " + ", ".join(missing) + ". Fill them in on the Configuration tab.")
        sys.exit(1)
    env.update({
        "UNIFI_NETWORK_HOST": opts["unifi_host"].strip(),
        "UNIFI_NETWORK_USERNAME": opts["unifi_username"],
        "UNIFI_NETWORK_PASSWORD": opts["unifi_password"],
        "UNIFI_NETWORK_SITE": opts.get("unifi_site") or "default",
        "UNIFI_NETWORK_VERIFY_SSL": "true" if opts.get("verify_ssl") else "false",
        "UNIFI_READ_ONLY": "true" if opts.get("read_only") else "false",
        "UNIFI_TOOL_PERMISSION_MODE": "confirm",
        "UNIFI_REQUIRE_PREVIEW_TOKEN": "true" if opts.get("require_preview_token", True) else "false",
        "UNIFI_MCP_HTTP_ENABLED": "true",
        # The server skips HTTP when it is not PID 1; it is a child here, so force it.
        "UNIFI_MCP_HTTP_FORCE": "true",
        # No stdio client exists here; with stdio on, EOF on stdin would stop the HTTP server.
        "UNIFI_MCP_STDIO_ENABLED": "false",
        # UCG / UDM consoles run UniFi OS, which proxies the Network API.
        "UNIFI_NETWORK_CONTROLLER_TYPE": opts.get("controller_type") or "proxy",
        "UNIFI_MCP_HTTP_TRANSPORT": "streamable-http",
        "UNIFI_MCP_HOST": "127.0.0.1",
        "UNIFI_MCP_PORT": str(MCP_PORT),
        "UNIFI_MCP_LOG_LEVEL": opts.get("log_level") or "INFO",
    })
    if mode == "tunnel":
        token = opts["http_auth_token"].strip()
        if len(token) < 32:
            log("http_auth_token must be at least 32 characters.")
            sys.exit(1)
        public = opts["public_hostname"].strip().removeprefix("https://").split("/")[0]
        hosts = ["localhost", "127.0.0.1", public, INTERNAL_HOST, f"{INTERNAL_HOST}:{MCP_PORT}"]
        env.update({
            # Reached by the Cloudflared app over HA's internal Docker network; no host port is published.
            "UNIFI_MCP_HOST": "0.0.0.0",
            "UNIFI_MCP_HTTP_AUTH_TOKEN": token,
            "UNIFI_MCP_ALLOWED_HOSTS": ",".join(hosts),
        })
    else:
        env.update({
            "UNIFI_RELAY_URL": opts["relay_url"].rstrip("/"),
            "UNIFI_RELAY_TOKEN": opts["relay_token"],
            "UNIFI_RELAY_LOCATION_NAME": opts.get("location_name") or "Home",
            "UNIFI_RELAY_SERVERS": f"http://127.0.0.1:{MCP_PORT}",
        })
    if str(opts.get("ssl_fingerprint") or "").strip():
        env["UNIFI_NETWORK_SSL_FINGERPRINT"] = opts["ssl_fingerprint"].strip()
    if str(opts.get("unifi_api_key") or "").strip():
        env["UNIFI_NETWORK_API_KEY"] = opts["unifi_api_key"].strip()
    return env


def wait_for_port(port, proc, timeout=90):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if proc.poll() is not None:
            return False
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=1):
                return True
        except OSError:
            time.sleep(1)
    return False


def main():
    opts = load_options(os.environ.get("OPTIONS_PATH", OPTIONS))
    env = build_env(opts)
    log(f"Controller {env['UNIFI_NETWORK_HOST']} site {env['UNIFI_NETWORK_SITE']}, read_only={env['UNIFI_READ_ONLY']}")

    procs = []

    def stop(*_, code=0):
        for p in procs:
            if p.poll() is None:
                p.terminate()
        for p in procs:
            try:
                p.wait(timeout=10)
            except subprocess.TimeoutExpired:
                p.kill()
        sys.exit(code)

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)

    server = subprocess.Popen(["python", "-u", "/serve.py"], env=env, stdin=subprocess.DEVNULL)
    procs.append(server)
    if not wait_for_port(MCP_PORT, server):
        log("MCP server did not start; see the lines above.")
        stop(code=1)
    log(f"MCP server listening on {env['UNIFI_MCP_HOST']}:{MCP_PORT}")

    watched = [("MCP server", server)]
    if "UNIFI_RELAY_URL" in env:
        relay = subprocess.Popen(["unifi-mcp-relay"], env=env, stdin=subprocess.DEVNULL)
        procs.append(relay)
        watched.append(("relay", relay))
        log(f"Relay started towards {env['UNIFI_RELAY_URL']} as location '{env['UNIFI_RELAY_LOCATION_NAME']}'")
    else:
        log(f"Tunnel mode: point the Cloudflared app at http://{INTERNAL_HOST}:{MCP_PORT} for {env['UNIFI_MCP_ALLOWED_HOSTS'].split(',')[2]}")

    while True:
        for name, p in watched:
            code = p.poll()
            if code is not None:
                log(f"{name} exited with code {code}; stopping so Home Assistant can restart the app.")
                stop(code=code or 1)
        time.sleep(2)


if __name__ == "__main__":
    main()
