# Investigator

Aplicación web local que revisa un artículo científico, extrae sus hallazgos y busca en la web
evidencias que los respalden o contradigan. Cada evidencia muestra una cita que el programa
comprueba que aparece tal cual en la fuente (palabras completas, al menos cuatro), junto con la
frase completa de la fuente que la contiene; los veredictos sin citas verificadas se rebajan a
«evidencia insuficiente».

- Orquestación: LangGraph. Búsqueda: Firecrawl autoalojado. Interfaz: FastAPI + JavaScript.
- Modelos: Anthropic, OpenAI o Google si se configura una clave en **Configuración**; si no,
  Claude Code en modo headless (`claude -p`) con su sesión iniciada.

## Requisitos

- [uv](https://docs.astral.sh/uv/) y Python 3.12.
- Firecrawl en Docker escuchando en `http://localhost:3002`:
  `docker compose -f D:\firecrawl\docker-compose.yaml up -d`
  (en un arranque en frío ejecútelo dos veces: RabbitMQ tarda en pasar su healthcheck).
- Claude Code instalado y con sesión iniciada (`claude`, luego `/login`), o una clave de API.

## Uso

```bash
uv sync
uv run investigator
```

Abra <http://127.0.0.1:8765>, pegue el texto del artículo y pulse **Analizar**. En
**Configuración** puede guardar claves de API, probarlas, elegir modelo y ordenar los
proveedores. Las opciones del servidor (puerto, límites, URL de Firecrawl, modelo de Claude Code)
se leen de variables `INVESTIGATOR_*`; vea `.env.example`.

## Pruebas

```bash
uv run ruff check . && uv run ruff format --check . && uv run mypy
uv run pytest                                   # pruebas unitarias
uv run pytest -m integration tests/integration  # requiere Firecrawl y `claude` con sesión
```

La prueba de extremo a extremo consume uso real de Claude Code (≈ 11 llamadas).

## Límites

- Un solo usuario local: escucha solo en 127.0.0.1, sin inicio de sesión.
- Los análisis se guardan en memoria y se pierden al reiniciar.
- Las claves de API se guardan en texto plano en `data/settings.json` (excluido de git).
- Muchas editoriales bloquean el acceso automático; en ese caso se usa el fragmento del
  buscador («solo fragmento»).
- Sin un motor de búsqueda configurado, Firecrawl usa DuckDuckGo, que puede bloquear las
  búsquedas automáticas. Si un análisis termina sin fuentes para ningún hallazgo, la página lo
  advierte. Para búsquedas fiables, configure SearXNG en Firecrawl (`SEARXNG_ENDPOINT` en su `.env`).
