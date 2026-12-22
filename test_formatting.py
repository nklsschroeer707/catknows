"""Self-check: post, comment and DM text is made tappable and taggable.

Two lessons from running catknows for real:

1. A bare address in a post shows as the whole long URL, and in a DM a bare
   ``www.`` address is not tappable at all. Skool stores links as
   ``[label](https://...)``, so bare http(s):// and www. addresses become that,
   with the address minus scheme and trailing slash as the label. Finished
   links, @-mentions (``obj://``), link targets and code stay as they are.
2. A plain "@Name" notifies nobody. Only ``[@Name](obj://user/<id>)`` is a
   tag. The pure part here finds the plain @names and swaps in the tags it is
   given; who is who is looked up elsewhere, at confirm time.

Run: python test_formatting.py    (no network, no pytest)
"""

from catknows.formatting import apply_tags, link_bare_urls, plain_mentions


def test_bare_https_becomes_a_link_with_a_short_label():
    assert link_bare_urls("see https://example.com/") == \
        "see [example.com](https://example.com/)"
    assert link_bare_urls("https://example.com/a/b?x=1") == \
        "[example.com/a/b?x=1](https://example.com/a/b?x=1)"
    assert link_bare_urls("http://example.com") == "[example.com](http://example.com)"


def test_www_gets_https_as_target():
    assert link_bare_urls("go to www.example.com.") == \
        "go to [www.example.com](https://www.example.com)."


def test_trailing_punctuation_stays_outside():
    for p in ".,;:!?":
        assert link_bare_urls(f"at https://example.com/x{p}") == \
            f"at [example.com/x](https://example.com/x){p}", p
    assert link_bare_urls("(see https://example.com/x)") == \
        "(see [example.com/x](https://example.com/x))"
    assert link_bare_urls("https://en.wikipedia.org/wiki/Foo_(bar)") == \
        "[en.wikipedia.org/wiki/Foo_(bar)](https://en.wikipedia.org/wiki/Foo_(bar))"
    assert link_bare_urls("wow https://example.com!!") == \
        "wow [example.com](https://example.com)!!"
    assert link_bare_urls("**https://example.com**") == \
        "**[example.com](https://example.com)**"


def test_finished_links_mentions_and_code_stay():
    for text in (
        "[here](https://example.com)",
        "[https://example.com](https://example.com)",
        "[@Ann B](obj://user/abc123) hi",
        "run `curl https://example.com` now",
        "```\nhttps://example.com\n```",
        "mail me at ann@www.example.com",
        "",
    ):
        assert link_bare_urls(text) == text, text


def test_existing_links_are_never_broken():
    for text in (
        '[a](https://x.com "t")',
        "[a [b] c](https://x.com)",
        "[two\nlines](https://x.com)",
        "[w](https://en.wikipedia.org/wiki/Foo_(bar))",
        "[a](https://x.com) then [@Bea B](obj://user/u1)",
    ):
        assert link_bare_urls(text) == text, text
        assert plain_mentions(text) == [], text
    # a target the protected pattern can't read is still never re-linked
    assert link_bare_urls("[a](https://x.com 'odd')") == "[a](https://x.com 'odd')"


def test_url_in_parentheses_ends_at_its_closing_bracket():
    assert link_bare_urls("(https://x.com/a)b") == "([x.com/a](https://x.com/a))b"
    out = link_bare_urls("(https://x.com/a)b")
    assert link_bare_urls(out) == out, out


def test_linking_is_idempotent():
    once = link_bare_urls("a https://x.io/ b www.y.io, c [z](https://z.io)")
    assert link_bare_urls(once) == once, once
    assert once == "a [x.io](https://x.io/) b [www.y.io](https://www.y.io), c [z](https://z.io)"


def test_newlines_survive():
    assert link_bare_urls("line one\nhttps://a.io\nline three") == \
        "line one\n[a.io](https://a.io)\nline three"


def test_plain_mentions_are_found():
    assert plain_mentions("@Bob thanks") == ["Bob"]
    assert plain_mentions("hey @Bob Hendricks, and @ann!") == ["Bob Hendricks", "ann"]
    assert plain_mentions("@Bob and again @Bob") == ["Bob"], "each name once"
    assert plain_mentions("hi @The Skool Cat!") == ["The Skool Cat"]
    assert plain_mentions("@Mary Ann Van Dyke Smith x") == ["Mary Ann Van Dyke"], "at most four words"
    assert plain_mentions("@Ann Lee and more") == ["Ann Lee"], "a lowercase word ends the name"


def test_not_mentions():
    for text in (
        "[@Bob B](obj://user/u1) hi",       # already a tag
        "mail bob@example.com",              # an address
        "see https://x.com/@bob",            # inside a URL
        "[x](https://x.com/@bob)",           # inside a link target
        "`@bob` in code",                    # code
        "@ alone", "@123",
        "",
    ):
        assert plain_mentions(text) == [], text


def test_apply_tags_swaps_the_longest_form():
    text = "@Bob Hendricks and @ann, thanks"
    out = apply_tags(text, {"Bob Hendricks": ("u1", "Bob Hendricks"),
                            "ann": ("u2", "Ann Lee")})
    assert out == "[@Bob Hendricks](obj://user/u1) and [@Ann Lee](obj://user/u2), thanks", out


def test_apply_tags_at_the_very_end():
    assert apply_tags("thanks @Bob", {"Bob": ("u1", "Bob B")}) == \
        "thanks [@Bob B](obj://user/u1)"


def test_apply_tags_first_word_only_keeps_the_rest():
    # "@Bob Thanks" was found as a two-word candidate; only "Bob" resolved.
    out = apply_tags("@Bob Thanks for this", {"Bob": ("u1", "Bob Hendricks")})
    assert out == "[@Bob Hendricks](obj://user/u1) Thanks for this", out


def test_apply_tags_leaves_unresolved_and_protected_alone():
    text = "@Zed hi, [@Bob B](obj://user/u1) and `@Bob`"
    assert apply_tags(text, {"Bob": ("u1", "Bob B")}) == text
    assert apply_tags("@Bobby hi", {"Bob": ("u1", "Bob B")}) == "@Bobby hi"


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
    print("ok: bare addresses become links, plain @names are found and tagged; "
          "links, tags and code stay as they are")
