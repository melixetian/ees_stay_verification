#!/usr/bin/env python3
"""
Send a stay verification request to the EU EES/TCN API.

Install dependency:
    python3 -m pip install requests

Example:
    python3 ees_stay_verification.py
"""

from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass
from typing import Any

import requests

API_URL = "https://travel-europe.europa.eu/api/tcn/stay-verification"

DEFAULT_CORRELATION_ID = "cc815e19229c4edb8517975d71e7826e"
DEFAULT_CAPTCHA_SID = "wt_captcha_6a60d13a6e189"
DEFAULT_CAPTCHA_ANSWER = "ZkYvdFpRRnBhWFo1c2xSOGtudWh5eFVPRW1EK2ZVUm52RzYzUUpYYUZ6MD0="

DEFAULT_ENTRY_DATE = "2026-08-07"
DEFAULT_EXIT_DATE = "2026-08-24"
DEFAULT_STATE_OF_ENTRY = "ITA"
DEFAULT_ISSUING_COUNTRY = "RUS"
DEFAULT_DOCUMENT_TYPE = "P"
DEFAULT_DOCUMENT_NUMBER = "550930048"


@dataclass
class Args:
    correlation_id: str
    captcha_sid: str
    captcha_answer: str
    entry_date: str
    exit_date: str
    state_of_entry: str
    document_type: str
    document_number: str
    issuing_country: str
    timeout: float


def build_payload(args: Args) -> dict[str, Any]:
    return {
        "correlationId": args.correlation_id,
        "captchaParams": {
            "sid": args.captcha_sid,
            "answer": args.captcha_answer,
        },
        "tcn": {
            "travel": {
                "entryDate": args.entry_date,
                "exitDate": args.exit_date,
                "memberStateOfEntry": args.state_of_entry,
            },
            "travelDocument": {
                "documentType": args.document_type,
                "number": args.document_number,
                "issuingCountry": args.issuing_country,
            },
        },
    }


def verify_stay(payload: dict[str, Any], timeout: float) -> dict[str, Any]:
    headers = {
        "Accept": "application/json",
        "Content-Type": "application/json",
        "User-Agent": "ees-stay-verification-script/1.0",
    }

    response = requests.post(API_URL, headers=headers, json=payload, timeout=timeout)
    response.raise_for_status()
    return response.json()


def readable_value(value: Any) -> str:
    if value is None:
        return "не указано"
    if value is True:
        return "да"
    if value is False:
        return "нет"
    return str(value)


def format_response(result: dict[str, Any], args: Args) -> str:
    _captcha: dict[str, dict] = result.get("captchaStatus", {})
    verification: dict[str, dict] = result.get("verificationStatus", {})
    stay: dict[str, dict] = verification.get("intendedPeriodOfStay", {})
    entry_authorisation: dict[str, dict] = verification.get("entryAuthorisation", {})

    lines = [
        "Результат проверки EES",
        "",
        f"Поездка: {args.entry_date} -> {args.exit_date}, страна въезда: {args.state_of_entry}",
        f"Документ: {args.document_type} {args.document_number}, страна выдачи: {args.issuing_country}",
        "",
    ]

    lines.extend(
        [
            "",
            f"Статус проверки: {verification.get('verificationStatus')}",
            f"Тип TCN: {readable_value(verification.get('tcnType'))}",
            "",
            "Период пребывания:",
            f"  Осталось дней на дату въезда: {readable_value(stay.get('remainingDaysOnEntry'))}",
            f"  Осталось дней на дату выезда: {readable_value(stay.get('remainingDaysOnExit'))}",
            f"  Ограничено лимитом: {readable_value(stay.get('isCapped'))}",
            f"  Разрешенная страна: {readable_value(stay.get('authorisedCountry'))}",
            "",
            "Разрешение на въезд:",
            f"  Тип: {readable_value(entry_authorisation.get('entryAuthorisationType'))}",
            (
                "  Ограниченная территориальная действительность: "
                f"{readable_value(entry_authorisation.get('limitedTerritorialValidity'))}"
            ),
        ]
    )

    return "\n".join(lines)


def parse_args() -> Args:
    parser = argparse.ArgumentParser(description="Send a POST request to the EES stay verification API.")
    parser.add_argument(
        "--correlation-id",
        default=DEFAULT_CORRELATION_ID,
    )
    parser.add_argument("--captcha-sid", default=DEFAULT_CAPTCHA_SID)
    parser.add_argument(
        "--captcha-answer",
        default=DEFAULT_CAPTCHA_ANSWER,
    )
    parser.add_argument("--entry-date", default=DEFAULT_ENTRY_DATE)
    parser.add_argument("--exit-date", default=DEFAULT_EXIT_DATE)
    parser.add_argument("--state-of-entry", default=DEFAULT_STATE_OF_ENTRY)
    parser.add_argument("--document-type", default=DEFAULT_DOCUMENT_TYPE)
    parser.add_argument("--document-number", default=DEFAULT_DOCUMENT_NUMBER)
    parser.add_argument("--issuing-country", default=DEFAULT_ISSUING_COUNTRY)
    parser.add_argument("--timeout", type=float, default=30.0)

    return Args(**vars(parser.parse_args()))


def main() -> int:
    args = parse_args()
    payload = build_payload(args)
    print(payload)

    try:
        result = verify_stay(payload, args.timeout)
    except requests.HTTPError as exc:
        print(f"HTTP error: {exc}", file=sys.stderr)
        if exc.response is not None:
            print(exc.response.text, file=sys.stderr)
        return 1
    except requests.RequestException as exc:
        print(f"Request failed: {exc}", file=sys.stderr)
        return 1
    except ValueError as exc:
        print(f"Response is not valid JSON: {exc}", file=sys.stderr)
        return 1

    print(format_response(result, args))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
