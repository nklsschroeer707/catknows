"""The rule that decides which accounts the nightly cleanup may delete."""
import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location(
    "prune_unverified", Path(__file__).parent / "deploy/keycloak/prune_unverified.py")
prune = importlib.util.module_from_spec(spec)
spec.loader.exec_module(prune)

DAY = 86_400_000
NOW = 1_800_000_000_000
KEEP = {"founder-id"}


def user(**kw):
    base = {"id": "x", "emailVerified": False, "createdTimestamp": NOW - 8 * DAY}
    base.update(kw)
    return base


def test_old_unverified_account_goes():
    assert prune.is_dead(user(), NOW, KEEP)


def test_verified_account_stays_however_old():
    assert not prune.is_dead(user(emailVerified=True, createdTimestamp=NOW - 400 * DAY), NOW, KEEP)


def test_fresh_unverified_account_stays():
    assert not prune.is_dead(user(createdTimestamp=NOW - 6 * DAY), NOW, KEEP)
    assert not prune.is_dead(user(createdTimestamp=NOW - 7 * DAY), NOW, KEEP)


def test_founder_stays_even_unverified():
    assert not prune.is_dead(user(id="founder-id"), NOW, KEEP)


def test_missing_or_empty_founders_list_stops_the_run(tmp_path):
    import pytest
    with pytest.raises(OSError):
        prune.load_keep(tmp_path / "nope.txt")
    empty = tmp_path / "founders.txt"
    empty.write_text("\n")
    with pytest.raises(RuntimeError):
        prune.load_keep(empty)
    empty.write_text("a\n\nb\n")
    assert prune.load_keep(empty) == {"a", "b"}


def test_service_account_stays():
    assert not prune.is_dead(user(serviceAccountClientId="catknows-prune"), NOW, KEEP)
    # The user list omits serviceAccountClientId; only the name gives it away.
    assert not prune.is_dead(user(username="service-account-catknows-prune"), NOW, KEEP)


def test_missing_fields_never_delete():
    assert not prune.is_dead({"id": "x"}, NOW, KEEP)
    assert not prune.is_dead({"id": "x", "emailVerified": False}, NOW, KEEP)
    assert not prune.is_dead(user(emailVerified=None), NOW, KEEP)
