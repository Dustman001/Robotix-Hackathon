from pathlib import Path
from typing import Any

import pytest
from pdf_builder import write_pdf
from review_fakes import ReviewFakeLLM
from review_fixtures import make_paper, spec

from investigator.checks import CheckResult
from investigator.collection import PaperInput, discover
from investigator.config import Settings
from investigator.domain import Source
from investigator.external_evidence import (
    _search_warnings,
    cap_queries,
    gather_external,
    is_same_publication,
    same_publication_reason,
)
from investigator.firecrawl import SearchError
from investigator.llm.base import LLMResponseError
from investigator.review_models import Claim, ExternalQuery, ExternalQueryPlan

PAPER_DOI = "10.1056/NEJMoa0804742"
TITLE = "Genotype Score in Addition to Common Risk Factors for Prediction of Type 2 Diabetes"
INDEPENDENT = "https://journal.example.org/replication-study"
TEXT = "An independent cohort replicated the finding that the genotype score adds little. " * 10


def _settings(**kw: Any) -> Settings:
    return Settings(_env_file=None, **kw)  # type: ignore[call-arg]


def _claims(n: int = 2) -> list[Claim]:
    return [
        Claim(id=f"C{i}", text=f"claim {i}", section="Results", page=1, quote_verified=True, citation=None)
        for i in range(1, n + 1)
    ]


def _paper(tmp_path: Path, *, external: dict[str, bytes | str] | None = None) -> PaperInput:
    root = tmp_path / "papers"
    folder = make_paper(root, readme_links=[("Data", "https://doi.org/10.7303/syn18485175")])
    readme = folder / "README.md"
    readme.write_text(
        f"# {TITLE}\n\nDOI: {PAPER_DOI}\n" + readme.read_text(encoding="utf-8"), encoding="utf-8"
    )
    for rel, content in (external or {}).items():
        path = folder / "external" / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(content, bytes):
            path.write_bytes(content)
        else:
            path.write_text(content, encoding="utf-8")
    return discover(root)[0]


def _mismatch(check_id: str = "m1") -> CheckResult:
    return CheckResult(
        spec=spec(check_id, has_reported_value=True, reported_value=41, reported_text="41"),
        status="mismatch",
        computed=40.0,
        reason="",
        file_rel="data/figure_1b_counts.csv",
        sheet="",
        range_ref="D2",
        data_kind="extract",
    )


class QueryLLM(ReviewFakeLLM):
    def __init__(self, plan: ExternalQueryPlan, **kw: Any) -> None:
        super().__init__(**kw)
        self.plan = plan

    async def generate(self, *, system: str, user: str, schema: type[Any], images: Any = ()) -> Any:
        if schema is ExternalQueryPlan:
            self.calls.append((schema.__name__, user, 0))
            if schema in self.errors:
                raise self.errors[schema]
            return self.plan
        return await super().generate(system=system, user=user, schema=schema, images=images)


class SearchWeb:
    def __init__(self, results: dict[str, list[Source]] | None = None, *, fail: bool = False) -> None:
        self.results = results or {}
        self.fail = fail
        self.calls = 0
        self.queries: list[tuple[str, int]] = []

    async def search(self, query: str, limit: int) -> list[Source]:
        self.calls += 1
        self.queries.append((query, limit))
        if self.fail:
            raise SearchError("search down")
        return self.results.get(query, [])

    async def scrape(self, url: str) -> Source | None:
        raise AssertionError("not used")


def _src(url: str, title: str = "Independent replication", content: str = TEXT, kind: str = "page") -> Source:
    return Source(id="", url=url, title=title, content=content, kind=kind, truncated=False)  # type: ignore[arg-type]


def _plan(*queries: tuple[str, str, str]) -> ExternalQueryPlan:
    return ExternalQueryPlan(queries=[ExternalQuery(claim_id=c, check_id=k, query=q) for c, k, q in queries])


def test_same_publication_by_doi_url_and_title(tmp_path: Path) -> None:
    paper = _paper(tmp_path)
    assert paper.doi == PAPER_DOI.lower()
    assert "DOI" in same_publication_reason(f"https://www.nejm.org/doi/full/{PAPER_DOI}", "NEJM", paper)
    assert "title" in same_publication_reason("https://pubmed.ncbi.nlm.nih.gov/19020323/", TITLE + ".", paper)
    assert is_same_publication("https://pmc.example.org/x", f"{TITLE} - PMC", paper)
    assert not is_same_publication(INDEPENDENT, "Independent replication of genotype scores", paper)


