terraform {
  required_providers {
    pulsegrid = {
      source  = "mustafasahin0/pulsegrid"
      version = ">= 0.1.0"
    }
  }
}

# Authenticates with an org-bound API key. The key can also be set via
# the PULSEGRID_API_KEY environment variable, and the base URL via
# PULSEGRID_BASE_URL (defaults to http://localhost:8000).
provider "pulsegrid" {
  api_key  = var.pulsegrid_api_key
  base_url = "http://localhost:8000"
}

variable "pulsegrid_api_key" {
  type      = string
  sensitive = true
}
