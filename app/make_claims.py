"""Step 1c: make 40 sample motor claims, each with its documents and an answer key.

Run:  python -m app.make_claims
Every person, garage and document here is made up, and every document is marked SAMPLE.
"""
import json
import random
import shutil
from datetime import date, timedelta
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from app.config import settings
from app.policies import FIELDS, PAID_INVOICES, POLICIES, seed

# scenario: (how many claims, expected decision, expected flags). This is the answer key.
PLAN = {
    "clean": (9, "fast_track", []),
    "clean_flood": (1, "fast_track", []),
    "clean_fire": (1, "fast_track", []),
    "above_auto_limit": (5, "adjuster_review", ["ABOVE_AUTO_LIMIT"]),
    "theft_with_fir": (2, "adjuster_review", ["THEFT_CLAIM", "ABOVE_AUTO_LIMIT"]),
    "theft_no_fir": (2, "adjuster_review", ["THEFT_CLAIM", "MISSING_FIR", "ABOVE_AUTO_LIMIT"]),
    "policy_expired": (3, "reject", ["POLICY_NOT_ACTIVE"]),
    "third_party_only": (3, "reject", ["NOT_COVERED"]),
    "vehicle_mismatch": (3, "adjuster_review", ["VEHICLE_MISMATCH"]),
    "name_mismatch": (1, "adjuster_review", ["NAME_MISMATCH"]),
    "invoice_math": (3, "adjuster_review", ["INVOICE_MATH"]),
    "duplicate_invoice": (3, "adjuster_review", ["DUPLICATE_INVOICE"]),
    "invoice_before_incident": (2, "adjuster_review", ["INVOICE_BEFORE_INCIDENT"]),
    "late_report": (2, "adjuster_review", ["LATE_REPORT"]),
}

CARS = ["P-24001", "P-24002", "P-24003", "P-24004", "P-24005", "P-24006", "P-24013"]  # active, comprehensive
ACTIVE = CARS + ["P-24009", "P-24010"]  # plus two-wheelers
POOLS = {  # which policies each scenario uses (all others use ACTIVE)
    "clean_flood": CARS, "clean_fire": CARS, "above_auto_limit": CARS,
    "theft_with_fir": ["P-24009", "P-24003"], "theft_no_fir": ["P-24010", "P-24005"],
    "policy_expired": ["P-24007", "P-24008", "P-24014"],
    "third_party_only": ["P-24011", "P-24012", "P-24015"],
    "duplicate_invoice": ["P-24001", "P-24004", "P-24006"],  # their city's garage has an invoice already paid
}

CITY = {"KA": "Bengaluru", "KL": "Kochi", "DL": "New Delhi", "TN": "Chennai", "TS": "Hyderabad",
        "MH": "Mumbai", "MH12": "Pune", "MH14": "Pune", "GJ": "Ahmedabad", "WB": "Kolkata"}
