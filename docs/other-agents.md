# What Handfast sees, and other agents that do not have it

Every row here has a test in [`tests/test_stress.py`](../tests/test_stress.py), [`tests/test_plug.py`](../tests/test_plug.py) or
[`tests/test_a2a.py`](../tests/test_a2a.py), unless it says otherwise. The flows run with
[`examples/other_agents.py`](../examples/other_agents.py).

## Is it middleware?

In LangGraph it plugs in as middleware, and in Google ADK as a plugin. That is how it gets to see each action before it
happens. It does not read or change the messages an agent writes. It looks at **actions**: tool calls, and handing the
conversation to an agent somewhere else.

## What it sees

| What happens | Seen? | What Handfast does |
|---|---|---|
| Your agent calls a tool, also an MCP tool or another agent used as a tool | Yes | Judges the call before it runs. The reply counts as text from outside |
| Several tool calls in one turn | Yes | LangGraph: judged together. ADK: one by one |
| ADK hands the conversation to an agent on another machine (`RemoteA2aAgent`), as a sub-agent or a step in a sequence | Yes | Judges it as an action with the agent's name. The reply counts as text from outside |
| ADK moves between agents inside your app | Their tool calls, yes | The move itself reaches nothing outside, so it is not judged |
| Web search or code that runs **at the model provider** | Only that it happened | It cannot be stopped here. Its text counts as outside. LangGraph warns when such a tool is offered |
| What the model writes to the user, or thinks | No | Not judged. Use a content filter for that |
| A LangGraph helper you built without the plugin | Only the call to it | What the helper does is not checked. Give it the same `Handfast` object |
| Text your own code, or ADK's memory preload, puts into the prompt | No (preload not tested) | It counts as yours. Use `outside=True` if it is not |
| Code that a tool runs by itself | No | Only the tool call is judged |
| ADK's local code executor, which runs code the model wrote | No, and not tested | Do not combine it with tools that act |

For a LangGraph graph without `create_agent`, use `ToolNode(tools, wrap_tool_call=plugin.wrap_tool_call)`. It runs what your
rules allow and refuses the rest, because there is no step in which it could pause and ask.

## When the other agent does not have Handfast

Nothing breaks. You lose only the check on the other side.

| Who talks to whom | What happens |
|---|---|
| **You, to an agent without it** | Your side still checks. You are asked before the conversation goes out, unless you named the agent in `allow`. What comes back counts as outside text, so it cannot choose a payee |
| **You sign, and it does not know the field** | It ignores the field. The message arrives as normal |
| **An agent without it, to you: you check proofs** | Refused before your agent sees it |
| **An agent without it, to you: you do not check proofs** | Set `outside=True`. It can get what your rules fix exactly. Anything else is asked about or refused |
| **Both have it** | The receiver checks the signature, the limits and the stop. A changed message or the same one again is refused |

**The limit:** what the other agent does on its own machine, with its own tools and keys, is outside your control. Handfast
decides what leaves your agent and what your agent does with the answer. If it needs money or data from a service of yours,
let that service check proofs.

Name a remote agent like a tool:

```python
from handfast.adk import Handfast

Handfast(allow={"helper": {}}, times={"helper": 5})  # may be handed the conversation five times
```

ADK sends the remote agent the conversation so far, not only the last message. That is why the first hand-over is asked about.

## Where the field goes

Only if you turn on signing. LangGraph and ADK messages are never changed. The proof is one extra entry in the metadata of the
request that leaves your machine:

```json
{
  "message": {"messageId": "m-1", "role": "ROLE_USER", "parts": [{"text": "Book a table"}]},
  "metadata": {
    "https://github.com/lokesMCI/Handfast/ext/guard/v0": "<signed envelope>"
  }
}
```

That is an A2A `SendMessageRequest`. The entry is on the request, not in the message, and the extension is named in the A2A
extensions header. The signature covers the whole request. For MCP the entry is in `_meta` of `tools/call`. What is inside the
envelope is in [PROTOCOL.md](../PROTOCOL.md).

## Signed proof

LangGraph and ADK already call MCP tools and A2A agents, and the plugin already judges those calls. The lines below add one thing:
proof that the **other side** can check. You need them only if you run that side too, or if it asks for them. Run `handfast init`
once to make keys for development.

**Another agent, over A2A** (experimental, `pip install "handfast[a2a]"`):

```python
from a2a.plugins.manager import sequential, set_global
from handfast.a2a import Handfast, HandfastServer

# your side, before the agent starts. Signs what goes to this agent, and to no other
set_global(sequential(Handfast("https://helper.example/a2a")))

# their side
handler = DefaultRequestHandlerV2(..., plugins=sequential(HandfastServer("https://helper.example/a2a")))
```

**A service behind MCP** (`pip install "handfast[mcp]"`):

```python
from handfast.mcp import Handfast, HandfastServer

client = Client(url, middleware=[Handfast(to="bank")])  # inside your LangGraph or ADK tool
server = MCPServer("bank", middleware=[HandfastServer("bank")])  # their side
```

You do not write your rules again. When a LangGraph or ADK tool sends the same call that the agent's plugin allowed, with the
same name and values, it is signed on that decision, and a person's yes goes with it. If the tool sends anything else, it is
judged by the rules on that line, and without rules it is not sent.

**Why the plugin does not sign by itself.** The MCP adapters of both frameworks make the connection themselves and offer no
place to add this field: ADK's `McpToolset` creates the session internally, and LangChain's tool interceptors can change the name,
arguments and HTTP headers only. So signing needs a tool of your own that uses `Client`. Without signing, both work as they are.

A plain MCP client with no framework can use the same rules: `Client(url, middleware=[Handfast(reads=..., allow=...)])`.
