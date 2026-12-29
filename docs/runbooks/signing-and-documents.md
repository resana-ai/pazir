# Runbook: signing and document problems

**Signals:** support tickets "the code never came", "I cannot sign", "the PDF does not open";
`security_alert` notifications for document view limits; `pdf_status` stuck at `pending`.

## Signing

| Symptom                                | Check                                                          | Action                                                                                        |
| -------------------------------------- | -------------------------------------------------------------- | --------------------------------------------------------------------------------------------- |
| code not received                      | Core message status for the OTP (`core.message.failed` events) | the person can ask again after 60 s (3 per 15 min, 10 per day); a wrong mobile is fixed by HR |
| `otp_locked`                           | five wrong codes on the challenge                              | a new challenge after 15 minutes; never unlock by hand                                        |
| `document_changed` on sign             | the contract was re-rendered after the page loaded             | reload the page; the hash shown must match the hash signed                                    |
| PDF `pending` for more than 10 minutes | journeys `housekeeping` loop and Core's render service         | see [journeys-backlog.md](journeys-backlog.md); the render is retried                         |
| a signed contract must change          | never edit                                                     | HR voids it with a reason and sends a replacement (`supersedes_id`); both stay in the history |

## Documents

| Symptom                        | Check                                            | Action                                                                                       |
| ------------------------------ | ------------------------------------------------ | -------------------------------------------------------------------------------------------- |
| upload stops at a chunk        | the portal retries from the chunks the API has   | ask the person to open the page again; uploads expire after 24 h                             |
| `file_infected`                | the scan result in the audit log                 | the file is not stored; ask for a clean copy                                                 |
| view-limit `security_alert`    | `document.view_limit_exceeded` in the audit log  | contact the organisation's owner; the reader is blocked for the hour automatically           |
| erasure refused for a document | legal hold or a signed-contract retention period | explain the retention reason returned in the DSR report; nothing is deleted under legal hold |