LOCAL = {  # city: (garage, invoice prefix, police station)
    "Bengaluru": ("Sri Ganesh Auto Works", "SGA", "Indiranagar Police Station"),
    "Kochi": ("Malabar Motor Garage", "MMG", "Ernakulam Town Police Station"),
    "New Delhi": ("Capital Auto Hub", "CAH", "Saket Police Station"),
    "Chennai": ("Kumar Motors", "KMR", "Adyar Police Station"),
    "Hyderabad": ("AutoCare Associates", "AAC", "Banjara Hills Police Station"),
    "Mumbai": ("Speedline Car Clinic", "SCC", "Andheri Police Station"),
    "Pune": ("City Wheels Service", "CWS", "Kothrud Police Station"),
    "Ahmedabad": ("Sabarmati Service Point", "SSP", "Navrangpura Police Station"),
    "Kolkata": ("Howrah Auto Repairs", "HAR", "Salt Lake Police Station"),
}
ITEMS = {  # (part, lowest price, highest price). The last line of each list is labour.
    "car_accident": [("Front bumper replacement", 4500, 12000), ("Headlamp assembly", 3500, 9000),
                     ("Bonnet denting and painting", 3000, 8000), ("Door panel repair and painting", 2500, 7000),
                     ("Side mirror assembly", 1500, 4500), ("Rear bumper repair", 2000, 6000),
                     ("Tail lamp", 1800, 4500), ("Labour charges", 1500, 5000)],
    "car_major": [("Radiator and condenser replacement", 9000, 18000), ("Front suspension assembly", 12000, 30000),
                  ("Airbag module replacement", 25000, 45000), ("Windshield glass replacement", 8000, 16000),
                  ("Full front body repair and painting", 15000, 35000), ("Labour charges", 5000, 12000)],
    "car_flood": [("Engine cleaning after water entry", 6000, 15000), ("Wiring harness check and repair", 3000, 8000),
                  ("Interior cleaning and drying", 2500, 6000), ("Battery replacement", 4500, 8000),
                  ("Air filter and engine oil change", 1500, 3500), ("Labour charges", 1500, 5000)],
    "car_fire": [("Wiring harness replacement", 6000, 14000), ("Bonnet repair and painting", 3500, 8000),
                 ("Battery and terminal replacement", 4500, 8000), ("Engine bay cleaning", 1500, 4000),
                 ("Fuse box replacement", 2000, 5000), ("Labour charges", 1500, 5000)],
    "two_wheeler": [("Front fork repair", 1200, 3500), ("Headlight assembly", 800, 2500), ("Front mudguard", 400, 1200),
                    ("Side panel", 700, 2000), ("Brake lever and cable", 300, 900), ("Crash guard", 900, 2200),
                    ("Labour charges", 300, 1000)],
}
STORIES = {
    "car_accident": ["Another vehicle hit my car at a traffic signal. Body panels and lights were damaged. No one was hurt.",
                     "While parking, the car hit a pillar. The front and one side were damaged.",
                     "A truck changed lanes suddenly and hit the side of my car on the highway. No injuries."],
    "two_wheeler_accident": ["The vehicle skidded on a wet road and fell. Front parts and the headlight were damaged.",
                             "A car door opened suddenly and my vehicle hit it. The front was damaged. Minor injury only."],
    "car_flood": ["Heavy rain flooded the road and water entered the car. The engine stopped and did not start again."],
    "car_fire": ["Smoke and a small fire started near the engine while the car was parked. It was put out quickly."],
    "theft": ["I parked the vehicle outside my house at night. In the morning it was missing.",
              "The vehicle was stolen from a market parking area in the afternoon."],
}
OTHER_FIRST_NAMES = ["Kiran", "Rohan", "Sneha", "Deepak", "Asha"]


# ---------- 1. Decide what each claim contains ----------

def plan(rng: random.Random) -> list[dict]:
    policies = {row[0]: dict(zip(FIELDS, row)) for row in POLICIES}
    paid = {garage: number for number, garage, _ in PAID_INVOICES}
    picks = []
    for scenario, (count, _, _) in PLAN.items():
        pool = POOLS.get(scenario, ACTIVE)
        pool = rng.sample(pool, len(pool))  # shuffled copy
        picks += [(scenario, pool[i % len(pool)]) for i in range(count)]
    rng.shuffle(picks)  # mix the scenarios so the claim number gives nothing away
    return [make_claim(f"CLM-{i:03d}", scenario, policies[number], paid, rng)
            for i, (scenario, number) in enumerate(picks, start=1)]


