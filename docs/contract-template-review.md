# Contract template approval

Pazira requires two independent legal reviewers by default for new contract template submissions. Complete migration `0010` before submitting. Each reviewer must already hold the required permissions. Assign two eligible people in addition to the author, editors and submitter. An explicit `PAZIRA_TEMPLATE_APPROVALS_REQUIRED=1` setting retains the earlier single-review mode. Keep the setting consistent across API replicas.

The count is fixed when the author submits an organization’s own contract template. Existing reviews keep their original count. An approver must be a person with the existing `pazira_legal_reviewer` relation and `pazira.templates:write` scope. Authors cannot approve their own versions. Two-person reviews also exclude the submitter and people who edited that draft, even if the edit preceded the switch to two reviewers. Editor IDs remain private when a reviewer returns a submission for changes. The single-review path keeps its usual eligibility rules. For drafts that predate editor tracking, start a fresh version to establish a complete history. Return an older two-person submission without a stored submitter for changes, then submit it again.

1. Open **Contract templates** and select the version. Read the clauses and compare them with the preceding version. Select **Send for legal review**.
2. A legal reviewer opens that version and selects **Record first approval**. It remains in review and cannot be used in a new contract. The page shows the count. **Check for updates** reloads the current state.
3. A different legal reviewer reads the current version and selects **Approve**. Pazira rechecks the previous reviewer’s membership and legal role before approving. If that person is no longer eligible, send the version back and submit it for a fresh review.
4. A legal reviewer can return a pending version with a comment. All previous approvals for that submission expire. The author can edit the draft and resubmit it.

The decision applies only to this template version. It does not sign a contract, send an offer, change a letter template, grant permission to an agent or replace Core’s policy decisions. Existing signed documents retain their current status.

## API clients

Read `GET /v1/template-versions/{version_id}` and retain its exact quoted `ETag`. Use a fresh `Idempotency-Key` for each decision and pass the ETag in `If-Match`. To retry a network failure, reuse the same key, body and ETag.

| Action under `/v1/template-versions/{version_id}`      | Result                                                                                |
| ------------------------------------------------------ | ------------------------------------------------------------------------------------- |
| `POST /submit-review`                                  | Sets the approval count for this submission.                                          |
| `POST /approve` with optional `notes` in a JSON object | The first of two leaves `status=in_review`. Only a final vote sets `status=approved`. |
| `POST /request-changes` with a JSON `reason`           | Returns the version to draft and clears the votes.                                    |

Use `approvals_required`, `approvals_received`, `approved_by_me` and `can_approve` to display progress. Intermediate reviewer identity and notes stay private. The final reviewer and final legal review remain visible as before. A replay can return the original receipt. Read the latest state before a new decision.

Two-person approval and return require a single current strong ETag. On 412 or 428, reload the latest version and review it again. Wildcards and validator lists cannot represent a specific version. A repeated vote from the same person returns 409. Returning a version can also resolve a 409 caused by a revoked first reviewer.

## بازبینی حقوقی قالب قرارداد

برای هر ارسال تازهٔ قالب قرارداد، پیش‌فرض دو بازبین حقوقی مستقل است. پس از مهاجرت `0010` دو بازبین دارای مجوز لازم‌اند. نویسنده، ویرایشگران و فرستندهٔ نسخه نمی‌توانند بازبین آن باشند. در بررسی‌های دونفرهٔ قدیمی که فرستنده ثبت نشده، نسخه را برای اصلاح برگردانید و دوباره ارسال کنید. تنظیم صریح `PAZIRA_TEMPLATE_APPROVALS_REQUIRED=1` روش تک‌نفره را حفظ می‌کند. تنظیم همهٔ نمونه‌های API باید یکسان باشد و دسترسی جدیدی ایجاد نمی‌کند.

در صفحهٔ قالب، نسخه و تفاوت بندهای آن را بخوانید و «ارسال برای بررسی حقوقی» را بزنید. بازبین اول «ثبت تأیید اول» را انتخاب می‌کند. نسخه همچنان در حال بررسی است و نمی‌توان از آن برای قرارداد استفاده کرد. بازبین دوم باید نسخهٔ جاری را بخواند و تأیید کند. با «بررسی وضعیت» می‌توانید نتیجهٔ تازه را ببینید.

اگر نقش بازبین اول لغو شده یا متن به اصلاح نیاز دارد، نسخه را با توضیح به نویسنده برگردانید. تأییدهای قبلی دیگر معتبر نیستند. بعد از اصلاح و ارسال دوباره، بررسی از ابتدا شروع می‌شود. در بررسی دونفره، کسی که این پیش‌نویس را ویرایش کرده نمی‌تواند آن را تأیید کند، حتی اگر ویرایش پیش از فعال شدن این گزینه بوده باشد. شناسهٔ ویرایشگران پس از بازگشت نسخه برای اصلاح هم محرمانه می‌ماند. شرایط تأیید یک‌نفره تغییری نکرده است. برای پیش‌نویس‌های قدیمی که سابقهٔ ویرایشگران را ندارند، نسخه‌ای تازه بسازید.

این فرایند فقط برای بازبینی نسخهٔ قالب قرارداد سازمان است. امضای قرارداد، ارسال پیشنهاد، بررسی نامه و مجوزهای دستیار همچنان روال خود را دارند.
