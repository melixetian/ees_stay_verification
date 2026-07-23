Build a Python application that automates checking the visa verification result on the official EU EES website:

https://travel-europe.europa.eu/ees/check-how-long-you-can-stay

Important:
- Do NOT attempt to bypass, solve, or automate the CAPTCHA.
- The user will solve the CAPTCHA manually.
- Everything else should be fully automated.

========================================
Tech stack
========================================

- Python 3.12+
- Playwright (async API)
- asyncio
- Pydantic v2
- Rich (console output)
- Persistent browser profile

========================================
Goal
========================================

The application should:

1. Launch Chromium using Playwright.
2. Open the EES "Check how long you can stay" page.
3. Automatically fill every field except the CAPTCHA.
4. Wait while the user solves the CAPTCHA.
5. Detect when the CAPTCHA has been completed successfully.
6. Automatically submit the form.
7. Wait for the API response.
8. Parse the JSON.
9. Print a human-friendly summary.
10. Save the full response into a history file.

The user interaction should be reduced to solving the CAPTCHA only.

========================================
Configuration
========================================

Store all user data inside config.json.

Example:

{
  "document_type": "P",
  "passport_number": "550930048",
  "issuing_country": "RUS",
  "member_state": "ITA",
  "entry_date": "2026-08-07",
  "exit_date": "2026-08-24"
}

Never hardcode these values.

========================================
Browser
========================================

Use Playwright persistent context.

Store browser profile in:

user_data/

This should preserve:

- cookies
- localStorage
- sessionStorage

between runs.

========================================
Form filling
========================================

Automatically fill:

- Passport type
- Passport number
- Issuing country
- Intended entry date
- Intended exit date
- Member State of destination

Do not submit immediately.

========================================
CAPTCHA
========================================

The CAPTCHA must always be solved manually.

Do NOT:

- use OCR
- use AI
- use CAPTCHA solving services
- reverse engineer it
- bypass it

The application should simply wait until the CAPTCHA is completed.

========================================
Automatic submit
========================================

Once the CAPTCHA has been solved successfully, automatically click the Submit button.

The user should not have to click Submit manually.

Detect this by observing the page state (for example, the Submit button becoming enabled).

========================================
Reading the result
========================================

Use Playwright's network interception.

Wait for the response to:

POST /api/tcn/stay-verification

Read the response JSON directly from the network.

Do NOT scrape the HTML page unless necessary.

========================================
Models
========================================

Create Pydantic models for:

CaptchaStatus

VerificationStatus

IntendedPeriodOfStay

EntryAuthorisation

VerificationResponse

========================================
Console output
========================================

Display progress messages.

Example:

Opening browser...
Loading page...
Filling form...
Waiting for CAPTCHA...
Submitting...
Waiting for API response...

After completion print:

Verification status: NOT_OK

Remaining days on entry: 0

Remaining days on exit: 0

Entry authorisation: None

========================================
History
========================================

Create history.json.

Append every verification result.

Each entry should contain:

- timestamp
- verification_status
- remaining_days_on_entry
- remaining_days_on_exit
- full_response

Never overwrite previous history.

========================================
Status change detection
========================================

If the previous verification status differs from the new one, print:

====================================
STATUS CHANGED
Previous: NOT_OK
Current: OK
====================================

========================================
Project structure
========================================

project/

    main.py

    browser.py

    parser.py

    models.py

    config.py

    history.py

    config.json

    history.json

    user_data/

========================================
Error handling
========================================

Handle gracefully:

- browser launch failure
- timeout waiting for API response
- network failure
- user closes browser
- unexpected JSON structure
- missing fields

========================================
Code quality
========================================

Requirements:

- fully typed
- async/await everywhere appropriate
- clean architecture
- small reusable functions
- no duplicated code
- no global mutable state
- easy to extend

========================================
Bonus
========================================

Implement automatic browser closing 5 seconds after the result is printed.

If possible, encapsulate browser automation into a BrowserSession class.
