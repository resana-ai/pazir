# 20. Verify the upstream Core release and the local maintenance patch

- Status proposed
- Date 2026-12-27
- Related decision [0016](0016-run-on-the-vendored-real-core.md)

Pazira runs a vendored copy of the real Core for local development and integration. The tree already contains changes to the dependencies, logs and queue offsets. A check of the original digest against this copy fails. The same checks on the upstream files from Pazira commit `de3f6a0` reproduce the expected Core release.

Keep this a temporary exception to the unmodified vendor rule. The [patch](../../platform/core-local.patch) records the existing changes and the checks on product identifiers before and after human approval. It also defers lookup of the account service in organization methods to avoid an import cycle at startup. An identifier check in the gateway cannot replace validation at the route that uses that identifier.

Run `bash platform/check-core.sh` from the product root. The guard checks the active tree and patch against [the vendor record](../../platform/core/VENDOR.json). In a separate temporary directory it reverses the patch, verifies the upstream file count and digest, then reapplies the patch and checks the resulting tree again. The guard does not change checked-in files.

At the next Core upgrade, compare each local change with upstream. Drop fixes that have landed there. When all are available in Core, remove the patch and replace the record with the ordinary upstream vendor record. Run the same guard and the integration suite on the resulting release.
