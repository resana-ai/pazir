# 10. The signing ceremony: exact hash, step-up code, hash chain, object lock

- Status: accepted
- Date: 2026-10-22

## Context

An employment contract signed in Pazira must hold up later: who signed which text, when, after
reading it, with what proof of identity. Iranian law accepts electronic signatures when the signer
and the document can be tied together reliably; the portal is used on phones over weak networks.

## Decision

1. **Freeze the document.** Sending renders the PDF once (Core's document service) and stores its
   SHA-256; every later step names that hash. Changing anything means a new version that
   supersedes the old one (`supersedes_id`); a signed contract is never edited.
2. **Read before signing.** The challenge requires `viewed_to_end`, which the portal sets only after
   the text was scrolled to the end.
3. **Step-up.** A one-time code is sent to the mobile HR registered (not the one typed at sign-in),
   bound to `purpose:subject:sha256:signer`; five wrong attempts lock the challenge, three codes
   per 15 minutes and ten per day per person. Attempts are counted in their own transaction so a
   failed signature still counts.
4. **Evidence.** Each signature is a `signature_records` row with the previous record's hash
   (a hash chain per contract), the IP, user agent and time. The completed contract gets a
   certificate PDF listing the signers and the hash.
5. **Immutability.** The signed copy is stored with S3 object lock (compliance mode, 10 years) in
   a lock-enabled bucket; retention jobs skip locked objects and legal hold stops deletion.
6. **Paper is allowed.** A wet-ink scan can be uploaded instead; the record says so.
7. **Never an agent.** Signing, sending an offer and probation decisions are `human_only`; MCP
   tools answer `requires_human`.

## Consequences

The ceremony is reproducible from the database and the bucket alone. A lost phone means HR resends
with a corrected mobile, which voids the open challenge.
