// Command terraform-provider-pulsegrid is the PulseGrid Terraform
// provider. It manages monitors, alert channels, maintenance windows,
// on-call schedules, webhooks, and heartbeats against the PulseGrid
// /api/v1 surface, authenticating with an org-bound API key.
package main

import (
	"context"
	"log"

	"github.com/hashicorp/terraform-plugin-framework/providerserver"

	"github.com/mustafasahin0/pulsegrid/terraform-provider-pulsegrid/internal/provider"
)

func main() {
	err := providerserver.Serve(context.Background(), provider.New("dev"), providerserver.ServeOpts{
		Address: "registry.terraform.io/mustafasahin0/pulsegrid",
		Debug:   false,
	})
	if err != nil {
		log.Fatal(err.Error())
	}
}
