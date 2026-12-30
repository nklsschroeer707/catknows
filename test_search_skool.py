"""Self-check: search_skool asks Skool's public catalog without the user's session.

Offline: the one network function is replaced. Run: python test_search_skool.py
"""
import json
import types

from catknows import catalog, mcp_server
from catknows.http import SkoolHTTPError

sent = []


def answer(status=200, body=None):
    def post(b):
        sent.append(b)
        return types.SimpleNamespace(status_code=status, text=body if isinstance(body, str) else json.dumps(body))
    return post


def ok(key, hits):
    return {"jsonrpc": "2.0", "id": 1, "result": {"structuredContent": {key: hits}}}


def refuses(call, kind, *parts):
    try:
        call()
    except kind as e:
        assert all(p in str(e) for p in parts), str(e)
        return e
    raise AssertionError("should have raised")


real = catalog._post
catalog._post = answer(body=ok("posts", [{"title": "Hi", "url": "u"}]))
assert catalog.search(" plan posts ", language="German", limit=99) == [{"title": "Hi", "url": "u"}]
assert sent[-1]["params"] == {"name": "search_posts", "arguments":
                              {"words": "plan posts", "limit": 10, "language": "german"}}
catalog._post = answer(body=ok("lessons", []))
assert catalog.search("bread", "lessons") == [] and sent[-1]["params"]["name"] == "search_lessons"
catalog._post = answer(body=ok("articles", [{"title": "Cancel"}]))
catalog.search("cancel", "help", language="german", limit=9)
assert sent[-1]["params"]["arguments"] == {"words": "cancel"}, "help takes words only"

n = len(sent)
refuses(lambda: catalog.search("x", "people"), ValueError, "kind")
refuses(lambda: catalog.search("  "), ValueError, "query")
refuses(lambda: catalog.search("x" * 201), ValueError, "query")
assert len(sent) == n, "a bad argument never reaches Skool"

catalog._post = answer(403, "<html>blocked</html>")
e = refuses(lambda: catalog.search("x"), SkoolHTTPError, "403", "login is not the problem")
assert e.status == 0, "must not read as an expired login"
assert len(sent) == n + 1, "no retry after a refusal"
catalog._post = answer(body="not json")
refuses(lambda: catalog.search("x"), SkoolHTTPError, "can't read")
catalog._post = answer(body={"result": {"isError": True, "content": [{"type": "text", "text": "bad language"}]}})
refuses(lambda: catalog.search("x"), SkoolHTTPError, "bad language")

# The real request carries an honest name and nothing of the user's session.
seen = {}
keep, catalog.requests = catalog.requests, types.SimpleNamespace(
    post=lambda url, **kw: seen.update(url=url, **kw))
real({"a": 1})
catalog.requests = keep
assert seen["url"] == "https://catalog.skool.com/mcp"
assert set(seen) == {"url", "json", "timeout", "headers"}, seen
assert seen["headers"]["User-Agent"].startswith("catknows/")
assert not {"cookie", "authorization"} & {h.lower() for h in seen["headers"]}

# The tool goes through the same door as every other one, so it counts the same.
asked = []
mcp_server._get_client = lambda *a, **k: asked.append(1)
catalog._post = answer(body=ok("posts", [{"title": "Hi"}]))
out = mcp_server.search_skool("hi")
assert asked == [1] and out == {"query": "hi", "kind": "posts", "results": [{"title": "Hi"}]}
assert "search_skool" in mcp_server._READ_ONLY
print("ok: search_skool asks without cookies, never retries, blames no login")
