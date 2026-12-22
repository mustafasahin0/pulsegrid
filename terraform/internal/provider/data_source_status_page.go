package provider

import (
	"context"

	"github.com/hashicorp/terraform-plugin-framework/datasource"
	"github.com/hashicorp/terraform-plugin-framework/datasource/schema"
	"github.com/hashicorp/terraform-plugin-framework/types"

	"github.com/mustafasahin0/pulsegrid/terraform-provider-pulsegrid/internal/client"
)

type statusPageDataSource struct {
	client *client.Client
}

func NewStatusPageDataSource() datasource.DataSource {
	return &statusPageDataSource{}
}

func (d *statusPageDataSource) Metadata(_ context.Context, req datasource.MetadataRequest, resp *datasource.MetadataResponse) {
	resp.TypeName = req.ProviderTypeName + "_status_page"
}

func (d *statusPageDataSource) Configure(_ context.Context, req datasource.ConfigureRequest, resp *datasource.ConfigureResponse) {
	if req.ProviderData == nil {
		return
	}
	c := providerData(req.ProviderData, &resp.Diagnostics)
	if resp.Diagnostics.HasError() {
		return
	}
	d.client = c
}

// statusPageModel exposes the organization identity plus the branding
// fields that drive the public status page (from GET /orgs/current).
type statusPageModel struct {
	ID                 types.Int64  `tfsdk:"id"`
	Name               types.String `tfsdk:"name"`
	Slug               types.String `tfsdk:"slug"`
	Plan               types.String `tfsdk:"plan"`
	MaxMonitors        types.Int64  `tfsdk:"max_monitors"`
	BrandColor         types.String `tfsdk:"brand_color"`
	LogoURL            types.String `tfsdk:"logo_url"`
	AnnouncementBanner types.String `tfsdk:"announcement_banner"`
	CreatedAt          types.String `tfsdk:"created_at"`
}

func (d *statusPageDataSource) Schema(_ context.Context, _ datasource.SchemaRequest, resp *datasource.SchemaResponse) {
	resp.Schema = schema.Schema{
		Description: "Reads the public status page branding for the organization bound to the API key (GET /orgs/current). Takes no arguments.",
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
				Description: "Organization slug used in public status page URLs.",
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
			"brand_color": schema.StringAttribute{
				Description: "Status page brand color (computed).",
				Computed:    true,
			},
			"logo_url": schema.StringAttribute{
				Description: "Status page logo URL (computed).",
				Computed:    true,
			},
			"announcement_banner": schema.StringAttribute{
				Description: "Status page announcement banner text (computed).",
				Computed:    true,
			},
			"created_at": schema.StringAttribute{
				Description: "Organization creation timestamp (computed).",
				Computed:    true,
			},
		},
	}
}

func (d *statusPageDataSource) Read(ctx context.Context, req datasource.ReadRequest, resp *datasource.ReadResponse) {
	o, err := d.client.GetOrg(ctx)
	if err != nil {
		addClientError(&resp.Diagnostics, "read status page", err)
		return
	}
	out := statusPageModel{
		ID:                 types.Int64Value(o.ID),
		Name:               types.StringValue(o.Name),
		Slug:               types.StringValue(o.Slug),
		Plan:               types.StringValue(o.Plan),
		MaxMonitors:        types.Int64Value(o.MaxMonitors),
		BrandColor:         strValue(o.BrandColor),
		LogoURL:            strValue(o.LogoURL),
		AnnouncementBanner: strValue(o.AnnouncementBanner),
		CreatedAt:          types.StringValue(o.CreatedAt),
	}
	resp.Diagnostics.Append(resp.State.Set(ctx, out)...)
}
