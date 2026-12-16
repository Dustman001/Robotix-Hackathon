"""Dossier language: the two-language catalog for the text the code writes and the HTML labels.

The model writes its own prose in the run language (``review_prompts.language_rule``); everything
else the reader sees comes from here. Enum values (verdicts, statuses, ...) stay English in the
models and the JSON; :func:`label` translates them only for display (dossier-language D-2).

This module imports nothing from the project, so every other module can import it.
Catalog strings use ``str.format`` placeholders: literal braces must be doubled, and substituted
values are never re-parsed, so model text with braces is safe.
"""

from __future__ import annotations

from typing import Literal

Language = Literal["en", "es"]
LANGUAGES: tuple[Language, ...] = ("en", "es")

_TEXT: dict[str, dict[Language, str]] = {
    # --- warnings the pipeline writes into the dossier (review_graph) --------------------------
    "warn.truncated": {
        "en": "The paper text was truncated at {chars} characters.",
        "es": "El texto del artículo se recortó a {chars} caracteres.",
    },
    "warn.low_text": {
        "en": "Little extractable text on PDF page(s) {pages}.",
        "es": "Hay poco texto extraíble en la(s) página(s) del PDF {pages}.",
    },
    "warn.no_sources_csv": {
        "en": "sources.csv was not found: data files are of unknown kind.",
        "es": "No se encontró sources.csv: el tipo de los archivos de datos es desconocido.",
    },
    "warn.few_claims": {
        "en": "Fewer than {min} main claims identified ({n}).",
        "es": "Se identificaron menos de {min} afirmaciones principales ({n}).",
    },
    "warn.summary_trimmed": {
        "en": "The summary was trimmed to {words} words.",
        "es": "El resumen se recortó a {words} palabras.",
    },
    "warn.figure_limit": {
        "en": (
            "{found} pages carry figure captions; only the first {read} were read "
            "(limit INVESTIGATOR_MAX_FIGURE_PAGES). Not read: page(s) {skipped}."
        ),
        "es": (
            "{found} páginas tienen leyendas de figura; solo se leyeron las primeras {read} "
            "(límite INVESTIGATOR_MAX_FIGURE_PAGES). No leídas: página(s) {skipped}."
        ),
    },
    "warn.data_plan_failed": {
        "en": "Data checks could not be planned: {error}",
        "es": "No se pudieron planificar las verificaciones de datos: {error}",
    },
    "warn.code_failed": {
        "en": "The code could not be reviewed: {error}",
        "es": "No se pudo revisar el código: {error}",
    },
    # --- Files-table notes (review_graph._ingest) and citation labels (citations) ---------------
    "file.pages": {"en": "{n} pages", "es": "{n} páginas"},
    "file.role_pages": {"en": "{role}, {n} pages", "es": "{role}, {n} páginas"},
    "file.code_limit": {
        "en": "code size limit reached; not read",
        "es": "se alcanzó el límite de tamaño del código; no se leyó",
    },
    "file.code_not_run": {
        "en": "read only; supplied code is never executed",
        "es": "solo se leyó; el código aportado nunca se ejecuta",
    },
    "file.documentation": {"en": "documentation; not checked", "es": "documentación; no se verificó"},
    "file.readme": {"en": "paper README", "es": "README del artículo"},
    "file.unrecognised": {
        "en": "not a recognised paper file",
        "es": "no es un archivo reconocido del artículo",
    },
    "file.unreadable": {"en": "could not be read: {reason}", "es": "no se pudo leer: {reason}"},
    "citation.snippet_suffix": {"en": " · search snippet", "es": " · fragmento de búsqueda"},
    "citation.check": {"en": "check", "es": "verificación"},
    "citation.sheet": {"en": "sheet", "es": "hoja"},
    "figure.none_found": {
        "en": "the model found no figure on this page",
        "es": "el modelo no encontró ninguna figura en esta página",
    },
    "assess.failed": {
        "en": "The assessment failed: {error}",
        "es": "La evaluación falló: {error}",
    },
    # --- data-file status notes ---------------------------------------------------------------
    "note.checks_mismatch": {
        "en": "{n} check(s) did not match",
        "es": "{n} verificación(es) no coincidieron",
    },
    "note.checks_matched": {
        "en": "{n} check(s) matched",
        "es": "{n} verificación(es) coincidieron",
    },
    "note.checks_approximate": {  # CR-26 is an internal id: English keeps it (D-9), Spanish drops it
        "en": "{n} check(s) agreed only approximately (CR-26)",
        "es": "{n} verificación(es) coincidieron solo de forma aproximada",
    },
    "note.profiled": {
        "en": "profiled; no reported value checked against it",
        "es": "perfilado; ningún valor publicado se verificó con él",
    },
    # --- collection notes ---------------------------------------------------------------------
    "collection.none": {
        "en": "No completed dossiers to compare.",
        "es": "No hay dossieres completos que comparar.",
    },
    "collection.failed": {
        "en": "The collection summary could not be generated: {error}",
        "es": "No se pudo generar el resumen de la colección: {error}",
    },
    "collection.single": {
        "en": "Only one completed dossier: nothing to compare across papers.",
        "es": "Solo hay un dossier completo: no hay nada que comparar entre artículos.",
    },
    # --- verdict enforcement notes (citations.enforce_verdict) --------------------------------
    "verdict.snippet_only": {
        "en": (
            "Model verdict “Supported” changed to “Partially supported”: only search snippets "
            "support it (the pages could not be read)."
        ),
        "es": (
            "Veredicto del modelo “Respaldada” cambiado a “Parcialmente respaldada”: solo la "
            "respaldan fragmentos de búsqueda (no se pudieron leer las páginas)."
        ),
    },
    "verdict.changed": {
        "en": "Model verdict “{model}” changed to “{changed}”: {reason}.",
        "es": "Veredicto del modelo “{model}” cambiado a “{changed}”: {reason}.",
    },
    "verdict.reason.no_external": {
        "en": "no verified independent external source supports it",
        "es": "ninguna fuente independiente externa verificada la respalda",
    },
    "verdict.reason.no_contradiction": {
        "en": "no verified evidence contradicts it",
        "es": "ninguna evidencia verificada la contradice",
    },
    "verdict.reason.no_citation": {
        "en": "no verified citation",
        "es": "ninguna cita verificada",
    },
    # --- external evidence warnings (external_evidence) ---------------------------------------
    "warn.external.off_no_local": {
        "en": (
            "External web search is off and there is no external/ folder: "
            "claims cannot be independently verified."
        ),
        "es": (
            "La búsqueda web externa está desactivada y no hay carpeta external/: "
            "las afirmaciones no se pueden verificar de forma independiente."
        ),
    },
    "warn.external.plan_failed": {
        "en": "External search could not be planned: {error}",
        "es": "No se pudo planificar la búsqueda externa: {error}",
    },
    "warn.external.snippets": {
        "en": (
            "{snippets} of {usable} external web sources are search snippets only (the pages "
            "could not be read): a snippet can make a claim at most “Partially supported”."
        ),
        "es": (
            "{snippets} de {usable} fuentes web externas son solo fragmentos de búsqueda (no se "
            "pudieron leer las páginas): un fragmento puede dejar una afirmación como mucho en "
            "“Parcialmente respaldada”."
        ),
    },
    "warn.external.outcome_local": {
        "en": "only the external/ documents can verify claims",
        "es": "solo los documentos de external/ pueden verificar las afirmaciones",
    },
    "warn.external.outcome_none": {
        "en": "claims could not be independently verified",
        "es": "las afirmaciones no se pudieron verificar de forma independiente",
    },
    "warn.external.all_failed": {
        "en": "Every external search failed: {outcome}.",
        "es": "Todas las búsquedas externas fallaron: {outcome}.",
    },
    "warn.external.none_returned": {
        "en": (
            "No external search returned results ({failed} failed, {empty} returned nothing; "
            "the search engine may be rate-limited): {outcome}."
        ),
        "es": (
            "Ninguna búsqueda externa devolvió resultados ({failed} fallaron, {empty} no devolvieron "
            "nada; puede que el buscador esté limitando las peticiones): {outcome}."
        ),
    },
    "warn.external.some_empty": {
        "en": (
            "{empty} of {total} external searches returned no results "
            "(the search engine may be rate-limited)."
        ),
        "es": (
            "{empty} de {total} búsquedas externas no devolvieron resultados "
            "(puede que el buscador esté limitando las peticiones)."
        ),
    },
    "warn.external.no_web_source_local": {
        "en": (
            "No independent web source was found for claim(s) {claims}: only the "
            "external/ documents can verify them."
        ),
        "es": (
            "No se encontró ninguna fuente web independiente para la(s) afirmación(es) {claims}: "
            "solo los documentos de external/ pueden verificarlas."
        ),
    },
    "warn.external.no_source": {
        "en": "No independent source was found for claim(s) {claims}: they cannot be independently verified.",
        "es": (
            "No se encontró ninguna fuente independiente para la(s) afirmación(es) {claims}: "
            "no se pueden verificar de forma independiente."
        ),
    },
    # --- HTML: shared -------------------------------------------------------------------------
    "html.title": {"en": "Review", "es": "Revisión"},
    "html.none_noted": {"en": "None noted.", "es": "No se indica nada."},
    # --- HTML: dossier ------------------------------------------------------------------------
    "html.dossier.title": {"en": "review dossier", "es": "dossier de revisión"},
    "html.dossier.back": {"en": "Collection", "es": "Colección"},
    "html.dossier.paper_id": {"en": "Paper ID", "es": "ID del artículo"},
    "html.dossier.llm_calls": {"en": "LLM calls", "es": "llamadas al LLM"},
    "html.dossier.review_failed": {"en": "Review failed", "es": "La revisión falló"},
    "html.dossier.at_stage": {"en": "at stage “{stage}”", "es": "en la etapa “{stage}”"},
    "html.dossier.no_summary": {
        "en": "No summary (the review did not complete).",
        "es": "Sin resumen (la revisión no se completó).",
    },
    "html.dossier.words": {"en": "{n} words", "es": "{n} palabras"},
    "html.dossier.corrections": {
        "en": "Published corrections (read first)",
        "es": "Correcciones publicadas (leídas primero)",
    },
    "html.dossier.quote_not_found": {
        "en": "Quote could not be located in the paper.",
        "es": "No se pudo localizar la cita en el artículo.",
    },
    "html.dossier.no_claims": {"en": "No claims extracted.", "es": "No se extrajeron afirmaciones."},
    "html.dossier.external_evidence": {"en": "External evidence", "es": "Evidencia externa"},
    "html.dossier.paper_and_data": {"en": "Paper and data", "es": "Artículo y datos"},
    "html.dossier.citations_dropped": {
        "en": "{n} citation(s) dropped because their location could not be verified.",
        "es": "{n} cita(s) descartada(s) porque no se pudo verificar su ubicación.",
    },
    "html.dossier.no_verdicts": {"en": "No claims were assessed.", "es": "No se evaluó ninguna afirmación."},
    "html.dossier.external_sources": {"en": "External sources", "es": "Fuentes externas"},
    "html.dossier.supported_rule": {
        "en": (
            "A claim is “Supported” only when an independent source (not the paper, its copies or "
            "its authors' data) confirms it."
        ),
        "es": (
            "Una afirmación es “Respaldada” solo cuando una fuente independiente (no el artículo, "
            "sus copias ni los datos de sus autores) la confirma."
        ),
    },
    "html.dossier.searches": {"en": "Searches:", "es": "Búsquedas:"},
    "html.dossier.th_id": {"en": "Id", "es": "Id"},
    "html.dossier.th_source": {"en": "Source", "es": "Fuente"},
    "html.dossier.th_status": {"en": "Status", "es": "Estado"},
    "html.dossier.th_used_for": {"en": "Used for", "es": "Usada para"},
    "html.dossier.search_snippet": {"en": "search snippet", "es": "fragmento de búsqueda"},
    "html.dossier.query": {"en": "query: {q}", "es": "consulta: {q}"},
    "html.dossier.all_claims": {"en": "all claims", "es": "todas las afirmaciones"},
    "html.dossier.no_external": {
        "en": "No external sources were found or supplied.",
        "es": "No se encontraron ni se aportaron fuentes externas.",
    },
    "html.dossier.files": {"en": "Files", "es": "Archivos"},
    "html.dossier.th_file": {"en": "File", "es": "Archivo"},
    "html.dossier.th_role_kind": {"en": "Role / kind", "es": "Función / tipo"},
    "html.dossier.th_note": {"en": "Note", "es": "Nota"},
    "html.dossier.data_checks": {
        "en": "Data checks (computed by code)",
        "es": "Verificaciones de datos (calculadas por código)",
    },
    "html.dossier.th_check": {"en": "Check", "es": "Verificación"},
    "html.dossier.th_location": {"en": "Location", "es": "Ubicación"},
    "html.dossier.th_reported": {"en": "Reported", "es": "Publicado"},
    "html.dossier.th_computed": {"en": "Computed", "es": "Calculado"},
    "html.dossier.recomputation": {
        "en": "recomputation from the paper's own numbers",
        "es": "recálculo a partir de las propias cifras del artículo",
    },
    "html.dossier.checks_dropped": {
        "en": "{n} proposed check(s) not run (limit reached).",
        "es": "{n} verificación(es) propuesta(s) sin ejecutar (límite alcanzado).",
    },
    "html.dossier.no_checks": {
        "en": "No data checks were run.",
        "es": "No se ejecutó ninguna verificación de datos.",
    },
    "html.dossier.figures": {"en": "Figures (vision model)", "es": "Figuras (modelo de visión)"},
    "html.dossier.pdf_page": {"en": "PDF page {page}", "es": "Página {page} del PDF"},
    "html.dossier.consistent": {"en": "Consistent with text:", "es": "Coherente con el texto:"},
    "html.dossier.values": {"en": "values:", "es": "valores:"},
    "html.dossier.could_not_read": {"en": "Could not be read:", "es": "No se pudo leer:"},
    "html.dossier.no_figures": {
        "en": "No figure pages were found or read.",
        "es": "No se encontraron ni se leyeron páginas con figuras.",
    },
    "html.dossier.code": {"en": "Code (read, never run)", "es": "Código (leído, nunca ejecutado)"},
    "html.dossier.code_lines": {"en": "{file} lines {start}–{end}", "es": "{file} líneas {start}–{end}"},
    "html.dossier.location_not_verified_paren": {
        "en": "(location not verified)",
        "es": "(ubicación no verificada)",
    },
    "html.dossier.matches_methods": {"en": "matches methods:", "es": "coincide con los métodos:"},
    "html.dossier.no_code": {"en": "No code supplied.", "es": "No se aportó código."},
    "html.dossier.not_retrieved": {
        "en": "Could not be run or retrieved",
        "es": "No se pudo ejecutar ni obtener",
    },
    "html.dossier.web_context": {
        "en": "Web context (not used as the basis of any verdict)",
        "es": "Contexto web (no se usa como base de ningún veredicto)",
    },
    "html.dossier.no_web": {"en": "No web sources retrieved.", "es": "No se obtuvieron fuentes web."},
    "html.dossier.problems": {"en": "Problems", "es": "Problemas"},
    "html.dossier.location_not_verified": {"en": "Location not verified", "es": "Ubicación no verificada"},
    "html.dossier.problem_dropped": {
        "en": "({n} citation(s) dropped)",
        "es": "({n} cita(s) descartada(s))",
    },
    "html.dossier.no_problems": {"en": "No problems documented.", "es": "No se documentaron problemas."},
    "html.dossier.missing_information": {"en": "Missing information", "es": "Información que falta"},
    "html.dossier.none": {"en": "None.", "es": "Ninguna."},
    "html.dossier.suggested_corrections": {"en": "Suggested corrections", "es": "Correcciones sugeridas"},
    "html.dossier.paper_reports": {"en": "The paper reports", "es": "El artículo indica"},
    "html.dossier.source_gives": {"en": "an independent source gives", "es": "una fuente independiente da"},
    "html.dossier.no_suggestions": {
        "en": (
            "None (a correction is suggested only when a data check did not match and an "
            "independent source states the correct value)."
        ),
        "es": (
            "Ninguna (solo se sugiere una corrección cuando una verificación de datos no coincidió "
            "y una fuente independiente indica el valor correcto)."
        ),
    },
    "html.dossier.confidence": {"en": "Confidence:", "es": "Confianza:"},
    "html.dossier.no_recommendation": {
        "en": "No recommendation (the review did not complete).",
        "es": "Sin recomendación (la revisión no se completó).",
    },
    # --- HTML: index --------------------------------------------------------------------------
    "html.index.title": {"en": "Collection review", "es": "Revisión de la colección"},
    "html.index.meta": {
        "en": "{ok} reviewed · {failed} failed · started {started}",
        "es": "{ok} revisados · {failed} fallidos · iniciada {started}",
    },
    "html.index.web_all_failed": {
        "en": "Every web context request failed (is Firecrawl running?). Web context is missing.",
        "es": (
            "Todas las peticiones de contexto web fallaron (¿está Firecrawl en marcha?). "
            "Falta el contexto web."
        ),
    },
    "html.index.external_all_failed": {
        "en": (
            "Every external search failed or returned nothing (are Firecrawl and SearXNG running, "
            "or is the search engine rate-limited?). Claims could be verified only against each "
            "paper's external/ documents, so a paper without them has no “Supported” claim."
        ),
        "es": (
            "Todas las búsquedas externas fallaron o no devolvieron nada (¿están Firecrawl y SearXNG "
            "en marcha, o el buscador está limitando las peticiones?). Las afirmaciones solo se "
            "pudieron verificar con los documentos de external/ de cada artículo, así que un "
            "artículo sin ellos no tiene ninguna afirmación “Respaldada”."
        ),
    },
    "html.index.web_disabled": {
        "en": (
            "Web search was disabled for this run (--no-web): claims are verified only against "
            "documents in each paper's external/ folder."
        ),
        "es": (
            "La búsqueda web se desactivó en esta ejecución (--no-web): las afirmaciones solo se "
            "verifican con los documentos de la carpeta external/ de cada artículo."
        ),
    },
    "html.index.papers": {"en": "Papers", "es": "Artículos"},
    "html.index.th_paper": {"en": "Paper", "es": "Artículo"},
    "html.index.th_status": {"en": "Status", "es": "Estado"},
    "html.index.th_recommendation": {"en": "Recommendation", "es": "Recomendación"},
    "html.index.th_verdicts": {"en": "Verdicts", "es": "Veredictos"},
    "html.index.summary": {"en": "Collection summary", "es": "Resumen de la colección"},
    "html.index.compared": {"en": "Compared papers:", "es": "Artículos comparados:"},
    "html.index.none": {"en": "none", "es": "ninguno"},
    "html.index.conflicts": {
        "en": "Conflicting findings across papers",
        "es": "Hallazgos contradictorios entre artículos",
    },
    "html.index.no_conflicts": {"en": "No conflicts found.", "es": "No se encontraron contradicciones."},
    "html.index.shared_data": {
        "en": "Studies that share the same data",
        "es": "Estudios que comparten los mismos datos",
    },
    "html.index.no_shared_data": {
        "en": "No shared data found.",
        "es": "No se encontraron datos compartidos.",
    },
    "html.index.further_evidence": {"en": "Further evidence needed", "es": "Evidencia adicional necesaria"},
    "html.index.web_context": {
        "en": "Web context (follow-up literature)",
        "es": "Contexto web (literatura posterior)",
    },
    "html.index.run": {"en": "Run", "es": "Ejecución"},
    "html.index.duration": {"en": "Duration", "es": "Duración"},
    "html.index.default_provider": {"en": "Default provider", "es": "Proveedor por defecto"},
    "html.index.stages": {"en": "Stages", "es": "Etapas"},
    "html.index.other_stages_default": {
        "en": "every other stage: default",
        "es": "las demás etapas: por defecto",
    },
    "html.index.all_stages_default": {"en": "all stages: default", "es": "todas las etapas: por defecto"},
    "html.index.llm_calls": {"en": "LLM calls", "es": "Llamadas al LLM"},
    "html.index.tokens": {"en": "Tokens", "es": "Tokens"},
    "html.index.tokens_value": {
        "en": "{input} input · {output} output",
        "es": "{input} de entrada · {output} de salida",
    },
    "html.index.tokens_not_reported": {
        "en": "not reported by the provider",
        "es": "el proveedor no los informa",
    },
    "html.index.calls_by_provider": {"en": "Calls by provider", "es": "Llamadas por proveedor"},
    "html.index.calls": {"en": "{n} calls", "es": "{n} llamadas"},
    "html.index.firecrawl_calls": {"en": "Firecrawl calls", "es": "Llamadas a Firecrawl"},
    "html.index.web_disabled_short": {"en": "(web disabled)", "es": "(web desactivada)"},
    "html.index.external_searches": {"en": "External searches", "es": "Búsquedas externas"},
}

