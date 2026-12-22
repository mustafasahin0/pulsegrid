resource "pulsegrid_webhook" "example" {
  url    = "https://example.com/events"
  name   = "example"
  secret = "change-me-signing-secret"

  events = ["incident.created", "incident.resolved"]
}
