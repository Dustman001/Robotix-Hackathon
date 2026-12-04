// Configuration page. Keys are sent to the server and never displayed back in full.
"use strict";

(() => {
  const NAMES = { anthropic: "Anthropic (Claude)", openai: "OpenAI (GPT)", google: "Google (Gemini)" };
  const providersEl = document.getElementById("providers");
  const priorityEl = document.getElementById("priority-list");
  const activeLabel = document.getElementById("active-label");
  const errorEl = document.getElementById("config-error");
  const cliStatus = document.getElementById("cli-status");
  let view = null;
  let order = [];

  function el(tag, opts = {}, children = []) {
    const node = document.createElement(tag);
    if (opts.className) node.className = opts.className;
    if (opts.text !== undefined) node.textContent = opts.text;
    if (opts.attrs) for (const [k, v] of Object.entries(opts.attrs)) node.setAttribute(k, v);
    for (const child of children) if (child) node.appendChild(child);
    return node;
  }

  function showError(message) {
    errorEl.textContent = message;
    errorEl.hidden = !message;
  }

  function detail(body, status) {
    if (body && typeof body.detail === "string") return body.detail;
    if (body && Array.isArray(body.detail) && body.detail.length) return body.detail[0].msg;
    return `Error ${status}`;
  }

  async function call(method, url, payload) {
    const resp = await fetch(url, {
      method,
      headers: payload ? { "Content-Type": "application/json" } : {},
      body: payload ? JSON.stringify(payload) : undefined,
    });
    const body = await resp.json().catch(() => null);
    if (!resp.ok) throw new Error(detail(body, resp.status));
    return body;
  }

  function statusChip(p) {
    if (!p.configured) return el("span", { className: "badge", text: "sin clave" });
    if (p.valid) return el("span", { className: "badge ok", text: "válida" });
    return el("span", { className: "badge pending", text: "sin probar" });
  }

  function renderProvider(name, p) {
    const keyInput = el("input", {
      attrs: { type: "password", autocomplete: "off", placeholder: p.configured ? "Nueva clave (opcional)" : "Clave de API", "aria-label": `Clave de ${NAMES[name]}` },
    });
    let modelInput;
    if (p.models.length) {
      modelInput = el("select", { attrs: { "aria-label": "Modelo" } }, [
        el("option", { text: "— elija un modelo —", attrs: { value: "" } }),
        ...p.models.map((m) => {
          const opt = el("option", { text: m, attrs: { value: m } });
          if (m === p.model) opt.selected = true;
          return opt;
        }),
      ]);
    } else {
      modelInput = el("input", { attrs: { type: "text", placeholder: "Modelo (pruebe la clave para ver la lista)", "aria-label": "Modelo" } });
      if (p.model) modelInput.value = p.model;
    }
    const result = el("p", { className: "muted", attrs: { "aria-live": "polite" } });

    const save = el("button", { text: "Guardar", attrs: { type: "button" } });
    save.addEventListener("click", async () => {
      showError("");
      const payload = {};
      if (keyInput.value.trim()) payload.api_key = keyInput.value.trim();
      if (modelInput.value) payload.model = modelInput.value;
      if (!Object.keys(payload).length) {
        result.textContent = "Nada que guardar.";
        return;
      }
      try {
        render(await call("PUT", `/api/config/providers/${name}`, payload));
      } catch (err) {
        showError(err.message);
      }
    });

    const test = el("button", { text: "Probar", attrs: { type: "button", class: "secondary" } });
    test.addEventListener("click", async () => {
      showError("");
      result.textContent = "Probando…";
      const payload = keyInput.value.trim() ? { api_key: keyInput.value.trim() } : {};
      try {
        const body = await call("POST", `/api/config/providers/${name}/test`, payload);
        if (body.ok) {
          render(body.view);
          if (payload.api_key) {
            // Typed but unsaved key: show the result without saving it.
            const card = document.getElementById(`provider-${name}`);
            card.querySelector(".muted").textContent = `Clave válida: ${body.models.length} modelos. Pulse Guardar para usarla.`;
          }
        } else {
          result.textContent = `Error: ${body.error}`;
        }
      } catch (err) {
        result.textContent = `Error: ${err.message}`;
      }
    });

    const remove = el("button", { text: "Eliminar", attrs: { type: "button", class: "danger" } });
    remove.disabled = !p.configured;
    remove.addEventListener("click", async () => {
      showError("");
      try {
        render(await call("DELETE", `/api/config/providers/${name}`));
      } catch (err) {
        showError(err.message);
      }
    });

    return el("div", { className: "panel provider-card", attrs: { id: `provider-${name}` } }, [
      el("div", { className: "card-head" }, [el("h2", { text: NAMES[name] }), statusChip(p)]),
      el("p", { text: p.configured ? `Clave guardada: ${p.key_masked}` : "Sin clave guardada." }),
      el("label", { text: "Clave de API" }),
      keyInput,
      el("label", { text: "Modelo" }),
      modelInput,
      el("div", { className: "form-row" }, [save, test, remove]),
      result,
    ]);
  }

  function renderPriority() {
    priorityEl.replaceChildren(
      ...order.map((name, i) => {
        const up = el("button", { text: "↑", attrs: { type: "button", "aria-label": `Subir ${NAMES[name]}`, class: "secondary" } });
        const down = el("button", { text: "↓", attrs: { type: "button", "aria-label": `Bajar ${NAMES[name]}`, class: "secondary" } });
        up.disabled = i === 0;
        down.disabled = i === order.length - 1;
        up.addEventListener("click", () => move(i, -1));
        down.addEventListener("click", () => move(i, 1));
        return el("li", {}, [el("span", { text: NAMES[name] }), up, down]);
      }),
    );
  }

  function move(i, delta) {
    const j = i + delta;
    [order[i], order[j]] = [order[j], order[i]];
    renderPriority();
  }

  document.getElementById("save-priority").addEventListener("click", async () => {
    showError("");
    try {
      render(await call("PUT", "/api/config/priority", { order }));
    } catch (err) {
      showError(err.message);
    }
  });

  function render(newView) {
    view = newView;
    order = [...view.priority];
    activeLabel.textContent = view.active.label;
    providersEl.replaceChildren(...Object.keys(NAMES).map((n) => renderProvider(n, view.providers[n])));
    renderPriority();
  }

  async function loadCliStatus() {
    try {
      const s = await call("GET", "/api/config/cli-status");
      const parts = [s.installed ? `instalado (${s.version || "?"})` : "no instalado", s.logged_in ? "sesión iniciada" : "sin sesión"];
      cliStatus.textContent = `${parts.join(" · ")}${s.message && s.message !== "listo" ? ` — ${s.message}` : ""}`;
      cliStatus.className = `badge ${s.installed && s.logged_in ? "ok" : "error"}`;
    } catch (err) {
      cliStatus.textContent = `no disponible: ${err.message}`;
      cliStatus.className = "badge error";
    }
  }

  call("GET", "/api/config").then(render).catch((err) => showError(err.message));
  loadCliStatus();
})();
