<p align="center"><img src="apps/web/public/reference/mark.svg" alt="Pazira" width="64" height="64"></p>

<h1 align="center">Pazira</h1>

<p align="center"><strong>Make day one someone’s responsibility</strong></p>

Pazira turns an accepted offer into a practical onboarding plan. Assign a person and a due date to each handoff, review the paperwork and ask the assistant what still stands between a new colleague and a smooth first week.

<p align="center">
<a href="docs/guide/en/features.md"><img src="docs/guide/badges/features.svg" alt="14 Guides" height="28"></a>
<a href="docs/guide/en/interfaces.md#http-operations"><img src="docs/guide/badges/interfaces.svg" alt="195 API" height="28"></a>
<a href="docs/guide/en/agents.md#registered-workflows"><img src="docs/guide/badges/agents.svg" alt="2 Workflows" height="28"></a>
<a href="docs/guide/en/interfaces.md#mcp-tools"><img src="docs/guide/badges/tools.svg" alt="66 MCP tools" height="28"></a>
<a href="docs/guide/en/deployment.md#deploy-kubernetes"><img src="docs/guide/badges/kubernetes.svg" alt="4 Workloads" height="28"></a>
</p>

<p align="center">
<a href="DEVELOPMENT.md"><img src="docs/guide/badges/python.svg" alt="Python" height="28"></a>
<a href="docs/guide/en/interfaces.md"><img src="docs/guide/badges/fastapi.svg" alt="FastAPI" height="28"></a>
<a href="docs/architecture/system.json"><img src="docs/guide/badges/postgres.svg" alt="PostgreSQL" height="28"></a>
<a href="docs/guide/en/index.md"><img src="docs/guide/badges/web.svg" alt="Next.js" height="28"></a>
</p>

<p align="center">
<a href="docs/guide/en/index.md">Start here</a> · <a href="docs/guide/en/features.md">Features</a> · <a href="docs/guide/en/agents.md">AI agents</a> · <a href="docs/guide/en/deployment.md#deploy-kubernetes">Kubernetes</a> · <a href="docs/guide/en/deployment.md#deploy-infrastructure">OpenTofu &amp; Terraform</a> · <a href="docs/guide/en/interfaces.md">API and MCP</a> · <a href="docs/explore.html">Interactive manual (open from checkout)</a>
</p>

<p align="center">
<a href="docs/guide/en/features.md">
<picture>
  <source media="(prefers-reduced-motion: reduce)" srcset="docs/images/journey.png">
  <img src="docs/images/journey.gif" alt="Pazira workflow. Confirm an accepted hire → Review onboarding documents → Review first-week blockers" width="100%">
</picture>
</a>
</p>

