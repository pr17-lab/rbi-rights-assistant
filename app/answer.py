"""Turn a question into a cited answer, a refusal or a logged failure."""

import json
import os
from functools import lru_cache

import httpx2
from dotenv import load_dotenv
from google import genai
from google.genai import errors, types

from app.db import ENV_FILE, with_connection
from app.instructions import INSTRUCTIONS, INSTRUCTIONS_VERSION
from app.sources import get_sources

MODEL = "gemini-3.5-flash-lite"
TIMEOUT_MS = 30_000

DOCUMENT_NAMES = {
    "cards": "Commercial Banks - Credit Cards and Debit Cards: Issuance and Conduct Directions, 2025",
    "conduct": "Commercial Banks - Responsible Business Conduct Directions, 2025",
    "kyc": "Commercial Banks - Know Your Customer Directions, 2025",
    "internal-ombudsman": "Commercial Banks - Internal Ombudsman Directions, 2026",
    "ombudsman-scheme-2026": "Reserve Bank - Integrated Ombudsman Scheme, 2026",
    "ombudsman-scheme-2021": "Reserve Bank - Integrated Ombudsman Scheme, 2021",
}

REPLY_SCHEMA = {
    "type": "object",
    "properties": {
        "status": {"type": "string", "enum": ["answered", "refused"]},
        "answer": {"type": "string"},
        "sources": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["status", "answer", "sources"],
}


class LLMError(Exception):
    """The LLM could not be reached or returned an error. The message never holds the key."""


def label_sources(sources):
    """The sources by label: S1, S2 and so on, in search order."""
    return {f"S{number}": source for number, source in enumerate(sources, start=1)}


def format_source(label, source):
    lines = [
        f"[{label}]",
        f"Document: {DOCUMENT_NAMES[source['doc']]}",
        f"Paragraph: {source['locator']}",
        f"Heading: {source['title'] or source['section_heading']}",
        f"Updated as on: {source['version_date']}",
    ]
    if source["applicability_note"]:
        lines.append(f"Applies only to: {source['applicability_note']}")
    elif source["complaints_received_from"]:
        lines.append(
            f"Applies only to: complaints received on or after {source['complaints_received_from']}. "
            "Earlier complaints follow the 2021 scheme (RB-IOS 2026, clause 20(2))."
        )
    lines.append(f"Text:\n{source['text']}")
    if source["other_note"]:
        lines.append(f"Note: {source['other_note']}")
    return "\n".join(lines)


def build_prompt(question, sources):
    """The labelled sources, then the question. The instructions are sent separately."""
    blocks = [format_source(label, source) for label, source in label_sources(sources).items()]
    return "=== SOURCES ===\n\n" + "\n\n".join(blocks) + f"\n\n=== CUSTOMER'S QUESTION ===\n\n{question}"


@lru_cache(maxsize=1)
def gemini_client():
    load_dotenv(ENV_FILE)
    key = os.getenv("GEMINI_API_KEY")
    if not key:
        raise RuntimeError("GEMINI_API_KEY is missing from .env")
    # One attempt means no retry. It is also the package's default, but written here to be sure.
    options = types.HttpOptions(timeout=TIMEOUT_MS, retry_options=types.HttpRetryOptions(attempts=1))
    return genai.Client(api_key=key, http_options=options)


def call_gemini(instructions, prompt):
    """One call to Gemini: the reply's raw text, the model and the token counts."""
    client = gemini_client()
    config = types.GenerateContentConfig(
        system_instruction=instructions,
        response_mime_type="application/json",
        response_json_schema=REPLY_SCHEMA,
    )
    try:
        response = client.models.generate_content(model=MODEL, contents=prompt, config=config)
    except errors.APIError as error:
        # Only the code is shown: the package's own message can repeat parts of the request.
        raise LLMError(f"Gemini returned an error (HTTP {error.code})") from None
    except (httpx2.HTTPError, ValueError) as error:
        # ValueError covers a response body that is not valid JSON.
        raise LLMError(f"Gemini gave no usable response ({type(error).__name__})") from None

    usage = response.usage_metadata or types.GenerateContentResponseUsageMetadata()
    return {
        "text": response.text,
        "model": MODEL,
        "input_tokens": usage.prompt_token_count,
        # Thinking tokens are counted as output too.
        "output_tokens": (usage.candidates_token_count or 0) + (usage.thoughts_token_count or 0),
    }


def find_problem(reply, labels):
    """Why a parsed reply can't be used, or None if it is fine."""
    if not isinstance(reply, dict):
        return "reply is not a JSON object"
    if reply.get("status") == "refused":
        return None
    if reply.get("status") != "answered":
        return "unknown status"
    if not isinstance(reply.get("answer"), str) or not reply["answer"].strip():
        return "empty answer"
    if not isinstance(reply.get("sources"), list) or not reply["sources"]:
        return "no source label"
    if not all(isinstance(label, str) and label in labels for label in reply["sources"]):
        return "unknown source label"
    return None


def check_reply(text, sources):
    """The status, answer, citations and fail reason. A bad reply is never repaired."""
    by_label = label_sources(sources)
    try:
        reply = json.loads(text or "")
        problem = find_problem(reply, by_label)
    except ValueError:
        problem = "reply is not valid JSON"

    if problem:
        return {"status": "failed", "answer": None, "citations": [], "fail_reason": problem}
    if reply["status"] == "refused":
        return {"status": "refused", "answer": None, "citations": [], "fail_reason": None}

    fields = ("para_ref", "chunk_id", "doc", "locator", "version_date")
    # dict.fromkeys removes repeated labels and keeps their order.
    citations = [{field: by_label[label][field] for field in fields} for label in dict.fromkeys(reply["sources"])]
    return {"status": "answered", "answer": reply["answer"], "citations": citations, "fail_reason": None}


def answer_question(question, call_llm=call_gemini):
    """Find the sources, ask the LLM once and check its reply."""
    sources = with_connection(lambda connection: get_sources(connection, question))
    # The database lock is free again here, so a slow LLM call blocks nobody.
    reply = call_llm(INSTRUCTIONS, build_prompt(question, sources))
    return {
        **check_reply(reply["text"], sources),
        # In label order: the first is S1.
        "sources_shown": [source["para_ref"] for source in sources],
        "model": reply["model"],
        "instructions_version": INSTRUCTIONS_VERSION,
        "input_tokens": reply["input_tokens"],
        "output_tokens": reply["output_tokens"],
    }
