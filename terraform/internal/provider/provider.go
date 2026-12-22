// Package provider implements the PulseGrid Terraform provider on
// terraform-plugin-framework.
//
// The provider authenticates with a single org-bound API key
// (X-API-Key). Tenant isolation is enforced server-side by the key's
// binding: there is deliberately no org attribute, and the provider
// never sends X-Org-Slug. Write-scoped keys act as admins for the
// write endpoints; read-scoped keys can only use data sources and
// reads. The API key is Sensitive, held in memory only, and never
// logged.
package provider

import (
	"context"
	"errors"
	"net/url"
	"os"
	"strings"

	"github.com/hashicorp/terraform-plugin-framework/datasource"
	"github.com/hashicorp/terraform-plugin-framework/diag"
	"github.com/hashicorp/terraform-plugin-framework/provider"
	"github.com/hashicorp/terraform-plugin-framework/provider/schema"
	"github.com/hashicorp/terraform-plugin-framework/resource"
	"github.com/hashicorp/terraform-plugin-framework/types"

	"github.com/mustafasahin0/pulsegrid/terraform-provider-pulsegrid/internal/client"
)

// version is reported in provider metadata; main.go passes "dev".
// Acceptance tests pass "test".
type pulsegridProvider struct {
	version string
}

// New returns a provider factory for the given version.
func New(version string) func() provider.Provider {
	return func() provider.Provider {
		return &pulsegridProvider{version: version}
	}
}

func (p *pulsegridProvider) Metadata(_ context.Context, _ provider.MetadataRequest, resp *provider.MetadataResponse) {
	resp.TypeName = "pulsegrid"
	resp.Version = p.version
}

func (p *pulsegridProvider) Schema(_ context.Context, _ provider.SchemaRequest, resp *provider.SchemaResponse) {
	resp.Schema = schema.Schema{
		Description: "PulseGrid provider. Authenticates with an org-bound API key (write scope for resources, read scope for data sources). The key binds the tenant server-side, so no organization attribute is needed or accepted.",
		Attributes: map[string]schema.Attribute{
			"api_key": schema.StringAttribute{
				Description: "PulseGrid API key. Set here or via the PULSEGRID_API_KEY environment variable (Configure errors if neither is set). Use a write-scoped key for resources; data sources work with a read-scoped key.",
				Sensitive:   true,
				Optional:    true,
			},
			"base_url": schema.StringAttribute{
				Description: "Base URL of the PulseGrid instance, e.g. http://localhost:8000. Can also be set with the PULSEGRID_BASE_URL environment variable. Defaults to http://localhost:8000.",
				Optional:    true,
			},
		},
	}
}

func (p *pulsegridProvider) Configure(ctx context.Context, req provider.ConfigureRequest, resp *provider.ConfigureResponse) {
	var data struct {
		APIKey  types.String `tfsdk:"api_key"`
		BaseURL types.String `tfsdk:"base_url"`
	}
	resp.Diagnostics.Append(req.Config.Get(ctx, &data)...)
	if resp.Diagnostics.HasError() {
		return
	}

	apiKey := data.APIKey.ValueString()
	if data.APIKey.IsNull() || data.APIKey.IsUnknown() || apiKey == "" {
		apiKey = os.Getenv("PULSEGRID_API_KEY")
	}
	if apiKey == "" {
		resp.Diagnostics.AddError(
			"Missing API key",
			"Set api_key in the provider block or PULSEGRID_API_KEY in the environment.",
		)
		return
	}

	baseURL := "http://localhost:8000"
	if !data.BaseURL.IsNull() && !data.BaseURL.IsUnknown() {
		baseURL = data.BaseURL.ValueString()
	} else if env := os.Getenv("PULSEGRID_BASE_URL"); env != "" {
		baseURL = env
	}
	baseURL = strings.TrimRight(strings.TrimSpace(baseURL), "/")
	parsed, err := url.Parse(baseURL)
	if err != nil || parsed.Scheme == "" || parsed.Host == "" {
		resp.Diagnostics.AddError(
			"Invalid base_url",
			"base_url must be an absolute URL such as http://localhost:8000.",
		)
		return
	}

	resp.DataSourceData = client.New(baseURL, apiKey)
	resp.ResourceData = client.New(baseURL, apiKey)
}

func (p *pulsegridProvider) Resources(_ context.Context) []func() resource.Resource {
	return []func() resource.Resource{
		NewMonitorResource,
		NewAlertChannelResource,
		NewMaintenanceWindowResource,
		NewOnCallScheduleResource,
		NewWebhookResource,
		NewHeartbeatResource,
	}
}

func (p *pulsegridProvider) DataSources(_ context.Context) []func() datasource.DataSource {
	return []func() datasource.DataSource{
		NewMonitorDataSource,
		NewStatusPageDataSource,
		NewOrgDataSource,
	}
}

// providerData extracts the *client.Client from a ConfigureRequest's
// data, adding a diagnostic if the provider was not configured.
func providerData(data any, resp *diag.Diagnostics) *client.Client {
	c, ok := data.(*client.Client)
	if !ok || c == nil {
		resp.AddError(
			"Provider not configured",
			"The provider Configure step did not supply a client. Check api_key/base_url configuration.",
		)
		return nil
	}
	return c
}

// addClientError translates a client error into diagnostics without
// echoing request bodies (which may carry secrets). 422s surface the
// server's validation detail; auth failures get a dedicated message.
func addClientError(resp *diag.Diagnostics, op string, err error) {
	var apiErr *client.APIError
	switch {
	case err == nil:
		return
	case isAPIError(err, &apiErr) && apiErr.IsAuth():
		resp.AddError(
			"PulseGrid authentication failed",
			"PulseGrid rejected the API key ("+op+"). Check that api_key is valid and, for writes, has the write scope. Detail: "+apiErr.Detail,
		)
	case isAPIError(err, &apiErr) && apiErr.IsValidation():
		resp.AddError(
			"PulseGrid rejected the request",
			op+": "+apiErr.Detail,
		)
	case isAPIError(err, &apiErr):
		resp.AddError(
			"PulseGrid API error",
			op+": "+apiErr.Error(),
		)
	default:
		resp.AddError(
			"PulseGrid request failed",
			op+": "+err.Error(),
		)
	}
}

// isAPIError unwraps err to *client.APIError.
func isAPIError(err error, target **client.APIError) bool {
	return errors.As(err, target)
}
