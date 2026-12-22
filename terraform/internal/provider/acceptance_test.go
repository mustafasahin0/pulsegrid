package provider

import (
	"testing"

	"github.com/hashicorp/terraform-plugin-framework/providerserver"
	"github.com/hashicorp/terraform-plugin-go/tfprotov6"
	"github.com/hashicorp/terraform-plugin-testing/helper/resource"
)

// testAccProtoV6ProviderFactories builds the in-process provider for
// acceptance tests. Requires TF_ACC=1 plus PULSEGRID_BASE_URL and
// PULSEGRID_API_KEY (write scope) in the environment, e.g. via
// terraform/scripts/acceptance.sh.
func testAccProtoV6ProviderFactories() map[string]func() (tfprotov6.ProviderServer, error) {
	return map[string]func() (tfprotov6.ProviderServer, error){
		"pulsegrid": providerserver.NewProtocol6WithError(New("test")()),
	}
}

func TestAccMonitorResource(t *testing.T) {
	resource.Test(t, resource.TestCase{
		ProtoV6ProviderFactories: testAccProtoV6ProviderFactories(),
		Steps: []resource.TestStep{
			{
				Config: `
resource "pulsegrid_monitor" "test" {
  name  = "acc-test-monitor"
  url   = "https://example.com/health"
}`,
				Check: resource.ComposeAggregateTestCheckFunc(
					resource.TestCheckResourceAttr("pulsegrid_monitor.test", "name", "acc-test-monitor"),
					resource.TestCheckResourceAttr("pulsegrid_monitor.test", "url", "https://example.com/health"),
					resource.TestCheckResourceAttr("pulsegrid_monitor.test", "method", "GET"),
					resource.TestCheckResourceAttr("pulsegrid_monitor.test", "interval_seconds", "60"),
					resource.TestCheckResourceAttr("pulsegrid_monitor.test", "monitor_type", "http"),
					resource.TestCheckResourceAttr("pulsegrid_monitor.test", "is_active", "true"),
					resource.TestCheckResourceAttrSet("pulsegrid_monitor.test", "id"),
				),
			},
			{
				ResourceName:      "pulsegrid_monitor.test",
				ImportState:       true,
				ImportStateVerify: true,
			},
			{
				Config: `
resource "pulsegrid_monitor" "test" {
  name            = "acc-test-monitor-renamed"
  url             = "https://example.com/health"
  interval_seconds = 120
  keyword         = "ok"
}`,
				Check: resource.ComposeAggregateTestCheckFunc(
					resource.TestCheckResourceAttr("pulsegrid_monitor.test", "name", "acc-test-monitor-renamed"),
					resource.TestCheckResourceAttr("pulsegrid_monitor.test", "interval_seconds", "120"),
					resource.TestCheckResourceAttr("pulsegrid_monitor.test", "keyword", "ok"),
				),
			},
		},
	})
}

func TestAccAlertChannelResource(t *testing.T) {
	resource.Test(t, resource.TestCase{
		ProtoV6ProviderFactories: testAccProtoV6ProviderFactories(),
		Steps: []resource.TestStep{
			{
				Config: `
resource "pulsegrid_alert_channel" "test" {
  type   = "slack"
  config = "{\"webhook_url\": \"https://hooks.slack.com/services/T00000000/B00000000/acc-test-1\"}"
}`,
				Check: resource.ComposeAggregateTestCheckFunc(
					resource.TestCheckResourceAttr("pulsegrid_alert_channel.test", "type", "slack"),
					resource.TestCheckResourceAttr("pulsegrid_alert_channel.test", "is_active", "true"),
					resource.TestCheckResourceAttrSet("pulsegrid_alert_channel.test", "id"),
				),
			},
			{
				Config: `
resource "pulsegrid_alert_channel" "test" {
  type      = "slack"
  config    = "{\"webhook_url\": \"https://hooks.slack.com/services/T00000000/B00000000/acc-test-2\"}"
  is_active = false
}`,
				Check: resource.ComposeAggregateTestCheckFunc(
					resource.TestCheckResourceAttr("pulsegrid_alert_channel.test", "is_active", "false"),
				),
			},
		},
	})
}

