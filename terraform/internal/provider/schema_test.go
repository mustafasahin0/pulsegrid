package provider

import (
	"context"
	"testing"

	"github.com/hashicorp/terraform-plugin-framework/datasource"
	"github.com/hashicorp/terraform-plugin-framework/provider"
	"github.com/hashicorp/terraform-plugin-framework/resource"
)

// TestAllResourceSchemasValid constructs every resource via the
// provider's factory list, calls Schema, and requires zero diagnostics
// plus the expected type name. This catches attribute definition
// mistakes (e.g. WriteOnly on a Computed attribute) without a live
// server.
func TestAllResourceSchemasValid(t *testing.T) {
	p := New("test")()
	var metaResp provider.MetadataResponse
	p.Metadata(context.Background(), provider.MetadataRequest{}, &metaResp)
	if metaResp.TypeName != "pulsegrid" {
		t.Fatalf("provider type name = %q, want %q", metaResp.TypeName, "pulsegrid")
	}

	want := map[string]bool{
		"pulsegrid_monitor":            false,
		"pulsegrid_alert_channel":      false,
		"pulsegrid_maintenance_window": false,
		"pulsegrid_oncall_schedule":    false,
		"pulsegrid_webhook":            false,
		"pulsegrid_heartbeat":          false,
	}
	for _, factory := range p.Resources(context.Background()) {
		r := factory()
		var meta resource.MetadataResponse
		r.Metadata(context.Background(), resource.MetadataRequest{ProviderTypeName: metaResp.TypeName}, &meta)
		if _, ok := want[meta.TypeName]; !ok {
			t.Errorf("unexpected resource type %q", meta.TypeName)
			continue
		}
		want[meta.TypeName] = true
		var schemaResp resource.SchemaResponse
		r.Schema(context.Background(), resource.SchemaRequest{}, &schemaResp)
		if schemaResp.Diagnostics.HasError() {
			t.Errorf("resource %s schema diagnostics: %v", meta.TypeName, schemaResp.Diagnostics)
		}
		if len(schemaResp.Schema.Attributes) == 0 {
			t.Errorf("resource %s has no attributes", meta.TypeName)
		}
	}
	for name, seen := range want {
		if !seen {
			t.Errorf("resource %s not registered", name)
		}
	}
}

// TestAllDataSourceSchemasValid is the data-source analogue.
func TestAllDataSourceSchemasValid(t *testing.T) {
	p := New("test")()
	var metaResp provider.MetadataResponse
	p.Metadata(context.Background(), provider.MetadataRequest{}, &metaResp)

	want := map[string]bool{
		"pulsegrid_monitor":     false,
		"pulsegrid_status_page": false,
		"pulsegrid_org":         false,
	}
	for _, factory := range p.DataSources(context.Background()) {
		ds := factory()
		var meta datasource.MetadataResponse
		ds.Metadata(context.Background(), datasource.MetadataRequest{ProviderTypeName: metaResp.TypeName}, &meta)
		if _, ok := want[meta.TypeName]; !ok {
			t.Errorf("unexpected data source type %q", meta.TypeName)
			continue
		}
		want[meta.TypeName] = true
		var schemaResp datasource.SchemaResponse
		ds.Schema(context.Background(), datasource.SchemaRequest{}, &schemaResp)
		if schemaResp.Diagnostics.HasError() {
			t.Errorf("data source %s schema diagnostics: %v", meta.TypeName, schemaResp.Diagnostics)
		}
		if len(schemaResp.Schema.Attributes) == 0 {
			t.Errorf("data source %s has no attributes", meta.TypeName)
		}
	}
	for name, seen := range want {
		if !seen {
			t.Errorf("data source %s not registered", name)
		}
	}
}

// TestProviderSchemaValid checks the provider block itself.
func TestProviderSchemaValid(t *testing.T) {
	p := New("test")()
	var resp provider.SchemaResponse
	p.Schema(context.Background(), provider.SchemaRequest{}, &resp)
	if resp.Diagnostics.HasError() {
		t.Fatalf("provider schema diagnostics: %v", resp.Diagnostics)
	}
	if _, ok := resp.Schema.Attributes["api_key"]; !ok {
		t.Error("provider schema missing api_key")
	}
	if _, ok := resp.Schema.Attributes["base_url"]; !ok {
		t.Error("provider schema missing base_url")
	}
}
