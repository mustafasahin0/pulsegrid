resource "pulsegrid_maintenance_window" "example" {
  title     = "Planned upgrade"
  starts_at = "2030-01-01T00:00:00Z"
  ends_at   = "2030-01-01T02:00:00Z"
}
