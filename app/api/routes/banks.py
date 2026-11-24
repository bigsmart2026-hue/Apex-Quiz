"""Bank listing routes backed by the Paystack /bank endpoint."""
from typing import Optional

from fastapi import APIRouter, HTTPException, Query, status

from app.config.settings import get_settings
from app.schemas.common import ErrorCode, ErrorDetail, SuccessResponse
from app.services.paystack import PaystackError, list_banks


router = APIRouter(prefix="/banks", tags=["banks"])


@router.get("", response_model=SuccessResponse[list[dict]])
async def get_banks(
    country: str = Query(
        "nigeria",
        description="nigeria, ghana, kenya or south africa",
    ),
    currency: Optional[str] = Query(
        None,
        description="Filter by currency: NGN, GHS, ZAR or KES",
    ),
    bank_type: Optional[str] = Query(
        None,
        alias="type",
        description="Financial channel: mobile_money or ghipss (Ghana)",
    ),
    pay_with_bank_transfer: Optional[bool] = None,
    pay_with_bank: Optional[bool] = None,
    enabled_for_verification: Optional[bool] = None,
    gateway: Optional[str] = Query(None, description="emandate or digitalbankmandate"),
):
    """Return every supported bank, following Paystack cursor pagination."""
    if not get_settings().PAYSTACK_SECRET_KEY:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=ErrorDetail(
                code=ErrorCode.SERVICE_UNAVAILABLE,
                message="Bank listing is not configured",
                recoverable=False,
                suggestions=["Set PAYSTACK_SECRET_KEY on the server"],
            ).model_dump(),
        )

    try:
        banks = await list_banks(
            country=country,
            currency=currency,
            bank_type=bank_type,
            pay_with_bank_transfer=pay_with_bank_transfer,
            pay_with_bank=pay_with_bank,
            enabled_for_verification=enabled_for_verification,
            gateway=gateway,
        )
    except PaystackError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail=ErrorDetail(
                code=ErrorCode.SERVICE_UNAVAILABLE,
                message=exc.message,
                recoverable=True,
                suggestions=["Try again in a moment"],
            ).model_dump(),
        ) from exc

    return SuccessResponse(data=banks, message="Banks retrieved")
