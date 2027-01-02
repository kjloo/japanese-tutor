# Server tests

| Directory | What it tests | Naming | Needs | Run |
| --- | --- | --- | --- | --- |
| `unit/` | One `app/` file in isolation; other layers are mocked | Mirrors `app/`: `app/service/llm/llm_service.py` -> `unit/service/llm/test_llm_service.py` | Nothing | `make server/test/unit` |
| `functional/` | Several modules together in-process, e.g. an HTTP route through its service to a file | `test_<feature>_api.py` / `test_<flow>.py` | Nothing | `make server/test/functional` |
| `integration/` | Code against real infrastructure (MongoDB via testcontainers) | `test_<component>.py` | Docker | `make server/test/integration` |

- `make server/test` runs everything. Pass pytest arguments with `ARGS`, e.g.
  `make server/test ARGS="-k anki"` or
  `make server/test ARGS=tests/unit/service/llm/test_llm_service.py`.
- Shared fixtures: `conftest.py` (FastAPI `client`) and `integration/conftest.py`
  (`mongo_test` ephemeral Testcontainers instance).
- Pytest forces `ENV=testing`, so an ignored machine-local
  `server/app/resources/config-local.yaml` is not loaded in local or CI test
  runs. Environment variables still override individual service endpoints.
- A unit test that needs more than one `app/` file working for real belongs in
  `functional/`; one that needs Docker belongs in `integration/`.
