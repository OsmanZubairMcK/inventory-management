# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

Factory Inventory Management System Demo with GitHub integration - Full-stack application with Vue 3 frontend, Python FastAPI backend, and in-memory mock data (no database).

> ⚠️ **This repository and any fork you create are PUBLIC.** Do not commit credentials, internal hostnames, or private registry URLs. `client/.npmrc` pins the public npm registry and `client/package-lock.json` is gitignored to prevent locally-configured registries from leaking into commits — leave both in place.

Directory-specific guidance also lives in `client/CLAUDE.md` (Vue patterns) and `server/CLAUDE.md` (FastAPI patterns).

## Critical Tool Usage Rules

### Subagents
Use the Task tool with these specialized subagents for appropriate tasks:

- **vue-expert**: Use for Vue 3 frontend features, UI components, styling, and client-side functionality
  - Examples: Creating components, fixing reactivity issues, performance optimization, complex state management
  - **MANDATORY RULE: ANY time you need to create or significantly modify a .vue file, you MUST delegate to vue-expert**
- **code-reviewer**: Use after writing significant code to review quality and best practices
- **security-auditor**: Use for security review of changed files
- **Explore**: Use for understanding codebase structure, searching for patterns, or answering questions about how components work
- **general-purpose**: Use for complex multi-step tasks or when other agents don't fit

### Skills
- **backend-api-test** skill: Use when writing or modifying tests in `tests/backend` directory with pytest and FastAPI TestClient

### MCP Tools
- **ALWAYS use GitHub MCP tools** (`mcp__github__*`) for ALL GitHub operations
  - Exception: Local branches only - use `git checkout -b` instead of `mcp__github__create_branch`
- **ALWAYS use Playwright MCP tools** (`mcp__playwright__*`) for browser testing
  - Test against: `http://localhost:3000` (frontend), `http://localhost:8001` (API)

## Stack
- **Frontend**: Vue 3 + Composition API + Vite 8 + vue-router + axios (port 3000). Node `^20.19.0 || >=22.12.0`
- **Backend**: Python 3.11+ FastAPI + Pydantic v2, managed with `uv` (port 8001)
- **Data**: JSON files in `server/data/` loaded once at import time by `server/mock_data.py`. Changes made at runtime don't persist, and JSON edits need a server restart.

## Commands

```bash
# Install
cd server && uv sync              # includes pytest dev deps
cd client && npm install

# Run both servers (macOS/Linux); stop with ./scripts/stop.sh
./scripts/start.sh

# Run individually
cd server && uv run python main.py   # API docs at http://localhost:8001/docs
cd client && npm run dev

# Production build
cd client && npm run build           # output: client/dist/
```

### Tests
Backend tests live in `tests/backend/`. Run them **from `server/`** so uv uses the server project's venv. `cd tests && uv run pytest`, as documented in `tests/README.md`, fails because `tests/` has no uv project. Pass `-c ../tests/pytest.ini` to pick up the pytest config.

```bash
cd server
uv run pytest -c ../tests/pytest.ini ../tests/backend                       # all
uv run pytest -c ../tests/pytest.ini ../tests/backend/test_inventory.py     # one file
uv run pytest -c ../tests/pytest.ini "../tests/backend/test_inventory.py::TestInventoryEndpoints::test_get_all_inventory"  # one test
```

`tests/backend/conftest.py` adds `server/` to `sys.path` and imports `main.app` directly, so the server doesn't need to be running. There are no frontend tests, linters, or type checking configured.

## Architecture

**Data flow**: Vue view → `useFilters()` → `client/src/api.js` → FastAPI → in-memory filtering → Pydantic `response_model` → raw data in refs (`allOrders`, `inventoryItems`) → derived data in computed properties.

**Filter system** (4 filters: Time Period, Warehouse, Category, Order Status):
- `client/src/composables/useFilters.js` keeps its refs at module scope, so every component shares one filter state. `getCurrentFilters()` maps `selectedLocation` → `warehouse` and `selectedPeriod` → `month`.
- `api.js` drops any filter whose value is `'all'` before building query params. The API base URL is hardcoded to `http://localhost:8001/api`, and there is no Vite proxy.
- `server/main.py` has two shared helpers: `apply_filters()` matches warehouse exactly and category/status case-insensitively, and `filter_by_month()` accepts either `YYYY-MM` or a quarter key like `Q1-2025` (from a hardcoded quarter→months map, 2025 only). Reuse both in new endpoints.

**i18n**: `client/src/composables/useI18n.js` provides `t('key.path')` from `client/src/locales/en.js` and `ja.js`. Locale is persisted in `localStorage` (`app-locale`) and also switches currency (en→USD, ja→JPY, see `client/src/utils/currency.js`). Any new UI string must be added to **both** locale files.

**Routing**: `client/src/main.js` defines routes for Dashboard, Inventory, Orders, Demand, Spending, Reports. `Backlog.vue` exists but isn't routed; backlog data appears on the Dashboard.

## API Endpoints
- `GET /api/inventory`, `/api/inventory/{id}` - Filters: warehouse, category
- `GET /api/orders`, `/api/orders/{id}` - Filters: warehouse, category, status, month
- `GET /api/dashboard/summary` - All filters
- `GET /api/demand`, `/api/backlog` - No filters
- `GET /api/spending/{summary,monthly,categories,transactions}`
- `GET /api/reports/quarterly`, `/api/reports/monthly-trends`

## Code Conventions
- Always document non-obvious logic changes with comments

## Common Issues
1. Use unique keys in v-for (not `index`) - use `sku`, `month`, etc.
2. Validate dates before `.getMonth()` calls
3. Update Pydantic models in `server/main.py` when changing JSON data structure
4. Inventory filters don't support month (no time dimension)
5. Revenue goals: $800K/month single, $9.6M YTD all months

## File Locations
- Views: `client/src/views/*.vue`; modals and shared UI: `client/src/components/`
- API Client: `client/src/api.js`
- Backend: `server/main.py` (models + routes), `server/mock_data.py` (loader), `server/generate_data.py` (data generator)
- Data: `server/data/*.json`
- Global styles: `client/src/App.vue`

## Design System
- Colors: Slate/gray (#0f172a, #64748b, #e2e8f0)
- Status: green/blue/yellow/red
- Charts: Custom SVG, CSS Grid for layouts
- No emojis in UI