**1** [Confirm an accepted hire](docs/guide/en/features.md#topic-hire-intake) · **2** [Review onboarding documents](docs/guide/en/features.md#topic-document-review) · **3** [Review first-week blockers](docs/guide/en/features.md#topic-week-one)

### Inside Pazira

Give every new hire a first week with clear owners and dates. Onboarding — offer acceptance, contract signing, documents, team checklists and probation.

[![Pazira home in dark mode](docs/images/resana-dark.png)](docs/guide/en/index.md)

## Start with a real task

### Get a Saturday starter ready for day one

A new colleague starts on Saturday. Import the confirmed hire or enter it once, select the onboarding journey and assign equipment, paperwork and the first check-in to named owners.

**[Check which new hires are still in draft and who needs a review before day one.](docs/guide/en/features.md#topic-manual-hire)**

![Check which new hires are still in draft and who needs a review before day one.](docs/images/workspace.png)

### Follow the workflow

<p align="center"><img src="docs/guide/figures/guide-hire-intake.svg" alt="Confirm an accepted hire" width="624"></p>

| Step | Guide | How to check your work |
| --- | --- | --- |
| 1 | [Confirm an accepted hire](docs/guide/en/features.md#topic-hire-intake) | Find the new hire and confirm that the right tasks appear for their start date. |
| 2 | [Review onboarding documents](docs/guide/en/features.md#topic-document-review) | Check the latest review status for every required document. |
| 3 | [Review first-week blockers](docs/guide/en/features.md#topic-week-one) | Follow a waiting task back to its prerequisite and identify who can unblock it. |

**[Track fifteen onboarding tasks by person, owner and due date.](docs/guide/en/features.md#topic-task-follow-up)**

![Track fifteen onboarding tasks by person, owner and due date.](docs/images/workflow.png)

> [!TIP]
> **Each task has an owner and a due date.** Use a private copy when editing a contract. Submit a specific revision for legal review. If a reviewer sends it back, edit a new revision and check the review counter before sharing it with a new hire.

A new contract-template revision starts with two independent legal reviews by default. Reviewers need the legal reviewer role and template write permission. Editing, submitting and approving are distinct steps.

**[Review eight tasks assigned to one new hire and see which are required.](docs/guide/en/features.md#topic-week-one)**

![Review eight tasks assigned to one new hire and see which are required.](docs/images/detail.png)

### Plan the first week across the team

Compare first days with the tasks due before each start. If a date changes, check the revised deadlines against fixed appointments and signed terms before confirming it.

**[Plan a month around eight start dates and the tasks due around them.](docs/guide/en/features.md#topic-onboarding-calendar)**

![Plan a month around eight start dates and the tasks due around them.](docs/images/page.png)

## AI agents and human review

<p>
<a href="docs/guide/en/agents.md"><img src="docs/guide/badges/copilot.svg" alt="AI assistant" height="28"></a>
<a href="docs/guide/en/agents.md#access-and-effects"><img src="docs/guide/badges/permissions.svg" alt="Permissions" height="28"></a>
</p>

Open Copilot in the relevant account. Try this request against a record you can inspect.

<p align="center"><img src="docs/guide/figures/ai.svg" alt="Request, assistant and review in Pazira" width="624"></p>

> [!NOTE]
> Find first-week tasks at risk in Pazira. Group them by owner, show dates and leave the contracts and reminders untouched.

Choose **Check first-week tasks** in the workflow guide. The registered agent is `resana.hire_copilot`. This sequence uses registered tools. Verify the start date and outstanding documents in the employee view. Publishing a contract template requires two independent legal reviewers on that version. An edit starts a new review.

<details>
<summary>Trace the agent’s tool calls</summary>

```mermaid
sequenceDiagram
    actor Person
    participant Run as Workflow
    participant P0 as Pazira
    Person->>Run: first_week
    Note over Person,Run: Check account, permissions and inputs
    Run->>P0: get_onboarding_status
    P0-->>Run: Result or request for review
    Run->>P0: get_first_week_plan
    P0-->>Run: Result or request for review
    Run-->>Person: Inspect the record and any outstanding decision
```

</details>

> [!IMPORTANT]
> Check the active account and workspace before confirming a proposal. If a tool stops at a permission or approval step, inspect the saved record before retrying.

[![The Pazira AI guide and example request](docs/images/assistant-guide.png)](docs/guide/en/agents.md)

> [!CAUTION]
> Changing one clause can invalidate an earlier review. Compare the exact revision being sent with the revision each reviewer approved.

**[Check first-day readiness before proposing a later start for Ava Carter.](docs/guide/en/features.md#topic-change-first-day)**

![Check first-day readiness before proposing a later start for Ava Carter.](docs/images/context.png)

## System design

Pazira tracks a new hire, their documents and the owners of onboarding tasks. A document request needs its own review before delivery. A confirmed Kadr hire can enter Pazira through Core. Match the hire reference before creating a manual record. Check the employee portal separately from the HR view.

[![Pazira system architecture, components and data flow](docs/images/system-design.png)](docs/images/system-design.svg)

Open the [architecture explorer](docs/architecture/explore.html) in your checkout. Select a service to follow the request, trace a Copilot review or change replica counts to see how Kubernetes resource requests change.

[Open the vector diagram](docs/images/system-design.svg) · [Diagram source](docs/architecture/system.py) · [Components and data paths](docs/architecture/system.json) · [Rendering instructions](docs/architecture/render.md)

<details>
<summary>Trace an individual request</summary>

```mermaid
flowchart LR
  U["Onboarding lead"] --> W["New hire and start date"]
  W --> P["Pazira API"]
  P --> C["Template revision"]
  C --> S[("A reviewed onboarding file")]
  U -. "Connected workflow" .-> A["Resana Copilot"]
  A --> G["Core identity and tool policy"]
  G --> P
  A -. "Optional inference" .-> M["Model router"]
  S --> V["Onboarding"]
```

</details>

**195 documented HTTP operations** · **66 MCP tools** · **2 guided workflows** · **14 feature guides**

Use the [interface inventory](docs/guide/en/interfaces.md) to identify the operation and its product. The [interactive reference](apps/web/public/reference/index.html) includes the exported request and response definitions. A registered tool still needs the relevant user's access and an enabled product.

## Install with Docker

<p>
<a href="docs/guide/en/deployment.md#deploy-docker"><img src="docs/guide/badges/docker.svg" alt="Docker Compose" height="28"></a>
</p>

Run these commands in a checkout of this repository with Docker, Compose v2 and Make available. Check access to the object store and document scanner before testing intake. Use synthetic documents. Open the employee portal separately from the team workspace and verify the two views have different access.

```bash
set -eu
make dev
```

Open [the development site](http://localhost:3000). Reserve the published host ports `2525`, `3000`, `3001`, `3002`, `5432`, `8000`, `8025`, `8080`, `9001` when running the complete development stack. Use the same Compose project when reading the logs.

```bash
docker compose ps
docker compose logs --tail=60 web api portal journeys
```

[Deployment guide](docs/guide/en/deployment.md) · [First workflow](docs/guide/en/features.md) · [Developer setup](DEVELOPMENT.md)

## Kubernetes and Helm

<p>
<a href="docs/guide/en/deployment.md#deploy-kubernetes"><img src="docs/guide/badges/helm.svg" alt="Helm" height="28"></a>
</p>

<p align="center"><img src="docs/guide/figures/kubernetes.svg" alt="Pazira Helm chart and 4 workloads" width="624"></p>

The [pazira chart](deploy/helm/pazira/Chart.yaml) describes 4 application components. Inspect its [values](deploy/helm/pazira/values.yaml) and render a preview before selecting an environment.

```bash
set -eu
umask 077
chart=deploy/helm/pazira
helm dependency build "$chart" --skip-refresh
helm lint "$chart"
preview=$(mktemp)
helm template pazira "$chart" --namespace resana > "$preview"
grep '^kind:' "$preview" | sort | uniq -c
printf 'Review %s locally\n' "$preview"
```

| Chart key | Enabled | Replicas | CPU request | Memory request | Autoscaling |
| --- | --- | --- | --- | --- | --- |
| `components.web` | Yes | 3 | 100m | 192Mi | HPA 3–10 |
| `components.api` | Yes | 3 | 250m | 256Mi | HPA 3–20 |
| `components.portal` | Yes | 2 | 100m | 160Mi | HPA 2–8 |
| `components.journeys` | Yes | 2 | 100m | 192Mi | KEDA 2–6 |

At the chart minimum, 10 application pods request 1.45 CPU cores and 2,048 MiB of RAM. [Compare replica counts](docs/explore.html?lang=en#kubernetes) in the downloaded guide and export the estimate as JSON.

The table shows requests per replica and the chart’s autoscaling range. A dash means the value is unspecified. KEDA workloads require its operator and event sources.

> [!WARNING]
> Allow capacity for data services, system pods and overlapping replicas during a rollout. Keep cluster credentials and production values out of the checkout.

Watch the journeys worker when scheduled tasks fall behind. Check one hire’s start date, task prerequisites and current template version before replaying a workflow. Replaying a handoff must not create a second hire.

## Ansible release checks

<p>
<a href="docs/guide/en/deployment.md#deploy-ansible"><img src="docs/guide/badges/ansible.svg" alt="Ansible" height="28"></a>
</p>

Use [the release playbook](deploy/ansible/release.yml) from the product checkout. The initial check leaves the cluster unchanged. Prepare an absolute, private values file for your target environment.

```bash
python3.13 -m venv .release-venv
. .release-venv/bin/activate
python -m pip install ansible==13.8.0
ansible-galaxy collection list kubernetes.core
helm version --short
ansible-playbook -i localhost, deploy/ansible/release.yml --check
```

[Review values, rollout and recovery](docs/guide/en/deployment.md) before enabling an install. Choose a single owner for a release. Check the existing state before switching tools.

## OpenTofu, Terraform and GitOps

<p>
<a href="docs/guide/en/deployment.md#deploy-infrastructure"><img src="docs/guide/badges/tofu.svg" alt="OpenTofu" height="28"></a>
<a href="deploy/cloud/preview/main.tf"><img src="docs/guide/badges/terraform.svg" alt="Terraform" height="28"></a>
<a href="docs/guide/en/deployment.md#deploy-vagrant"><img src="docs/guide/badges/vagrant.svg" alt="Vagrant" height="28"></a>
<a href="docs/guide/en/deployment.md#deploy-flux"><img src="docs/guide/badges/flux.svg" alt="Flux GitOps" height="28"></a>
</p>

<p align="center"><img src="docs/guide/figures/infrastructure.svg" alt="OpenTofu, Helm and Terraform" width="624"></p>

Compare a local render of the pazira chart with the Helm provider. Install Python 3.10+, Helm 3 and one of the two supported engines. Pick one command and set the preview Kubernetes version to match your target.

```bash
python3 deploy/cloud/run.py preview tofu --kube-version 1.35.0
python3 deploy/cloud/run.py preview terraform --kube-version 1.35.0
```

The sample chart renders **45 Kubernetes objects** without test hooks. Open the [OpenTofu guide](docs/explore.html?lang=en&engine=tofu#infrastructure) or [Terraform guide](docs/explore.html?lang=en&engine=terraform#infrastructure) in the checkout to compare the JSON counts, then review the plan with the release owner.

| Path | What it does |
| --- | --- |
| [OpenTofu and Terraform](deploy/cloud/preview/main.tf) | Compare resources by kind with a provider plan. The preview has no writable release. |
| [Remote state](deploy/cloud/release/main.tf) | Prepare a separate stage, review the Kubernetes namespace and lock state before applying a plan. |
| [Vagrant lab](deploy/cloud/Vagrantfile) | Package the chart at HEAD. Compare both engines in an isolated Ubuntu or Debian guest. |
| [Flux GitOps](deploy/cloud/run.py) | Generate a suspended HelmRelease for a reviewed Git source and a namespace-scoped values Secret. |

### Verify a release from GitHub and GHCR

<p>
<a href="docs/releases.md"><img src="docs/guide/badges/ghcr.svg" alt="GHCR" height="28"></a>
<a href=".github/workflows/release.yml"><img src="docs/guide/badges/signatures.svg" alt="Signatures" height="28"></a>
</p>

[Download the release package](https://github.com/resana-ai/pazir/releases) · [Browse GitHub Packages](https://github.com/orgs/resana-ai/packages)

Before rolling out Pazira, match the signed container images to the Helm chart and Git commit. The [release guide](docs/releases.md) lists the image paths, checksums and verification commands.

[Follow the release, VM and GitOps instructions](docs/guide/en/deployment.md) · [Explore the interactive guide](docs/explore.html#infrastructure)

## Explore the guides

[![Pazira interactive manual in dark mode](docs/images/manual-dark.png)](docs/explore.html)

Open `docs/explore.html` from the checkout in your browser. Select a numbered part of the illustration, search for a feature with **Ctrl+K** and follow its links to the relevant API and agent tools. The Markdown editions work directly in the repository.

[English guides](docs/guide/en/index.md) · [Workflow steps](docs/guide/en/agents.md) · [API inventory](docs/guide/en/interfaces.md)

[Docker Compose](docs/guide/en/deployment.md#deploy-docker) · [Helm](docs/guide/en/deployment.md#deploy-kubernetes) · [Ansible](docs/guide/en/deployment.md#deploy-ansible) · [OpenTofu and Terraform](docs/guide/en/deployment.md#deploy-infrastructure) · [Vagrant](docs/guide/en/deployment.md#deploy-vagrant) · [Flux](docs/guide/en/deployment.md#deploy-flux)
