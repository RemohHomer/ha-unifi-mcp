"""Start unifi-network-mcp, also accepting the token in an X-Auth-Token or X-Api-Key header.

Claude's custom-connector header list does not always offer `authorization`, so a token sent as
`x-auth-token: <token>` (or `x-api-key`) is turned into `Authorization: Bearer <token>` before the
server's own bearer check runs. An explicit Authorization header always wins.
"""
import sys

import unifi_mcp_shared.transport as transport

_ALT_HEADERS = (b"x-auth-token", b"x-api-key")
_original_call = transport.BearerTokenMiddleware.__call__


async def _call(self, scope, receive, send):
    if scope.get("type") in ("http", "websocket"):
        headers = scope.get("headers", [])
        if not any(name == b"authorization" for name, _ in headers):
            for name, value in headers:
                if name in _ALT_HEADERS:
                    token = value.strip()
                    if token.lower().startswith(b"bearer "):
                        token = token[7:].strip()
                    scope = dict(scope)
                    scope["headers"] = list(headers) + [(b"authorization", b"Bearer " + token)]
                    break
    return await _original_call(self, scope, receive, send)


transport.BearerTokenMiddleware.__call__ = _call

from unifi_network_mcp.main import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
