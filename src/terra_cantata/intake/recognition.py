"""Place and sky recognition by the coding agent that drives this repository.

No model runs inside the tool. Intake writes ``requests.json`` with small
previews; the agent (Claude Code, Codex, ...) looks at each preview with its
own vision model and writes ``answers.json``; the next intake run validates the
answers against the gazetteer and caches them by photo hash. See
docs/agent-recognition.md for the exact contract given to the agent.
"""

import json
from pathlib import Path

PROTOCOL = "terra-cantata-agent-recognition-v1"
PROMPT_VERSION = "place-sky-v1"
BACKEND = "agent"
CONDITIONS = ("sunny", "partly_cloudy", "overcast", "rain", "snow")
KINDS = ("landmark", "townscape", "landscape")
MAX_CANDIDATES = 5

INSTRUCTIONS = (
    "For every request, open the preview image and answer from what is visible. "
    "place: up to 5 candidates for where the photo was taken, most likely first; "
    "name is what is shown (a landmark, lake or town), locality is the town or "
    "village it belongs to as it appears on a map, longitude/latitude are the "
    "shown place's coordinates in WGS 84, confidence is 0-1, kind is landmark, "
    "townscape or landscape, evidence is one sentence about the visible features. "
    "Give no candidate rather than a guess. sky: the weather visible in the photo "
    "(sunny, partly_cloudy, overcast, rain or snow) with a confidence 0-1 and one "
    "sentence of evidence, or null when no sky or weather is visible. "
    "Use the context only to choose between look-alikes; never invent a place from it."
)


class AnswerError(ValueError):
    pass


def paths(workspace):
    base = Path(workspace) / "intake/recognition"
    return {
        "base": base,
        "requests": base / "requests.json",
        "answers": base / "answers.json",
        "cache": base / "cache.json",
        "previews": base / "previews",
    }


def load_cache(workspace):
    path = paths(workspace)["cache"]
    return json.loads(path.read_text()) if path.is_file() else {}


def write_requests(workspace, requests):
    p = paths(workspace)
    document = {
        "protocol": PROTOCOL,
        "prompt_version": PROMPT_VERSION,
        "instructions": INSTRUCTIONS,
        "answers_file": str(p["answers"]),
        "answer_format": {
            "model": "the model id that looked at the photos",
            "prompt_version": PROMPT_VERSION,
            "answers": [
                {
                    "photo_id": "photo-…",
                    "candidates": [
                        {
                            "name": "…",
                            "locality": "…",
                            "country": "ISO 3166-1 alpha-2",
                            "longitude": 0.0,
                            "latitude": 0.0,
                            "confidence": 0.0,
                            "kind": "landmark | townscape | landscape",
                            "evidence": "…",
                        }
                    ],
                    "sky": {"condition": "…", "confidence": 0.0, "evidence": "…"},
                }
            ],
        },
        "requests": requests,
    }
    p["requests"].parent.mkdir(parents=True, exist_ok=True)
    p["requests"].write_text(json.dumps(document, ensure_ascii=False, indent=2) + "\n")
    return p["requests"]


def _check_candidate(c):
    keys = {
        "name",
        "locality",
        "country",
        "longitude",
        "latitude",
        "confidence",
        "kind",
        "evidence",
    }
    if set(c) != keys:
        raise AnswerError(f"candidate fields must be exactly {sorted(keys)}")
    if not (isinstance(c["country"], str) and len(c["country"]) == 2 and c["country"].isupper()):
        raise AnswerError("country must be an ISO alpha-2 code")
    if c["kind"] not in KINDS:
        raise AnswerError(f"kind must be one of {KINDS}")
    for key in ("longitude", "latitude", "confidence"):
        if not isinstance(c[key], int | float):
            raise AnswerError(f"{key} must be a number")
    if not (-180 <= c["longitude"] <= 180 and -90 <= c["latitude"] <= 90):
        raise AnswerError("coordinates out of range")
    if not 0 <= c["confidence"] <= 1:
        raise AnswerError("confidence must be between 0 and 1")
    for key in ("name", "locality", "evidence"):
        if not (isinstance(c[key], str) and c[key].strip()):
            raise AnswerError(f"{key} must be text")


def _check_sky(sky):
    if sky is None:
        return
    if set(sky) != {"condition", "confidence", "evidence"}:
        raise AnswerError("sky fields must be condition, confidence, evidence")
    if sky["condition"] not in CONDITIONS:
        raise AnswerError(f"sky condition must be one of {CONDITIONS}")
    if not (isinstance(sky["confidence"], int | float) and 0 <= sky["confidence"] <= 1):
        raise AnswerError("sky confidence must be between 0 and 1")


def absorb_answers(workspace, photos_by_id):
    """Validate ``answers.json`` and move every answer into the hash-keyed cache.

    Returns the number of answers absorbed. Invalid answers raise ``AnswerError``
    naming the photo, so the agent can correct the file and rerun.
    """
    p = paths(workspace)
    if not p["answers"].is_file():
        return 0
    document = json.loads(p["answers"].read_text())
    if document.get("prompt_version") != PROMPT_VERSION:
        raise AnswerError(f"answers.json must use prompt_version {PROMPT_VERSION}")
    model = document.get("model")
    if not (isinstance(model, str) and model.strip()):
        raise AnswerError("answers.json must name the model that looked at the photos")
    cache = load_cache(workspace)
    absorbed = 0
    for answer in document.get("answers", []):
        photo = photos_by_id.get(answer.get("photo_id"))
        if photo is None:
            raise AnswerError(f"answer for unknown photo {answer.get('photo_id')}")
        try:
            candidates = answer.get("candidates", [])
            if len(candidates) > MAX_CANDIDATES:
                raise AnswerError(f"at most {MAX_CANDIDATES} candidates")
            for c in candidates:
                _check_candidate(c)
            _check_sky(answer.get("sky"))
        except AnswerError as exc:
            raise AnswerError(f"{answer['photo_id']}: {exc}") from None
        cache[photo["sha256"]] = {
            "backend": BACKEND,
            "model": model.strip(),
            "prompt_version": PROMPT_VERSION,
            "candidates": sorted(candidates, key=lambda c: -c["confidence"]),
            "sky": answer.get("sky"),
        }
        absorbed += 1
    p["cache"].write_text(json.dumps(cache, ensure_ascii=False, indent=2, sort_keys=True) + "\n")
    p["answers"].rename(p["base"] / "answers.absorbed.json")
    return absorbed
