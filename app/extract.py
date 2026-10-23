import re
from pypdf import PdfReader

def read_pdf_text(path):
    reader = PdfReader(path)
    return "\n".join((pg.extract_text() or "") for pg in reader.pages)

def extract_property(text, source):
    """Pull structured fields with regex; keep full text as prose."""
    rec = {"source": source}

    def find(pattern, cast=str):
        m = re.search(pattern, text, re.IGNORECASE)
        return cast(m.group(1)) if m else None

    rec["beds"] = find(r"(\d+)\s+Bedroom")
    rec["baths"] = find(r"(\d+)\s+Bathroom")
    rec["reception"] = find(r"(\d+)\s+Reception")
    price_raw = find(r"£([\d,]+)")
    rec["price"] = int(price_raw.replace(",","")) if price_raw else None
    rec["postcode"] = find(r"([A-Z]{1,2}\d{1,2}\s*\d[A-Z]{2})")
    rec["tenure"] = find(r"(Freehold|Leasehold)")
    rec["epc"] = find(r"EPC\s+([A-G])")
    rec["council_tax"] = find(r"Council Tax Band\s+([A-H])")

    rec["prose"] = text
    return rec