#!/usr/bin/env python3
"""
mcp_shell.py — interactive MCP client for exercising a target.

Connects once, enumerates the advertised surface, then drops you into a REPL so
you can call tools, read resources (static or templated) and fetch prompts
WITHOUT editing code between attempts. Pairs with mcp_enum.py (same connection
logic); this one adds the invoke loop.

Only run against systems you are authorized to test.

Usage:
    python mcp_shell.py http://154.57.164.70:31525/mcp
    python mcp_shell.py https://mcp.example.ai/mcp -H "Authorization: Bearer TOKEN"

Inside the REPL type `help`.
"""

import argparse
import asyncio
import base64
import re
import shlex
import sys

from fastmcp import Client
from fastmcp.client.transports import StreamableHttpTransport

PLACEHOLDER = re.compile(r"\{([^}]+)\}")

HELP = """\
commands:
  ls | list              re-print the indexed catalog
  <n>                    invoke catalog item #n (prompts you for each argument,
                         and type-coerces tool args from the schema)
  tool <name> k=v k=v    call a tool by name with inline args (values stay strings)
  read <uri>             read any resource URI directly, e.g.  read price://apple
  prompt <name> k=v      fetch a prompt by name
  help | ?               this help
  quit | exit | Ctrl-D   leave
"""

# ---------- connection (shared with mcp_enum.py) ----------

def parse_headers(pairs) -> dict:
    headers = {}
    for p in pairs or []:
        if ":" not in p:
            sys.exit(f"Bad header (expected 'Key: Value'): {p!r}")
        k, v = p.split(":", 1)
        headers[k.strip()] = v.strip()
    return headers


def build_client(target, headers):
    if target.startswith(("http://", "https://")):
        if headers:
            return Client(StreamableHttpTransport(url=target, headers=headers))
        return Client(target)
    return Client(target)  # stdio/file inferred by fastmcp; server-specific


# ---------- helpers ----------

def desc(obj) -> str:
    d = getattr(obj, "description", None)
    return (d or "").strip() or "(no description)"


def coerce(value, jsontype):
    """Best-effort cast of a typed-in string to the schema's declared type."""
    try:
        if jsontype == "integer":
            return int(value)
        if jsontype == "number":
            return float(value)
        if jsontype == "boolean":
            return str(value).strip().lower() in ("1", "true", "yes", "y", "on")
    except ValueError:
        pass
    return value


def kv_args(tokens):
    args = {}
    for tok in tokens:
        if "=" not in tok:
            print(f"    skipping malformed arg (need k=v): {tok!r}")
            continue
        k, v = tok.split("=", 1)
        args[k] = v
    return args


# ---------- result rendering (defensive across fastmcp versions) ----------

def render_tool_result(result):
    content = getattr(result, "content", None)
    if content is None and isinstance(result, list):
        content = result
    content = content or []
    if not content:
        data = getattr(result, "data", None)
        print(data if data is not None else result)
        return
    for block in content:
        text = getattr(block, "text", None)
        print(text if text is not None else block)


def render_resource_result(result):
    items = result if isinstance(result, list) else [result]
    for it in items:
        text = getattr(it, "text", None)
        print(text if text is not None else getattr(it, "blob", it))


def render_prompt_result(result):
    for m in (getattr(result, "messages", None) or []):
        role = getattr(m, "role", "?")
        content = getattr(m, "content", None)
        text = getattr(content, "text", None)
        print(f"[{role}] {text if text is not None else content}")


# ---------- catalog ----------

async def build_catalog(client):
    async def safe(fn):
        try:
            return await fn()
        except Exception as e:
            print(f"  [!] {fn.__name__}: {type(e).__name__}: {e}", file=sys.stderr)
            return []

    tools     = await safe(client.list_tools)
    resources = await safe(client.list_resources)
    templates = await safe(client.list_resource_templates)
    prompts   = await safe(client.list_prompts)

    catalog = []
    catalog += [{"kind": "tool",     "obj": t}  for t in tools]
    catalog += [{"kind": "resource", "obj": r}  for r in resources]
    catalog += [{"kind": "template", "obj": rt} for rt in templates]
    catalog += [{"kind": "prompt",   "obj": p}  for p in prompts]
    return catalog


