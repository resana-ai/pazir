# 11. Documents: encrypted at rest, resumable uploads, named readers only

- Status: accepted
- Date: 2026-10-22

## Context

New hires send national ID cards, degrees, insurance histories and bank details, often from a
phone on a weak connection. The organisation's owner should not see them by default; payroll does.

## Decision

- **Resumable uploads.** `POST /v1/portal/documents` opens an upload with a chunk size; chunks are
  `PUT` in any order and completion assembles, checks size and type, scans for malware and reads
  the fields we are allowed to extract. The portal forwards chunks through its own route handler,
  so the browser never holds the access token.
- **Encryption.** Files and sensitive fields (national id, Sheba, address, free-text answers) are
  encrypted with AES-GCM under a per-organisation key derived from the vault (`FieldCipher`);
  lookups use HMAC `contact_key`s, never the clear value.
- **Named readers.** Only users named in Settings → sensitive readers (three at most) see document
  content, full national ids and full Sheba numbers; HR sees status and masked values; the owner
  is not a reader unless named.
- **Short links.** A view is a 60-second signed link with the viewer's name and time as a watermark
  header; downloads need a written reason. Every view is audited and a burst of views alerts the
  owner.
- **Retention.** Each requirement carries a retention period; a daily job purges expired files
  (respecting legal hold) and wrong files can be deleted early with a reason, which requests them
  again.

## Consequences

Support (`ops`) sees metadata only. Re-encryption on key rotation is a background job reading the
key id stored with each ciphertext.
