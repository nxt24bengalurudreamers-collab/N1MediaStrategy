# config (strategy)

Configuration read by the strategy code. Its path is set by the `CHANNEL_MIX_PRIORS_FILE` environment variable (default `strategy_svc/config/channel_mix_priors.json`).

## What is here

- `channel_mix_priors.json`: the demo channel-mix priors. Per objective, the default share for social, programmatic and search, and the channel that leads. Also the proposed line-item defaults for social and search (platform, type, KPI name and target, frequency cap), the projection rate ranges, and the channel labels. The pipeline loads this file in the extracting stage and stores it with the run. The offline responder and the observed layer read the same values.

## Status

These are demo assumptions. They are labelled `AS-01`, `AS-02` and `AS-03` in the plan. Replace them with the SME playbook split rules (question Q-058) before any real use.

## What does not go here

- Client-specific rates (these come from the brief).
- Secrets.
- Settings read by the platform (see `platform_svc/config/`).
