# Terraform provider for PulseGrid

Manage PulseGrid resources from Terraform. The provider talks only to the
PulseGrid API over HTTP and authenticates with a single API key.

## Authentication

Create a **write-scoped** API key in the PulseGrid dashboard (API Keys →
New). Resources use write endpoints, so a `read`-only key cannot create,
update, or delete anything; data sources work with either scope.

Configure the provider one of two ways — the environment variables are
preferred, so the key never lands in state or source control:

```hcl
terraform {
  required_providers {
    pulsegrid = {
      source  = "mustafasahin0/pulsegrid"
      version = ">= 0.1.0"
    }
  }
}

provider "pulsegrid" {
  api_key  = var.pulsegrid_api_key # or PULSEGRID_API_KEY
  base_url = var.pulsegrid_url     # or PULSEGRID_BASE_URL; defaults to http://localhost:8000
}
```

The key is sent as the `X-API-Key` header only. The provider never sends
`X-Org-Slug` and never logs or stores the key. Tenant isolation is enforced
server-side by the API key's organization binding — there is no client-side
organization selector.

## Resources

| Resource | Description |
| --- | --- |
| `pulsegrid_monitor` | HTTP / TCP / DNS uptime monitor |
| `pulsegrid_alert_channel` | Alert channel (webhook, Slack, PagerDuty, Opsgenie, SMS, …) |
| `pulsegrid_maintenance_window` | Maintenance window, optionally recurring |
| `pulsegrid_oncall_schedule` | On-call rotation schedule |
| `pulsegrid_webhook` | Outbound event webhook |
| `pulsegrid_heartbeat` | Push-monitoring heartbeat endpoint |

## Data sources

| Data source | Description |
| --- | --- |
| `pulsegrid_monitor` | Look up a monitor by `id` |
| `pulsegrid_status_page` | Current org's status-page settings (branding included) |
| `pulsegrid_org` | Current org |

## Secret handling

Secrets never round-trip through state when the API masks them:

- `pulsegrid_monitor.request_headers_json` and
  `pulsegrid_alert_channel.config` are **WriteOnly** (sensitive). They are
  sent on create/update but never stored in state. To remove headers from a
  monitor, set `request_headers_json = "{}"`. Alert-channel `config` is
  replaced wholesale on update, except that native-channel secrets omitted
  from `config` (PagerDuty `routing_key`, Opsgenie `api_key`, SMS
  `account_sid` / `auth_token`) are preserved server-side.
- `pulsegrid_webhook.url` is sensitive and preserved when the API returns
  its mask (`********`) on read; the provider never echoes the mask back.
  `pulsegrid_webhook.secret` is WriteOnly, create-only, and forces
  replacement on change. The human-only `GET /webhooks/{id}/secret`
  endpoint is never called.
- `pulsegrid_heartbeat.token` is computed and sensitive: it is revealed
  once on creation and preserved in state when later reads return the mask.

## Local development

Build the provider and point Terraform at it with `dev_overrides`:

```bash
cd terraform
go build -o terraform-provider-pulsegrid .
```

```hcl
# ~/.terraformrc
provider_installation {
  dev_overrides {
    "mustafasahin0/pulsegrid" = "<absolute path to terraform/>"
  }
  direct {}
}
```

## Acceptance tests

Acceptance tests run against a real PulseGrid stack. They are skipped unless
`TF_ACC=1`, `PULSEGRID_BASE_URL`, and `PULSEGRID_API_KEY` (write scope) are
set. `terraform/scripts/acceptance.sh` wires everything up: it starts an
isolated E2E stack via `scripts/e2e-smoke.sh`, registers a throwaway user,
mints a write-scoped API key, runs the `TestAcc*` tests, and tears the stack
down:

```bash
PATH="$(go env GOPATH)/bin:$PATH" bash terraform/scripts/acceptance.sh
```

Requires `terraform` and `go` on `PATH` and Docker available. The script
prints `acceptance: PASS` on success.

## Documentation

Generated docs live in `docs/`. Regenerate with:

```bash
go install github.com/hashicorp/terraform-plugin-docs/cmd/tfplugindocs@v0.24.0
tfplugindocs generate --provider-name pulsegrid
```

Requires a Terraform CLI binary on `PATH`.
