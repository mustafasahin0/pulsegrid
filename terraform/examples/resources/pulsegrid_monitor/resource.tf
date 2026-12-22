resource "pulsegrid_monitor" "example" {
  name  = "example"
  url   = "https://example.com/health"

  interval_seconds = 60
  timeout_ms       = 10000
  expected_status  = 200
}
