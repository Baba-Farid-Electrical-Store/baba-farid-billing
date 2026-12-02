import asyncio
import hashlib
import json
import logging
from typing import Annotated

from fastapi import APIRouter, Header, Query, Request, Response
from sqlalchemy import delete, select, update
from sqlalchemy.exc import IntegrityError

from ..audit import audit
from ..clients.odoo import OdooError
from ..deps import CurrentUser, OdooDep, OwnerUser, SessionDep, SettingsDep
from ..errors import AppError
from ..models import IdempotencyKey
from ..schemas import InvoiceIn, InvoiceOut, InvoiceSummary
from ..utils import to_odoo_price

router = APIRouter(prefix="/invoices", tags=["invoices"])
log = logging.getLogger("invoices")


async def _get_or_404(odoo, invoice_id: int) -> dict:
    inv = await odoo.get_invoice(invoice_id)
    if inv is None:
        raise AppError(404, "invoice_not_found", "Invoice not found")
    return inv


async def _create(body: InvoiceIn, odoo, settings) -> dict:
    lines = [ln.model_dump() for ln in body.lines]
    priced = [ln for ln in lines if ln["price_unit"] is not None]
    products = await asyncio.gather(*(odoo.get_product(ln["product_id"]) for ln in priced))
    for ln, p in zip(priced, products):  # prices arrive GST-inclusive; Odoo wants them before tax
        if p is None:
            raise AppError(422, "product_not_found", f"Product {ln['product_id']} was not found in Odoo")
        if p["gst"] is None and not settings.odoo_prices_tax_included:
            raise AppError(422, "gst_missing", f"{p['name']} has no GST rate in Odoo. Save its GST first.")
        ln["price_unit"] = to_odoo_price(ln["price_unit"], p["gst"], settings)
    invoice_id = await odoo.create_draft_invoice(
        body.partner_id, lines, body.invoice_date, body.ref, body.note)
    warnings: list[str] = []
    if body.confirm:
        try:
            await odoo.post_invoice(invoice_id)
        except OdooError as e:
            # Keep the draft (never lose the sale) and tell the app it still needs confirming.
            log.warning("confirm failed for draft %s: %s", invoice_id, e)
            warnings.append(f"Draft created but not confirmed: {e}")
    inv = await _get_or_404(odoo, invoice_id)
    inv["warnings"] = warnings
    return inv


@router.post("", response_model=InvoiceOut, status_code=201)
async def create_invoice(
    body: InvoiceIn, request: Request, response: Response, user: CurrentUser, odoo: OdooDep, session: SessionDep,
    settings: SettingsDep,
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key", max_length=128)] = None,
):
    """Create a draft invoice (or a confirmed one with confirm=true).

    Send a unique Idempotency-Key per bill from the app: if the phone loses signal and retries,
    the same invoice is returned instead of a duplicate being created.
    """
    row = None
    user_id = user.id  # read now: a rollback below expires ORM objects
    if idempotency_key:
        req_hash = hashlib.sha256(body.model_dump_json().encode()).hexdigest()
        row = IdempotencyKey(user_id=user_id, key=idempotency_key, request_hash=req_hash, status="pending")
        session.add(row)
        try:
            await session.commit()
        except IntegrityError:
            await session.rollback()
            existing = (await session.execute(select(IdempotencyKey).where(
                IdempotencyKey.user_id == user_id, IdempotencyKey.key == idempotency_key))).scalar_one()
            if existing.request_hash != req_hash:
                raise AppError(422, "idempotency_key_reused", "This Idempotency-Key was used for a different invoice")
            if existing.status == "done" and existing.response_json:
                response.status_code = 200
                response.headers["Idempotent-Replay"] = "true"
                return json.loads(existing.response_json)
            raise AppError(409, "request_in_progress",
                           "The first attempt is still running or was interrupted. Check recent invoices before retrying.")
    row_id = row.id if row is not None else None
    try:
        inv = await _create(body, odoo, settings)
    except BaseException:
        if row_id is not None:
            await session.execute(delete(IdempotencyKey).where(IdempotencyKey.id == row_id))
            await session.commit()
        raise
    if row_id is not None:
        await session.execute(update(IdempotencyKey).where(IdempotencyKey.id == row_id)
                              .values(status="done", response_json=json.dumps(inv)))
        await session.commit()
    await audit(session, request, user, "invoice_created", invoice_id=inv["id"], partner_id=body.partner_id,
                lines=len(body.lines), state=inv["state"])
    return inv


@router.get("", response_model=list[InvoiceSummary])
async def list_invoices(_: CurrentUser, odoo: OdooDep, q: Annotated[str | None, Query(max_length=60)] = None,
                        limit: Annotated[int, Query(ge=1, le=100)] = 20, offset: Annotated[int, Query(ge=0)] = 0):
    return await odoo.list_invoices(q.strip() if q else None, limit, offset)


@router.get("/{invoice_id}", response_model=InvoiceOut)
async def get_invoice(invoice_id: int, _: CurrentUser, odoo: OdooDep):
    return await _get_or_404(odoo, invoice_id)


@router.post("/{invoice_id}/confirm", response_model=InvoiceOut)
async def confirm_invoice(invoice_id: int, request: Request, user: CurrentUser, odoo: OdooDep, session: SessionDep):
    """Post a draft: Odoo assigns the next bill number."""
    inv = await _get_or_404(odoo, invoice_id)
    if inv["state"] != "draft":
        raise AppError(409, "not_draft", f"Invoice is already {inv['state']}")
    await odoo.post_invoice(invoice_id)
    inv = await _get_or_404(odoo, invoice_id)
    inv["warnings"] = []
    await audit(session, request, user, "invoice_confirmed", invoice_id=invoice_id, number=inv["name"])
    return inv


@router.get("/{invoice_id}/pdf")
async def invoice_pdf(invoice_id: int, _: CurrentUser, odoo: OdooDep):
    inv = await _get_or_404(odoo, invoice_id)
    if inv["state"] != "posted":
        raise AppError(409, "not_posted", "Confirm the invoice before downloading the PDF")
    pdf = await odoo.invoice_pdf(invoice_id)
    filename = (inv["name"] or f"invoice-{invoice_id}").replace("/", "-")
    return Response(pdf, media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="{filename}.pdf"'})


@router.delete("/{invoice_id}", status_code=204)
async def delete_draft(invoice_id: int, request: Request, owner: OwnerUser, odoo: OdooDep, session: SessionDep):
    """Owner only, drafts only. Posted bills can never be deleted (their numbers are legal records)."""
    inv = await _get_or_404(odoo, invoice_id)
    if inv["state"] != "draft":
        raise AppError(409, "not_draft", "Only draft invoices can be deleted")
    await odoo.delete_invoice(invoice_id)
    await audit(session, request, owner, "invoice_draft_deleted", invoice_id=invoice_id)
    return Response(status_code=204)
