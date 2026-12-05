FROM python:3.13-slim

# Pinned versions; bump these and the app version together.
ARG UNIFI_NETWORK_MCP_VERSION=0.53.2
ARG UNIFI_MCP_RELAY_VERSION=0.3.23

RUN pip install --no-cache-dir \
      "unifi-network-mcp==${UNIFI_NETWORK_MCP_VERSION}" \
      "unifi-mcp-relay==${UNIFI_MCP_RELAY_VERSION}"

COPY run.py /run.py
COPY serve.py /serve.py
CMD ["python", "-u", "/run.py"]
