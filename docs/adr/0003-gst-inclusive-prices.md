# 0003: Prices are GST-inclusive at the API boundary

**Status:** accepted

## Context
Counter staff quote and think in tax-inclusive (MRP-style) prices. Odoo, by default, stores `list_price` and `price_unit` before tax.

## Decision
Every price in the API (product `price`, new/patched products, invoice `price_unit`) is GST-inclusive. The API converts using the product's total GST rate: `odoo = round(incl / (1 + gst/100), 4)` on the way in and `round(odoo * (1 + gst/100), 2)` on the way out. Group taxes (CGST+SGST) are summed. If Odoo's sale taxes are configured as "included in price", set `ODOO_PRICES_TAX_INCLUDED=true` and no conversion happens. A product without a GST rate cannot be priced on an invoice (`422 gst_missing`).

## Consequences
- Clients never do tax maths.
- Odoo stores 2 decimals, so a converted price can differ from the typed one by a paisa; totals are always Odoo's.
- Changing `ODOO_PRICES_TAX_INCLUDED` after go-live changes how existing prices are interpreted. Don't flip it casually.
- The Havells portal price is ignored on purpose: the shop's own price is authoritative. Havells tax/total only provides a GST *hint*, snapped to an allowed slab (`ALLOWED_GST_RATES`, default 0, 5, 18, 40).
