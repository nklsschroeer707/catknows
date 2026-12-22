"""Self-check: a draft warns when "@Anna Danke" will be looked up as a full name.

A capitalised word after a first name makes the pair a full-name candidate
("Anna Danke"), so "Anna" alone is never tagged. The draft says so and shows
the fix (a comma). Only in the draft, no Skool call.

Run: python test_tag_note.py    (no network, no pytest)
"""

import os

os.environ["CATKNOWS_ALLOW_WRITE"] = "1"  # the write tools only exist with this

import catknows.mcp_server as m  # noqa: E402


def _fn(tool):
    return tool.fn if hasattr(tool, "fn") else tool


def _draft(call):
    def no_client():
        raise AssertionError("a draft must not reach Skool")

    real = m._get_client
    m._get_client = no_client
    try:
        return call()
    finally:
        m._get_client = real


def main():
    d = _draft(lambda: _fn(m.create_comment)("s", "p1", "@Anna Danke dir!"))["would_comment"]
    assert d["will_try_to_tag"] == ["@Anna Danke"], d
    note = d["tag_note"]
    assert "@Anna Danke" in note and "full name" in note and '"@Anna, ..."' in note, note

    d = _draft(lambda: _fn(m.create_post)("s", "T", "Hi @Bob Miller and @Cy", labels="General"))["would_post"]
    assert d["will_try_to_tag"] == ["@Bob Miller", "@Cy"] and '"@Bob, ..."' in d["tag_note"], d

    for text in ("@Anna, danke dir!", "@Anna danke", "no names here"):
        d = _draft(lambda: _fn(m.create_comment)("s", "p1", text))["would_comment"]
        assert "tag_note" not in d, (text, d)
    print("ok: two-word @names get a note in the draft, one-word names none")


if __name__ == "__main__":
    main()