def test_self_refs_excluded(tmp_path: Path) -> None:
    paper = _paper(tmp_path)
    assert "own material" in same_publication_reason(
        "https://www.synapse.org/10.7303/syn18485175", "x", paper
    )
    # sources.csv source_url of the paper's data file (no DOI in it): matched by normalised URL
    assert "README" in same_publication_reason("http://www.x.org/", "Counts", paper)


@pytest.mark.parametrize(
    "title",
    [
        # VD-17: titles as the live Meigs run returned them (truncated and decorated by the engine)
        "Genotype score in addition to common risk factors for ... - PubMed",
        "PDF Genotype Score in Addition to Common Risk Factors for Prediction of ...",
        "[PDF] Genotype Score in Addition to Common Risk Factors for Prediction of Type 2 Diabetes",
        "Genotype Score in Addition to Common Risk Factors for Prediction of Type 2 Diabetes | NEJM",
        "Scholars@Duke publication: Genotype score in addition to common risk ...",  # Level 4, fix 2
    ],
)
def test_truncated_and_decorated_titles_excluded(tmp_path: Path, title: str) -> None:
    paper = _paper(tmp_path)
    assert "same title" in same_publication_reason("https://pubmed.ncbi.nlm.nih.gov/19020323/", title, paper)


@pytest.mark.parametrize(
    "title",
    [
        "Type 2 Diabetes - Wikipedia",  # a short phrase of the paper's title is not the paper
        "Genetic risk scores for diabetes: a replication in two cohorts",
        "Type 2 diabetes: risk factors for prediction in primary care",
        "Clinical Risk Factors, DNA Variants, and the Development of Type 2 ...",
    ],
)
def test_independent_titles_not_excluded(tmp_path: Path, title: str) -> None:
    assert not is_same_publication(INDEPENDENT, title, _paper(tmp_path))


def test_self_ref_on_sibling_host_excluded(tmp_path: Path) -> None:
    # VD-17: README links web.stanford.edu; the search engine returns www.stanford.edu, same path
    paper = _paper(tmp_path)
    paper.self_refs.append(
        "https://web.stanford.edu/class/gene210/files/readings/poor-prediction-t2dm-nejm.pdf"
    )
    url = "https://www.stanford.edu/class/gene210/files/readings/poor-prediction-t2dm-nejm.pdf"
    assert "README" in same_publication_reason(url, "Course reading", paper)
    other_site = "https://www.example.edu/class/gene210/files/readings/poor-prediction-t2dm-nejm.pdf"
    assert not is_same_publication(other_site, "Course reading", paper)


def test_query_caps_and_unknown_ids_dropped() -> None:
    plan = _plan(
        ("C1", "", "q1"),
        ("C1", "", "q2"),
        ("C1", "", "q3 over the cap"),
        ("C9", "", "unknown claim"),
        ("", "m1", "true value of m1"),
        ("", "m1", "second query for m1"),
        ("", "zz", "unknown check"),
        ("C2", "", "Q1"),  # duplicate of q1 (case-insensitive)
        ("C2", "", "x" * 300),
    )
    kept = cap_queries(plan, _claims(), [_mismatch("m1")], per_claim=2)
    assert [(q.claim_id, q.check_id, q.query[:20]) for q in kept] == [
        ("C1", "", "q1"),
        ("C1", "", "q2"),
        ("", "m1", "true value of m1"),
        ("C2", "", "x" * 20),
    ]
    assert len(kept[-1].query) == 200


async def test_results_deduped_by_url_with_merged_claims(tmp_path: Path) -> None:
    paper = _paper(tmp_path)
    snippet = _src("https://paywalled.example.org/a", "Paywalled study", "Short abstract text.", "snippet")
    web = SearchWeb({"q1": [_src(INDEPENDENT), snippet], "q2": [_src(INDEPENDENT + "/")]})
    llm = QueryLLM(_plan(("C1", "", "q1"), ("C2", "", "q2")))
    ev = await gather_external(paper, _claims(), [], llm=llm, web=web, settings=_settings())
    ok = [s for s in ev.sources if s.status == "ok"]
    assert [s.url for s in ok] == [INDEPENDENT, "https://paywalled.example.org/a"]
    assert ok[0].claim_ids == ["C1", "C2"] and ok[0].id == "X1"
    assert ok[1].kind == "snippet" and "snippet" in ok[1].note
    assert ev.queries == ["q1", "q2"] and ev.searches == 2
    assert web.queries[0][1] == 3  # external_results_per_query


