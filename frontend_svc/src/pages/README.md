# pages

One module per tab: `StrategyPage.jsx` (Strategy), `OptimizationPage.jsx` (Optimization) and `AdminPage.jsx`
(Admin, admins only). Each page is a thin wrapper that picks the shared workspace or admin panel and passes the
active environment. The layout and behaviour are described in `doc/screens.md`.