# Spanish display labels for enum values. English shows the value with "_" as a space (today's text).
_ES_LABELS: dict[str, str] = {
    # Verdict
    "Supported": "Respaldada",
    "Partially supported": "Parcialmente respaldada",
    "Not supported": "No respaldada",
    "Not independently verified": "No verificada de forma independiente",
    "Cannot be assessed": "No evaluable",
    # Recommendation
    "Accept": "Aceptar",
    "Minor revision": "Revisión menor",
    "Major revision": "Revisión mayor",
    "Reject": "Rechazar",
    # Confidence
    "High": "Alta",
    "Medium": "Media",
    "Low": "Baja",
    # YesNo
    "yes": "sí",
    "no": "no",
    "unclear": "incierto",
    # Stance
    "supports": "respalda",
    "contradicts": "contradice",
    "neutral": "neutral",
    # CitationKind (also file roles "paper", "code", "external")
    "paper": "artículo",
    "figure": "figura",
    "data_check": "verificación de datos",
    "code": "código",
    "external": "externo",
    "web": "web",
    # Dossier.status, FileStatus.status, check, external and web source statuses
    "ok": "correcto",
    "failed": "fallido",
    "verified": "verificado",
    "read": "leído",
    "not_run": "no ejecutado",
    "not_read": "no leído",
    "match": "coincide",
    "approximate": "aproximado",
    "mismatch": "no coincide",
    "computed": "calculado",
    "invalid": "no válida",
    "error": "error",
    "excluded": "excluida",
    "unavailable": "no disponible",
    "not_retrieved": "no obtenida",
    "skipped": "omitida",
    # ExternalSource.origin
    "local": "local",
    # FileRole
    "supplement": "suplemento",
    "correction": "corrección",
    "data": "datos",
    "documentation": "documentación",
    "readme": "readme",
    "other": "otro",
}

