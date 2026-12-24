import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from gehaltsstruktur import parse_gehalt


def test_parse_gehalt():
    assert parse_gehalt("1,15Mio. €/J.") == 1_150_000
    assert parse_gehalt("750K €/J.") == 750_000
    assert parse_gehalt("220K € – 279K € /J.") == 249_500
    assert parse_gehalt("n.a.") is None
