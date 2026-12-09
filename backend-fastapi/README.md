# Speech Companion - Backend

FastAPI service for model serving and session state. The mobile app is
offline-first, so this backend is for the dev/server-assisted path
(testing predictions against full-size models before they're optimized
to run on-device), see `frontend-flutter/lib/services/api/api_client.dart`.

## Structure

```
app/
  main.py            FastAPI app, router wiring, /health
  api/
    detect.py        POST /detect     - Stage 1 disfluency detection
    transcribe.py    POST /transcribe - Stage 2 speech-to-text
    predict.py       POST /predict    - Stage 3 blocked-word prediction
    enroll.py        POST /enroll     - Stage 4 voice enrolment (XTTS)
    synthesize.py    POST /synthesize - Stage 4 voice synthesis
  core/config.py     Settings (env vars, prefixed SC_)
  schemas/           Pydantic request/response models
  models/
    weights/         exported checkpoints (see training/)
    architectures.py CNN2D / LSTM_LM classes + char vocab (runtime copy)
    audio.py         WAV bytes -> log-mel spectrogram / 16kHz waveform
    detector.py      Stage 1 inference (real)
    predictor.py     Stage 3 inference + beam search (real)
    recognizer.py    Stage 2 MMS-1b-all inference (real, lazy-loaded)
training/            scripts that reproduce the paper's checkpoints
                     locally from the SEP28k/Stage3 dataset packages
tests/               pytest + FastAPI TestClient
```

`/detect`, `/transcribe` and `/predict` run real models (see `DECISIONS.md`
for which checkpoint/model serves each stage). `/enroll` and `/synthesize`
(Stage 4, XTTS v2) are still stubs pending the GPU host.

## Running locally

```
cd backend-fastapi
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

API docs at `http://localhost:8000/docs`.

## Testing

```
pytest
```

## Docker

```
docker build -t speech-companion-backend .
docker run -p 8000:8000 speech-companion-backend
```
