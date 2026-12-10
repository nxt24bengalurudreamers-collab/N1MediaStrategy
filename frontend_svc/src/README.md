# src

- `main.jsx` and `App.jsx`: start-up, login state, the tab bar and the environment switcher.
- `api/`: the API client. `pages/`: one module per tab. `components/`: the building blocks (upload, stages, plan
  output, review and approval chat, approval pop-up, feedback, admin panels).
- `state/useRunState.js`: polls a run, keeps its stages, plan and versions. `styles/`: the stylesheet.
- `format.js`: display helpers (tested in `tests/`).
