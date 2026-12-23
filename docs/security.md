# Protecting a synthetic visit

This project demonstrates controls with fictional patients. Running the stack does not establish compliance or clinical suitability. Keep the default loopback binding. Use one API worker. Local HTTP and the private Compose network are intended for development on a trusted machine.

## Information boundaries

| Information | Storage and access | Demo lifetime |
| --- | --- | --- |
| Visit state, text replies, bearer sessions | API and browser memory. Patient token authorizes a single visit. | 15 minutes of inactivity, explicit clear, or restart. Patient token has a one-hour hard limit. |
| Report JSON including name, age, gender, symptoms, history and urgent quote | PostgreSQL ciphertext. Only the assigned doctor can list, view, review or export. | 24 hours from consent, earlier on withdrawal or administrator deletion. |
| Appointment | Random booking and consent IDs, UTC slot and confirmation status remain visible to PostgreSQL. Staff and administrators use the anonymous booking reference in the schedule. | Up to 24 hours from consent. Withdrawal, deleting the associated report or expiry removes the appointment. |
| Feedback | One rating per consent, encrypted free text. Staff and administrators see aggregate metrics. | Same as report. Withdrawal removes feedback and consent. Session end without a booking or report removes them too. |
| Consent and operational metadata | Random IDs, acceptance time, notice version, expiry, assignment, timestamps and numeric ratings remain visible to the database. | Same as report. Expired rows are excluded from clinical and usage queries. A task deletes expired records every 30 seconds while running. |
| Audit events | Actor, role, action, time, record UUID, outcome. Administrator can inspect the latest 200. No names, answers, passwords or tokens. | 30 days. Subject to the same cleanup schedule. These IDs can be linkable, so protect the log. |
| PDF | Generated in memory. The requesting device owns the downloaded file. | Outside server deletion. Remove local copies after testing. |

The notice is a demo agreement. Use **Withdraw consent** while the visit is active to delete its consent and dependent booking, report and feedback. Clearing a completed chat signs out the kiosk while keeping the submitted report and booking. A new kiosk visit cannot resume an old booking. Administrative deletion requires a report UUID and leaves an audit event. Expiry or deletion cannot erase external copies, backups or past disclosures.

## Optional data flows

The base installation does not require cloud inference or delivery. Hosted interview extraction requires deployment configuration and separate per-visit consent. It can send each eligible clinical answer, including treatment and prior care, in a separate request. Any submitted free text can identify someone. Email and WhatsApp require deployment configuration, a preconfigured test recipient, an eligible nonurgent report and a separate request for each channel. Messages contain only a generic demo notice. A local withdrawal cannot recall external requests or delivery metadata. See [inference](architecture.md#optional-hosted-inference) and [notification settings](notifications.md).

## Access and keys

- Run `./scripts/setup-env.sh` on a fresh installation. Preserve the private `.env` securely. Never include it in a build context, issue, screenshot or commit. Avoid printing resolved Compose configuration. Use `docker compose config --quiet` for validation.
- First start seeds three local accounts with independent random passwords and Argon2id hashes. Subsequent starts preserve existing accounts. Changing an environment password alone cannot reset a stored account. The demo routes new visits to the active account named `doctor`. Without that account the records have no reader. The `staff` and `admin` accounts cannot read clinical content.
- Staff tokens last 15 minutes. The API checks the signed JWT and a process-local list of issued tokens, then checks active status and role in the database on protected team routes. Sign-out revokes a token. Restart invalidates all tokens. Use named staff accounts, external identity management, MFA and a shared revocation store before scaling.
- The API encrypts report JSON and feedback comments using AES-256-GCM with a fresh random 96-bit nonce. Associated data binds each envelope to its key version, purpose and row UUID. Report envelopes also bind assignment and consent. A modified record fails authentication. Keys and plaintext exist in the API process. Data encryption cannot protect a compromised application host.
- For planned rotation, provision a fresh 32-byte hex `OPD_DATA_KEY`, a new `OPD_KEY_ID` and a private JSON map of older IDs to hex keys in `OPD_PREVIOUS_KEYS`. Recreate the API and verify access before retiring keys. Keep old keys until all dependent records and backups have expired or been migrated. Loss of a key makes affected ciphertext unreadable. Rotate `OPD_JWT_SECRET` independently.
- Never reuse secrets previously committed in the legacy project. Revoke and replace the old database and mail credentials at their providers, review access logs, and plan history remediation separately. Removing files in a new commit does not remove earlier versions.

## Safeguards and remaining work

| Reference | Demonstrated here | Needed before considering real use |
| --- | --- | --- |
| [HHS Security Rule overview](https://www.hhs.gov/hipaa/for-professionals/security/laws-regulations/index.html) | Authentication, access limits, audit events, integrity checks, at-rest encryption and session expiry. | Determine applicability, perform risk analysis, secure premises and workstations, train staff, enforce TLS, isolate database and migration privileges, manage backups and keys, review business associate arrangements, monitor tamper-resistant logs and exercise incident and recovery plans. |
| [India's DPDP Act 2023](https://www.meity.gov.in/static/uploads/2024/02/Digital-Personal-Data-Protection-Act-2023.pdf), particularly sections 5, 6, 8 and 11–13 | Consent before screening, optional questions, purpose-limited data, review, correction, withdrawal and scheduled erasure. | Review lawful purpose, provide accessible complete notices and contact details, verify identity, implement rights requests after logout, support grievances and breach response, and determine duties for minors and guardians. |
| [DPDP Rules 2025](https://www.meity.gov.in/static/uploads/2025/11/53450e6e5dc0bfa85ebd78686cadad39.pdf) | The demonstration separates access metadata from clinical fields and demonstrates deletion. | Check phased commencement and applicable retention, notice, security, processor and reporting obligations with counsel. The demo time limits are engineering choices. They do not set a hospital's legal retention schedule. |

Clinical review, emergency escalation procedures, language validation, accessibility testing and hospital approval remain necessary. Never rely on an urgent report to summon help. If storage fails the patient can still see urgent guidance without a recorded report.
