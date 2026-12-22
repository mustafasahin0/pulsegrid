resource "pulsegrid_alert_channel" "example" {
  type = "slack"

  # JSON object string; write-only and never stored in state.
  config = jsonencode({
    webhook_url = "https://hooks.slack.com/services/T00000000/B00000000/XXXX"
  })
}
