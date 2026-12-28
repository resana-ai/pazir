# What Pazira asks of Resana Core v2

Things Pazira's features need that Core v2 does not offer. Each has a setting in Pazira that is off
by default ([ADR 0019](adr/0019-features-that-need-the-previous-core.md)).

1. **A vector store for a product's own documents.** Ask Pazira ranks a handbook of at most 100
   articles with `/ai/rerank`, which embeds the question and every article on each call. A
   `PUT /vectors/{collection}/documents/{id}` and `POST /vectors/{collection}/search`, like the
   previous Core's, would embed each article once.
2. **The company's own mailbox and calendar** (Google, Microsoft) through `/connectors/{provider}/{action}`:
   `send_mail` for the welcome letter, and a Meet link for an event. Pazira sends the welcome letter
   from the company's address only with `PAZIRA_LEGACY_MAILBOX`.
3. **A public appearance of an organisation** (`GET /public/orgs/{org_id}/appearance`: its brand
   color, if it chose to apply it to the products), so the web app can wear it
   (`PAZIRA_LEGACY_CORE`).
4. **A browser companion** (pairing a browser with an organisation, `/companion/*`), for the overlay
   that fills a new hire's form on an HR or insurance site (`PAZIRA_LEGACY_CORE`,
   `PAZIRA_LEGACY_COMPANION`).
5. **A copilot hub** (`/copilot/runs`, `/ai/assist`, `/ai/classify`, `/copilot/briefing`) for the
   Copilot dock and the AI parts of the pages (`RESANA_COPILOT_URL`).
