"""Every tool is classified on purpose. Run: python test_tool_sets.py

`_annotate_tools()` turns `_READ_ONLY` and `_DESTRUCTIVE` into the
readOnlyHint/destructiveHint a client uses to decide what needs a
confirmation. The default is "not read-only", so a new tool in neither set is
annotated a writer: that fails closed, but silently (a read tool then asks for
confirmation forever and nobody notices). Same logic as the hosted server's
`--self-check`, here as a test so main holds it too. In fresh processes
without and with CATKNOWS_ALLOW_WRITE=1 (the flag is read at import), on the
catalog a client gets (`list_tools()` over an in-process MCP client):

1. Each tool is in exactly one class: `_READ_ONLY` (plus the hosted
   `_LOCAL_READ`), `_DESTRUCTIVE`, or the always-on tools that act locally.
2. The served annotations say the same as the sets.
3. Write tools exist only with the flag, and with it all of `_DESTRUCTIVE`
   is registered; no set names a tool that does not exist.
4. The write-audit context (D8) still reaches tool calls.
"""
import json
import os
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent

# Always on, not read-only: they act on this machine (or, on the hosted
# server, delete the stored session).
LOCAL_ACTORS = {"login_to_skool", "update_catknows", "pull_to_vault", "forget_skool_session"}

_PROBE = r"""
import asyncio, json
from catknows import mcp_server as m
from mcp import Client

async def served():
    async with Client(m.mcp) as client:
        return (await client.list_tools()).tools

tools = []
for t in asyncio.run(served()):
    a = t.annotations
    tools.append({"name": t.name, "annotated": a is not None,
                  "read_only": bool(a and a.read_only_hint),
                  "destructive": bool(a and a.destructive_hint)})
print(json.dumps({"tools": tools, "read_only": sorted(m._READ_ONLY),
                  "local_read": sorted(getattr(m, "_LOCAL_READ", set())),
                  "destructive": sorted(m._DESTRUCTIVE)}))
"""


def _served(allow_write: bool) -> dict:
    env = dict(os.environ)
    env["CATKNOWS_ALLOW_WRITE"] = "1" if allow_write else "0"
    env["PYTHONPATH"] = os.pathsep.join(filter(None, [str(ROOT), env.get("PYTHONPATH", "")]))
    done = subprocess.run([sys.executable, "-c", _PROBE], cwd=ROOT, env=env,
                          capture_output=True, text=True, timeout=120)
    assert done.returncode == 0, f"could not list the server's tools:\n{done.stderr[-800:]}"
    return json.loads(done.stdout.strip().splitlines()[-1])


def check_mode(allow_write: bool) -> int:
    got = _served(allow_write)
    read = set(got["read_only"]) | set(got["local_read"])
    destructive = set(got["destructive"])
    tools = {t["name"]: t for t in got["tools"]}
    mode = f"CATKNOWS_ALLOW_WRITE={int(allow_write)}"
    assert tools, f"{mode}: no tools served"

    assert not (read & destructive), f"in both sets: {sorted(read & destructive)}"
    assert not (read & LOCAL_ACTORS), f"local actors listed as read-only: {sorted(read & LOCAL_ACTORS)}"
    assert not (destructive & LOCAL_ACTORS), f"local actors in _DESTRUCTIVE: {sorted(destructive & LOCAL_ACTORS)}"
    unclassified = sorted(set(tools) - read - destructive - LOCAL_ACTORS)
    assert not unclassified, (
        f"{mode}: tools in neither _READ_ONLY nor _DESTRUCTIVE: {unclassified} — "
        "add each one (docs/CHANGE_MAP.md, New tool)")

    unannotated = sorted(n for n, t in tools.items() if not t["annotated"])
    assert not unannotated, f"{mode}: tools without annotations: {unannotated}"
    for name, t in tools.items():
        assert t["read_only"] is (name in read), f"{mode}: {name} read_only_hint={t['read_only']}"
        assert t["destructive"] is (name in destructive), f"{mode}: {name} destructive_hint={t['destructive']}"

    stale = sorted(set(got["read_only"]) - set(tools))
    assert not stale, f"{mode}: _READ_ONLY names tools the server does not register: {stale}"
    if allow_write:
        missing = sorted(destructive - set(tools))
        assert not missing, f"_DESTRUCTIVE names tools the server does not register: {missing}"
    else:
        leaked = sorted(destructive & set(tools))
        assert not leaked, f"write tools served without the flag: {leaked}"
    return len(tools)


_AUDIT_PROBE = r"""
import inspect
from catknows import audit, mcp_server as m

probe = {}

def _audit_probe(community_slug: str = "probe-slug", post_id: str = "probe-post") -> dict:
    probe.update(tool=audit.current_tool(), ctx=dict(audit._CONTEXT.get()))
    return {}

# Wrap without registering: a probe tool in the real catalog would ship.
wrapped = m._with_audit_context(_audit_probe)
wrapped()
assert probe.get("tool") == "_audit_probe", (
    f"tool calls no longer carry an audit context (got {probe.get('tool')!r}): "
    "the write log would lose the tool name (catknows/audit.py)")
assert probe["ctx"].get("community") == "probe-slug", probe["ctx"]
assert probe["ctx"].get("post_id") == "probe-post", probe["ctx"]
assert wrapped.__name__ == "_audit_probe", wrapped.__name__
assert "community_slug" in inspect.signature(wrapped).parameters, "signature lost"
assert all(t.name != "wrapper" for t in m.mcp._tool_manager.list_tools()), \
    "a tool registered under the wrapper's own name: functools.wraps was lost"
print("ok")
"""


def check_audit_context() -> None:
    env = dict(os.environ)
    env["CATKNOWS_ALLOW_WRITE"] = "1"
    env["PYTHONPATH"] = os.pathsep.join(filter(None, [str(ROOT), env.get("PYTHONPATH", "")]))
    done = subprocess.run([sys.executable, "-c", _AUDIT_PROBE], cwd=ROOT, env=env,
                          capture_output=True, text=True, timeout=120)
    assert done.returncode == 0, f"audit context check failed:\n{done.stderr[-800:]}"


if __name__ == "__main__":
    without = check_mode(allow_write=False)
    with_write = check_mode(allow_write=True)
    check_audit_context()
    print(f"ok — {without} tools without the write flag, {with_write} with it: "
          "each in exactly one class, annotations match, audit context reaches tool calls")
