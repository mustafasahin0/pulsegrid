resource "pulsegrid_oncall_schedule" "example" {
  name = "Primary rotation"

  participants = [
    { name = "Alice", email = "alice@example.com" },
    { name = "Bob", email = "bob@example.com" },
  ]
}
