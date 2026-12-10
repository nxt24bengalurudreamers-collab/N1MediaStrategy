# services

`pipeline.py`: `run_pipeline` runs the stages in order: extracting data, building pivots, analysing (then one row into `optimization_run_summary`), calling the LLM, parsing its output (one repair retry), validating and saving. `prepare_params` reads the window and horizon.

`chat.py`: `run_chat` answers a planner message in the four layers and regenerates the plan only when a change is asked for.

`assembly.py`: builds the reference facts, and wraps the model body in the plan document (code sets from amounts, change percent, envelope, budget totals, observed and analysed layers).

`checks.py`: grounding, tracking first, step size (G-10), budget, and warnings.

`payload.py`: the JSON the model receives, and the prompt reader.

`mock_responder.py`: deterministic offline responder used when `LLM_PROVIDER=mock`.
