"""Shared identifiers: every status the engine can set has a UI tag,
colour and battle animation, and the old spellings still resolve."""
from pkmn.core.ids import Capability, Status, Volatile, status_id
from pkmn.game.battle_timeline import STATUS_FX
from pkmn.game.contract import CAPABILITY_FLAGS
from pkmn.game.dialog import STATUS_COLORS, STATUS_LABELS


def test_every_status_has_label_colour_and_fx():
    for s in Status:
        assert s in STATUS_LABELS, s
        assert s in STATUS_COLORS, s
        assert s in STATUS_FX, s
    for v in Volatile:
        assert v in STATUS_FX, v


def test_ids_compare_equal_to_their_strings():
    assert Status.TOXIC == "toxic"
    assert STATUS_LABELS["toxic"] == "TOX"        # plain-string lookups work
    assert "can_surf" in {Capability.SURF}


def test_aliases_resolve():
    assert status_id("bad-poison") is Status.TOXIC
    assert status_id("TOXIC") is Status.TOXIC
    assert status_id("nonsense") is None
    assert status_id(None) is None


def test_contract_capabilities_come_from_ids():
    assert CAPABILITY_FLAGS == {c.value for c in Capability}


def test_engine_status_strings_are_known():
    """Every status string the battle code assigns is a Status member."""
    import re
    from pathlib import Path
    root = Path(__file__).resolve().parents[1] / "pkmn" / "battle"
    found = set()
    for f in root.glob("*.py"):
        found |= set(re.findall(r'\.status = "([a-z-]+)"', f.read_text()))
    assert found, "pattern found nothing; update the test"
    assert found <= {s.value for s in Status}, found - {s.value for s in Status}
