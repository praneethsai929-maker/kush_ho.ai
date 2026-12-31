# KushoQA

An autonomous, self-healing QA testing and validation platform powered by **Playwright**, **FastAPI**, **LangChain**, and **Google Gemini** (`gemini-3.5-flash`).

KushoQA records browser workflows, executes them against live web applications, automatically heals broken selectors, remediates test data constraints (such as duplicate email errors), and validates outcomes against natural-language business requirements.

---

## Key Capabilities

- **Self-Healing Execution (`RecoveryAgent` + `MemoryAgent`)**: Detects missing or changed DOM selectors during test execution, uses Gemini to locate the intended element in the live DOM, and caches healed selectors in persistent memory for future runs.
- **Autonomous Test Data Remediation (`DataGenerationAgent`)**: Detects form validation and uniqueness constraints (e.g., duplicate email registration) and dynamically generates valid replacement test data.
- **3-Level Validation Engine (`RequirementValidator`)**:
  - **Level 1 — UI Assertions**: Checks for HTTP/server error states (`404 Not Found`, `500 Internal Server Error`) in the rendered page.
  - **Level 2 — Business Rules Validation**: Scrapes numeric/DOM variables from the page and evaluates parsed formulas and conditional rules.
  - **Level 3 — Semantic Validation**: Uses Gemini structured output to verify whether the final page state semantically satisfies the business requirement.
- **Action Recorder (`recorder/action_recorder.py`)**: Captures user interactions in the browser and extracts step intents.
- **Web Dashboard (`ui/`)**: Interactive UI for managing workflows, parsing requirements, triggering live test runs, viewing real-time execution logs, inspecting screenshots, and browsing healed selector memory.
- **Built-in Mock E-Commerce App (`/mock-app`)**: Integrated FastAPI mock application with configurable failure modes (e.g., selector drift, duplicate registration, checkout/discount bugs) for end-to-end testing.

---

## Project Structure

```text
kusho/
├── agents/
│   ├── data_generator.py       # Generates replacement test data on constraint errors
│   ├── intent_extractor.py     # Extracts human-readable intent from recorded actions
│   ├── memory_agent.py         # Persists and recalls healed selectors & generated data
│   ├── recovery_agent.py       # Heals broken selectors using live DOM inspection
│   └── requirement_agent.py    # Parses natural-language requirements into structured rules
├── api/
│   └── main.py                 # FastAPI backend, dashboard serving, and /mock-app routes
├── database/
│   ├── db.json                 # JSON database for workflows, requirements, reports, memory
│   └── db_utils.py             # Database read/write helpers
├── recorder/
│   └── action_recorder.py      # Playwright-based browser action recorder
├── validator/
│   └── requirement_validator.py # 3-level validation engine (UI, rules, semantic)
├── ui/
│   ├── index.html              # Web dashboard
│   ├── app.js                  # Frontend logic
│   └── style.css               # Dashboard styling
├── tests/
│   └── run_e2e_tests.py        # Integrated E2E test suite
├── orchestrator.py             # UnifiedTestOrchestrator coordinating execution & healing
├── main.py                     # Standalone Gemini/LangSmith CLI check
└── .gitignore
```

---

## API Endpoints

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/api/workflows` | List saved test workflows |
| `POST` | `/api/workflows/save` | Save or update a workflow |
| `POST` | `/api/record` | Launch browser recorder for a workflow |
| `POST` | `/api/requirements/parse` | Parse natural-language requirements into rules |
| `GET` | `/api/requirements` | Retrieve stored requirements and rules |
| `POST` | `/api/execute` | Start a live workflow execution |
| `GET` | `/api/active-run/{run_id}` | Poll live execution status and logs |
| `GET` | `/api/reports` | List execution reports |
| `GET` | `/api/memory` | View healed selectors and generated data memory |
| `GET/POST` | `/api/mock-app/settings` | Configure mock app test/chaos settings |
| `GET/POST` | `/mock-app/*` | Built-in mock e-commerce app routes |

---

## Setup

1. **Activate the virtual environment** (or create one with Python 3.12+):
   ```bash
   # Windows
   venv\Scripts\activate
   ```
2. **Configure environment variables** in `.env`:
   ```env
   GEMINI_API_KEY=your_gemini_api_key_here
   ```

---

## Running

### Start the FastAPI Backend & Dashboard
```bash
uvicorn api.main:app --reload
```
Then open `http://localhost:8000` in your browser.

### Run the End-to-End Test Suite
```bash
python tests/run_e2e_tests.py
```
The E2E suite starts the FastAPI server, initializes `database/db.json`, and runs automated scenarios against `/mock-app`.
