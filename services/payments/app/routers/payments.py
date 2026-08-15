from __future__ import annotations

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from pay_common.auth import Principal, get_principal
from pay_common.errors import forbidden, not_found

from ..database import get_db
from ..deps import get_gateway, require_idempotency_key
from ..models import Payment
from ..schemas import (
    CreatePaymentRequest,
    CreatePaymentResponse,
    PaymentDetailResponse,
    PaymentMethodSummary,
    RefundRequest,
    RefundResponse,
)
from ..services import idempotency
from ..services.payment_service import initiate_payment
from ..services.refund_service import issue_refund
from ..services.stripe_gateway import StripeGateway

router = APIRouter(tags=["payments"])


@router.post("/payments", status_code=status.HTTP_201_CREATED, response_model=CreatePaymentResponse)
async def create_payment(
    body: CreatePaymentRequest,
    response: Response,
    db: AsyncSession = Depends(get_db),
    principal: Principal = Depends(get_principal),
    idem_key: str = Depends(require_idempotency_key),
    gateway: StripeGateway = Depends(get_gateway),
):
    payload = body.model_dump()
    endpoint = "POST /payments"
    cached = await idempotency.begin(idem_key, endpoint, payload)
    if cached is not None:
        response.status_code = cached.status
        return cached.body

    try:
        payment = await initiate_payment(
            db,
            caller_subject=principal.subject,
            order_id=body.order_id,
            payment_method_id=body.payment_method_id,
            amount=body.amount,
            currency=body.currency,
            gateway=gateway,
        )
        result = CreatePaymentResponse(
            payment_id=payment.payment_id,
            order_id=payment.order_id,
            status=payment.status.value,
            amount=payment.amount,
            currency=payment.currency,
            client_secret=payment.client_secret,
            created_at=payment.created_at,
        )
        body_out = result.model_dump(mode="json")
        await db.commit()
    except Exception:
        # Free the reservation so the client can retry this key.
        await db.rollback()
        await idempotency.release(idem_key, endpoint)
        raise

    await idempotency.complete(idem_key, endpoint, payload, status.HTTP_201_CREATED, body_out)
    return body_out


@router.get("/payments/{id}", response_model=PaymentDetailResponse)
async def get_payment(
    id: str,
    db: AsyncSession = Depends(get_db),
    principal: Principal = Depends(get_principal),
):
    payment = await db.get(Payment, id)
    if payment is None:
        raise not_found("payment_id", "No payment exists with the given id")
    # Owner or internal service role only.
    if payment.customer_id != principal.subject and not principal.has_role("service", "admin"):
        raise forbidden()
    return PaymentDetailResponse(
        payment_id=payment.payment_id,
        order_id=payment.order_id,
        status=payment.status.value,
        amount=payment.amount,
        currency=payment.currency,
        payment_method_summary=PaymentMethodSummary(brand=payment.card_brand, last4=payment.card_last4),
        created_at=payment.created_at,
        updated_at=payment.updated_at,
    )


@router.post(
    "/payments/{id}/refund",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=RefundResponse,
)
async def refund_payment(
    id: str,
    body: RefundRequest,
    response: Response,
    db: AsyncSession = Depends(get_db),
    principal: Principal = Depends(get_principal),
    idem_key: str = Depends(require_idempotency_key),
    gateway: StripeGateway = Depends(get_gateway),
):
    # customer-service or admin role required; customers cannot self-serve.
    if not principal.has_role("customer-service", "admin"):
        raise forbidden()

    payload = body.model_dump(mode="json")
    endpoint = f"POST /payments/{id}/refund"
    cached = await idempotency.begin(idem_key, endpoint, payload)
    if cached is not None:
        response.status_code = cached.status
        return cached.body

    try:
        refund = await issue_refund(
            db,
            payment_id=id,
            amount=body.amount,
            reason=body.reason.value if body.reason else None,
            gateway=gateway,
        )
        result = RefundResponse(
            payment_id=refund.payment_id,
            refund_id=refund.refund_id,
            status=refund.status.value,
            amount=refund.amount,
            currency=refund.currency,
        )
        body_out = result.model_dump(mode="json")
        await db.commit()
    except Exception:
        await db.rollback()
        await idempotency.release(idem_key, endpoint)
        raise

    await idempotency.complete(idem_key, endpoint, payload, status.HTTP_202_ACCEPTED, body_out)
    return body_out
