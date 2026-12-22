"""Self-check: what a client of the hosted server sees, and the draft gate there.

The hosted server (per-user sessions on, CATKNOWS_SESSION_DIR) registers a
different catalog than a local install:
* no update_catknows: any signed-in user could make the shared install fetch
  and reinstall itself; the hosted server is updated by a deploy;
* no login_to_skool: it promises a browser window the server does not have
  (people connect Skool at catknows.app/connect);
* no pull_to_vault: it writes member data to the server's disk;
* plus forget_skool_session and show_upgrade.
The catalog is read through a real MCP client and held to the same size
budget as the local one (test_catalog_lean.BUDGET_CHARS).

The draft gate keys drafts per verified user, and it works with the hosted
copy-paste mode (CATKNOWS_WRITE_MODE=draft_only): posts and comments come back
as text to paste, never written, early confirm or not.

Run: python test_hosted_catalog.py    (no network, no pytest)
"""

import asyncio
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from cryptography.fernet import Fernet

tmp = tempfile.TemporaryDirectory()
os.environ["CATKNOWS_SESSION_DIR"] = str(Path(tmp.name, "sessions"))
os.environ["CATKNOWS_SESSION_KEY"] = Fernet.generate_key().decode()
os.environ["CATKNOWS_BILLING_DIR"] = str(Path(tmp.name, "billing"))
os.environ["CATKNOWS_QUOTA_DB"] = str(Path(tmp.name, "free-requests.sqlite"))
os.environ.pop("CATKNOWS_KASSE_AB", None)
os.environ["CATKNOWS_ALLOW_WRITE"] = "1"  # on for the hosted server
os.environ["CATKNOWS_WRITE_MODE"] = "draft_only"
os.environ.pop("CATKNOWS_WRITE_ALLOW_SLUGS", None)

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

import catknows.mcp_server as m  # noqa: E402
import test_catalog_lean as lean  # noqa: E402

LOCAL_ONLY = {"update_catknows", "login_to_skool", "pull_to_vault"}
HOSTED_ONLY = {"forget_skool_session", "show_upgrade"}
SLUG = "my-community"
POST = "a" * 32


def catalog() -> tuple[int, int, int]:
    tools = asyncio.run(lean._served())
    names = {t.name for t in tools}
    assert not names & LOCAL_ONLY, f"hosted must not offer {sorted(names & LOCAL_ONLY)}"
    assert HOSTED_ONLY <= names, f"hosted lacks {sorted(HOSTED_ONLY - names)}"
    size = lean._catalog(tools)  # every argument kept, no titles, within the budget

    env = dict(os.environ, CATKNOWS_ALLOW_WRITE="0", PYTHONPATH=str(ROOT))
    code = ("import asyncio, json; from catknows import mcp_server as m; "
            "print(json.dumps(sorted(t.name for t in asyncio.run(m.mcp.list_tools()))))")
    done = subprocess.run([sys.executable, "-c", code], cwd=ROOT, env=env,
                          capture_output=True, text=True, timeout=120)
    assert done.returncode == 0, done.stderr[-800:]
    read_names = set(json.loads(done.stdout.strip().splitlines()[-1]))
    assert not read_names & LOCAL_ONLY and HOSTED_ONLY <= read_names, sorted(read_names)
    return len(tools), len(read_names), size


class _Client:
    def __init__(self):
        self.writes = []

    def group_id_for(self, slug, for_write=False):
        return "g" * 32

    def follow_post(self, post_id, follow=True):
        self.writes.append((post_id, follow))
        return {}

    def reply_target(self, slug, post_id, parent_comment_id):
        return {"flattened": False, "mention": "", "parent_id": parent_comment_id}

    def __getattr__(self, name):  # anything that would write
        raise AssertionError(f"copy-paste mode must not call Skool's {name}")


def _call(c, subject, name, **args):
    from mcp import Client

    async def run():
        async with Client(m.mcp) as client:
            res = await client.call_tool(name, args)
            assert not res.is_error, res
            return json.loads(res.content[0].text)

    real = m._get_client
    m._get_client = lambda *a, **k: c
    m._subject = lambda: subject
    try:
        return asyncio.run(run())
    finally:
        m._get_client = real


def per_user_drafts():
    m._DRAFTS.clear()
    c = _Client()
    out = _call(c, "acc-a", "follow_post", community_slug=SLUG, post_id=POST)
    assert out["status"].startswith("DRAFT") and not c.writes, out
    out = _call(c, "acc-b", "follow_post", community_slug=SLUG, post_id=POST, confirm=True)
    assert out["status"].startswith("DRAFT") and not c.writes, "B confirmed A's draft"
    assert "Nothing was written" in out["next_step"], out
    out = _call(c, "acc-a", "follow_post", community_slug=SLUG, post_id=POST, confirm=True)
    assert c.writes == [(POST, True)], (out, c.writes)
    keys = [json.loads(k)[0] for k in m._DRAFTS]
    assert keys == ["acc-b"], f"drafts are keyed by the verified user: {keys}"


def copy_paste_mode():
    m._DRAFTS.clear()
    c = _Client()
    for confirm in (True, False, True):  # early confirm, the draft, the confirm
        out = _call(c, "acc-a", "create_post", community_slug=SLUG, title="Hi",
                    content="Hello all", labels="General", confirm=confirm)
        assert out["status"].startswith("NOT posted") and out["copy_paste_text"] == "Hi\n\nHello all", out
        out = _call(c, "acc-a", "create_comment", community_slug=SLUG, post_id=POST,
                    content="Thanks", parent_comment_id="c" * 32, confirm=confirm)
        assert out["status"].startswith("NOT written") and out["copy_paste_text"].endswith("Thanks"), out
    assert "Do NOT call again with confirm=true" in out["next_step"], out


def main():
    n_all, n_read, size = catalog()
    per_user_drafts()
    copy_paste_mode()
    tmp.cleanup()
    print(f"hosted catalog OK: {n_all} tools ({n_read} without the write switch), "
          f"{size} characters (budget {lean.BUDGET_CHARS}); no update_catknows, login_to_skool, "
          "pull_to_vault; drafts per user; copy-paste mode behind the gate")


if __name__ == "__main__":
    main()
