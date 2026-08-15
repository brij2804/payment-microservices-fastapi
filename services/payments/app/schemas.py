from __future__ import annotations

import enum

from pydantic import BaseModel, ConfigDict, Field

from pay_common.timeutil import IsoDatetime


# --- POST /payments -------------------------------------------------------- #


class CreatePaymentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    order_id: str = Field(..., min_length=1)
    payment_method_id: str = Field(..., min_length=1)
    amount: int = Field(..., gt=0, description="Amount in minor currency units.")
    currency: str = Field(..., min_length=3, max_length=3)


class CreatePaymentResponse(BaseModel):
    payment_id: str
    order_id: str
    status: str
    amount: int
    currency: str
    client_secret: str | None = None
    created_at: IsoDatetime


# --- GET /payments/{id} ---------------------------------------------------- #


class PaymentMethodSummary(BaseModel):
    brand: str | None = None
    last4: str | None = None


class PaymentDetailResponse(BaseModel):
    payment_id: str
    order_id: str
    status: str
    amount: int
    currency: str
    payment_method_summary: PaymentMethodSummary
    created_at: IsoDatetime
    updated_at: IsoDatetime


# --- POST /payments/{id}/refund -------------------------------------------- #


class RefundReason(str, enum.Enum):
    duplicate = "duplicate"
    fraudulent = "fraudulent"
    requested_by_customer = "requested_by_customer"


class RefundRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    amount: int | None = Field(default=None, gt=0, description="Omit to refund full remaining balance.")
    reason: RefundReason | None = None


class RefundResponse(BaseModel):
    payment_id: str
    refund_id: str
    status: str
    amount: int
    currency: str


# --- GET /customers/{id}/transactions -------------------------------------- #


class TransactionItem(BaseModel):
    payment_id: str
    order_id: str
    amount: int
    currency: str
    status: str
    created_at: IsoDatetime


class TransactionListResponse(BaseModel):
    transactions: list[TransactionItem]
    page: int
    page_size: int
    total: int


# --- POST /webhooks/stripe ------------------------------------------------- #


class WebhookAck(BaseModel):
    received: bool = True