_LABELS: dict[Language, dict[str, str]] = {
    "en": {value: value.replace("_", " ") for value in _ES_LABELS},
    "es": _ES_LABELS,
}

_SECTIONS: dict[Language, tuple[str, ...]] = {
    "en": (
        "1. Summary",
        "2. Main claims",
        "3. Evidence check",
        "4. Data and code check",
        "5. Reporting gaps",
        "6. Questions for the authors",
        "7. Recommendation",
    ),
    "es": (
        "1. Resumen",
        "2. Afirmaciones principales",
        "3. Verificación de la evidencia",
        "4. Verificación de datos y código",
        "5. Carencias de la publicación",
        "6. Preguntas para los autores",
        "7. Recomendación",
    ),
}

_KIND_LABELS: dict[Language, dict[str, str]] = {
    "en": {
        "extract": "extract from the publication (recomputation only)",
        "author": "author data",
        "documentation": "documentation",
        "unknown": "unknown kind (not in sources.csv)",
    },
    "es": {
        "extract": "extracto de la publicación (solo recálculo)",
        "author": "datos de los autores",
        "documentation": "documentación",
        "unknown": "tipo desconocido (no está en sources.csv)",
    },
}


def t(language: Language, key: str, **params: object) -> str:
    """The catalog sentence ``key`` in ``language``; an unknown key is a programming error (KeyError)."""
    return _TEXT[key][language].format(**params)


def label(language: Language, value: str) -> str:
    """The display label of an enum value; an unknown value is shown as itself."""
    return _LABELS[language].get(value, value)


_WEB_PURPOSES_ES = {
    "code repository": "repositorio de código",
    "linked supplement": "suplemento enlazado",
    "corrections/retractions search": "búsqueda de correcciones o retractaciones",
}
_FOLLOW_UP = "follow-up studies for "


def web_purpose(language: Language, purpose: str) -> str:
    """The display text of a web source's purpose (``WebSource.purpose`` stays English: prompts use it)."""
    if language == "en":
        return purpose
    if purpose.startswith(_FOLLOW_UP):
        return f"estudios de seguimiento de {purpose[len(_FOLLOW_UP) :]}"
    return _WEB_PURPOSES_ES.get(purpose, purpose)


def sections(language: Language) -> tuple[str, ...]:
    """The seven dossier section titles."""
    return _SECTIONS[language]


def kind_labels(language: Language) -> dict[str, str]:
    """Display labels for the data-file kinds."""
    return dict(_KIND_LABELS[language])


__all__ = ["LANGUAGES", "Language", "kind_labels", "label", "sections", "t"]
