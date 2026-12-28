# Workspace search

Resana Core calls `pazira.search_records` from the organization search. A direct MCP client uses the local tool name `search_records` and the same organization and person as the product page. The caller needs `pazira.new_hires:read`. The tool has read access only.

Search covers visible new hires by name, job title, and department. Results show the role and department only. The request takes a query of 2 to 80 characters and an optional limit of 1 to 20. Core requests six results. To retrieve three results through MCP, send this request to the authenticated MCP endpoint.

```json
{
  "jsonrpc": "2.0",
  "id": 1,
  "method": "tools/call",
  "params": { "name": "search_records", "arguments": { "q": "تهران", "limit": 3 } }
}
```

The response contains `total`, the count of visible matches, and `items`. Each item has `id`, `kind` (`onboarding`), `title`, `note`, and an absolute `url` for `/new-hires/{id}`. Core accepts links only on the configured product origin. Keep the product web origin and Core’s registered public URL in sync. A person following a link must still pass the page’s access checks.

An empty result means no visible records matched. If the product does not answer, check the product’s availability and access settings before interpreting the results. The [tool catalog](agent-actions.md) describes other available actions.
