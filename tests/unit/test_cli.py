from pathlib import Path
from typing import Any

import pytest
from review_fakes import ReviewFakeLLM
from review_fixtures import make_paper

from investigator import cli
from investigator.config import Settings
from investigator.domain import ProviderChoice
from investigator.llm.base import LLMAuthError
from investigator.llm.factory import StagePlan
from investigator.review_models import ClaimsExtraction

CHOICE = ProviderChoice(provider="claude-cli", model="opus")


def _setup(llm: Any) -> cli.LLMSetup:
    return cli.LLMSetup(plan=StagePlan.single(CHOICE), clients={CHOICE: llm})


@pytest.fixture
def fake_llm(monkeypatch: pytest.MonkeyPatch) -> ReviewFakeLLM:
    llm = ReviewFakeLLM()
    monkeypatch.setattr(cli, "build_llms", lambda settings: _setup(llm))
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
    monkeypatch.setattr(cli, "build_llms", lambda settings: _setup(llm))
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


# --- per-stage providers (Task 7) ---


def _settings_from_env(monkeypatch: pytest.MonkeyPatch, **env: str) -> None:
    """``get_settings`` builds from these env vars only (no .env file, no cache)."""
    for key, value in env.items():
        monkeypatch.setenv(f"INVESTIGATOR_{key}", value)
    monkeypatch.setattr(cli, "get_settings", lambda: Settings(_env_file=None))  # type: ignore[call-arg]


def _args(tmp_path: Path) -> list[str]:
    make_paper(tmp_path / "papers")
    return ["review", str(tmp_path / "papers"), "--out", str(tmp_path / "out"), "--no-web"]


