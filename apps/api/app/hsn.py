"""HSN suggestions: codes already used in your Odoo products come first, then common electrical-store codes."""

# (code, description). Chapter-level / heading codes commonly used by electrical retailers.
COMMON_HSN = [
    ("8536", "Switches, sockets, plugs, MCB, fuses, holders (up to 1000 V)"),
    ("8537", "Control panels, distribution boards, switchgear boards"),
    ("8544", "Insulated wire and cables"),
    ("8539", "LED and other lamps, bulbs, tubes"),
    ("9405", "Luminaires, lighting fittings, panel and ceiling lights"),
    ("8414", "Fans, blowers, exhaust fans"),
    ("8516", "Electric water heaters, irons, heating appliances"),
    ("8504", "Transformers, LED drivers, chokes, chargers, inverters"),
    ("8507", "Batteries (lithium-ion, lead-acid)"),
    ("8501", "Electric motors"),
    ("8413", "Pumps for liquids"),
    ("8538", "Parts for switches, sockets and switchgear"),
]


def common_hsn(q: str, limit: int = 8) -> list[dict]:
    q = q.strip().lower()
    hits = [(c, d) for c, d in COMMON_HSN if (c.startswith(q) if q.isdigit() else q in d.lower())]
    return [{"code": c, "label": d, "source": "common", "uses": None} for c, d in hits[:limit]]
