from pathlib import Path

import pandas as pd
import pyreadr
import pytest

from investigator.datafiles import (
    DataFileError,
    PaperData,
    a1,
    col_letter,
    load_tables,
    parse_a1,
    parse_range,
    profile_tables,
)


def test_csv_rows_map_to_a1(tmp_path: Path) -> None:
    f = tmp_path / "t.csv"
    f.write_text("group,n\nAffected,30\nControls,91\n", encoding="utf-8")
    df = load_tables(f, 10)[""]
    r, c = parse_a1("B3")
    assert df.iat[r, c] == "91"
    assert df.iat[0, 0] == "group"


def test_xlsx_sheets_loaded(tmp_path: Path) -> None:
    f = tmp_path / "w.xlsx"
    with pd.ExcelWriter(f, engine="openpyxl") as writer:
        pd.DataFrame({"gene": ["TP53", "EGFR"], "n": [37, 15]}).to_excel(writer, sheet_name="S1", index=False)
        pd.DataFrame({"x": [1]}).to_excel(writer, sheet_name="S2", index=False)
    tables = load_tables(f, 10)
    assert list(tables) == ["S1", "S2"]
    assert tables["S1"].iat[parse_a1("B2")[0], parse_a1("B2")[1]] == 37


def test_rda_objects_loaded(tmp_path: Path) -> None:
    f = tmp_path / "d.rda"
    pyreadr.write_rdata(
        str(f), pd.DataFrame({"Gene": ["IDH1", "TP53"], "NrSamp": [12, 37]}), df_name="GeneSamp"
    )
    tables = load_tables(f, 10)
    df = tables["GeneSamp"]
    assert list(df.iloc[0]) == ["Gene", "NrSamp"]  # names inserted as row 1
    assert df.iat[parse_a1("B3")[0], 1] == 37


def test_too_large_file_rejected(tmp_path: Path) -> None:
    f = tmp_path / "big.csv"
    f.write_bytes(b"a\n" * (1024 * 1024))  # 2 MB
    with pytest.raises(DataFileError, match="too large"):
        load_tables(f, 1)


def test_unsupported_extension(tmp_path: Path) -> None:
    f = tmp_path / "x.parquet"
    f.write_bytes(b"x")
    with pytest.raises(DataFileError, match="unsupported"):
        load_tables(f, 10)


def test_unreadable_file_is_data_file_error(tmp_path: Path) -> None:
    f = tmp_path / "broken.xlsx"
    f.write_bytes(b"not a zip")
    with pytest.raises(DataFileError, match="could not be read"):
        load_tables(f, 10)


def test_profile_contains_sheet_shape_and_kind(tmp_path: Path) -> None:
    f = tmp_path / "t.csv"
    f.write_text("group,n\nAffected,30\n", encoding="utf-8")
    text = profile_tables(load_tables(f, 10), "data/t.csv", "extract")
    assert '<data file="data/t.csv" kind="extract">' in text
    assert "2 rows × 2 columns" in text
    assert "A2=Affected | B2=30" in text


def test_parse_a1_and_ranges() -> None:
    assert col_letter(0) == "A" and col_letter(25) == "Z" and col_letter(26) == "AA"
    assert parse_a1("AA10") == (9, 26)
    assert parse_range("C5:B2") == ((1, 1), (4, 2))
    assert parse_range("B4") == ((3, 1), (3, 1))
    assert a1(0, 0) == "A1"
    with pytest.raises(ValueError):
        parse_a1("4B")


def test_paper_data_caches_and_caches_errors(tmp_path: Path) -> None:
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "t.csv").write_text("a\n1\n", encoding="utf-8")
    data = PaperData(tmp_path, 10)
    first = data.get("data/t.csv")
    (tmp_path / "data" / "t.csv").unlink()
    assert data.get("data/t.csv") is first
    with pytest.raises(DataFileError):
        data.get("data/missing.parquet")
