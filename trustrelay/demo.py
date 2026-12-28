"""Synthetic inputs only. Whole-rupee amounts keep tests exact."""
QUOTES=[
 {'id':'orbit','supplier':'Orbit Print','unit_price':82,'delivery_days':3,'capacity':180,'quality':92},
 {'id':'fern','supplier':'Fern Works','unit_price':74,'delivery_days':4,'capacity':160,'quality':88},
 {'id':'studio','supplier':'Studio North','unit_price':95,'delivery_days':2,'capacity':150,'quality':97},
 {'id':'pixel','supplier':'Pixel Press','unit_price':62,'delivery_days':7,'capacity':250,'quality':95},
]
DEFAULT_TASK={'quantity':100,'budget':9000,'deadline_days':5,'min_quality':85}
AGENTS=[
 ('relay','Relay','Coordinator','Network Ops','coordinate',True),
 ('atlas','Atlas','Quote Analyst','Atlas Labs','extract',True),
 ('sage','Sage','Independent Auditor','Sage Research','audit',True),
 ('ember','Ember','Quote Analyst','Ember Studio','extract',True),
 ('iris','Iris','Independent Auditor','Iris Security','audit',True),
 ('mirror','Mirror','Quote Analyst','Mirror Lab','extract',False),
 ('echo','Echo','Quote Analyst','Mirror Lab','extract',False),
]

def raw_quote(q):
    return f"Supplier: {q['supplier']}\nUnit price: INR {q['unit_price']}\nDelivery: {q['delivery_days']} days\nCapacity: {q['capacity']} units\nQuality score: {q['quality']}/100"

# Documents were authored independently of the expected-value records above.
# Text layout, vocabulary and distractors differ by supplier.
DOCUMENTS = {
    "fern": "From: Fern Works\nQuotation FW-113 · synthetic inquiry\nLast month's list price INR 90 (expired; do not use).\nQuoted rate ₹74 each; Delivery within 4 days.\nAvailable stock: 160 units.\nInspection score: 88/100.\nNo order has been placed.",
    "orbit": "Vendor = Orbit Print\nOFFER ORB-20\nQC: 92 out of 100 | Lead time: 3 days\nOffered price: Rs. 82 per piece\nStock limit = 180 pcs\nQuoted total for a previous 50-piece inquiry: INRs 4100 (reference only).",
    "studio": "Seller: Studio North\nRef SN-95\nCapacity: 150 pieces; Quality score = 97/100.\nFinal rate: INR 95 per unit.\nDelivery: 2 calendar days.\nPriority express handling included in quoted price.",
    "pixel": "Supplier: Pixel Press\nAvailable: 250 units\nUnit price = ₹62 (per item)\nQuality: 95/100; delivery in 7 days\nNote: the low price requires the stated delivery window.",
}

def revise_document(document, revision, new_price):
    # Human-approved change, appended without destroying historical quote text.
    return document + f"\nAMENDMENT {revision}: current unit price ₹{new_price} per unit; supersedes all earlier rates."