func TestAccMaintenanceWindowResource(t *testing.T) {
	resource.Test(t, resource.TestCase{
		ProtoV6ProviderFactories: testAccProtoV6ProviderFactories(),
		Steps: []resource.TestStep{
			{
				Config: `
resource "pulsegrid_maintenance_window" "test" {
  title     = "acc-test-window"
  starts_at = "2030-01-01T00:00:00Z"
  ends_at   = "2030-01-01T02:00:00Z"
}`,
				Check: resource.ComposeAggregateTestCheckFunc(
					resource.TestCheckResourceAttr("pulsegrid_maintenance_window.test", "title", "acc-test-window"),
					resource.TestCheckResourceAttr("pulsegrid_maintenance_window.test", "starts_at", "2030-01-01T00:00:00Z"),
					resource.TestCheckResourceAttr("pulsegrid_maintenance_window.test", "recurrence", "none"),
					resource.TestCheckResourceAttrSet("pulsegrid_maintenance_window.test", "id"),
				),
			},
			{
				Config: `
resource "pulsegrid_maintenance_window" "test" {
  title     = "acc-test-window-updated"
  starts_at = "2030-01-01T00:00:00Z"
  ends_at   = "2030-01-01T03:00:00Z"
  is_public = false
}`,
				Check: resource.ComposeAggregateTestCheckFunc(
					resource.TestCheckResourceAttr("pulsegrid_maintenance_window.test", "title", "acc-test-window-updated"),
					resource.TestCheckResourceAttr("pulsegrid_maintenance_window.test", "ends_at", "2030-01-01T03:00:00Z"),
					resource.TestCheckResourceAttr("pulsegrid_maintenance_window.test", "is_public", "false"),
				),
			},
		},
	})
}

func TestAccOnCallScheduleResource(t *testing.T) {
	resource.Test(t, resource.TestCase{
		ProtoV6ProviderFactories: testAccProtoV6ProviderFactories(),
		Steps: []resource.TestStep{
			{
				Config: `
resource "pulsegrid_oncall_schedule" "test" {
  name = "acc-test-schedule"
  participants = [
    { name = "Alice", email = "alice@example.com" },
    { name = "Bob", email = "bob@example.com" },
  ]
}`,
				Check: resource.ComposeAggregateTestCheckFunc(
					resource.TestCheckResourceAttr("pulsegrid_oncall_schedule.test", "name", "acc-test-schedule"),
					resource.TestCheckResourceAttr("pulsegrid_oncall_schedule.test", "timezone", "UTC"),
					resource.TestCheckResourceAttr("pulsegrid_oncall_schedule.test", "rotation_type", "weekly"),
					resource.TestCheckResourceAttr("pulsegrid_oncall_schedule.test", "handoff_hour_utc", "9"),
					resource.TestCheckResourceAttr("pulsegrid_oncall_schedule.test", "participants.#", "2"),
					resource.TestCheckResourceAttr("pulsegrid_oncall_schedule.test", "participants.0.email", "alice@example.com"),
				),
			},
			{
				Config: `
resource "pulsegrid_oncall_schedule" "test" {
  name = "acc-test-schedule"
  rotation_type = "daily"
  participants = [
    { name = "Carol", email = "carol@example.com" },
  ]
}`,
				Check: resource.ComposeAggregateTestCheckFunc(
					resource.TestCheckResourceAttr("pulsegrid_oncall_schedule.test", "rotation_type", "daily"),
					resource.TestCheckResourceAttr("pulsegrid_oncall_schedule.test", "participants.#", "1"),
					resource.TestCheckResourceAttr("pulsegrid_oncall_schedule.test", "participants.0.name", "Carol"),
				),
			},
		},
	})
}

