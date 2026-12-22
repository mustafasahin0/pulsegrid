package provider

import (
	"context"
	"testing"

	"github.com/hashicorp/terraform-plugin-framework/provider"
	"github.com/hashicorp/terraform-plugin-framework/tfsdk"
	"github.com/hashicorp/terraform-plugin-framework/types"
	"github.com/hashicorp/terraform-plugin-go/tftypes"

	"github.com/mustafasahin0/pulsegrid/terraform-provider-pulsegrid/internal/client"
)

// configureWithAPIKey builds a ConfigureRequest carrying the given
// api_key (nil means null) and calls Configure, returning whether
// diagnostics contain an error.
func configureWithAPIKey(t *testing.T, apiKey *string) bool {
	t.Helper()
	p := &pulsegridProvider{version: "test"}
	var schemaResp provider.SchemaResponse
	p.Schema(context.Background(), provider.SchemaRequest{}, &schemaResp)
	objType := tftypes.Object{
		AttributeTypes: map[string]tftypes.Type{
			"api_key":  tftypes.String,
			"base_url": tftypes.String,
		},
	}
	values := map[string]tftypes.Value{"base_url": tftypes.NewValue(tftypes.String, nil)}
	if apiKey == nil {
		values["api_key"] = tftypes.NewValue(tftypes.String, nil)
	} else {
		values["api_key"] = tftypes.NewValue(tftypes.String, *apiKey)
	}
	req := provider.ConfigureRequest{
		Config: tfsdk.Config{
			Raw:    tftypes.NewValue(objType, values),
			Schema: schemaResp.Schema,
		},
	}
	var resp provider.ConfigureResponse
	p.Configure(context.Background(), req, &resp)
	return resp.Diagnostics.HasError()
}

// TestConfigureEmptyAPIKeyFallsBackToEnv guards the regression where
// an explicitly empty api_key in config skipped the PULSEGRID_API_KEY
// fallback and Configure failed even though the env var was set.
func TestConfigureEmptyAPIKeyFallsBackToEnv(t *testing.T) {
	t.Setenv("PULSEGRID_API_KEY", "pg_test_env_key")
	empty := ""
	if configureWithAPIKey(t, &empty) {
		t.Fatal("expected empty-string api_key to fall back to PULSEGRID_API_KEY")
	}
	if configureWithAPIKey(t, nil) {
		t.Fatal("expected null api_key to fall back to PULSEGRID_API_KEY")
	}
}

func TestConfigureMissingAPIKeyErrors(t *testing.T) {
	t.Setenv("PULSEGRID_API_KEY", "")
	if !configureWithAPIKey(t, nil) {
		t.Fatal("expected error when neither config nor env supplies an API key")
	}
}

// TestWebhookFromWireMaskPreservation guards the imported-webhook
// perpetual diff: when the prior value (plan) holds the real URL and
// the API-key read returns the mask, the real URL must win. Passing
// a mask-holding prior (the old Update behaviour of using &state)
// re-stores the mask.
func TestWebhookFromWireMaskPreservation(t *testing.T) {
	wire := &client.Webhook{
		ID:          7,
		URL:         client.MaskedValue,
		SecretHint:  "ab****cd",
		IsActive:    true,
		MaxAttempts: 5,
		CreatedAt:   "2026-01-01T00:00:00Z",
	}
	real := "https://example.com/hook"

	prior := webhookModel{URL: types.StringValue(real)}
	if got := webhookFromWire(wire, &prior); got.URL.ValueString() != real {
		t.Fatalf("expected plan URL preserved over mask, got %q", got.URL.ValueString())
	}

	maskedPrior := webhookModel{URL: types.StringValue(client.MaskedValue)}
	if got := webhookFromWire(wire, &maskedPrior); got.URL.ValueString() != client.MaskedValue {
		t.Fatalf("expected mask-prior to be preserved over masked wire value, got %q", got.URL.ValueString())
	}

	if got := webhookFromWire(wire, nil); got.URL.ValueString() != client.MaskedValue {
		t.Fatalf("expected bare import to store masked server value, got %q", got.URL.ValueString())
	}
}
