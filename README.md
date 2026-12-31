# KushoQA

Autonomous QA orchestration, action recording, self-healing execution, and requirement validation powered by Playwright, FastAPI, and Gemini.

## Project Structure

- `agents/` — AI agents for data generation (`data_generator.py`), intent extraction (`intent_extractor.py`), self-healing recovery (`recovery_agent.py`), memory (`memory_agent.py`), and requirement parsing (`requirement_agent.py`)
- `api/` — FastAPI backend server (`api/main.py`)
- `database/` — JSON-based persistence (`database/db.json`, `database/db_utils.py`)
- `orchestrator.py` — Unified test orchestrator (`UnifiedTestOrchestrator`)
- `recorder/` — Browser action recorder (`recorder/action_recorder.py`)
- `validator/` — Requirement validation engine (`validator/requirement_validator.py`)
- `ui/` — Web dashboard (`ui/index.html`, `ui/app.js`, `ui/style.css`)
- `tests/` — End-to-end test suite (`tests/run_e2e_tests.py`)
- `main.py` — CLI entrypoint

## Setup

1. Create and activate the virtual environment, then install dependencies.
2. Configure your Gemini API key in `.env`.

## Running

Start the FastAPI backend and dashboard:
```bash
uvicorn api.main:app --reload
```

Run the end-to-end test suite:
```bash
python tests/run_e2e_tests.py
```
