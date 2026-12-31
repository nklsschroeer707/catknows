"""Self-check: a failed tool call tells the user why, and nothing secret.

MCP SDK 2.x shows a client only "Error executing tool X" for any exception
that is not a ToolError, so a live page edit on 2026-12-22 failed with no
reason at all. Every served tool now turns its failure into a ToolError:

- Skool's errors keep the status and Skool's reason ("Skool refused (HTTP
  400): ... invalid request body");
- catknows' own refusals (ValueError and the like) keep their text;
- anything else shows only its type, never its text;
- e-mail addresses and secret query values are masked on the way;
- a ToolError raised on purpose passes through unchanged;
- Python callers of the module functions still get the original exception.

Run: python test_tool_errors.py    (no network, no pytest)
"""

import asyncio
import os

os.environ["CATKNOWS_ALLOW_WRITE"] = "1"  # the write tools only exist with this

import catknows.mcp_server as m  # noqa: E402
from catknows.http import SkoolHTTPError  # noqa: E402

SLUG = "cats"
POST = "a" * 32


class _Client:
    def __init__(self, error):
        self.error = error

    def group_id_for(self, slug, for_write=False):
        return "g" * 32

    def follow_post(self, post_id, follow=True):
        raise self.error


def _call(error, name="follow_post", **args):
    from mcp import Client

    async def run():
        async with Client(m.mcp) as client:
            await client.call_tool(name, {**args, "confirm": False})
            return await client.call_tool(name, {**args, "confirm": True})

    real = m._get_client
    m._get_client = lambda: _Client(error)
    m._DRAFTS.clear()
    try:
        res = asyncio.run(run())
    finally:
        m._get_client = real
    assert res.is_error, res
    return res.content[0].text


def test_skool_errors_keep_status_and_reason():
    text = _call(SkoolHTTPError('HTTP 400 on /posts/x/follow — {"message":"invalid request body"}', 400),
                 community_slug=SLUG, post_id=POST)
    assert "Skool refused (HTTP 400)" in text and "invalid request body" in text, text


BLOCK = "<HTML><BODY><H1>403 ERROR</H1>\nRequest blocked.\n</BODY></HTML>"
LONG = "https://www.skool.com/_next/data/" + "b" * 13 + "/" + "a-very-long-community-slug" * 3 + "/-/members.json"


def test_what_skools_refusal_means_arrives_whole():
    """The advice stands at the end: cut at 400 characters it was lost."""
    from catknows.http import _auth_rejected

    for url in ("https://api2.skool.com/posts/x", LONG, LONG + "?q=" + "z" * 5000):
        for code, body, end in (
                (403, BLOCK, "reconnect it only if this is still there later."),
                (401, "", "delete the profile dir if it persists)."),
                (401, "action not permitted", "works without membership.")):
            text = _call(_auth_rejected(code, url, body), community_slug=SLUG, post_id=POST)
            assert text.endswith(end), (len(url), text)
            assert "https://" in text and len(text) < 950, (len(text), text)


def test_a_long_address_is_masked_before_it_is_cut():
    from catknows.http import _auth_rejected

    for n in range(140, 210):
        url = "https://api2.skool.com/x?q=" + "z" * n + "&email=anna.example@example.com&token=abc123secret"
        text = m._error_text(_auth_rejected(403, url, BLOCK))
        assert "anna.ex" not in text and "abc123" not in text, text


def test_a_long_foreign_answer_stays_cut():
    for error in (SkoolHTTPError("HTTP 500 on /x — " + "y" * 5000, 500),
                  SkoolHTTPError("HTTP 403 on /x — " + "y" * 5000, 403), ValueError("y" * 5000)):
        assert len(m._error_text(error)) == 400, error


def test_a_refusal_inside_an_answer_arrives_whole_too():
    """The report and the About of several communities carry the error themselves."""
    from catknows.http import _auth_rejected

    def refused(*a, **k):
        raise _auth_rejected(403, LONG, BLOCK)

    class Blocked:
        def __getattr__(self, name):
            return refused

    real = m._get_client
    m._get_client = lambda: Blocked()
    try:
        report = m.get_community_report(SLUG)["about"]["error"]
        several = m.get_community_about("one, two")["communities"][0]["error"]
    finally:
        m._get_client = real
    for text in (report, several):
        assert text.endswith("still there later."), text


def test_own_refusals_keep_their_text_and_addresses_are_masked():
    text = _call(ValueError("Nothing was changed: anna@example.com is not a member."),
                 community_slug=SLUG, post_id=POST)
    assert "Nothing was changed" in text and "anna@example.com" not in text, text


def test_anything_else_shows_only_its_type():
    text = _call(KeyError("auth_token=abc123secret"), community_slug=SLUG, post_id=POST)
    assert "KeyError" in text and "abc123secret" not in text, text


def test_a_deliberate_tool_error_passes_unchanged():
    text = _call(m._ToolError("Connect your Skool login first."), community_slug=SLUG, post_id=POST)
    assert text.endswith("Connect your Skool login first."), text
    assert "Skool refused" not in text and "Unexpected" not in text, text


def test_python_callers_get_the_original_exception():
    real = m._get_client
    m._get_client = lambda: _Client(SkoolHTTPError("HTTP 500", 500))
    try:
        m.follow_post(SLUG, POST, confirm=True)
    except SkoolHTTPError as e:
        assert e.status == 500
    else:
        raise AssertionError("the module function must raise the Skool error")
    finally:
        m._get_client = real


def test_every_served_tool_is_wrapped():
    for tool in m.mcp._tool_manager.list_tools():
        assert tool.fn.__code__ is m._tool_errors(lambda: None).__code__, tool.name


def main():
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
    print("ok: tool failures reach the client with a short, safe reason")


if __name__ == "__main__":
    main()
