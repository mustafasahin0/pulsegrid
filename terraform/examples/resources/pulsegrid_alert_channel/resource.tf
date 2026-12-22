resource "pulsegrid_alert_channel" "example" {
  type = "webhook"

  # JSON object string; write-only and never stored in state.
  config = jsonencode({
    webhook_url = "https://example.com/hook"
  })
}
