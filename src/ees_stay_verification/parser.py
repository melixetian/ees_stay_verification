from __future__ import annotations

from typing import Any

from .models import VerificationResponse


def parse_verification_response(payload: dict[str, Any]) -> VerificationResponse:
    return VerificationResponse.model_validate(payload)


def readable_value(value: Any) -> str:
    if value is None:
        return "None"
    if value is True:
        return "yes"
    if value is False:
        return "no"
    return str(value)


def verification_status_value(response: VerificationResponse) -> str | None:
    if response.verification_status is None:
        return None
    return response.verification_status.verification_status


def remaining_days_on_entry(response: VerificationResponse) -> int | None:
    verification = response.verification_status
    stay = verification.intended_period_of_stay if verification else None
    return stay.remaining_days_on_entry if stay else None


def remaining_days_on_exit(response: VerificationResponse) -> int | None:
    verification = response.verification_status
    stay = verification.intended_period_of_stay if verification else None
    return stay.remaining_days_on_exit if stay else None


def format_summary(response: VerificationResponse) -> str:
    captcha = response.captcha_status
    verification = response.verification_status
    stay = verification.intended_period_of_stay if verification else None
    entry_authorisation = verification.entry_authorisation if verification else None

    return "\n".join(
        [
            f"Captcha: {readable_value(captcha.status if captcha else None)}",
            f"Captcha message: {readable_value(captcha.message if captcha else None)}",
            "",
            f"Verification status: {readable_value(verification.verification_status if verification else None)}",
            f"TCN type: {readable_value(verification.tcn_type if verification else None)}",
            "",
            f"Remaining days on entry: {readable_value(stay.remaining_days_on_entry if stay else None)}",
            f"Remaining days on exit: {readable_value(stay.remaining_days_on_exit if stay else None)}",
            f"Is capped: {readable_value(stay.is_capped if stay else None)}",
            f"Authorised country: {readable_value(stay.authorised_country if stay else None)}",
            "",
            (
                "Entry authorisation: "
                f"{readable_value(entry_authorisation.entry_authorisation_type if entry_authorisation else None)}"
            ),
            (
                "Limited territorial validity: "
                f"{readable_value(entry_authorisation.limited_territorial_validity if entry_authorisation else None)}"
            ),
        ]
    )
