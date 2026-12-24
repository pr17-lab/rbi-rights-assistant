"""Count Gemini tokens in the extracted text of each of the nine documents.

Counts section headings, paragraph titles and paragraph text.
Front matter and footnotes are left out.
"""

import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MODEL = "gemini-3.5-flash-lite"
URL = f"https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:countTokens"


def read_key():
    for line in (ROOT / ".env").read_text(encoding="utf-8-sig").splitlines():
        name, _, value = line.partition("=")
        if name.strip() == "GEMINI_API_KEY" and value.strip():
            return value.strip().strip("\"'")
    sys.exit("GEMINI_API_KEY is missing from .env")


def document_text(path):
    """The document as one text, each heading and title written once."""
    pieces = []
    last_heading = None
    with open(path, encoding="utf-8") as f:
        for line in f:
            chunk = json.loads(line)
            if chunk["section_heading"] != last_heading:
                last_heading = chunk["section_heading"]
                pieces.append(last_heading)
            if chunk["title"] and chunk["part"] == 1:
                pieces.append(chunk["title"])
            pieces.append(chunk["text"])
    return "\n\n".join(pieces)


def count_tokens(text, key):
    body = json.dumps({"contents": [{"parts": [{"text": text}]}]}).encode("utf-8")
    request = urllib.request.Request(
        URL,
        data=body,
        headers={"Content-Type": "application/json", "x-goog-api-key": key},
    )
    with urllib.request.urlopen(request, timeout=60) as response:
        return json.load(response)["totalTokens"]


def main():
    paths = sorted((ROOT / "data" / "processed").glob("*.jsonl"))
    if len(paths) != 9:
        sys.exit(f"Expected 9 documents, found {len(paths)}")
    key = read_key()

    print("model:", MODEL)
    for path in paths:
        text = document_text(path)
        try:
            tokens = count_tokens(text, key)
        except urllib.error.HTTPError as error:
            sys.exit(f"{path.stem}: stopped, HTTP {error.code}")
        except urllib.error.URLError:
            sys.exit(f"{path.stem}: stopped, could not reach the API")
        print(f"{path.stem:40} {len(text):>8,} characters {tokens:>8,} tokens")


if __name__ == "__main__":
    main()
