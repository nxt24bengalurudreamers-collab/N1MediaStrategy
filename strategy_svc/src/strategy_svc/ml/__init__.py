"""ML timing forecast for the strategy service (doc/architecture/20_ml_timing_forecast_v1.md).

Three regressors (LightGBM, random forest, a small neural network) learn a KPI index from synthetic campaign history.
The forecast tool scores candidate start dates near the brief's planned start, and ranks day of week, daypart, device,
gender, age band and geography. The result goes to the strategy model as evidence (deterministic pipeline, decision
D-097); the same function is exposed as a tool spec for later model-driven calls.
"""
