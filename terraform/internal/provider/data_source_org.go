package provider

import (
	"context"

	"github.com/hashicorp/terraform-plugin-framework/datasource"
	"github.com/hashicorp/terraform-plugin-framework/datasource/schema"
	"github.com/hashicorp/terraform-plugin-framework/types"

	"github.com/mustafasahin0/pulsegrid/terraform-provider-pulsegrid/internal/client"
)

type orgDataSource struct {
	client *client.Client
}

func NewOrgDataSource() datasource.DataSource {
	return &orgDataSource{}
}

func (d *orgDataSource) Metadata(_ context.Context, req datasource.MetadataRequest, resp *datasource.MetadataResponse) {
	resp.TypeName = req.ProviderTypeName + "_org"
}

func (d *orgDataSource) Configure(_ context.Context, req datasource.ConfigureRequest, resp *datasource.ConfigureResponse) {
	if req.ProviderData == nil {
		return
	}
	c := providerData(req.ProviderData, &resp.Diagnostics)
	if resp.Diagnostics.HasError() {
		return
	}
	d.client = c
}

// orgModel exposes only the organization identity (no branding fields;
// use pulsegrid_status_page for those).
type orgModel struct {
	ID          types.Int64  `tfsdk:"id"`
	Name        types.String `tfsdk:"name"`
	Slug        types.String `tfsdk:"slug"`
	Plan        types.String `tfsdk:"plan"`
	MaxMonitors types.Int64  `tfsdk:"max_monitors"`
	CreatedAt   types.String `tfsdk:"created_at"`
}

func (d *orgDataSource) Schema(_ context.Context, _ datasource.SchemaRequest, resp *datasource.SchemaResponse) {
	resp.Schema = schema.Schema{
		Description: "Reads the organization bound to the API key (GET /orgs/current). Takes no arguments.",
		Attributes: map[string]schema.Attribute{
			"id": schema.Int64Attribute{
				Description: "Organization id.",
				Computed:    true,
			},
			"name": schema.StringAttribute{
				Description: "Organization name.",
				Computed:    true,
			},
			"slug": schema.StringAttribute{
				Description: "Organization slug.",
				Computed:    true,
			},
			"plan": schema.StringAttribute{
				Description: "Organization plan.",
				Computed:    true,
			},
			"max_monitors": schema.Int64Attribute{
				Description: "Monitor quota for the plan.",
				Computed:    true,
			},
			"created_at": schema.StringAttribute{
				Description: "Organization creation timestamp (computed).",
				Computed:    true,
			},
		},
	}
}

func (d *orgDataSource) Read(ctx context.Context, req datasource.ReadRequest, resp *datasource.ReadResponse) {
	o, err := d.client.GetOrg(ctx)
	if err != nil {
		addClientError(&resp.Diagnostics, "read org", err)
		return
	}
	out := orgModel{
		ID:          types.Int64Value(o.ID),
		Name:        types.StringValue(o.Name),
		Slug:        types.StringValue(o.Slug),
		Plan:        types.StringValue(o.Plan),
		MaxMonitors: types.Int64Value(o.MaxMonitors),
		CreatedAt:   types.StringValue(o.CreatedAt),
	}
	resp.Diagnostics.Append(resp.State.Set(ctx, out)...)
}
