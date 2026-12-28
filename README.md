# Email QA Framework

[![Tests](https://github.com/dgerridge/email-qa-framework/actions/workflows/tests.yml/badge.svg)](https://github.com/dgerridge/email-qa-framework/actions/workflows/tests.yml)

An open, configurable reference framework for marketing email quality assurance across the campaign lifecycle.

It combines deterministic checks, optional AI-assisted review, and human approval checkpoints in one portable workflow.
> **Portfolio status:** This repository is a working reference implementation built with synthetic campaign data. It demonstrates the product architecture and report experience; it is not a production sending system.

## What it demonstrates

- A canonical campaign format that separates QA logic from ESP APIs
- Composable rule packs for standard, platform, and company-specific policies
- Deterministic checks that work without an LLM
- A consistent finding model: pass, fail, warning, or human review
- A self-contained HTML report suitable for Slack, Teams, or a review portal
- Explicit human approval boundaries—automation informs launch decisions but does not send email
- A durable lifecycle model for preflight, approval, audience, deployment, and post-deployment observations
- Versioned schemas, stage-aware rules, and an inspectable SQLite reference run store

## See it in action

[![Email QA report showing a launch-blocked verdict and actionable findings](docs/assets/email-qa-report-preview.png)](https://dgerridge.github.io/email-qa-framework/examples/reports/launch-blocked.html)

*Example report generated from synthetic campaign data. [Open the interactive HTML report →](https://dgerridge.github.io/email-qa-framework/examples/reports/launch-blocked.html)*

The repository includes two pre-send QA examples and one campaign lifecycle (audience validation and post-deployment checks) example:

- [Launch-blocked report](https://dgerridge.github.io/email-qa-framework/examples/reports/launch-blocked.html): missing tracking, placeholder copy, and other actionable findings
- [Ready-for-review report](https://dgerridge.github.io/email-qa-framework/examples/reports/ready-for-review.html): deterministic checks pass, with final editorial confirmation still required
- [Normal lifecycle report](examples/reports/lifecycle-normal.html): approval, audience, deployment, and post-deployment observations with normalized campaign metrics

Generate them again locally:

```bash
python3 -m pip install -e .
python3 -m email_qa_framework.cli \
  examples/data/synthetic-campaign.json \
  --config config/example-company.json \
  --output examples/reports/launch-blocked.html
```

When running from a source checkout without installing the package:

```bash
PYTHONPATH=src python3 -m email_qa_framework.cli examples/data/synthetic-campaign.json \
  --config config/example-company.json \
  --output examples/reports/launch-blocked.html
```

Run the tests:

```bash
python3 -m pip install -e .
python3 -m unittest discover -s tests -v
```

## Lifecycle foundation

Version 0.2 adds a read-only lifecycle workflow while preserving the original command. Start a durable run:

```bash
email-qa preflight examples/data/synthetic-campaign-ready.json \
  --config config/example-company.json \
  --db .email-qa/runs.sqlite3
```

Use the returned run ID to record approval and append synthetic lifecycle observations:

```bash
email-qa observe RUN_ID --stage approval \
  --scenario examples/lifecycle/normal-send.json \
  --config config/example-company.json \
  --db .email-qa/runs.sqlite3

email-qa observe RUN_ID --stage audience \
  --scenario examples/lifecycle/normal-send.json \
  --config config/example-company.json \
  --db .email-qa/runs.sqlite3
```

The included normal, unexpected-audience-growth, and abnormal-deployment-volume scenarios demonstrate lifecycle behavior without ESP credentials or subscriber data. See [v0.2 lifecycle foundations](docs/v0.2-lifecycle-foundations.md).

## How it works

```text
ESP, file, or API
       |
       v
Source adapter -> Canonical campaign -> Rule packs -> QA report
                                             |             |
                                      optional AI      Slack / Teams /
                                         review        HTML / webhook
```

The source adapter is the only component that needs to understand Iterable, Braze, Klaviyo, Salesforce Marketing Cloud, or another ESP. Everything downstream receives the same canonical campaign object.

Rule packs can be layered:

1. **Standard:** links, tracking, accessibility, compliance, rendering hygiene
2. **Platform:** Liquid, Handlebars, snippets, authenticated links, ESP limitations
3. **Company:** sender policy, naming conventions, brand voice, promotion mechanics

See [Architecture](docs/architecture.md) and [Product overview](docs/product-overview.md).

## Included checks

The reference implementation intentionally uses a small, inspectable subset:

| Check | Type | Outcome |
|---|---|---|
| Subject length | Deterministic | Warning above configured length |
| Preheader present | Deterministic | Fail when absent |
| Unsubscribe marker | Deterministic | Fail when absent |
| Placeholder copy | Deterministic | Fail on configured patterns |
| Required tracking parameters | Deterministic | Fail when links omit them |
| Insecure HTTP links | Deterministic | Fail on `http://` destinations |
| Image alt text | Deterministic | Warning when meaningful images omit `alt` |
| Final content review | Human checkpoint | Always requires confirmation |
| Final approval decision | Human checkpoint | Resolves final content review when approved or rejected |
| Expected audience volume | Deterministic | Fail outside configured range |
| Required suppressions | Deterministic | Fail when configured suppressions are absent |
| Deployment confirmation | Deterministic | Record provider campaign state |
| Deployment volume | Deterministic | Warn or fail on configured variance |
| Metric availability | Deterministic | Record normalized post-deployment metrics |

The design supports additional validators without changing the runner or report renderer.

## Repository layout

```text
config/                  Example client policy pack
docs/                    Product and technical narrative
examples/data/           Synthetic canonical campaigns
examples/lifecycle/      Synthetic lifecycle observations
examples/reports/        Rendered report mockups
src/.../schemas/         Versioned JSON Schemas
src/email_qa_framework/  Reference implementation
tests/                   Unit tests for the example checks
```

## Design principles

- **Deterministic first:** objective checks should be testable and reproducible.
- **AI where judgment helps:** tone, clarity, brief alignment, and ambiguous offers are review tasks—not hidden launch gates.
- **Human accountable:** “ready for review” is not the same as “approved to send.”
- **Configuration over forks:** client policies belong in rule packs rather than duplicated codebases.
- **Adapters at the edges:** vendor APIs and workflow tools do not leak into the core.
- **Evidence with every finding:** reports explain what was detected and what to do next.

## Roadmap

- Read-only Iterable or Braze lifecycle adapter
- Background observation scheduling and alert delivery
- Provider capability discovery and adapter contract tests
- Normalized deliverability and engagement policies
- Optional model-provider interface for editorial review
- Brief comparison adapter for Notion and other work-management systems
- Slack and Teams delivery adapters
- Seed-profile rendering and third-party inbox rendering integrations
- Separately authorized action adapters and guarded remediation

## Responsible use

This framework analyzes campaign content, not subscriber records. Production deployments should minimize data collection, use read-only ESP credentials, redact sensitive content from logs, and keep a human approval step before deployment.

## License

The code is provided under the [MIT License](LICENSE). Brand names in documentation are illustrative only and do not imply endorsement.
