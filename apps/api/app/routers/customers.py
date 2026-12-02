import logging
from typing import Annotated

from fastapi import APIRouter, Query, Request

from ..audit import audit
from ..deps import CurrentUser, GstDep, OdooDep, SessionDep
from ..errors import AppError
from ..gst import GstError, normalize_gstin, state_from_gstin
from ..schemas import CustomerOut, GeoCountry, GeoState, GstDetails, NewCustomer

router = APIRouter(prefix="/customers", tags=["customers"])
log = logging.getLogger("customers")


@router.get("", response_model=list[CustomerOut])
async def search(_: CurrentUser, odoo: OdooDep, q: Annotated[str, Query(min_length=2, max_length=60)]):
    return await odoo.search_customers(q.strip())


@router.get("/countries", response_model=list[GeoCountry])
async def countries(_: CurrentUser, odoo: OdooDep):
    return await odoo.list_countries()


@router.get("/states", response_model=list[GeoState])
async def states(_: CurrentUser, odoo: OdooDep, country: Annotated[str, Query(min_length=2, max_length=2)] = "IN"):
    return await odoo.list_states(country.upper())


@router.get("/gst/{gstin}", response_model=GstDetails)
async def gst_details(gstin: str, _: CurrentUser, gst: GstDep):
    """Validate a GSTIN, derive its state, and (if a GST API is configured) fetch name and address.

    Always answers 200 for a valid GSTIN: if the provider is off or down, only the state is returned
    (source="gstin") and the user types the rest.
    """
    try:
        g = normalize_gstin(gstin)
    except ValueError as e:
        raise AppError(422, "invalid_gstin", str(e))
    name, _iso = state_from_gstin(g)
    out = {"gstin": g, "state_code": g[:2], "state": name, "country": "IN", "source": "gstin", "warnings": []}
    if not gst.configured:
        out["warnings"].append("Name and address auto-fill is not set up. Enter them manually.")
        return out
    try:
        found = await gst.lookup(g)
    except GstError as e:
        log.warning("gst lookup failed: %s", e)
        out["warnings"].append("Could not fetch details from the GST service. Enter them manually.")
        return out
    if not found:
        out["warnings"].append("No taxpayer found for this GSTIN. Check the number or enter details manually.")
        return out
    out.update(found, source="provider")
    if found.get("status") and found["status"].lower() != "active":
        out["warnings"].append(f"This GSTIN is {found['status']}. Confirm with the customer before billing.")
    return out


@router.post("", response_model=CustomerOut, status_code=201)
async def create(body: NewCustomer, request: Request, user: CurrentUser, odoo: OdooDep, session: SessionDep):
    same = await odoo.search_customers(body.name, limit=5, exact=True)
    for c in same:
        if not body.phone or not c["phone"] or c["phone"].replace(" ", "") == body.phone.replace(" ", ""):
            raise AppError(409, "customer_exists", f"A customer named '{c['name']}' already exists (id {c['id']})")
    state = body.state
    if not state and body.gstin and body.country == "IN":
        state = state_from_gstin(body.gstin)[0]  # GSTIN already tells us the state
    if state:
        known = await odoo.list_states(body.country)
        w = state.lower().replace("&", "and")
        if known and not any(s["name"].lower().replace("&", "and") == w or (s["code"] or "").lower() == w for s in known):
            raise AppError(422, "unknown_state", f"State '{state}' is not in the list for {body.country}")
    customer = await odoo.create_customer(body.name, body.phone, body.gstin, body.street, body.city, body.zip,
                                          state, body.country)
    await audit(session, request, user, "customer_created", partner_id=customer["id"])
    return customer
