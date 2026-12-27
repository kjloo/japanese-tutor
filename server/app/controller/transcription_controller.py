from fastapi import APIRouter, UploadFile
from fastapi.responses import JSONResponse

from app.form.speech import transcribe_form
from app.model.speech.transcription import TranscriptionError, TranscriptionErrorCode
from app.service.speech import stt_service

transcription_routes = APIRouter(prefix="/api/speech", tags=["speech"])

_STATUS_CODES = {
    TranscriptionErrorCode.INVALID_AUDIO: 400,
    TranscriptionErrorCode.UNSUPPORTED_MEDIA_TYPE: 415,
    TranscriptionErrorCode.AUDIO_TOO_LARGE: 413,
    TranscriptionErrorCode.AUDIO_TOO_LONG: 413,
    TranscriptionErrorCode.NO_SPEECH: 422,
    TranscriptionErrorCode.PROVIDER_UNAVAILABLE: 503,
    TranscriptionErrorCode.TRANSCRIPTION_FAILED: 500,
}


@transcription_routes.post("/transcribe")
def transcribe_speech(audio: UploadFile):
    try:
        # One byte past the limit is enough for the form to reject the upload.
        form = transcribe_form.TranscribeForm(
            audio.file.read(transcribe_form.MAX_AUDIO_BYTES + 1), audio.content_type
        )
        return stt_service.transcribe(form.audio, form.media_type)
    except TranscriptionError as e:
        return JSONResponse(
            {"error": str(e), "code": e.code}, status_code=_STATUS_CODES[e.code]
        )
