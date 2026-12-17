"""``python -m pazira_api.jobs.schedule``: every scheduled job of this product, for a deployment
without Kubernetes. The Helm chart runs the same list as CronJobs; a test keeps the two equal."""

from pazira_common.cron import Job, main

JOBS = (
    Job("expire-offers", "5 * * * *", ("pazira_api.jobs.expire_offers",)),
    Job("signing-reminders", "15 * * * *", ("pazira_api.jobs.signing_reminders",)),
    Job("purge-documents", "0 3 * * *", ("pazira_api.jobs.purge_documents",)),
    Job("retention", "30 3 * * *", ("pazira_api.jobs.retention",)),
    Job("legal-params-sync", "0 4 * * *", ("pazira_api.jobs.legal_params_sync",)),
    Job("signatory-expiry", "0 8 * * *", ("pazira_api.jobs.signatory_expiry",)),
    Job("usage-report", "0 2 * * *", ("pazira_api.jobs.usage_report",)),
    Job("purge-exports", "45 * * * *", ("pazira_api.jobs.purge_exports",)),
)

if __name__ == "__main__":
    main(JOBS)
