resource "pulsegrid_heartbeat" "example" {
  name                      = "cron-job"
  expected_interval_seconds = 3600
  grace_seconds             = 60
}
