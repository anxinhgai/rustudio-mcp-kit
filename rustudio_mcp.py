#!/usr/bin/env python3
"""language: python3 (stdlib only), file: rustudio_mcp.py, target: any OS with python3.8+
Rustudio MCP client — fixed endpoint, token from env RUSTUDIO_TOKEN (or --token).

usage:
  python3 rustudio_mcp.py session                 # init + session_info smoke test
  python3 rustudio_mcp.py tools                    # list all tools (name + one-line description)
  python3 rustudio_mcp.py tools --full             # full JSON schemas
  python3 rustudio_mcp.py call <tool> ['<json>']   # call a tool, e.g.
  python3 rustudio_mcp.py call get_tree '{"path":"game","depth":1}'
  python3 rustudio_mcp.py call screenshot --save out.png   # image content -> file

env: RUSTUDIO_TOKEN=<token>   (or pass --token <token>)
"""
import argparse
import base64
import json
import os
import sys
import time
import urllib.error
import urllib.request

# ── fixed endpoint — do not change ─────────────────────────────
URL = "https://web.rustudio.org/__mcp/996d9b901936bee7"
TIMEOUT = 120


class RustudioMCP:
    def __init__(self, token: str):
        self.token = token
        self.session_id = None

    def _post(self, body: dict, timeout: int = TIMEOUT) -> bytes:
        req = urllib.request.Request(
            URL,
            data=json.dumps(body, separators=(",", ":")).encode(),
            headers={
                "Content-Type": "application/json",
                "Accept": "application/json, text/event-stream",
                "Authorization": f"Bearer {self.token}",
                "User-Agent": "mcp-kit/1.0",  # Cloudflare 1010 blocks Python-urllib default UA
                **({"Mcp-Session-Id": self.session_id} if self.session_id else {}),
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                sid = resp.headers.get("Mcp-Session-Id")
                if sid:
                    self.session_id = sid
                return resp.read()
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", "replace")[:300]
            if e.code == 401:
                sys.exit(f"ERROR: 401 Unauthorized — bad/expired token? server said: {body}")
            raise RuntimeError(f"HTTP {e.code}: {body}")

    @staticmethod
    def _parse(raw: bytes) -> dict:
        text = raw.decode("utf-8", "replace")
        payload = None
        for line in text.splitlines():
            if line.startswith("data:"):
                payload = line[5:].strip()
                break
        if payload:
            text = payload
        return json.loads(text)

    def initialize(self):
        """Handshake: initialize -> capture session id -> notifications/initialized."""
        self._post({
            "jsonrpc": "2.0", "id": 1, "method": "initialize",
            "params": {
                "protocolVersion": "2025-03-26",
                "capabilities": {},
                "clientInfo": {"name": "mcp-kit", "version": "1.0"},
            },
        })
        if not self.session_id:
            sys.exit("ERROR: no session id — bad token?")
        self._post({"jsonrpc": "2.0", "method": "notifications/initialized"})

    def rpc(self, method: str, params: dict, retries: int = 3) -> dict:
        last_err = None
        for attempt in range(retries):
            try:
                raw = self._post({"jsonrpc": "2.0", "id": 2, "method": method, "params": params})
                if not raw:
                    last_err = "empty response"
                    time.sleep(1)
                    continue
                return self._parse(raw)
            except Exception as e:  # network hiccup or bad SSE frame
                last_err = e
                time.sleep(1)
        raise RuntimeError(f"rpc failed after {retries} attempts: {last_err}")

    def list_tools(self) -> list:
        return self.rpc("tools/list", {}).get("result", {}).get("tools", [])

    def call_tool(self, name: str, arguments: dict, save_image: str | None = None) -> None:
        result = self.rpc("tools/call", {"name": name, "arguments": arguments}).get("result", {})
        if result.get("isError"):
            print("TOOL-ERROR:", file=sys.stderr)
        for c in result.get("content", []):
            kind = c.get("type")
            if kind == "image":
                data = c.get("data", "")
                if save_image:
                    with open(save_image, "wb") as f:
                        f.write(base64.b64decode(data))
                    print(f"saved image -> {save_image}")
                else:
                    print(f"[image content: {len(data)} base64 chars — pass --save <file> to write it]")
            elif kind == "text":
                t = c["text"]
                try:
                    print(json.dumps(json.loads(t), ensure_ascii=False, indent=2))
                except Exception:
                    print(t)


def main():
    ap = argparse.ArgumentParser(description="Rustudio MCP client (fixed URL, token via env/--token)")
    ap.add_argument("--token", default=os.environ.get("RUSTUDIO_TOKEN", ""),
                    help="bearer token (default: env RUSTUDIO_TOKEN)")
    sub = ap.add_subparsers(dest="cmd", required=True)

    sub.add_parser("session", help="init + session_info smoke test")

    p_tools = sub.add_parser("tools", help="list tools")
    p_tools.add_argument("--full", action="store_true", help="print full JSON schemas")

    p_call = sub.add_parser("call", help="call a tool")
    p_call.add_argument("tool")
    p_call.add_argument("args", nargs="?", default="{}", help="JSON arguments")
    p_call.add_argument("--save", default=None, help="save image content to this file")

    ns = ap.parse_args()
    if not ns.token:
        sys.exit("ERROR: no token — set RUSTUDIO_TOKEN or pass --token")

    mcp = RustudioMCP(ns.token)
    try:
        mcp.initialize()
        if ns.cmd == "session":
            mcp.call_tool("session_info", {})
        elif ns.cmd == "tools":
            tools = mcp.list_tools()
            if ns.full:
                print(json.dumps({"tools": tools}, ensure_ascii=False, indent=2))
            else:
                print(f"{len(tools)} tools:")
                for t in tools:
                    first = (t.get("description") or "").split("\n")[0]
                    print(f"  {t['name']:<26} {first[:100]}")
        elif ns.cmd == "call":
            try:
                arguments = json.loads(ns.args)
            except json.JSONDecodeError as e:
                sys.exit(f"ERROR: args must be valid JSON: {e}")
            mcp.call_tool(ns.tool, arguments, save_image=ns.save)
    except RuntimeError as e:
        sys.exit(f"ERROR: {e}")


if __name__ == "__main__":
    main()
