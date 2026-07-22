from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class ApiModel(BaseModel):
    model_config = ConfigDict(extra="allow", populate_by_name=True)


class CaptchaStatus(ApiModel):
    status: str | None = None
    message: str | None = None


class IntendedPeriodOfStay(ApiModel):
    remaining_days_on_entry: int | None = Field(default=None, alias="remainingDaysOnEntry")
    remaining_days_on_exit: int | None = Field(default=None, alias="remainingDaysOnExit")
    is_capped: bool | None = Field(default=None, alias="isCapped")
    authorised_country: str | None = Field(default=None, alias="authorisedCountry")


class EntryAuthorisation(ApiModel):
    entry_authorisation_type: str | None = Field(default=None, alias="entryAuthorisationType")
    limited_territorial_validity: Any | None = Field(default=None, alias="limitedTerritorialValidity")


class VerificationStatus(ApiModel):
    tcn_type: str | None = Field(default=None, alias="tcnType")
    verification_status: str | None = Field(default=None, alias="verificationStatus")
    intended_period_of_stay: IntendedPeriodOfStay | None = Field(default=None, alias="intendedPeriodOfStay")
    entry_authorisation: EntryAuthorisation | None = Field(default=None, alias="entryAuthorisation")


class VerificationResponse(ApiModel):
    captcha_status: CaptchaStatus | None = Field(default=None, alias="captchaStatus")
    verification_status: VerificationStatus | None = Field(default=None, alias="verificationStatus")