def test_invalid_stage_config_exit_2(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _settings_from_env(monkeypatch, STAGE_PROVIDERS="bogus=local")  # EC-2
    assert cli.main(_args(tmp_path)) == 2
    err = capsys.readouterr().err
    assert "invalid configuration" in err and "bogus" in err
    assert not (tmp_path / "out").exists()


def test_stage_on_unconfigured_provider_exit_2(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv("INVESTIGATOR_OPENAI_API_KEY", raising=False)
    _settings_from_env(monkeypatch, STAGE_PROVIDERS="assess=openai:gpt-x")  # EC-5
    assert cli.main(_args(tmp_path)) == 2
    assert "stage assess uses openai but INVESTIGATOR_OPENAI_API_KEY is not set" in capsys.readouterr().err
    assert list((tmp_path / "out").iterdir()) == []


def test_figures_on_text_only_local_exit_2(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _settings_from_env(  # EC-6
        monkeypatch, STAGE_PROVIDERS="figures=local", LOCAL_BASE_URL="http://127.0.0.1:9/v1", LOCAL_MODEL="m"
    )
    assert cli.main(_args(tmp_path)) == 2
    assert "INVESTIGATOR_LOCAL_SUPPORTS_IMAGES" in capsys.readouterr().err


def test_local_server_unreachable_exit_2(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _settings_from_env(  # EC-7: port 9 (discard) refuses at once; the pre-flight fails before any paper
        monkeypatch, STAGE_PROVIDERS="claims=local", LOCAL_BASE_URL="http://127.0.0.1:9/v1", LOCAL_MODEL="m"
    )
    assert cli.main(_args(tmp_path)) == 2
    assert "not reachable at http://127.0.0.1:9/v1" in capsys.readouterr().err
    assert list((tmp_path / "out").iterdir()) == []


class _ClosingLLM(ReviewFakeLLM):
    def __init__(self, fail_close: bool = False, **kw: Any) -> None:
        super().__init__(**kw)
        self.closed = False
        self.fail_close = fail_close

    async def aclose(self) -> None:
        self.closed = True
        if self.fail_close:
            raise RuntimeError("close failed")


def test_semaphore_per_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # AC-7: the local client gets its own semaphore sized by local_concurrency
    local_choice = ProviderChoice(provider="local", model="gpt-oss-20b")
    default, local = ReviewFakeLLM(), ReviewFakeLLM()
    setup = cli.LLMSetup(
        plan=StagePlan(default=CHOICE, stages={"queries": local_choice}),
        clients={CHOICE: default, local_choice: local},
    )
    monkeypatch.setattr(cli, "build_llms", lambda settings: setup)
    seen: dict[str, Any] = {}

    async def capture(papers: Any, deps: Any, plan: Any) -> Any:
        seen["deps"] = deps
        raise LLMAuthError("x", "stop here")

    monkeypatch.setattr(cli, "run_review", capture)
    _settings_from_env(monkeypatch, LLM_CONCURRENCY="5", LOCAL_CONCURRENCY="2")
    assert cli.main(_args(tmp_path)) == 2
    deps = seen["deps"]
    assert deps.llm._inner is default and deps.llm._semaphore._value == 5
    queries = deps.stage_llms["queries"]
    assert queries._inner is local and queries._semaphore._value == 2
    assert set(deps.stage_llms) == {"queries"}


def test_local_models_share_one_semaphore(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # CR-4: two models on the one local server are capped together by LOCAL_CONCURRENCY
    gpt, qwen = (ProviderChoice(provider="local", model=m) for m in ("gpt-oss-20b", "qwen3:30b"))
    setup = cli.LLMSetup(
        plan=StagePlan(default=CHOICE, stages={"claims": gpt, "queries": qwen}),
        clients={CHOICE: ReviewFakeLLM(), gpt: ReviewFakeLLM(), qwen: ReviewFakeLLM()},
    )
    monkeypatch.setattr(cli, "build_llms", lambda settings: setup)
    seen: dict[str, Any] = {}

    async def capture(papers: Any, deps: Any, plan: Any) -> Any:
        seen["deps"] = deps
        raise LLMAuthError("x", "stop here")

    monkeypatch.setattr(cli, "run_review", capture)
    _settings_from_env(monkeypatch, LLM_CONCURRENCY="5", LOCAL_CONCURRENCY="1")
    assert cli.main(_args(tmp_path)) == 2
    deps = seen["deps"]
    claims, queries = deps.stage_llms["claims"], deps.stage_llms["queries"]
    assert claims._inner is not queries._inner
    assert claims._semaphore is queries._semaphore and claims._semaphore._value == 1
    assert deps.llm._semaphore is not claims._semaphore and deps.llm._semaphore._value == 5


def test_all_clients_closed_on_failure(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    local_choice = ProviderChoice(provider="local", model="gpt-oss-20b")
    broken = _ClosingLLM(
        errors={ClaimsExtraction: LLMAuthError("claude-cli", "not logged in")}, fail_close=True
    )
    local = _ClosingLLM()
    setup = cli.LLMSetup(
        plan=StagePlan(default=CHOICE, stages={"queries": local_choice}),
        clients={CHOICE: broken, local_choice: local},
    )
    monkeypatch.setattr(cli, "build_llms", lambda settings: setup)
    _settings_from_env(monkeypatch)
    assert cli.main(_args(tmp_path)) == 2
    assert broken.closed and local.closed  # the first close raised; the second still ran


# --- dossier-language (Task 9) ---


def _index(tmp_path: Path) -> str:
    return (tmp_path / "out" / "index.html").read_text(encoding="utf-8")


def test_language_flag_overrides_env(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fake_llm: ReviewFakeLLM
) -> None:
    # AC-2
    _settings_from_env(monkeypatch, DOSSIER_LANGUAGE="en")
    assert cli.main([*_args(tmp_path), "--language", "es"]) == 0
    assert '<html lang="es">' in _index(tmp_path)
    dossier = (tmp_path / "out" / "01_Test_Paper" / "dossier.html").read_text(encoding="utf-8")
    assert '<html lang="es">' in dossier


def test_language_from_env_when_no_flag(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fake_llm: ReviewFakeLLM
) -> None:
    # AC-1
    _settings_from_env(monkeypatch, DOSSIER_LANGUAGE=" ES ")
    assert cli.main(_args(tmp_path)) == 0
    assert '<html lang="es">' in _index(tmp_path)


def test_language_defaults_to_english(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fake_llm: ReviewFakeLLM
) -> None:
    monkeypatch.delenv("INVESTIGATOR_DOSSIER_LANGUAGE", raising=False)
    _settings_from_env(monkeypatch)
    assert cli.main(_args(tmp_path)) == 0
    assert '<html lang="en">' in _index(tmp_path)


def test_invalid_language_flag_is_usage_error(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    # EC-1
    with pytest.raises(SystemExit) as info:
        cli.main([*_args(tmp_path), "--language", "fr"])
    assert info.value.code == 2
    assert "invalid choice: 'fr'" in capsys.readouterr().err


def test_invalid_language_env_exit_2(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    # EC-1
    _settings_from_env(monkeypatch, DOSSIER_LANGUAGE="fr")
    assert cli.main(_args(tmp_path)) == 2
    assert "invalid configuration: dossier_language" in capsys.readouterr().err
    assert not (tmp_path / "out").exists()