def make_claim(claim_id: str, scenario: str, p: dict, paid: dict, rng: random.Random) -> dict:
    _, decision, flags = PLAN[scenario]
    city = CITY.get(p["vehicle_reg"][:4]) or CITY[p["vehicle_reg"][:2]]
    garage, prefix, station = LOCAL[city]
    loss = "theft" if scenario.startswith("theft") else {"clean_flood": "flood", "clean_fire": "fire"}.get(scenario, "accident")

    if scenario == "policy_expired":  # the incident happens after the policy ended
        incident = min(date.fromisoformat(p["end_date"]) + timedelta(days=rng.randint(15, 45)), date(2026, 11, 25))
    else:
        incident = date(2026, 9, 1) + timedelta(days=rng.randint(0, 80))
    days_to_report = rng.randint(35, 60) if scenario == "late_report" else rng.randint(0, 4)
    reported = incident + timedelta(days=days_to_report)

    name, reg = p["holder_name"], p["vehicle_reg"]
    if scenario == "name_mismatch":  # someone else fills in the form
        first, last = name.split()
        name = rng.choice([f for f in OTHER_FIRST_NAMES if f != first]) + " " + last
    if scenario == "vehicle_mismatch":  # one digit of the number plate is different
        i = rng.randint(6, 9)
        reg = reg[:i] + rng.choice([d for d in "0123456789" if d != reg[i]]) + reg[i + 1:]

    story = "theft" if loss == "theft" else f"{p['vehicle_type']}_{loss}"
    fields = {
        "policy_number": p["policy_number"], "policyholder_name": name, "phone": p["phone"], "email": p["email"],
        "vehicle_reg_number": reg, "vehicle_make_model": p["make_model"],
        "incident_date": incident.isoformat(), "incident_type": loss, "incident_city": city,
        "description": rng.choice(STORIES[story]), "report_date": reported.isoformat(),
        "garage_name": None, "invoice_number": None, "invoice_date": None, "line_items": [],
        "subtotal_inr": None, "gst_inr": None, "invoice_total_inr": None,
        "fir_number": None, "police_station": None, "fir_date": None,
    }

    if loss != "theft":  # theft claims have no garage invoice
        if p["vehicle_type"] == "two_wheeler":
            items = pick_items(ITEMS["two_wheeler"], 1500, 15000, rng)
        elif scenario == "above_auto_limit":
            items = pick_items(ITEMS["car_major"], 60000, min(p["idv_inr"], 250000), rng)
        else:
            items = pick_items(ITEMS[f"car_{loss}"], 6000, 40000, rng)
        odd = int(claim_id[-3:]) % 2
        subtotal = sum(item["amount_inr"] for item in items)
        if scenario == "invoice_math" and odd:  # the subtotal does not match the items
            subtotal += rng.choice([1000, 1500, 3000])
        gst = round(subtotal * 0.18)
        total = subtotal + gst
        if scenario == "invoice_math" and not odd:  # the total is wrong
            total += rng.choice([1000, 2000, 5000])
        days = -rng.randint(5, 20) if scenario == "invoice_before_incident" else rng.randint(2, 10)
        number = paid[garage] if scenario == "duplicate_invoice" else f"{prefix}/2026/{rng.randint(1200, 9999)}"
        fields.update(garage_name=garage, invoice_number=number, invoice_date=(incident + timedelta(days=days)).isoformat(),
                      line_items=items, subtotal_inr=subtotal, gst_inr=gst, invoice_total_inr=total)

    if scenario == "theft_with_fir":
        fields.update(fir_number=f"{rng.randint(100, 2999):04d}/2026", police_station=station,
                      fir_date=(incident + timedelta(days=rng.randint(0, 1))).isoformat())

    documents = ["claim_form.jpg"]
    if fields["invoice_number"]:
        documents.append("invoice.pdf")
    if fields["fir_number"]:
        documents.append("police_report.jpg")
    return {"claim_id": claim_id, "scenario": scenario, "expected_decision": decision,
            "expected_flags": flags, "documents": documents, "fields": fields}


def pick_items(catalog: list, low: int, high: int, rng: random.Random) -> list[dict]:
    """Choose 2-4 parts plus labour so the invoice total (with 18% GST) lands between low and high."""
    *parts, labour = catalog
    while True:
        chosen = rng.sample(parts, rng.randint(2, min(4, len(parts)))) + [labour]
        items = [{"item": name, "amount_inr": round(rng.uniform(lo, hi) / 50) * 50} for name, lo, hi in chosen]
        subtotal = sum(i["amount_inr"] for i in items)
        if low <= subtotal + round(subtotal * 0.18) <= high:
            return items


# ---------- 2. Draw the documents ----------

PAPER, INK, BLACK, RED = (250, 249, 244), (28, 48, 150), (25, 25, 25), (200, 30, 30)
WARNING = "SAMPLE - SYNTHETIC TEST DATA - NOT A REAL DOCUMENT"


def font(size: int):
    return ImageFont.load_default(size=size)  # built into Pillow 10.1+, works on Windows and Mac


def day_first(iso: str) -> str:  # 2026-11-08 -> 08/11/2026, the way dates are written in India
    return date.fromisoformat(iso).strftime("%d/%m/%Y")


def plate(reg: str) -> str:  # KA01AB1234 -> KA 01 AB 1234
    return f"{reg[:2]} {reg[2:4]} {reg[4:6]} {reg[6:]}"


def mobile(phone: str) -> str:  # 9800000101 -> +91 98000 00101
    return f"+91 {phone[:5]} {phone[5:]}"


def rupees(amount: int) -> str:  # Indian digit grouping: 111510 -> 1,11,510.00
    s = str(amount)
    head, groups = s[:-3], [s[-3:]]
    while len(head) > 2:
        groups.insert(0, head[-2:])
        head = head[:-2]
    return ",".join(([head] if head else []) + groups) + ".00"


def wrap(draw, text: str, fnt, width: int) -> list[str]:
    lines, line = [], ""
    for word in text.split():
        if draw.textlength(f"{line} {word}".strip(), font=fnt) <= width:
            line = f"{line} {word}".strip()
        else:
            lines.append(line)
            line = word
    return lines + [line]


