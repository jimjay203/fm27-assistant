"""Import: rückwärts stehende Kopfzeile des Exporters wird erkannt und gedreht."""

import importlib

fm_import = importlib.import_module("import")


def test_rueckwaerts_stehende_kopfzeile_wird_gedreht(tmp_path):
    pfad = tmp_path / "2026-08-30_kader.csv"
    pfad.write_text("Endet,Alter,Endet,Spieler,Unique ID,\nx,A,30.6.2030,Vera,30.6.2031,( G ),\n", encoding="utf-8")
    assert fm_import._kopf_rueckwaerts(pfad, None, "utf-8") is None  # erste Spalte ist keine UID
    pfad.write_text("Endet,Alter,Endet,Spieler,Unique ID,\n7,Vera,30.6.2030,33,30.6.2031,( G ),\n", encoding="utf-8")
    df = fm_import.read_table(pfad)
    assert list(df.columns) == ["Unique ID", "Spieler", "Endet", "Alter", "Endet.1", "Gruppen"]
    assert df.iloc[0].tolist() == ["7", "Vera", "30.6.2030", "33", "30.6.2031", "( G )"]


def test_normale_kopfzeile_bleibt(tmp_path):
    pfad = tmp_path / "2026-08-30_kader.csv"
    pfad.write_text("Unique ID,Spieler\n7,Vera\n", encoding="utf-8")
    assert list(fm_import.read_table(pfad).columns) == ["Unique ID", "Spieler"]
