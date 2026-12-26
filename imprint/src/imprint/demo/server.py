"""The demo program: serves the web page and the stored sessions (GitHub issue 48)."""

from pathlib import Path

import uvicorn
from fastapi import FastAPI, HTTPException, Response
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as WebError

from ..config.loader import default_config_path, load_config
from ..data.storage.edf import EDF
from ..processing.filtering import EEGFilter


def create_app(sessions_folder, page_folder):
    config = load_config()
    # The automatic help pages are off, because they load files from the internet.
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)

    def find_people():
        """Return every prepared person, such as {"P003": "Participant 3"}."""
        ids = sorted({path.stem.rsplit("_", 1)[0] for path in sessions_folder.glob("*_*.edf")})
        return {person_id: f"Participant {number}" for number, person_id in enumerate(ids, start=1)}

    def load_recording(person_id):
        """Load one session, or stop with an error message that the page can show."""
        if person_id not in find_people():
            raise HTTPException(404, f"No person has the id {person_id}.")
        for kind in ("session", "calibration"):
            if not (sessions_folder / f"{person_id}_{kind}.edf").exists():
                raise HTTPException(500, f"{person_id}_{kind}.edf is missing.")
        try:
            recording, _ = EDF.load_session(sessions_folder, person_id)
        except Exception as error:
            raise HTTPException(500, f"The files of {person_id} cannot be read.") from error
        return recording

    @app.exception_handler(WebError)
    def send_error(request, error):
        return JSONResponse({"error": error.detail}, status_code=error.status_code)

    @app.get("/api/people")
    def people():
        return {"people": [{"id": person_id, "code": code} for person_id, code in find_people().items()]}

    @app.get("/api/sessions/{person_id}")
    def session(person_id: str):
        recording = load_recording(person_id)
        return {
            "id": person_id,
            "code": find_people()[person_id],
            "sampling_rate_hz": recording.sampling_rate_hz,
            "n_samples": recording.n_samples,
            "duration_s": recording.duration_s,
            "picture_duration_s": config.session.picture_duration_ms / 1000,
            "channels": [
                {
                    "name": channel.name,
                    "role": channel.role.value,
                    # Blinks are large, and they appear in the vertical eye channel.
                    "scale_uv": 300 if channel.name == "EYE_VERTICAL" else 75,
                }
                for channel in recording.channels
            ],
            "pictures": [
                {
                    "trial": trial,
                    "block": int(event.block_id.rsplit("-", 1)[1]),
                    "onset_s": round(event.onset_time_s, 3),
                    "stimulus_id": event.stimulus_id,
                    "picture_type": event.label.value,
                }
                for trial, event in enumerate(recording.events, start=1)
            ],
        }

    @app.get("/api/signals/{person_id}")
    def signals(person_id: str):
        # This filter is only for the screen. The decision will use the original recording.
        recording = EEGFilter(config.filtering).transform(load_recording(person_id))
        microvolts = (recording.data * 1_000_000).astype("<f4")  # 32-bit little-endian floats
        return Response(microvolts.tobytes(), media_type="application/octet-stream")

    # The page exists only after "npm run build".
    if page_folder.exists():
        app.mount("/", StaticFiles(directory=page_folder, html=True))
    return app


if __name__ == "__main__":
    sessions_folder = default_config_path().parents[1] / "storage" / "sessions"
    app = create_app(sessions_folder, Path(__file__).parent / "frontend" / "dist")
    # 127.0.0.1 accepts connections only from this computer.
    uvicorn.run(app, host="127.0.0.1", port=8000)