def stamp(draw, x: int, y: int):
    draw.rectangle((x, y, x + 230, y + 64), outline=RED, width=4)
    draw.text((x + 24, y + 10), "SAMPLE", font=font(40), fill=RED)


def scan_look(img: Image.Image, rng: random.Random) -> Image.Image:
    """Make a clean drawing look like a phone scan: slightly tilted, a little blurry, with specks."""
    img = img.rotate(rng.uniform(-1.5, 1.5), resample=Image.Resampling.BICUBIC, fillcolor=(232, 231, 226))
    draw = ImageDraw.Draw(img)
    for _ in range(600):
        g = rng.randint(120, 200)
        draw.point((rng.randrange(img.width), rng.randrange(img.height)), fill=(g, g, g))
    return img.filter(ImageFilter.GaussianBlur(0.8))


def claim_form(claim: dict, rng: random.Random) -> Image.Image:
    f = claim["fields"]
    img = Image.new("RGB", (1240, 1754), PAPER)  # an A4 page at 150 dpi
    draw = ImageDraw.Draw(img)
    small, pen = font(24), font(30)
    draw.text((80, 70), "DemoSure General Insurance Ltd.", font=font(44), fill=BLACK)
    draw.text((80, 130), "MOTOR CLAIM FORM", font=font(30), fill=BLACK)
    draw.text((640, 136), f"Form no: {claim['claim_id']}", font=small, fill=BLACK)
    stamp(draw, 930, 50)
    draw.line((80, 185, 1160, 185), fill=BLACK, width=3)
    y = 215

    def section(title):
        nonlocal y
        draw.rectangle((80, y, 1160, y + 42), fill=(226, 226, 226))
        draw.text((95, y + 9), title, font=small, fill=BLACK)
        y += 70

    def row(label, value):
        nonlocal y
        draw.text((95, y + 4), label, font=small, fill=BLACK)
        draw.line((470, y + 38, 1145, y + 38), fill=(160, 160, 160), width=1)
        draw.text((480, y), value, font=pen, fill=INK)  # blue "pen" handwriting
        y += 62

    section("A. POLICY AND POLICYHOLDER")
    row("Policy number", f["policy_number"])
    row("Name of policyholder", f["policyholder_name"])
    row("Mobile number", mobile(f["phone"]))
    row("Email", f["email"])
    section("B. VEHICLE")
    row("Registration number", plate(f["vehicle_reg_number"]))
    row("Make and model", f["vehicle_make_model"])
    section("C. INCIDENT")
    row("Date of incident", day_first(f["incident_date"]))
    draw.text((95, y + 4), "Type of loss", font=small, fill=BLACK)
    for i, loss in enumerate(["Accident", "Theft", "Flood", "Fire"]):
        x = 480 + i * 165
        draw.rectangle((x, y + 4, x + 28, y + 32), outline=BLACK, width=2)
        if loss.lower() == f["incident_type"]:  # tick the box with an X
            draw.line((x + 5, y + 9, x + 23, y + 27), fill=INK, width=4)
            draw.line((x + 23, y + 9, x + 5, y + 27), fill=INK, width=4)
        draw.text((x + 40, y + 4), loss, font=small, fill=BLACK)
    y += 62
    row("City of incident", f["incident_city"])
    for i, line in enumerate(wrap(draw, f["description"], pen, 660)):
        row("What happened" if i == 0 else "", line)
    section("D. DECLARATION")
    draw.text((95, y), "I declare that the details in this form are true and complete.", font=small, fill=BLACK)
    y += 60
    row("Signature", f["policyholder_name"])
    row("Date", day_first(f["report_date"]))
    draw.text((80, 1690), WARNING, font=small, fill=RED)
    return scan_look(img, rng)


