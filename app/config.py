"""All settings in one place. Values come from the .env file."""
import os
from dataclasses import dataclass

from dotenv import load_dotenv

load_dotenv()


@dataclass(frozen=True)
class Settings:
    google_api_key: str = os.getenv("GOOGLE_API_KEY", "")
    gemini_model: str = os.getenv("GEMINI_MODEL", "gemini-3.6-flash")
    db_path: str = os.getenv("DB_PATH", "data/policies.db")
    claims_dir: str = os.getenv("CLAIMS_DIR", "data/claims")
    auto_approve_limit: int = int(os.getenv("AUTO_APPROVE_LIMIT_INR", "50000"))
    price_input_per_1m: float = float(os.getenv("PRICE_INPUT_PER_1M_USD", "0"))
    price_output_per_1m: float = float(os.getenv("PRICE_OUTPUT_PER_1M_USD", "0"))
    usd_to_inr: float = float(os.getenv("USD_TO_INR", "88"))


settings = Settings()
