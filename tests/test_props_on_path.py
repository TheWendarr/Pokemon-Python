"""Look.props_on_path: a lamp standing in a road sits on the road."""
from pkmn.kit import looks
from pkmn.kit.region import Map, Region


def _region(flag):
    R = Region("unused", looks.basic(props_on_path=flag))
    R.add(Map("town", ["....", "::L:", "....", "...."], ground="grass",
              path="cobble"))
    return R.maps["town"]


def test_lamp_in_road_counts_as_road():
    m = _region(True)
    assert m.on_path(2, 1)
    assert m.kind(2, 1) == "path"


def test_off_by_default():
    m = _region(False)
    assert not m.on_path(2, 1)
    assert m.kind(2, 1) == "other"