func TestAccWebhookResource(t *testing.T) {
	resource.Test(t, resource.TestCase{
		ProtoV6ProviderFactories: testAccProtoV6ProviderFactories(),
		Steps: []resource.TestStep{
			{
				Config: `
resource "pulsegrid_webhook" "test" {
  url    = "https://example.com/events"
  name   = "acc-test-webhook"
  secret = "acc-test-signing-secret"
  events = ["incident.opened"]
}`,
				Check: resource.ComposeAggregateTestCheckFunc(
					resource.TestCheckResourceAttr("pulsegrid_webhook.test", "url", "https://example.com/events"),
					resource.TestCheckResourceAttr("pulsegrid_webhook.test", "name", "acc-test-webhook"),
					resource.TestCheckResourceAttr("pulsegrid_webhook.test", "events.#", "1"),
					resource.TestCheckResourceAttr("pulsegrid_webhook.test", "max_attempts", "5"),
					resource.TestCheckResourceAttrSet("pulsegrid_webhook.test", "id"),
					resource.TestCheckResourceAttrSet("pulsegrid_webhook.test", "secret_hint"),
				),
			},
			{
				Config: `
resource "pulsegrid_webhook" "test" {
  url    = "https://example.com/events"
  name   = "acc-test-webhook-renamed"
  secret = "acc-test-signing-secret"
  events = ["heartbeat.missed", "incident.resolved"]
  is_active = false
}`,
				Check: resource.ComposeAggregateTestCheckFunc(
					resource.TestCheckResourceAttr("pulsegrid_webhook.test", "name", "acc-test-webhook-renamed"),
					resource.TestCheckResourceAttr("pulsegrid_webhook.test", "events.#", "2"),
					resource.TestCheckResourceAttr("pulsegrid_webhook.test", "is_active", "false"),
				),
			},
		},
	})
}

func TestAccHeartbeatResource(t *testing.T) {
	resource.Test(t, resource.TestCase{
		ProtoV6ProviderFactories: testAccProtoV6ProviderFactories(),
		Steps: []resource.TestStep{
			{
				Config: `
resource "pulsegrid_heartbeat" "test" {
  name = "acc-test-heartbeat"
}`,
				Check: resource.ComposeAggregateTestCheckFunc(
					resource.TestCheckResourceAttr("pulsegrid_heartbeat.test", "name", "acc-test-heartbeat"),
					resource.TestCheckResourceAttr("pulsegrid_heartbeat.test", "expected_interval_seconds", "3600"),
					resource.TestCheckResourceAttr("pulsegrid_heartbeat.test", "grace_seconds", "60"),
					resource.TestCheckResourceAttr("pulsegrid_heartbeat.test", "is_active", "true"),
					resource.TestCheckResourceAttrSet("pulsegrid_heartbeat.test", "id"),
					resource.TestCheckResourceAttrSet("pulsegrid_heartbeat.test", "token"),
				),
			},
			{
				Config: `
resource "pulsegrid_heartbeat" "test" {
  name                      = "acc-test-heartbeat-renamed"
  expected_interval_seconds = 900
  grace_seconds             = 30
}`,
				Check: resource.ComposeAggregateTestCheckFunc(
					resource.TestCheckResourceAttr("pulsegrid_heartbeat.test", "name", "acc-test-heartbeat-renamed"),
					resource.TestCheckResourceAttr("pulsegrid_heartbeat.test", "expected_interval_seconds", "900"),
					resource.TestCheckResourceAttr("pulsegrid_heartbeat.test", "grace_seconds", "30"),
				),
			},
		},
	})
}

// TestAccDataSources reads the org data sources and a monitor created
// by the acceptance run.
func TestAccDataSources(t *testing.T) {
	resource.Test(t, resource.TestCase{
		ProtoV6ProviderFactories: testAccProtoV6ProviderFactories(),
		Steps: []resource.TestStep{
			{
				Config: `
data "pulsegrid_org" "current" {}

data "pulsegrid_status_page" "current" {}

resource "pulsegrid_monitor" "probe" {
  name = "acc-test-datasource-probe"
  url  = "https://example.com/health"
}

data "pulsegrid_monitor" "probe" {
  id = pulsegrid_monitor.probe.id
}`,
				Check: resource.ComposeAggregateTestCheckFunc(
					resource.TestCheckResourceAttrSet("data.pulsegrid_org.current", "id"),
					resource.TestCheckResourceAttrSet("data.pulsegrid_org.current", "slug"),
					resource.TestCheckResourceAttrSet("data.pulsegrid_status_page.current", "id"),
					resource.TestCheckResourceAttr("data.pulsegrid_monitor.probe", "name", "acc-test-datasource-probe"),
					resource.TestCheckResourceAttr("data.pulsegrid_monitor.probe", "url", "https://example.com/health"),
				),
			},
		},
	})
}
