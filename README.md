# Last Call

[The interactive demo](docs/index.html) needs no credentials or build step. Open the first Search row on each side of Fall back. The missing candidate is the bug.

The first selection is a Sentry sample with 10 verified journeys and 44 spans. The other five choices replay the separate 50-run local experiment. The film is docs/last-call.mp4 with English captions in docs/captions.vtt. Some browsers block external caption files when opening HTML directly from disk. A local HTTP preview supports those tracks.

## Reproduce

Use Python 3.11+ and Ollama with llama3.2:1b installed. The original run used Python 3.13.1, Ollama 0.24.0 and model layer 74701a8c35f6. Start Ollama locally on its default port. Run from this directory in a fresh virtual environment.

    python -m pip install -r requirements.txt
    ollama pull llama3.2:1b
    python -m unittest -v
    python agent.py --repeat 5 --output local.js

The default transport records actual SDK envelopes in memory and checks trace separation, parentage, child IDs and AI attributes. It never sends telemetry to Sentry. Use a separate output file to preserve the baseline. To refresh the replay after reviewing the results, replace docs/runs.js with the new file. Serve only docs/ if publishing.

## Live evidence

Set SENTRY_DSN privately in the process environment to the challenge project's public ingestion DSN. Never include credentials in the web app. The following command sends synthetic agent spans using the SDK's network transport.

    python agent.py --send --repeat 1 --output live.js

To match the submitted evidence settings, set RAIL_LOW_MEMORY=1 before running the live sample. This uses CPU inference with a 512-token context and memory mapping. Leave the flag unset for the original 50-run benchmark. The SDK traces every challenge run and samples 10% when LAST_CALL_ENV is production. The film and demo only read precomputed data.

Look for environment challenge, agent Last Call, and experiment.variant wall vs instant. In Agent Activity compare find_connections results, chat usage and hold_train results. In a private folder, save live.js together with one JSON file per trace from the following command, naming each file with its full trace ID and a .json suffix.

    sentry trace view ORG/PROJECT/TRACE_ID --json

Run `python verify.py PRIVATE_FOLDER` in a separate copy of this project. It rewrites docs/proof/verified.csv after matching the ten traces to the local record. Keep full raw exports private. Sentry can show logs before the trace tree finishes indexing.

The warm-up is outside the experiment. Each case runs both variants, alternating order by case and replicate. Temperature 0, seed 42, constrained JSON, 2048 context, 32 generation cap. No network ticketing, payments or real passenger data. Tests cover 3 zones × 8,760 hourly samples × 4 intervals plus the five fixtures. The selected cases intentionally overrepresent offset transitions. They measure the defect, not its prevalence.


