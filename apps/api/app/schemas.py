import re
from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from .gst import normalize_gstin

CODE_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9\-./]{2,39}$")
HSN_RE = re.compile(r"^\d{4,8}$")
GSTIN_RE = re.compile(r"^\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]$")
PIN_RE = re.compile(r"^\d{6}$")
PHONE_RE = re.compile(r"^\+?\d[\d \-]{6,17}$")
USERNAME_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{2,31}$")


def clean_code(v: str) -> str:
    v = v.strip().upper()
    if not CODE_RE.match(v):
        raise ValueError("Item code must be 3-40 characters: letters, digits, - . /")
    return v


# ---------------------------------------------------------------- auth / users
class LoginIn(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=256)


class RefreshIn(BaseModel):
    refresh_token: str = Field(min_length=10, max_length=200)


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    username: str
    role: str
    is_active: bool


class TokenOut(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserOut


class PasswordChange(BaseModel):
    old_password: str = Field(min_length=1, max_length=256)
    new_password: str = Field(min_length=10, max_length=128)


class UserCreate(BaseModel):
    username: str
    password: str = Field(min_length=10, max_length=128)
    role: Literal["owner", "staff"] = "staff"

    @field_validator("username")
    @classmethod
    def _username(cls, v: str) -> str:
        v = v.strip().lower()
        if not USERNAME_RE.match(v):
            raise ValueError("Username: 3-32 chars, lowercase letters, digits, . _ -")
        return v


class UserUpdate(BaseModel):
    role: Literal["owner", "staff"] | None = None
    is_active: bool | None = None
    password: str | None = Field(default=None, min_length=10, max_length=128)


# ---------------------------------------------------------------- products
class Suggestion(BaseModel):
    code: str
    label: str


class OdooProduct(BaseModel):
    id: int
    code: str | None
    name: str
    price: float
    hsn: str | None
    gst: float | None


class ProductLookup(BaseModel):
    status: Literal["ready", "needs_input"]
    code: str
    name: str | None
    image: str | None
    odoo_id: int | None
    price: float | None
    hsn: str | None
    gst: float | None
    needs_input: list[str] = []
    gst_hint: float | None = None  # GST slab worked out from Havells TAX / TotalPrice; a suggestion only
    sources: dict[str, bool]
    warnings: list[str] = []


class HsnSuggestion(BaseModel):
    code: str
    label: str
    source: Literal["odoo", "common"]
    uses: int | None = None


class NewProduct(BaseModel):
    code: str
    name: str = Field(min_length=1, max_length=200)
    price: float = Field(gt=0, le=10_000_000, description="Selling price INCLUDING GST")
    hsn: str
    gst: float = Field(description="Total GST percent, e.g. 18")

    @field_validator("code")
    @classmethod
    def _code(cls, v: str) -> str:
        return clean_code(v)

    @field_validator("hsn")
    @classmethod
    def _hsn(cls, v: str) -> str:
        v = v.strip()
        if not HSN_RE.match(v):
            raise ValueError("HSN must be 4-8 digits")
        return v


class ProductPatch(BaseModel):
    hsn: str | None = None
    gst: float | None = None
    price: float | None = Field(default=None, gt=0, le=10_000_000, description="Selling price INCLUDING GST")

    @field_validator("hsn")
    @classmethod
    def _hsn(cls, v):
        if v is None:
            return v
        v = v.strip()
        if not HSN_RE.match(v):
            raise ValueError("HSN must be 4-8 digits")
        return v

    @model_validator(mode="after")
    def _any(self):
        if self.hsn is None and self.gst is None and self.price is None:
            raise ValueError("Provide at least one of hsn, gst, price")
        return self


# ---------------------------------------------------------------- customers
class CustomerOut(BaseModel):
    id: int
    name: str
    phone: str | None = None
    vat: str | None = None
    street: str | None = None
    city: str | None = None
    zip: str | None = None
    state: str | None = None
    country: str | None = None


class GeoCountry(BaseModel):
    code: str
    name: str


class GeoState(BaseModel):
    code: str | None
    name: str


class GstDetails(BaseModel):
    gstin: str
    state_code: str
    state: str
    country: str = "IN"
    source: Literal["provider", "gstin"]  # provider = name/address fetched; gstin = only state derived
    legal_name: str | None = None
    trade_name: str | None = None
    street: str | None = None
    city: str | None = None
    zip: str | None = None
    status: str | None = None
    warnings: list[str] = []


class NewCustomer(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    phone: str | None = None
    gstin: str | None = None
    street: str | None = Field(default=None, max_length=120)
    city: str | None = Field(default=None, max_length=60)
    zip: str | None = Field(default=None, description="6-digit PIN code")
    state: str | None = Field(default=None, max_length=80, description="State name or code, e.g. Punjab or PB")
    country: str = Field(default="IN", min_length=2, max_length=2, description="ISO country code")

    @field_validator("country")
    @classmethod
    def _country(cls, v):
        return v.strip().upper()

    @field_validator("state")
    @classmethod
    def _state(cls, v):
        return " ".join(v.split()) if v and v.strip() else None

    @field_validator("street", "city")
    @classmethod
    def _addr(cls, v):
        v = " ".join(v.split()) if v else None
        return v or None

    @field_validator("zip")
    @classmethod
    def _zip(cls, v):
        if not v:
            return None
        v = v.strip()
        if not PIN_RE.match(v):
            raise ValueError("PIN code must be 6 digits")
        return v

    @field_validator("name")
    @classmethod
    def _name(cls, v: str) -> str:
        return " ".join(v.split())

    @field_validator("phone")
    @classmethod
    def _phone(cls, v):
        if not v:
            return None
        v = v.strip()
        if not PHONE_RE.match(v):
            raise ValueError("Invalid phone number")
        return v

    @field_validator("gstin")
    @classmethod
    def _gstin(cls, v):
        if not v:
            return None
        try:
            return normalize_gstin(v)
        except ValueError as e:
            raise ValueError(str(e))


# ---------------------------------------------------------------- invoices
class InvoiceLineIn(BaseModel):
    product_id: int = Field(gt=0)
    quantity: float = Field(default=1, gt=0, le=100_000)
    price_unit: float | None = Field(default=None, ge=0, le=10_000_000, description="Unit price INCLUDING GST")
    serial_numbers: list[str] = Field(default_factory=list, max_length=500)
    description: str | None = Field(default=None, max_length=500)

    @field_validator("serial_numbers")
    @classmethod
    def _serials(cls, v: list[str]) -> list[str]:
        out = []
        for s in v:
            s = s.strip()
            if not s or len(s) > 64 or "\n" in s:
                raise ValueError("Each serial number must be 1-64 characters, one line")
            out.append(s)
        return out

    @model_validator(mode="after")
    def _count(self):
        if len(self.serial_numbers) > self.quantity:
            raise ValueError("More serial numbers than quantity")
        return self


class InvoiceIn(BaseModel):
    partner_id: int = Field(gt=0)
    lines: list[InvoiceLineIn] = Field(min_length=1, max_length=100)
    confirm: bool = Field(default=False, description="Post the invoice immediately and assign its bill number")
    invoice_date: date | None = Field(default=None, description="Defaults to today in Odoo; cannot be in the future")
    ref: str | None = Field(default=None, max_length=64, description="Customer reference / PO number")
    note: str | None = Field(default=None, max_length=500, description="Internal note printed under the bill")

    @field_validator("invoice_date")
    @classmethod
    def _not_future(cls, v):
        if v and v > date.today():
            raise ValueError("Invoice date cannot be in the future")
        return v

    @field_validator("ref", "note")
    @classmethod
    def _blank(cls, v):
        return (v or "").strip() or None


class PartnerRef(BaseModel):
    id: int | None
    name: str | None


class InvoiceLineOut(BaseModel):
    name: str
    product_id: int | None
    quantity: float
    price_unit: float
    price_total: float


class InvoiceSummary(BaseModel):
    id: int
    name: str | None
    state: str | None
    partner: PartnerRef
    invoice_date: str | None
    amount_total: float
    payment_state: str | None


class InvoiceOut(InvoiceSummary):
    amount_untaxed: float
    amount_tax: float
    ref: str | None = None
    note: str | None = None
    customer_gstin: str | None = None
    customer_address: str | None = None
    lines: list[InvoiceLineOut] = []
    warnings: list[str] = []
