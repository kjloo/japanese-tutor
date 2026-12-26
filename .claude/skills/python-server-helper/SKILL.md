version: 1.0

skill_name: python-server-helper

### Description
Server code generator for FastAPI architecture following project patterns. Automates implementation of:
- New API routes with proper router registration
- Service layer implementations
- Form validation classes extending BaseForm
- Repository pattern data access
- Dependency injection setups
- Error handling patterns

### Generator Capabilities
1. **Route Creation**: Automatic APIRouter registration
2. **Service Generation**: Business logic implementation
3. **Form Handling**: Validation class creation
4. **Test Scaffolding**: Unit test templates with mocks
5. **Dependency Management**: Injected services

### Guidelines
- Always extend BaseForm for validation
- Use repository pattern for data access
- Commit business logic to service layer
- Register routers in app_module.py via `app.include_router`
- Include mocks in tests
- When changing Python files, validate with `make server/test`
- Never use raw `print()`. Use `logger` from `app.module.logging_module`:
  debug for diagnostics, info for significant normal events, warning for
  unexpected recoverable conditions, and error for failed operations.

### Server Package Layout
- `main.py` – FastAPI app bootstrap, router registration, and the Socket.IO ASGI wrapper.
- `controller` – APIRouter modules exposing HTTP endpoints.
- `form` – Validation classes extending `BaseForm`.
- `service` – Business‑logic layer called by controllers.
- `repository` – Data‑access layer (MongoDB) used by services.
- `mapper` – Functions translating between domain objects and JSON/Mongo formats.
- `model` – Domain model definitions.
- `gateway` – Clients for external systems (`anki`, `llm`, `speech`).
- `module` – App wiring: config (`module/config/`), logging, database, sockets, providers.
- `serde` – JSON encoding and responses.
- `util` – Shared exceptions and TTS path helpers.

#### Router Registration
`server/app/main.py` imports `register_all_blueprints(app)` from `app/module/app_module.py`, which imports each router from `app/controller/*` and registers them via `app.include_router`.

```python
import socketio

from app.module.app_module import app, register_all_blueprints
from app.module.socket_module import socketio as socket_module

register_all_blueprints(app)

app = socketio.ASGIApp(socket_module.server, other_asgi_app=app)
```

#### Form Structure
All form classes inherit from `BaseForm` (defined in `app/form/base_form.py`). Sub‑folders under `app/form`:
- `anki` – Anki card and settings forms
- `frequency` – Frequency analysis forms
- `llm` – LLM chat and voice description forms
- `speech` – TTS generation form

Example form class:

```python
from app.form.base_form import BaseForm

class ExampleForm(BaseForm):
    field: str
```

#### Socket Events
`app/module/socket_module.py` exposes `socketio`, a sync facade over
`socketio.AsyncServer(async_mode="asgi")`. Services may call `socketio.emit()`
from worker threads; emits are scheduled on the ASGI event loop captured
during the FastAPI lifespan.

### Example Code & Golden Files
Below are reference implementations (golden files) that illustrate how the core components are structured. Use them as templates when generating new modules.

- **Application bootstrap** – `server/app/main.py`
  ```python
  import socketio

  from app.module.app_module import app, register_all_blueprints
  from app.module.socket_module import socketio as socket_module

  # Register all routers (routes) with the FastAPI app
  register_all_blueprints(app)

  # Wrap FastAPI with the Socket.IO ASGI app
  app = socketio.ASGIApp(socket_module.server, other_asgi_app=app)
  ```
- **Router registration helper** – `server/app/module/app_module.py`
  Shows how each router is imported and registered.

- **Route example** – `server/app/controller/word_controller.py`
  ```python
  from fastapi import APIRouter
  from app.service import word_service

  word_routes = APIRouter(prefix="/api/word", tags=["word"])

  @word_routes.post("/ignore-list/sync")
  def sync_ignore_list(payload: dict) -> dict:
      word_service.update_from_anki(payload.get("deck_id"), payload.get("field_name"))
      return {"ignore_list": word_service.update_from_file()}
  ```
- **Base form definition** – `server/app/form/base_form.py`
  ```python
  from abc import ABC, abstractmethod

  class BaseForm(ABC):
      def __init__(self):
          self._validate()

      @abstractmethod
      def _validate(self):
          """Validate the form data."""
          pass
  ```
- **Service layer example** – `server/app/service/word_service.py`
  Demonstrates interaction with gateways, repositories, and socket notifications.

- **Repository example** – `server/app/repository/word/word_repository.py`
  Shows MongoEngine‑based data access patterns.

- **Gateway example** – `server/app/gateway/llm/llm_gateway.py`
  Provides a thin wrapper around the configured LLM provider.

Use these files as “golden” references when extending the codebase with new routes, services, forms, or repositories. The patterns (router registration, BaseForm inheritance, repository usage) are consistent throughout the project.

### Testing Requirements
- Unit tests under `server/tests/unit/`, mirroring `app/` (one `test_<name>.py` per `app/` file)
- Functional tests (several modules together) under `server/tests/functional/`
- Integration tests (real MongoDB in Docker) under `server/tests/integration/`
- `fastapi.testclient.TestClient` fixtures provided by `server/tests/conftest.py`
- Cover error handling patterns
- Enforce module structure
