"""Step 2: read a claim's documents with Gemini and fill 21 fields.

Try it on one claim:  python -m app.extract CLM-001
"""
import json
import sys
import time
from functools import lru_cache
from pathlib import Path
from typing import Literal, Optional

from google import genai
from google.genai import types
from pydantic import BaseModel, Field

from app.config import settings

MIME = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".webp": "image/webp",
        ".pdf": "application/pdf"}


class LineItem(BaseModel):
    item: str
    amount_inr: float


class ClaimFields(BaseModel):
    """The form the AI must fill. No default values on purpose: the AI must answer every
    field, and answer null when the value is not in the documents."""
    policy_number: Optional[str]
    policyholder_name: Optional[str] = Field(description="Name written on the claim form")
    phone: Optional[str]
    email: Optional[str]
    vehicle_reg_number: Optional[str] = Field(description="Number plate, for example KA 01 AB 1234")
    vehicle_make_model: Optional[str]
    incident_date: Optional[str] = Field(description="YYYY-MM-DD")
    incident_type: Optional[Literal["accident", "theft", "flood", "fire"]] = Field(description="The ticked box")
    incident_city: Optional[str]
    description: Optional[str] = Field(description="What happened, copied word for word")
    report_date: Optional[str] = Field(description="YYYY-MM-DD, the date next to the signature")
    garage_name: Optional[str]
    invoice_number: Optional[str]
    invoice_date: Optional[str] = Field(description="YYYY-MM-DD")
    line_items: list[LineItem]
    subtotal_inr: Optional[float]
    gst_inr: Optional[float]
    invoice_total_inr: Optional[float]
    fir_number: Optional[str]
    police_station: Optional[str]
    fir_date: Optional[str] = Field(description="YYYY-MM-DD")


PROMPT = """You are the claims intake assistant at DemoSure General Insurance.
The documents above belong to ONE motor insurance claim: a claim form, and maybe a garage
invoice and a police report (FIR). Fill every field from these documents.
Rules:
- Copy names, numbers and codes exactly as printed.
- Do not correct mistakes and do not do any maths. If a total looks wrong, still copy the printed total.
- Dates in the documents are day/month/year. Return them as YYYY-MM-DD.
- Amounts: plain numbers, no commas, no "Rs".
- If a value is not in any document, use null. Never guess."""

NOTE_PROMPT = """You help a motor claims adjuster at DemoSure General Insurance.
Write a short note (at most 6 lines) using ONLY the facts below.
Line 1: who is claiming, for which vehicle, what happened and when.
Then: the recommendation, each flag in plain words, and the next step for the adjuster.
Do not change the recommendation and do not add facts.

Facts:
{facts}"""

# The note does not need the phone number or email, so we do not send them (send only what is needed).
NOTE_FIELDS = ["policyholder_name", "vehicle_reg_number", "vehicle_make_model", "incident_date", "incident_type",
               "incident_city", "description", "garage_name", "invoice_total_inr", "fir_number"]


@lru_cache
def get_client() -> genai.Client:
    if not settings.google_api_key:
        raise RuntimeError("GOOGLE_API_KEY is missing. Put your key in the .env file.")
    return genai.Client(api_key=settings.google_api_key)


def usage(response, seconds: float) -> dict:
    """Tokens and cost of one call. Thinking tokens are billed as output tokens."""
    meta = response.usage_metadata
    tokens_in = (meta.prompt_token_count or 0) if meta else 0
    tokens_out = ((meta.candidates_token_count or 0) + (getattr(meta, "thoughts_token_count", 0) or 0)) if meta else 0
    usd = tokens_in * settings.price_input_per_1m / 1e6 + tokens_out * settings.price_output_per_1m / 1e6
    return {"seconds": seconds, "input_tokens": tokens_in, "output_tokens": tokens_out,
            "cost_inr": usd * settings.usd_to_inr}


def extract_fields(documents: list[tuple[str, bytes]]) -> tuple[dict, dict]:
    """documents: [(file name, file bytes), ...]. Returns (the 21 fields, usage)."""
    contents = []
    for name, data in documents:
        mime = MIME.get(Path(name).suffix.lower())
        if mime is None:
            raise ValueError(f"{name}: only JPG, PNG, WEBP and PDF files are supported")
        contents += [f"Document: {name}", types.Part.from_bytes(data=data, mime_type=mime)]
    contents.append(PROMPT)  # instructions after the documents, as in Google's own examples

    start = time.perf_counter()
    response = get_client().models.generate_content(
        model=settings.gemini_model,
        contents=contents,
        config={"response_mime_type": "application/json",
                "response_json_schema": ClaimFields.model_json_schema()},
    )
    fields = ClaimFields.model_validate_json(response.text)  # fails loudly if the answer breaks the form
    return fields.model_dump(), usage(response, time.perf_counter() - start)


def write_note(fields: dict, result: dict) -> tuple[str, dict]:
    """A short summary for the adjuster. The AI explains the decision; it never changes it."""
    facts = {"claim": {k: fields.get(k) for k in NOTE_FIELDS}, "recommendation": result["decision"],
             "payable_inr": result["payable_inr"], "flags": [f["message"] for f in result["flags"]]}
    start = time.perf_counter()
    response = get_client().models.generate_content(
        model=settings.gemini_model, contents=NOTE_PROMPT.format(facts=json.dumps(facts, indent=1)))
    return response.text.strip(), usage(response, time.perf_counter() - start)


if __name__ == "__main__":
    folder = Path(settings.claims_dir) / (sys.argv[1] if len(sys.argv) > 1 else "CLM-001")
    truth = json.loads((folder / "ground_truth.json").read_text(encoding="utf-8"))
    docs = [(name, (folder / name).read_bytes()) for name in truth["documents"]]
    fields, used = extract_fields(docs)
    print(json.dumps(fields, indent=2))
    print(f"\n{used['seconds']:.1f} s | {used['input_tokens']} tokens in | {used['output_tokens']} tokens out"
          f" | Rs {used['cost_inr']:.3f}")
    print(f"Compare with the answer key: {folder / 'ground_truth.json'}")
