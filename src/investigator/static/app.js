// Analysis page. All server/LLM data is inserted with textContent / createElement only.
"use strict";

(() => {
  const VERDICTS = {
    supported: "Respaldado",
    contradicted: "Contradicho",
    mixed: "Mixto",
    insufficient: "Evidencia insuficiente",
  };
  const STANCES = { supports: "Respalda", contradicts: "Contradice" };
  const KINDS = { page: "página", snippet: "solo fragmento" };

  const form = document.getElementById("analysis-form");
  const textarea = document.getElementById("article-text");
  const counter = document.getElementById("char-counter");
  const button = document.getElementById("analyze-btn");
  const formError = document.getElementById("form-error");
  const inputSection = document.getElementById("input-section");
  const resultsSection = document.getElementById("results-section");
  const statusText = document.getElementById("status-text");
  const statusProvider = document.getElementById("status-provider");
  const statusCounts = document.getElementById("status-counts");
  const articleView = document.getElementById("article-view");
  const cardsEl = document.getElementById("cards");
  const findingsNote = document.getElementById("findings-note");
  const maxChars = Number(form.dataset.maxChars);

  let articleText = "";
  let source = null;
  const cards = new Map();
  let doneCount = 0;
  let totalFindings = 0;

  function el(tag, opts = {}, children = []) {
    const node = document.createElement(tag);
    if (opts.className) node.className = opts.className;
    if (opts.text !== undefined) node.textContent = opts.text;
    if (opts.attrs) for (const [k, v] of Object.entries(opts.attrs)) node.setAttribute(k, v);
    for (const child of children) if (child) node.appendChild(child);
    return node;
  }

  function safeUrl(url) {
    try {
      const parsed = new URL(url);
      return parsed.protocol === "http:" || parsed.protocol === "https:" ? parsed.href : null;
    } catch {
      return null;
    }
  }

  function showFormError(message) {
    formError.textContent = message;
    formError.hidden = false;
  }

  function errorDetail(body, fallback) {
    if (body && typeof body.detail === "string") return body.detail;
    if (body && Array.isArray(body.detail) && body.detail.length) return body.detail[0].msg || fallback;
    return fallback;
  }

  textarea.addEventListener("input", () => {
    counter.textContent = `${textarea.value.length.toLocaleString("es")} / ${maxChars.toLocaleString("es")} caracteres`;
  });

  form.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    formError.hidden = true;
    const text = textarea.value.trim();
    if (!text) {
      showFormError("Pegue el texto del artículo.");
      return;
    }
    button.disabled = true;
    try {
      const resp = await fetch("/analyses", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text }),
      });
      const body = await resp.json().catch(() => null);
      if (resp.status !== 202) {
        showFormError(errorDetail(body, `Error ${resp.status}`));
        button.disabled = false;
        return;
      }
      history.replaceState(null, "", `/?analysis=${encodeURIComponent(body.id)}`);
      showResults(text);
      connect(body.id);
    } catch (err) {
      showFormError("No se pudo contactar con el servidor.");
      button.disabled = false;
    }
  });

  function showResults(text) {
    articleText = text;
    inputSection.hidden = true;
    resultsSection.hidden = false;
    renderArticle([]);
  }

  // --- article with highlights ----------------------------------------------------------

  function renderArticle(findings) {
    articleView.replaceChildren();
    const spans = findings
      .filter((f) => f.quote_located && Array.isArray(f.span))
      .map((f) => ({ id: f.id, start: f.span[0], end: f.span[1] }))
      .sort((a, b) => a.start - b.start);
    let pos = 0;
    let lastMark = null;
    for (const s of spans) {
      if (s.start < pos) {
        // Overlaps the previous highlight: mention it there instead of nesting.
        if (lastMark) lastMark.title = `${lastMark.title}, ${s.id}`;
        continue;
      }
      articleView.appendChild(document.createTextNode(articleText.slice(pos, s.start)));
      const mark = el("mark", {
        text: articleText.slice(s.start, s.end),
        attrs: { "data-finding": s.id, title: `Hallazgo ${s.id}`, tabindex: "0" },
      });
      mark.addEventListener("click", () => focusCard(s.id));
      articleView.appendChild(mark);
      lastMark = mark;
      pos = s.end;
    }
    articleView.appendChild(document.createTextNode(articleText.slice(pos)));
  }

  function focusCard(id) {
    const card = cards.get(id);
    if (!card) return;
    card.root.scrollIntoView({ behavior: "smooth", block: "center" });
    card.root.classList.add("flash");
    setTimeout(() => card.root.classList.remove("flash"), 1200);
  }

  function focusMark(id) {
    const mark = articleView.querySelector(`mark[data-finding="${CSS.escape(id)}"]`);
    if (!mark) return;
    mark.scrollIntoView({ behavior: "smooth", block: "center" });
    mark.classList.add("flash");
    setTimeout(() => mark.classList.remove("flash"), 1200);
  }

  // --- cards -------------------------------------------------------------------------------

  function createCard(f) {
    const verdict = el("span", { className: "badge verdict pending", text: "En curso…" });
    const step = el("p", { className: "muted step", text: "Planificando búsquedas…" });
    const queries = el("ul", { className: "queries" });
    const details = el("details", {}, [el("summary", { text: "Búsquedas" }), queries]);
    const evidence = el("div", { className: "evidence" });
    const rationale = el("p", { className: "rationale" });
    const quoteNote = f.quote_located ? null : el("p", { className: "warning", text: "Cita no localizada en el texto" });
    const root = el("div", { className: "card", attrs: { id: `card-${f.id}` } }, [
      el("div", { className: "card-head" }, [el("span", { className: "fid", text: f.id }), verdict]),
      el("p", { className: "claim", text: f.claim }),
      el("p", { className: "muted", text: `Sección: ${f.section}` }),
      el("blockquote", { className: "article-quote", text: f.quote }),
      quoteNote,
      step,
      details,
      rationale,
      evidence,
    ]);
    root.addEventListener("click", (ev) => {
      if (ev.target.closest("a, summary")) return;
      focusMark(f.id);
    });
    cardsEl.appendChild(root);
    cards.set(f.id, { root, verdict, step, queries, evidence, rationale });
  }

  function renderEvidence(card, items, discarded) {
    card.evidence.replaceChildren();
    if (!items.length) {
      card.evidence.appendChild(el("p", { className: "muted", text: "Sin evidencias verificadas." }));
    }
    for (const e of items) {
      const href = safeUrl(e.url);
      const title = href
        ? el("a", { text: e.title || e.url, attrs: { href, target: "_blank", rel: "noopener noreferrer" } })
        : el("span", { text: e.title || e.url });
      const meta = [STANCES[e.stance] || e.stance, KINDS[e.kind] || e.kind].join(" · ");
      card.evidence.appendChild(
        el("div", { className: `evidence-item ${e.stance}` }, [
          el("div", {}, [el("span", { className: `badge stance ${e.stance}`, text: meta }), title]),
          el("blockquote", { text: e.quote }),
          el("p", { className: "muted", text: e.rationale }),
        ]),
      );
    }
    if (discarded) {
      card.evidence.appendChild(
        el("p", { className: "muted", text: `${discarded} cita(s) descartada(s) por no aparecer en la fuente.` }),
      );
    }
  }

  function updateStatus() {
    statusCounts.textContent = totalFindings ? `${doneCount} / ${totalFindings} hallazgos analizados` : "";
  }

  // --- events ------------------------------------------------------------------------------

  const handlers = {
    analysis_started(d) {
      statusText.textContent = "Extrayendo hallazgos…";
      statusProvider.textContent = d.label;
    },
    findings_extracted(d) {
      cards.clear();
      cardsEl.replaceChildren();
      doneCount = 0;
      totalFindings = d.findings.length;
      renderArticle(d.findings);
      for (const f of d.findings) createCard(f);
      findingsNote.hidden = !(d.capped || !d.findings.length);
      findingsNote.textContent = d.findings.length
        ? `Se analizan los ${d.findings.length} hallazgos principales.`
        : "No se encontraron hallazgos verificables.";
      statusText.textContent = d.findings.length ? "Buscando evidencias…" : "Sin hallazgos.";
      updateStatus();
    },
    queries_planned(d) {
      const card = cards.get(d.finding_id);
      if (!card) return;
      card.queries.replaceChildren(...d.queries.map((q) => el("li", { text: q })));
      card.step.textContent = "Buscando fuentes…";
    },
    sources_found(d) {
      const card = cards.get(d.finding_id);
      if (!card) return;
      const truncated = d.sources.some((s) => s.truncated) ? " (algunas recortadas)" : "";
      card.step.textContent = `${d.sources.length} fuente(s) encontrada(s)${truncated}. Evaluando…`;
    },
    evidence_assessed(d) {
      const card = cards.get(d.finding_id);
      if (card) renderEvidence(card, d.evidence, d.discarded);
    },
    finding_done(d) {
      const card = cards.get(d.finding_id);
      if (!card) return;
      card.verdict.textContent = VERDICTS[d.verdict] || d.verdict;
      card.verdict.className = `badge verdict ${d.verdict}`;
      card.rationale.textContent = d.rationale;
      card.step.hidden = true;
      doneCount += 1;
      updateStatus();
    },
    finding_error(d) {
      const card = cards.get(d.finding_id);
      if (!card) return;
      card.verdict.textContent = "Error";
      card.verdict.className = "badge verdict error";
      card.step.textContent = d.message;
      card.step.className = "error step";
      doneCount += 1;
      updateStatus();
    },
    analysis_done(d) {
      const c = d.counts;
      statusText.textContent =
        `Terminado: ${c.supported} respaldados, ${c.contradicted} contradichos, ` +
        `${c.mixed} mixtos, ${c.insufficient} con evidencia insuficiente` +
        (d.errors ? `, ${d.errors} con error.` : ".");
      if (d.search_warning) {
        statusText.append(" ", el("strong", { className: "warning", text: d.search_warning }));
      }
      close();
    },
    analysis_failed(d) {
      statusText.replaceChildren(
        el("span", { className: "error", text: `Error: ${d.message} ` }),
        el("a", { text: "Ir a Configuración", attrs: { href: "/config" } }),
      );
      close();
    },
  };

  function close() {
    if (source) source.close();
    source = null;
  }

  function connect(id) {
    close();
    source = new EventSource(`/analyses/${encodeURIComponent(id)}/events`);
    for (const [type, handler] of Object.entries(handlers)) {
      source.addEventListener(type, (ev) => handler(JSON.parse(ev.data)));
    }
    source.onerror = () => {
      if (source && source.readyState === EventSource.CLOSED) {
        statusText.textContent = "Conexión perdida. Recargue la página para continuar.";
      }
    };
  }

  async function resume(id) {
    const resp = await fetch(`/analyses/${encodeURIComponent(id)}`);
    if (!resp.ok) {
      history.replaceState(null, "", "/");
      showFormError("El análisis ya no está disponible.");
      return;
    }
    const snap = await resp.json();
    showResults(snap.article);
    connect(id);
  }

  const params = new URLSearchParams(location.search);
  if (params.get("analysis")) resume(params.get("analysis"));
})();
