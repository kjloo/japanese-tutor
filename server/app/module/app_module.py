import asyncio
import traceback
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.module.config_module import config
from app.module.database_module import initialize_mongo_connection
from app.module.logging_module import logger
from app.module.paths_module import TTS_OUTPUT_DIR
from app.module.socket_module import socketio

# Built client assets (copied to /app/static in the Docker image)
STATIC_DIR = Path("/app/static")
INDEX_FILE = STATIC_DIR / "index.html"

# Generated TTS audio (server/output/tts)
OUTPUT_DIR = TTS_OUTPUT_DIR


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Capture the running event loop so worker threads can emit socket events
    socketio.set_loop(asyncio.get_running_loop())
    yield
    socketio.set_loop(None)


# Initialize FastAPI app
app: FastAPI = FastAPI(
    title="Japanese Freq API",
    description="API for the Japanese word frequency analyzer",
    version="1.0.0",
    lifespan=lifespan,
)

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

logger.setLevel(config.LOG_LEVEL)


def _log_error(label: str, exc: Exception) -> None:
    logger.error("%s: %s\n%s", label, str(exc), traceback.format_exc())


# 400 - Bad Request


@app.exception_handler(KeyError)
@app.exception_handler(ValueError)
@app.exception_handler(TypeError)
async def handle_bad_request(request: Request, exc: Exception) -> JSONResponse:
    _log_error("400 Bad Request", exc)
    return JSONResponse({"error": str(exc)}, status_code=400)


# 403 - Forbidden


@app.exception_handler(PermissionError)
async def handle_forbidden(request: Request, exc: Exception) -> JSONResponse:
    _log_error("403 Forbidden", exc)
    return JSONResponse({"error": "Forbidden"}, status_code=403)


# 404 - Not Found


@app.exception_handler(FileNotFoundError)
@app.exception_handler(NotImplementedError)
async def handle_not_found(request: Request, exc: Exception) -> JSONResponse:
    _log_error("404 Not Found", exc)
    return JSONResponse({"error": "Resource not found"}, status_code=404)


# 409 - Conflict


@app.exception_handler(RuntimeError)
async def handle_conflict(request: Request, exc: Exception) -> JSONResponse:
    _log_error("409 Conflict", exc)
    return JSONResponse({"error": "Conflict: " + str(exc)}, status_code=409)


# 415 - Unsupported Media Type


@app.exception_handler(OSError)
async def handle_unsupported_media_type(
    request: Request, exc: Exception
) -> JSONResponse:
    _log_error("415 Unsupported Media Type", exc)
    return JSONResponse({"error": "Unsupported media operation"}, status_code=415)


# 422 - Unprocessable Entity


@app.exception_handler(AttributeError)
async def handle_unprocessable_entity(request: Request, exc: Exception) -> JSONResponse:
    _log_error("422 Unprocessable Entity", exc)
    return JSONResponse({"error": "Unprocessable entity: " + str(exc)}, status_code=422)


@app.exception_handler(RequestValidationError)
async def handle_request_validation_error(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    _log_error("422 Unprocessable Entity", exc)
    return JSONResponse(
        {
            "error": "Unprocessable entity",
            "detail": jsonable_encoder(exc.errors()),
        },
        status_code=422,
    )


# Starlette HTTP exceptions (404 unknown route, 405 method not allowed, raised HTTPExceptions)


@app.exception_handler(StarletteHTTPException)
async def handle_http_exception(
    request: Request, exc: StarletteHTTPException
) -> JSONResponse:
    _log_error(f"{exc.status_code} HTTP Exception", exc)
    return JSONResponse({"error": exc.detail}, status_code=exc.status_code)


# 500 - Internal Server Error (catch-all)


@app.exception_handler(Exception)
async def handle_exception(request: Request, exc: Exception) -> JSONResponse:
    _log_error("500 Internal Server Error", exc)
    return JSONResponse(
        {"error": "Internal server error: " + str(exc)}, status_code=500
    )


# Initialize MongoDB connection
initialize_mongo_connection()


# Routes
def register_all_blueprints(app: FastAPI):
    from app.controller.admin_controller import admin_routes
    from app.controller.anki_controller import anki_routes
    from app.controller.debug_controller import debug_routes
    from app.controller.frequency_controller import frequency_routes
    from app.controller.io_controller import io_routes
    from app.controller.system_controller import system_routes
    from app.controller.video_controller import video_routes
    from app.controller.voice_profile_controller import learner_routes
    from app.controller.word_controller import word_routes

    model_features_enabled = config.LLM_CONFIG.model_features_enabled
    stt_enabled = model_features_enabled and config.STT_CONFIG.enabled

    routers = [
        admin_routes,
        anki_routes,
        debug_routes,
        frequency_routes,
        io_routes,
        system_routes,
        word_routes,
        video_routes,
    ]

    if model_features_enabled:
        from app.controller.llm_controller import llm_routes
        from app.controller.speech_controller import speech_routes

        routers.extend([llm_routes, speech_routes])

    if stt_enabled:
        from app.controller.transcription_controller import transcription_routes

        routers.append(transcription_routes)

    # Register all routers
    for router in routers:
        app.include_router(router)
    app.include_router(learner_routes, prefix="/api/speech", tags=["speech"])

    if model_features_enabled:
        # Serve generated MP3s so the client can play and download them.
        OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
        app.mount(
            "/api/speech/output", StaticFiles(directory=OUTPUT_DIR), name="output"
        )

    # Serve the built client (available in the Docker image)
    if (STATIC_DIR / "assets").is_dir():
        app.mount(
            "/assets",
            StaticFiles(directory=STATIC_DIR / "assets"),
            name="assets",
        )

    if INDEX_FILE.is_file():

        @app.get("/", include_in_schema=False)
        @app.get("/mine", include_in_schema=False)
        @app.get("/settings", include_in_schema=False)
        @app.get("/settings/profile", include_in_schema=False)
        @app.get("/settings/voice-profiles", include_in_schema=False)
        @app.get("/settings/anki", include_in_schema=False)
        def home() -> FileResponse:
            return FileResponse(INDEX_FILE)

        favicon = INDEX_FILE.with_name("japanese-tutor.svg")
        if favicon.is_file():

            @app.get("/japanese-tutor.svg", include_in_schema=False)
            def serve_favicon() -> FileResponse:
                return FileResponse(favicon)

        if model_features_enabled:
            app.add_api_route("/chat", home, include_in_schema=False)
            app.add_api_route("/tts", home, include_in_schema=False)