async def test_search_failure_marks_query_unavailable(tmp_path: Path) -> None:
    paper = _paper(tmp_path)
    ev = await gather_external(
        paper,
        _claims(),
        [],
        llm=QueryLLM(_plan(("C1", "", "q1"))),
        web=SearchWeb(fail=True),
        settings=_settings(),
    )
    assert [(s.status, s.note, s.claim_ids) for s in ev.sources] == [("unavailable", "search down", ["C1"])]
    assert any("Every external search failed" in w for w in ev.warnings)


async def test_all_searches_empty_warns_not_failed(tmp_path: Path) -> None:
    # CR-23: a rate-limited engine answers with no results, not an error; say so
    ev = await gather_external(
        _paper(tmp_path), _claims(), [],
        llm=QueryLLM(_plan(("C1", "", "q1"), ("C2", "", "q2"))), web=SearchWeb(), settings=_settings(),
    )  # fmt: skip
    assert ev.empty_searches == 2 and ev.sources == []
    assert ev.warnings == [
        "No external search returned results (0 failed, 2 returned nothing; the search engine may be "
        "rate-limited): claims could not be independently verified."
    ]


async def test_some_searches_empty_names_claims_without_sources(tmp_path: Path) -> None:
    # CR-23: C2's only search returned nothing; C1 found a source
    web = SearchWeb({"q1": [_src(INDEPENDENT)]})
    ev = await gather_external(
        _paper(tmp_path), _claims(), [],
        llm=QueryLLM(_plan(("C1", "", "q1"), ("C2", "", "q2"))), web=web, settings=_settings(),
    )  # fmt: skip
    assert ev.empty_searches == 1
    assert (
        "1 of 2 external searches returned no results (the search engine may be rate-limited)." in ev.warnings
    )
    assert (
        "No independent source was found for claim(s) C2: they cannot be independently verified."
        in ev.warnings
    )
    assert not any("C1" in w for w in ev.warnings)


async def test_empty_searches_with_local_documents_say_so(tmp_path: Path) -> None:
    # CR-27: external/ documents can still verify claims; the warnings must not say otherwise
    paper = _paper(tmp_path, external={"notes.txt": TEXT})
    ev = await gather_external(
        paper, _claims(), [],
        llm=QueryLLM(_plan(("C1", "", "q1"), ("C2", "", "q2"))), web=SearchWeb(), settings=_settings(),
    )  # fmt: skip
    assert ev.warnings == [
        "No external search returned results (0 failed, 2 returned nothing; the search engine may be "
        "rate-limited): only the external/ documents can verify claims."
    ]


async def test_claims_without_web_source_named_even_with_local_documents(tmp_path: Path) -> None:
    paper = _paper(tmp_path, external={"notes.txt": TEXT})
    ev = await gather_external(
        paper, _claims(), [],
        llm=QueryLLM(_plan(("C1", "", "q1"), ("C2", "", "q2"))),
        web=SearchWeb({"q1": [_src(INDEPENDENT)]}), settings=_settings(),
    )  # fmt: skip
    assert (
        "No independent web source was found for claim(s) C2: only the external/ documents can verify them."
        in ev.warnings
    )


async def test_snippet_sources_counted_in_warning(tmp_path: Path) -> None:
    # CR-24: the dossier says how much of the web evidence is snippets only
    web = SearchWeb(
        {"q1": [_src(INDEPENDENT), _src("https://other.example.org/s", "Other study", kind="snippet")]}
    )
    ev = await gather_external(
        _paper(tmp_path), _claims(1), [],
        llm=QueryLLM(_plan(("C1", "", "q1"))), web=web, settings=_settings(),
    )  # fmt: skip
    assert any(w.startswith("1 of 2 external web sources are search snippets only") for w in ev.warnings)


async def test_source_limit(tmp_path: Path) -> None:
    paper = _paper(tmp_path)
    web = SearchWeb({"q1": [_src(f"https://ex.org/{i}", f"Study {i}") for i in range(3)]})
    ev = await gather_external(
        paper, _claims(), [], llm=QueryLLM(_plan(("C1", "", "q1"))), web=web,
        settings=_settings(max_external_sources_per_paper=2),
    )  # fmt: skip
    assert [s.status for s in ev.sources] == ["ok", "ok", "excluded"]
    assert ev.sources[2].note == "source limit reached" and ev.sources[2].text == ""