def police_report(claim: dict, rng: random.Random) -> Image.Image:
    f = claim["fields"]
    img = Image.new("RGB", (1240, 1400), PAPER)
    draw = ImageDraw.Draw(img)
    text = font(26)
    draw.text((80, 70), "FIRST INFORMATION REPORT (FIR) - COPY", font=font(36), fill=BLACK)
    stamp(draw, 930, 150)
    y = 160
    for line in [f"Police station: {f['police_station']}", f"District: {f['incident_city']}",
                 f"FIR No.: {f['fir_number']}", f"Date of FIR: {day_first(f['fir_date'])}",
                 f"Complainant: {f['policyholder_name']}, mobile {mobile(f['phone'])}",
                 f"Vehicle: {plate(f['vehicle_reg_number'])} ({f['vehicle_make_model']})",
                 f"Date of theft: {day_first(f['incident_date'])}", "", "Facts in brief:"]:
        draw.text((80, y), line, font=text, fill=BLACK)
        y += 50
    story = f"The complainant reports that the vehicle above was stolen. {f['description']} Search is in progress."
    for line in wrap(draw, story, text, 1060):
        draw.text((80, y), line, font=text, fill=BLACK)
        y += 40
    draw.text((80, y + 60), "Officer in charge (sample)", font=text, fill=BLACK)
    draw.text((80, 1340), WARNING, font=font(24), fill=RED)
    return scan_look(img, rng)


def invoice_pdf(claim: dict, path: Path):
    f = claim["fields"]
    pdf = canvas.Canvas(str(path), pagesize=A4)
    w, h = A4
    pdf.setFont("Helvetica-Bold", 18)
    pdf.drawString(50, h - 60, f["garage_name"])
    pdf.setFont("Helvetica", 10)
    pdf.drawString(50, h - 78, f"Shop 12, Main Road, {f['incident_city']}   |   GSTIN: SAMPLE")
    pdf.setFont("Helvetica-Bold", 14)
    pdf.drawRightString(w - 50, h - 60, "TAX INVOICE")
    pdf.setFont("Helvetica", 10)
    y = h - 120
    for label, value in [("Invoice No.", f["invoice_number"]), ("Invoice Date", day_first(f["invoice_date"])),
                         ("Customer", f["policyholder_name"]), ("Vehicle No.", plate(f["vehicle_reg_number"])),
                         ("Make / Model", f["vehicle_make_model"])]:
        pdf.drawString(50, y, f"{label}:")
        pdf.drawString(150, y, value)
        y -= 16
    y -= 14
    pdf.setFillGray(0.88)
    pdf.rect(50, y - 5, w - 100, 18, fill=1, stroke=0)
    pdf.setFillGray(0)
    pdf.setFont("Helvetica-Bold", 10)
    pdf.drawString(56, y, "No.")
    pdf.drawString(90, y, "Description")
    pdf.drawRightString(w - 56, y, "Amount (Rs)")
    pdf.setFont("Helvetica", 10)
    for i, item in enumerate(f["line_items"], start=1):
        y -= 20
        pdf.drawString(56, y, str(i))
        pdf.drawString(90, y, item["item"])
        pdf.drawRightString(w - 56, y, rupees(item["amount_inr"]))
    y -= 12
    pdf.line(50, y, w - 50, y)
    for label, value in [("Subtotal", f["subtotal_inr"]), ("GST @ 18%", f["gst_inr"]), ("Total", f["invoice_total_inr"])]:
        y -= 18
        pdf.setFont("Helvetica-Bold" if label == "Total" else "Helvetica", 10)
        pdf.drawRightString(w - 160, y, label)
        pdf.drawRightString(w - 56, y, rupees(value))
    pdf.setFont("Helvetica", 10)
    pdf.drawRightString(w - 50, 110, "Authorised signatory")
    pdf.setFillColorRGB(0.8, 0.1, 0.1)
    pdf.setFont("Helvetica-Bold", 10)
    pdf.drawCentredString(w / 2, 40, WARNING)
    pdf.save()


# ---------- 3. Write everything to disk ----------

def build(out_dir=None, db_path=None) -> list[dict]:
    """Create the policy database and the 40 claims. Seed 42 gives the same claims every time."""
    rng = random.Random(42)
    seed(db_path)
    out = Path(out_dir or settings.claims_dir)
    shutil.rmtree(out, ignore_errors=True)
    claims = plan(rng)
    for claim in claims:
        folder = out / claim["claim_id"]
        folder.mkdir(parents=True)
        claim_form(claim, rng).save(folder / "claim_form.jpg", quality=85)
        if "invoice.pdf" in claim["documents"]:
            invoice_pdf(claim, folder / "invoice.pdf")
        if "police_report.jpg" in claim["documents"]:
            police_report(claim, rng).save(folder / "police_report.jpg", quality=85)
        (folder / "ground_truth.json").write_text(json.dumps(claim, indent=2), encoding="utf-8")
    return claims


if __name__ == "__main__":
    made = build()
    print(f"Made {len(made)} claims in {settings.claims_dir}/ and the policy database {settings.db_path}")
    for scenario in PLAN:
        print(f"  {scenario:<25}{sum(c['scenario'] == scenario for c in made)}")
