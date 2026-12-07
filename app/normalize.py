"""Small helpers that clean values before we compare them. Never trust the AI's formatting."""
import math
import re
from datetime import date, datetime


def text(value) -> str:
    """'  RAHUL   menon ' -> 'rahul menon'"""
    return " ".join(str(value).split()).casefold() if value else ""


def reg_number(value) -> str:
    """'KA 01 AB-1234' -> 'KA01AB1234'"""
    return re.sub(r"[^A-Z0-9]", "", str(value).upper()) if value else ""


def code(value) -> str:
    """Policy, invoice and FIR numbers: ' sga/2026/0388' -> 'SGA/2026/0388'"""
    return re.sub(r"\s", "", str(value).upper()) if value else ""


def phone(value) -> str:
    """'+91 98000 00101' -> '9800000101'"""
    return re.sub(r"\D", "", str(value))[-10:] if value else ""


def to_date(value) -> date | None:
    """Reads 2026-11-08, 08/11/2026, 08-11-2026 or 08.11.2026 (Indian day-first order)."""
    if not value:
        return None
    if isinstance(value, date):
        return value
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y"):
        try:
            return datetime.strptime(str(value).strip()[:10], fmt).date()
        except ValueError:
            pass
    return None


def amount(value) -> int | None:
    """'Rs. 1,11,510.00' -> 111510"""
    if value is None or value == "":
        return None
    if isinstance(value, (int, float)):
        return None if isinstance(value, float) and math.isnan(value) else round(value)
    match = re.search(r"\d[\d,]*(?:\.\d+)?", str(value))
    return round(float(match.group().replace(",", ""))) if match else None