async def test_paper_copies_excluded(tmp_path: Path) -> None:
    paper = _paper(tmp_path)
    web = SearchWeb({"q1": [_src(f"https://www.nejm.org/doi/full/{PAPER_DOI}", "NEJM"), _src(INDEPENDENT)]})
    ev = await gather_external(
        paper, _claims(), [], llm=QueryLLM(_plan(("C1", "", "q1"))), web=web, settings=_settings()
    )
    assert [(s.url.split("/")[2], s.status) for s in ev.sources] == [
        ("www.nejm.org", "excluded"),
        ("journal.example.org", "ok"),
    ]
    assert ev.sources[0].text == ""


async def test_mismatch_queries_sent(tmp_path: Path) -> None:
    paper = _paper(tmp_path)
    llm = QueryLLM(_plan(("", "m1", "true incidence count genotype score cohort")))
    web = SearchWeb()
    await gather_external(paper, _claims(), [_mismatch("m1")], llm=llm, web=web, settings=_settings())
    sent = [c for c in llm.calls if c[0] == "ExternalQueryPlan"][0][1]
    assert "m1:" in sent and "the paper reports 41, the data gives 40" in sent
    assert web.queries == [("true incidence count genotype score cohort", 3)]


async def test_local_external_pdf_and_text_loaded(tmp_path: Path) -> None:
    pdf = tmp_path / "rep.pdf"
    write_pdf(pdf, ["Replication page one.", "The genotype score added little in our cohort."])
    paper = _paper(
        tmp_path, external={"replication.pdf": pdf.read_bytes(), "notes.md": "Registry entry text."}
    )
    ev = await gather_external(paper, _claims(), [], llm=QueryLLM(_plan()), web=None, settings=_settings())
    by_rel = {s.rel: s for s in ev.sources}
    assert by_rel["external/replication.pdf"].pages[1].startswith("The genotype score added little")
    assert by_rel["external/notes.md"].text == "Registry entry text."
    assert {s.origin for s in ev.sources} == {"local"} and [s.id for s in ev.sources] == ["X1", "X2"]


async def test_unreadable_local_file_not_read(tmp_path: Path) -> None:
    paper = _paper(tmp_path, external={"broken.pdf": b"not a pdf"})
    ev = await gather_external(paper, _claims(), [], llm=QueryLLM(_plan()), web=None, settings=_settings())
    assert ev.sources[0].status == "not_read" and "could not be read" in ev.sources[0].note
    assert any("cannot be independently verified" in w for w in ev.warnings)


async def test_no_web_uses_local_only(tmp_path: Path) -> None:
    paper = _paper(tmp_path, external={"notes.txt": "Guideline text."})
    llm = QueryLLM(_plan(("C1", "", "q1")))
    ev = await gather_external(paper, _claims(), [_mismatch()], llm=llm, web=None, settings=_settings())
    assert llm.count("ExternalQueryPlan") == 0 and ev.queries == [] and ev.warnings == []
    assert [s.rel for s in ev.sources] == ["external/notes.txt"]


async def test_plan_llm_error_degrades(tmp_path: Path) -> None:
    paper = _paper(tmp_path)
    llm = QueryLLM(_plan(), errors={ExternalQueryPlan: LLMResponseError("fake", "bad plan")})
    web = SearchWeb()
    ev = await gather_external(paper, _claims(), [], llm=llm, web=web, settings=_settings())
    assert web.calls == 0 and any("could not be planned: bad plan" in w for w in ev.warnings)


async def test_zero_queries_per_claim_skips_llm(tmp_path: Path) -> None:
    paper = _paper(tmp_path)
    llm = QueryLLM(_plan(("C1", "", "q1")))
    await gather_external(
        paper, _claims(), [], llm=llm, web=SearchWeb(), settings=_settings(max_external_queries_per_claim=0)
    )
    assert llm.count("ExternalQueryPlan") == 0


@pytest.mark.parametrize("bad", ["", "   "])
def test_blank_queries_dropped(bad: str) -> None:
    assert cap_queries(_plan(("C1", "", bad)), _claims(), [], per_claim=2) == []


