from pathlib import Path
from typing import Any

import pytest
from review_fakes import ReviewFakeLLM
from review_fixtures import make_paper

from investigator import cli
from investigator.domain import ProviderChoice
from investigator.llm.base import LLMAuthError
from investigator.review_models import ClaimsExtraction


@pytest.fixture
def fake_llm(monkeypatch: pytest.MonkeyPatch) -> ReviewFakeLLM:
    llm = ReviewFakeLLM()
    monkeypatch.setattr(
        cli, "build_llm", lambda settings: (llm, ProviderChoice(provider="claude-cli", model="opus"))
    )
    return llm


def test_missing_folder_exit_2(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["review", str(tmp_path / "nope"), "--out", str(tmp_path / "out")]) == 2
    assert "papers folder not found" in capsys.readouterr().err


def test_out_inside_papers_exit_2(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    make_paper(tmp_path / "papers")
    assert cli.main(["review", str(tmp_path / "papers"), "--out", str(tmp_path / "papers" / "out")]) == 2
    assert cli.main(["review", str(tmp_path / "papers"), "--out", str(tmp_path / "papers")]) == 2
    assert "must not be the papers folder" in capsys.readouterr().err


def test_empty_papers_exit_2(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    (tmp_path / "papers").mkdir()
    assert cli.main(["review", str(tmp_path / "papers"), "--out", str(tmp_path / "out")]) == 2
    assert "no papers found" in capsys.readouterr().err


def test_unknown_paper_id_exit_2(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    make_paper(tmp_path / "papers")
    assert (
        cli.main(["review", str(tmp_path / "papers"), "--out", str(tmp_path / "out"), "--paper", "zz"]) == 2
    )
    assert "unknown paper id" in capsys.readouterr().err


def test_review_with_fakes_exit_0_and_writes_index(
    tmp_path: Path, fake_llm: ReviewFakeLLM, capsys: pytest.CaptureFixture[str]
) -> None:
    make_paper(tmp_path / "papers")
    code = cli.main(["review", str(tmp_path / "papers"), "--out", str(tmp_path / "out"), "--no-web"])
    assert code == 0
    assert (tmp_path / "out" / "index.html").is_file()
    assert (tmp_path / "out" / "01_Test_Paper" / "dossier.html").is_file()
    assert "index.html" in capsys.readouterr().out


def test_failed_paper_exit_1(tmp_path: Path, fake_llm: ReviewFakeLLM) -> None:
    make_paper(tmp_path / "papers", "01_Good")
    make_paper(tmp_path / "papers", "02_NoPdf", with_pdf=False)
    assert cli.main(["review", str(tmp_path / "papers"), "--out", str(tmp_path / "out"), "--no-web"]) == 1
    assert (tmp_path / "out" / "01_Good" / "dossier.html").is_file()


def test_auth_error_exit_2(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    llm = ReviewFakeLLM(errors={ClaimsExtraction: LLMAuthError("claude-cli", "Claude Code is not logged in")})
    monkeypatch.setattr(
        cli, "build_llm", lambda settings: (llm, ProviderChoice(provider="claude-cli", model="opus"))
    )
    make_paper(tmp_path / "papers")
    assert cli.main(["review", str(tmp_path / "papers"), "--out", str(tmp_path / "out"), "--no-web"]) == 2
    assert "not logged in" in capsys.readouterr().err


def test_only_selected_paper_reviewed(tmp_path: Path, fake_llm: Any) -> None:
    make_paper(tmp_path / "papers", "01_A")
    make_paper(tmp_path / "papers", "02_B")
    assert (
        cli.main(
            [
                "review",
                str(tmp_path / "papers"),
                "--out",
                str(tmp_path / "out"),
                "--no-web",
                "--paper",
                "02_B",
            ]
        )
        == 0
    )
    assert not (tmp_path / "out" / "01_A").exists() and (tmp_path / "out" / "02_B").exists()


def test_index_write_failure_exit_1(
    tmp_path: Path,
    fake_llm: ReviewFakeLLM,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    import investigator.review_graph as rg

    def fail(*a: Any, **k: Any) -> Any:
        raise PermissionError("index.html is locked")

    monkeypatch.setattr(rg, "write_index", fail)
    make_paper(tmp_path / "papers")
    assert cli.main(["review", str(tmp_path / "papers"), "--out", str(tmp_path / "out"), "--no-web"]) == 1
    assert "could not be written" in capsys.readouterr().err
