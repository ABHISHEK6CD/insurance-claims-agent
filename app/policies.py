"""Step 1b: the fake insurer's policy database (SQLite).

Run:  python -m app.policies      (python -m app.make_claims also does this for you)
"""
import sqlite3
from contextlib import closing
from pathlib import Path

from app import normalize as n
from app.config import settings

FIELDS = ["policy_number", "holder_name", "phone", "email", "vehicle_reg", "make_model", "vehicle_type",
          "cover_type", "idv_inr", "deductible_inr", "start_date", "end_date"]

# IDV (insured declared value) = the most the insurer will pay for this vehicle.
# A "third_party" policy only pays for damage you cause to OTHER people, never for your own vehicle.
POLICIES = [
    ("P-24001", "Ananya Rao", "9800000101", "ananya.rao@example.com", "KA01AB1234", "Maruti Suzuki Swift", "car", "comprehensive", 520000, 1000, "2026-03-01", "2027-02-28"),
    ("P-24002", "Rahul Menon", "9800000102", "rahul.menon@example.com", "KL07CD5678", "Hyundai Creta", "car", "comprehensive", 1150000, 2000, "2026-01-15", "2027-01-14"),
    ("P-24003", "Priya Sharma", "9800000103", "priya.sharma@example.com", "DL04CA4321", "Tata Nexon", "car", "comprehensive", 860000, 1000, "2026-06-01", "2027-05-31"),
    ("P-24004", "Arjun Nair", "9800000104", "arjun.nair@example.com", "TN09GH3456", "Honda City", "car", "comprehensive", 940000, 2000, "2026-04-10", "2027-04-09"),
    ("P-24005", "Fatima Khan", "9800000105", "fatima.khan@example.com", "TS08JK7890", "Kia Seltos", "car", "comprehensive", 1280000, 2000, "2026-02-20", "2027-02-19"),
    ("P-24006", "Vikram Singh", "9800000106", "vikram.singh@example.com", "MH12EF9012", "Mahindra XUV700", "car", "comprehensive", 1650000, 2000, "2026-05-05", "2027-05-04"),
    ("P-24007", "Meera Iyer", "9800000107", "meera.iyer@example.com", "MH02LM2345", "Hyundai i20", "car", "comprehensive", 610000, 1000, "2025-08-01", "2026-07-31"),
    ("P-24008", "Sameer Patel", "9800000108", "sameer.patel@example.com", "GJ01NP6789", "Maruti Suzuki Baleno", "car", "comprehensive", 580000, 1000, "2025-10-15", "2026-10-14"),
    ("P-24009", "Divya Thomas", "9800000109", "divya.thomas@example.com", "KL01QR4567", "Honda Activa 6G", "two_wheeler", "comprehensive", 62000, 100, "2026-07-01", "2027-06-30"),
    ("P-24010", "Karan Gupta", "9800000110", "karan.gupta@example.com", "WB02ST8901", "Royal Enfield Classic 350", "two_wheeler", "comprehensive", 165000, 100, "2026-03-20", "2027-03-19"),
    ("P-24011", "Neha Joshi", "9800000111", "neha.joshi@example.com", "MH14UV2345", "Tata Punch", "car", "third_party", 0, 0, "2026-04-01", "2027-03-31"),
    ("P-24012", "Suresh Kumar", "9800000112", "suresh.kumar@example.com", "KA05WX6789", "Bajaj Pulsar 150", "two_wheeler", "third_party", 0, 0, "2026-05-15", "2027-05-14"),
    ("P-24013", "Lakshmi Pillai", "9800000113", "lakshmi.pillai@example.com", "KL11YZ1234", "Toyota Innova Crysta", "car", "comprehensive", 1850000, 2000, "2026-01-01", "2026-12-31"),
    ("P-24014", "Imran Sheikh", "9800000114", "imran.sheikh@example.com", "MH01AA5566", "Renault Kwid", "car", "comprehensive", 340000, 1000, "2025-09-01", "2026-08-31"),
    ("P-24015", "Anjali Desai", "9800000115", "anjali.desai@example.com", "GJ05BB7788", "TVS Jupiter", "two_wheeler", "third_party", 0, 0, "2026-02-01", "2027-01-31"),
]

# Invoices already paid in earlier claims. A new claim with one of these numbers is a fraud signal.
PAID_INVOICES = [
    ("SGA/2026/0388", "Sri Ganesh Auto Works", "2026-09-14"),
    ("KMR/2026/1172", "Kumar Motors", "2026-10-02"),
    ("AAC/2026/0945", "AutoCare Associates", "2026-10-21"),
    ("SCC/2026/0310", "Speedline Car Clinic", "2026-08-30"),
    ("CWS/2026/0777", "City Wheels Service", "2026-09-05"),
]

SCHEMA = """
DROP TABLE IF EXISTS policies;
DROP TABLE IF EXISTS paid_invoices;
CREATE TABLE policies (
    policy_number TEXT PRIMARY KEY, holder_name TEXT, phone TEXT, email TEXT,
    vehicle_reg TEXT, make_model TEXT, vehicle_type TEXT, cover_type TEXT,
    idv_inr INTEGER, deductible_inr INTEGER, start_date TEXT, end_date TEXT
);
CREATE TABLE paid_invoices (invoice_number TEXT PRIMARY KEY, garage_name TEXT, paid_date TEXT);
"""


def seed(db_path=None) -> Path:
    path = Path(db_path or settings.db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path)) as conn:
        conn.executescript(SCHEMA)
        conn.executemany(f"INSERT INTO policies VALUES ({', '.join('?' * len(FIELDS))})", POLICIES)
        conn.executemany("INSERT INTO paid_invoices VALUES (?, ?, ?)", PAID_INVOICES)
        conn.commit()
    return path


def connect(db_path=None) -> sqlite3.Connection:
    path = Path(db_path or settings.db_path)
    if not path.exists():
        raise FileNotFoundError(f"{path} not found. Run this first:  python -m app.make_claims")
    return sqlite3.connect(path)


def get_policy(policy_number, db_path=None) -> dict | None:
    with closing(connect(db_path)) as conn:
        conn.row_factory = sqlite3.Row
        row = conn.execute("SELECT * FROM policies WHERE policy_number = ?", (n.code(policy_number),)).fetchone()
    return dict(row) if row else None


def paid_invoice_numbers(db_path=None) -> set[str]:
    with closing(connect(db_path)) as conn:
        return {row[0].upper() for row in conn.execute("SELECT invoice_number FROM paid_invoices")}


if __name__ == "__main__":
    print(f"Created {seed()} with {len(POLICIES)} policies and {len(PAID_INVOICES)} paid invoices.")
