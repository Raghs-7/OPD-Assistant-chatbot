# Optional demo notifications

Email and WhatsApp are **off by default**. The kiosk can request a generic notice after a normal, confirmed screening. A notice goes to one preconfigured test inbox or test phone. It contains no report, name, symptoms, appointment, record ID or link. The provider receives recipient and delivery metadata. Use synthetic visits and recipients who have agreed to this demo. Never use these channels for emergency alerts.

> A demo report is ready. Please sign in to the local dashboard to review it.

## Configuration

For an intentional integration test, set `OPD_NOTIFY_ENABLED=true` in the private `.env` and supply all settings for the intended channel. Recreate the backend after changing settings. Keep credentials and test contact details out of version control.

| Channel | Settings | Requirements |
| --- | --- | --- |
| Email | `OPD_NOTIFY_SMTP_HOST`, `OPD_NOTIFY_SMTP_PORT`, `OPD_NOTIFY_SMTP_USER`, `OPD_NOTIFY_SMTP_PASSWORD`, `OPD_NOTIFY_EMAIL_TO` | Implicit TLS with certificate verification, default port 465. The SMTP username must be the authorized sender email address. Use a single test mailbox for delivery. |
| WhatsApp | `OPD_NOTIFY_WHATSAPP_VERSION`, `OPD_NOTIFY_WHATSAPP_PHONE_ID`, `OPD_NOTIFY_WHATSAPP_TOKEN`, `OPD_NOTIFY_WHATSAPP_TO` | Use a supported Graph API version in `vN.N` format, the numeric sender phone ID, an access token and a test recipient number in international digits without a plus sign. |

The WhatsApp adapter uses Meta's [Cloud API text message endpoint](https://www.postman.com/meta/whatsapp-business-platform/request/8gvd47s/send-text-message). Only test where the provider allows a free-form text message. Template-based outreach and delivery webhooks are outside this adapter. Check provider eligibility, messaging rules, data flows and possible charges before enabling it.

## Patient request

Use the current patient bearer before clearing the chat. Only a confirmed, unexpired report is eligible. Urgent and incomplete visits cannot trigger delivery.

1. `GET /api/v1/notifications` lists available channels as `{"channels":["email","whatsapp"]}`. With delivery disabled, the list is empty.
2. Obtain separate permission for that channel. `POST /api/v1/notifications` accepts only `{"channel":"email","consent":true}` or `{"channel":"whatsapp","consent":true}`. The client cannot supply a recipient or message.
3. HTTP 202 means the provider accepted the message. It does not establish receipt. HTTP 409 indicates an ineligible or already attempted notice. HTTP 502 indicates unconfirmed delivery. HTTP 503 indicates a disabled channel.

The single API worker serializes each visit's writes. It records the opt-in in the audit log before delivery, then records the outcome against the report UUID. An interrupted attempt can leave just the opt-in event. No action retries automatically. A failed or uncertain send consumes that channel's single attempt for the visit to avoid duplicate messages. The report is already saved and remains available if messaging fails. Withdrawal removes the local report, but cannot recall mail or messages already sent.

## Offline checks

Run `cd backend && uv run --frozen pytest tests/integration/test_notifications.py`. Tests use mock SMTP and WhatsApp providers. They cover consent, recipient restrictions, concurrent requests, expiry and delivery failures without sending messages.