async def test_source_limit_shared_fairly_across_claims(tmp_path: Path) -> None:
    # VD-3 (plan v3): the per-paper limit is filled round-robin, so the last claim is not starved
    paper = _paper(tmp_path)
    results = {
        f"q{c}": [_src(f"https://ex.org/{c}/{i}", f"Study {c}-{i}") for i in range(3)] for c in (1, 2, 3)
    }
    llm = QueryLLM(_plan(("C1", "", "q1"), ("C2", "", "q2"), ("C3", "", "q3")))
    ev = await gather_external(
        paper,
        _claims(3),
        [],
        llm=llm,
        web=SearchWeb(results),
        settings=_settings(max_external_sources_per_paper=4),
    )
    ok = [s for s in ev.sources if s.status == "ok"]
    assert len(ok) == 4
    per_claim = {c: sum(c in s.claim_ids for s in ok) for c in ("C1", "C2", "C3")}
    assert per_claim == {"C1": 2, "C2": 1, "C3": 1}
    assert sum(s.note == "source limit reached" for s in ev.sources) == 5


async def test_shared_source_counts_once_in_fair_share(tmp_path: Path) -> None:
    paper = _paper(tmp_path)
    shared = _src(INDEPENDENT)
    web = SearchWeb({"q1": [shared, _src("https://ex.org/a")], "q2": [shared, _src("https://ex.org/b")]})
    llm = QueryLLM(_plan(("C1", "", "q1"), ("C2", "", "q2")))
    ev = await gather_external(
        paper, _claims(), [], llm=llm, web=web, settings=_settings(max_external_sources_per_paper=2)
    )
    ok = [s for s in ev.sources if s.status == "ok"]
    assert [s.url for s in ok] == [INDEPENDENT, "https://ex.org/b"]  # C2 gets its next result
    assert ok[0].claim_ids == ["C1", "C2"]


def test_local_files_and_pdf_text_capped(tmp_path: Path) -> None:
    # VD-1: at most 20 external/ files, each at most max_chars characters of text
    from investigator.external_evidence import load_local

    files: dict[str, bytes | str] = {f"note{i:02d}.txt": "x" * 3000 for i in range(20)}
    files["zz_extra.md"] = "over the file limit"
    paper = _paper(tmp_path, external=files)
    sources = load_local(paper, 2000)
    assert len(sources) == 21
    assert all(s.status == "ok" and len(s.text) == 2000 for s in sources[:20])
    assert sources[20].rel == "external/zz_extra.md" and sources[20].status == "not_read"
    assert "limit of 20" in sources[20].note


def test_pdf_pages_capped_keep_boundaries() -> None:
    from investigator.external_evidence import _cap_pages

    assert _cap_pages(["aaaa", "bbbb", "cccc"], 6) == (["aaaa", "bb"], True)
    assert _cap_pages(["aa", "bb"], 10) == (["aa", "bb"], False)


async def test_search_warnings_in_spanish(tmp_path: Path) -> None:
    # AC-4: counts and claim ids survive translation
    web = SearchWeb({"q1": [_src(INDEPENDENT)]})
    ev = await gather_external(
        _paper(tmp_path), _claims(), [],
        llm=QueryLLM(_plan(("C1", "", "q1"), ("C2", "", "q2"))), web=web,
        settings=_settings(dossier_language="es"),
    )  # fmt: skip
    assert ev.warnings == [
        "1 de 2 búsquedas externas no devolvieron resultados "
        "(puede que el buscador esté limitando las peticiones).",
        "No se encontró ninguna fuente independiente para la(s) afirmación(es) C2: "
        "no se pueden verificar de forma independiente.",
    ]
    queries = [ExternalQuery(claim_id="C1", check_id="", query="q1")]
    assert _search_warnings(queries, [], 1, [], "es") == [
        "Ninguna búsqueda externa devolvió resultados (0 fallaron, 1 no devolvieron nada; puede que el "
        "buscador esté limitando las peticiones): las afirmaciones no se pudieron verificar de forma "
        "independiente."
    ]


async def test_no_web_no_external_warning_in_spanish(tmp_path: Path) -> None:
    ev = await gather_external(
        _paper(tmp_path),
        _claims(),
        [],
        llm=QueryLLM(_plan()),
        web=None,
        settings=_settings(dossier_language="es"),
    )
    assert ev.warnings == [
        "La búsqueda web externa está desactivada y no hay carpeta external/: "
        "las afirmaciones no se pueden verificar de forma independiente."
    ]
