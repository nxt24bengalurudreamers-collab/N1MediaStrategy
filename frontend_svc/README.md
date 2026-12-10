# frontend_svc (container, localhost:5190)

The web UI: sign-in, the Strategy and Optimization tabs (upload, stages, AI output, review and approval chat, approval,
download) and the Admin tab for admins. React 18 and Vite 5.

- Start: `frontend_svc\run_frontend.bat` (or `start.bat`). Settings: `frontend_svc\.env` (ports only).
- The dev server proxies `/api/platform`, `/api/strategy` and `/api/optimization` to their containers (see `vite.config.js`).
- Folders: `src/` (app, pages, components, api client, state, styles), `tests/` (`npm test`), `doc/` (screens), `public/` (icon).
- Build check: `npx vite build`. Tests: `npm test`.
