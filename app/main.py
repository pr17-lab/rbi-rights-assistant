"""The web app: a health check and one route that answers a question."""

import logging
import time
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, StringConstraints

from app.answer import LLMError, answer_question
from app.complaint import COMPLAINT_PATH
from app.memory import peak_mb
from app.search import embed_question

BUSY_MESSAGE = "Sorry, we can't answer right now. Please try again in a minute."
QUESTION_MESSAGE = "Please send a question of 1 to 500 characters."

# Its own handler, because the web server only sets up logging for itself.
logger = logging.getLogger("rights_assistant")
logger.setLevel(logging.INFO)
logger.addHandler(logging.StreamHandler())


def warm_up():
    """Load the embedding model and use it once, so the first question does not wait."""
    embed_question("Hello")
    logger.info("started peak_mb=%s", peak_mb())


# The lifespan scope runs warm_up once at startup, not for each request.
app = FastAPI(dependencies=[Depends(warm_up, scope="lifespan")])


class Question(BaseModel):
    # The outer spaces are removed before the length is checked.
    question: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]


@app.exception_handler(RequestValidationError)
def bad_question(request, error):
    """A fixed message. The default one repeats the question, and crashes on broken characters."""
    return JSONResponse({"detail": QUESTION_MESSAGE}, status_code=422)


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/ask")
def ask(body: Question):
    # A normal def, so FastAPI runs it in a thread and slow work doesn't block other requests.
    started = time.perf_counter()
    try:
        result = answer_question(body.question)
    except (LLMError, ConnectionError) as error:
        # An LLMError's own message is safe to log, and shows the HTTP code.
        reason = f"LLMError: {error}" if isinstance(error, LLMError) else type(error).__name__
        logger.info(
            "status=error fail_reason=%s seconds=%.1f peak_mb=%s",
            reason,
            time.perf_counter() - started,
            peak_mb(),
        )
        raise HTTPException(status_code=503, detail=BUSY_MESSAGE) from None

    logger.info(
        "status=%s fail_reason=%s instructions=%s input_tokens=%s output_tokens=%s seconds=%.1f peak_mb=%s",
        result["status"],
        result["fail_reason"],
        result["instructions_version"],
        result["input_tokens"],
        result["output_tokens"],
        time.perf_counter() - started,
        peak_mb(),
    )
    return {
        "status": "refused" if result["status"] == "failed" else result["status"],
        "answer": result["answer"],
        "citations": result["citations"],
        "complaint_path": COMPLAINT_PATH,
    }
