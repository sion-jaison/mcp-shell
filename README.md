# MCP Shell

A lightweight interactive CLI for exploring and testing **Model Context Protocol (MCP)** servers.

`mcp_shell.py` connects to an MCP server, enumerates its exposed tools, resources, resource templates, and prompts, then opens a REPL where you can interact with them without modifying Python code between requests.

> Use only against systems you own or are authorized to test.

## Features

* Enumerates MCP:

  * Tools
  * Resources
  * Resource templates
  * Prompts
* Interactive REPL
* Invoke tools by catalog number or name
* Automatically prompts for tool arguments
* Basic schema-aware type conversion
* Read arbitrary MCP resources
* Resolve resource-template variables
* Fetch MCP prompts
* Supports Streamable HTTP
* Supports custom HTTP headers
* Supports HTTP Basic authentication
* Keeps a single MCP connection open while testing
* Continues enumeration when individual MCP methods are unsupported

## Installation

Requires Python 3 and `fastmcp`.

```bash
pip install fastmcp
```

Clone the repository and run:

```bash
python mcp_shell.py https://example.com/mcp
```

## Usage

### Connect to an MCP server

```bash
python mcp_shell.py https://example.com/mcp
```

### Bearer token

```bash
python mcp_shell.py https://example.com/mcp \
  -H "Authorization: Bearer TOKEN"
```

### Basic authentication

```bash
python mcp_shell.py https://example.com/mcp \
  -t username:password
```

Multiple custom headers can also be supplied:

```bash
python mcp_shell.py https://example.com/mcp \
  -H "Authorization: Bearer TOKEN" \
  -H "X-API-Key: KEY"
```

## Example

After connecting, MCP Shell builds a numbered catalog:

```text
[ 0] TOOL      get_user(username*)
       Get details of a user account

[ 1] TOOL      search_message(query*)
       Search messages

[ 2] RESOURCE  config://application
       Application configuration

[ 3] TEMPLATE  user://{username}
       Retrieve user information

[ 4] PROMPT    summarize(text*)
       Summarize supplied text
```

Invoke an entry by number:

```text
mcp> 0
    username* (string): alice
```

Or invoke a tool directly:

```text
mcp> tool get_user username=alice
```

Read a resource:

```text
mcp> read config://application
```

Fetch a prompt:

```text
mcp> prompt summarize text="hello world"
```

## REPL Commands

```text
ls | list
```

Reprint the discovered MCP catalog.

```text
<n>
```

Invoke catalog entry `<n>`.

```text
tool <name> k=v k=v
```

Call a tool directly.

```text
read <uri>
```

Read an MCP resource.

```text
prompt <name> k=v
```

Fetch an MCP prompt.

```text
help
```

Show command help.

```text
quit
```

Exit.

## Type Handling

When invoking a tool using its catalog number, MCP Shell reads the advertised input schema and performs basic conversion for:

* `string`
* `integer`
* `number`
* `boolean`

For example:

```text
mcp> 2
    user_id* (integer): 42
```

sends:

```json
{
  "user_id": 42
}
```

instead of `"42"`.

## Current Limitations

This is intentionally a small exploration tool rather than a full MCP testing framework.

Current limitations include:

* Complex JSON Schema types are not handled interactively

  * Arrays
  * Nested objects
  * `oneOf` / `anyOf`
  * Enums
* Direct `tool name k=v` arguments remain strings
* No raw JSON argument mode
* Catalog is only generated when initially connecting
* No command history or request replay
* No request/response logging
* No raw JSON-RPC or HTTP debug view
* Limited rendering for binary or structured content
* Authentication is limited to headers and Basic auth
* Credentials passed on the command line may appear in shell history
* No automated vulnerability detection or fuzzing

## Planned Improvements

Possible future additions:

* Full JSON Schema argument handling
* Raw JSON tool arguments
* Schema-aware direct tool calls
* `refresh` command to re-enumerate the server
* Tool/resource search
* Tab completion
* Command history
* Pretty JSON output
* Save/export responses
* Debug mode for JSON-RPC and HTTP traffic
* Environment-variable based credential handling
* Session recording
* Non-interactive/scriptable mode
* Schema-aware fuzzing for authorized security testing

## Intended Use

MCP Shell is useful for:

* MCP development
* Debugging MCP servers
* Learning the MCP protocol
* Exploring unfamiliar MCP implementations
* Manually testing tools and resources
* Authorized MCP security research

The goal is simple:

> **Connect, enumerate, inspect, and invoke MCP capabilities from one terminal session.**

## Disclaimer

MCP tools may expose powerful operations including file access, databases, internal APIs, messaging systems, or administrative actions.

Only use this tool against systems where you have explicit authorization.