def print_catalog(catalog):
    print()
    for i, e in enumerate(catalog):
        obj, kind = e["obj"], e["kind"]
        if kind == "tool":
            schema = getattr(obj, "inputSchema", None) or {}
            props = schema.get("properties") or {}
            required = set(schema.get("required") or [])
            sig = ", ".join(f"{p}{'*' if p in required else ''}" for p in props)
            print(f"[{i:>2}] TOOL      {obj.name}({sig})")
        elif kind == "resource":
            print(f"[{i:>2}] RESOURCE  {obj.uri}")
        elif kind == "template":
            print(f"[{i:>2}] TEMPLATE  {obj.uriTemplate}")
        elif kind == "prompt":
            args = getattr(obj, "arguments", None) or []
            sig = ", ".join(f"{a.name}{'*' if getattr(a,'required',False) else ''}" for a in args)
            print(f"[{i:>2}] PROMPT    {obj.name}({sig})")
        print(f"       {desc(obj)}")
    print("\n* = required.  Type an index to invoke, or `help`.\n")


# ---------- invocation ----------

async def invoke_entry(client, entry):
    obj, kind = entry["obj"], entry["kind"]

    if kind == "tool":
        schema = getattr(obj, "inputSchema", None) or {}
        props = schema.get("properties") or {}
        required = set(schema.get("required") or [])
        args = {}
        for pname, pinfo in props.items():
            ptype = (pinfo or {}).get("type", "string")
            star = "*" if pname in required else ""
            raw = input(f"    {pname}{star} ({ptype}): ").strip()
            if raw == "" and pname not in required:
                continue
            args[pname] = coerce(raw, ptype)
        render_tool_result(await client.call_tool(obj.name, args))

    elif kind == "resource":
        render_resource_result(await client.read_resource(str(obj.uri)))

    elif kind == "template":
        uri = obj.uriTemplate
        for var in PLACEHOLDER.findall(uri):
            uri = uri.replace("{" + var + "}", input(f"    {var}: ").strip())
        print(f"    -> {uri}")
        render_resource_result(await client.read_resource(uri))

    elif kind == "prompt":
        args = {}
        for a in (getattr(obj, "arguments", None) or []):
            star = "*" if getattr(a, "required", False) else ""
            raw = input(f"    {a.name}{star}: ").strip()
            if raw == "" and not getattr(a, "required", False):
                continue
            args[a.name] = raw
        render_prompt_result(await client.get_prompt(obj.name, args))


# ---------- REPL ----------

async def repl(client, catalog):
    print_catalog(catalog)
    while True:
        try:
            line = input("mcp> ").strip()
        except EOFError:
            print()
            return
        if not line:
            continue
        try:
            parts = shlex.split(line)
        except ValueError as e:
            print(f"    parse error: {e}")
            continue

        cmd = parts[0].lower()
        if cmd in ("quit", "exit"):
            return
        if cmd in ("help", "?"):
            print(HELP)
            continue
        if cmd in ("ls", "list"):
            print_catalog(catalog)
            continue

        try:
            if cmd.isdigit():
                idx = int(cmd)
                if 0 <= idx < len(catalog):
                    await invoke_entry(client, catalog[idx])
                else:
                    print("    no such index")
            elif cmd == "tool":
                render_tool_result(await client.call_tool(parts[1], kv_args(parts[2:])))
            elif cmd == "read":
                render_resource_result(await client.read_resource(parts[1]))
            elif cmd == "prompt":
                render_prompt_result(await client.get_prompt(parts[1], kv_args(parts[2:])))
            else:
                print("    unknown command; type `help`")
        except IndexError:
            print("    missing argument; type `help`")
        except Exception as e:
            print(f"    [x] {type(e).__name__}: {e}")


async def run(target, headers):
    client = build_client(target, headers)
    async with client:
        catalog = await build_catalog(client)
        if not catalog:
            print("Nothing enumerated — check auth, endpoint, or transport.")
            return
        await repl(client, catalog)


def main():
    ap = argparse.ArgumentParser(description="Interactive MCP client for authorized testing.")
    ap.add_argument("target", help="MCP server URL (or command/path for a stdio server)")
    ap.add_argument(
        "-H", "--header",
        action="append",
        help="HTTP header 'Key: Value' (repeatable, e.g. Authorization)",
    )
    ap.add_argument(
        "-t", "--token",
        help="HTTP Basic credentials as username:password",
    )

    args = ap.parse_args()
    headers = parse_headers(args.header)

    if args.token:
        token = base64.b64encode(args.token.encode("utf-8")).decode("ascii")
        headers["Authorization"] = f"Basic {token}"

    try:
        asyncio.run(run(args.target, headers))
    except KeyboardInterrupt:
        print()
    except Exception as e:
        sys.exit(f"[x] {type(e).__name__}: {e}")


if __name__ == "__main__":
    main()
