"""Self-check: the hosted server never touches a file a caller names.

A path argument means the disk of whoever runs the server. Locally that is the
user's own computer. On the hosted server it is the server's, and nobody who
calls has files there, so every such argument is refused before the disk is
asked anything, not even whether the file exists.

What must hold with per-user sessions on:
* every tool with a path argument refuses it, as a draft and as a confirm, with
  the same words for a file that exists and one that does not;
* no text argument of any registered tool leads to the disk, so a new tool that
  forgets the refusal is found here;
* without a file these tools work as before, and so does a picture address.
Locally nothing changes: the same calls describe the file in the draft.

Run: python test_hosted_paths.py    (no network, no pytest)
"""

import builtins
import io
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

from cryptography.fernet import Fernet

HOSTED = "--local" not in sys.argv
tmp = tempfile.TemporaryDirectory()
for name in ("CATKNOWS_SESSION_DIR", "CATKNOWS_WRITE_MODE", "CATKNOWS_KASSE_AB", "CATKNOWS_VOICE_FILE"):
    os.environ.pop(name, None)
if HOSTED:
    os.environ["CATKNOWS_SESSION_DIR"] = str(Path(tmp.name, "sessions"))
    os.environ["CATKNOWS_SESSION_KEY"] = Fernet.generate_key().decode()
os.environ["CATKNOWS_BILLING_DIR"] = str(Path(tmp.name, "billing"))
os.environ["CATKNOWS_QUOTA_DB"] = str(Path(tmp.name, "free-requests.sqlite"))
os.environ["CATKNOWS_ALLOW_WRITE"] = "1"

import catknows.mcp_server as m  # noqa: E402

MARK = "somebody-elses-file"
THERE = str(Path(tmp.name, MARK + ".png"))
Path(THERE).write_bytes(b"\x89PNG not yours")
MISSING = THERE.replace(".png", "-missing.png")
ID = "a" * 32

# Every tool argument that takes a local path: (tool, argument, the other arguments).
PATHS = [
    ("create_post", "attachments", dict(community_slug="c", title="t", content="x", labels="General")),
    ("create_comment", "attachments", dict(community_slug="c", post_id=ID, content="x")),
    ("send_dm", "attachments", dict(channel_id=ID, content="x")),
    ("create_calendar_event", "cover_image", dict(
        community_slug="c", title="t", start_time="2027-01-30T18:00:00+01:00",
        end_time="2027-01-30T19:00:00+01:00", timezone="Europe/Berlin")),
    ("update_calendar_event", "cover_image", dict(community_slug="c", event_id=ID)),
    ("set_community_images", "icon", dict(community_slug="c")),
    ("set_community_images", "cover", dict(community_slug="c")),
    ("edit_about_media", "image", dict(community_slug="c", action="add")),
]


class Watch:
    """Notes every look at a file whose name carries the mark."""

    def __enter__(self):
        self.seen, self._undo = [], []
        for where, name in ((os, "stat"), (os, "lstat"), (os, "open"), (os, "scandir"), (os, "listdir"),
                            (os, "mkdir"), (io, "open"), (builtins, "open")):
            p = patch.object(where, name, self._noting(getattr(where, name)))
            p.start()
            self._undo.append(p)
        return self

    def _noting(self, real):
        def look(*args, **kw):
            if args and MARK in str(args[0]):
                self.seen.append(str(args[0]))
            return real(*args, **kw)
        return look

    def __exit__(self, *exc):
        for p in self._undo:
            p.stop()


class NoSkool:
    def __getattr__(self, name):
        raise AssertionError(f"asked Skool ({name}) before refusing the file")


def _call(tool, args, client=NoSkool):
    with patch.object(m, "_get_client", lambda *a, **k: client()), Watch() as w:
        try:
            return getattr(m, tool)(**args), None, w.seen
        except Exception as e:
            return None, e, w.seen


def the_calendar_help_says_so():
    """The model reads the help first: it must not suggest a path that is refused."""
    import asyncio

    help_ = {t.name: " ".join(t.description.split()) for t in asyncio.run(m.mcp.list_tools())}
    line = help_["create_calendar_event"].split("cover_image:", 1)[1]
    assert "not on the hosted service" in line, line
    assert "Same fields and limits as create_calendar_event" in help_["update_calendar_event"]


def hosted_refuses_every_path():
    for tool, arg, rest in PATHS:
        for confirm in (False, True):
            said = set()
            for path in (THERE, MISSING, "~/" + MARK, f"file://{THERE}"):
                _, error, seen = _call(tool, {**rest, arg: path, "confirm": confirm})
                assert not seen, f"{tool}({arg}) looked at the disk: {seen}"
                assert isinstance(error, ValueError) and "not available on the hosted service" in str(error), \
                    f"{tool}({arg}, confirm={confirm}): {error!r}"
                assert MARK not in str(error)
                said.add(str(error))
            assert len(said) == 1, f"{tool}({arg}) tells files apart: {said}"


def no_text_argument_of_any_tool_reaches_the_disk():
    tools = m.mcp._tool_manager.list_tools()
    assert len(tools) > 70, len(tools)
    texts = 0
    known = {(tool, arg): rest for tool, arg, rest in PATHS}
    for t in tools:
        props = t.parameters.get("properties", {})
        needed = {k: 1 if props[k].get("type") == "integer" else "x" for k in t.parameters.get("required", [])}
        for arg, spec in props.items():
            if spec.get("type") in ("boolean", "integer", "number"):
                continue
            texts += 1
            for confirm in ({}, {"confirm": True}) if "confirm" in props else ({},):
                args = {**known.get((t.name, arg), needed), arg: THERE, **confirm}
                _, _, seen = _call(t.name, args, client=lambda: None)
                assert not seen, f"{t.name}({arg}) reached the disk"
    assert texts > 150, texts


def without_a_file_nothing_changes():
    class Images:
        def community_images(self, slug):
            return {}

    for tool, arg, rest in PATHS:
        if tool in ("set_community_images", "edit_about_media"):
            continue  # nothing to do without a picture
        rest = {**rest, "title": "t"} if tool == "update_calendar_event" else rest
        out, error, _ = _call(tool, {**rest, arg: ""})
        assert error is None and out["status"].startswith("DRAFT"), (tool, error)
    out, error, _ = _call("set_community_images",
                          dict(community_slug="c", icon="https://assets.example/i.png"), Images)
    assert error is None and out["status"].startswith("DRAFT"), error


def locally_the_draft_shows_the_file():
    class Images:
        def community_images(self, slug):
            return {}

    for tool, arg, rest in PATHS:
        out, error, seen = _call(tool, {**rest, arg: THERE}, Images)
        assert error is None and MARK in str(out) and seen, (tool, arg, error)
        _, error, _ = _call(tool, {**rest, arg: MISSING}, Images)
        assert isinstance(error, ValueError) and "hosted" not in str(error), (tool, arg, error)


if __name__ == "__main__":
    without_a_file_nothing_changes()
    the_calendar_help_says_so()
    if HOSTED:
        hosted_refuses_every_path()
        no_text_argument_of_any_tool_reaches_the_disk()
        subprocess.run([sys.executable, __file__, "--local"], check=True)
        print(f"ok - hosted: {len(PATHS)} path arguments refused before the disk is touched")
    else:
        locally_the_draft_shows_the_file()
        print(f"ok - local: {len(PATHS)} path arguments work as before")
