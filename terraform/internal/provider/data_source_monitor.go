package provider

import (
	"context"
	"errors"

	"github.com/hashicorp/terraform-plugin-framework/datasource"
	"github.com/hashicorp/terraform-plugin-framework/datasource/schema"
	"github.com/hashicorp/terraform-plugin-framework/types"

	"github.com/mustafasahin0/pulsegrid/terraform-provider-pulsegrid/internal/client"
)

type monitorDataSource struct {
	client *client.Client
}

func NewMonitorDataSource() datasource.DataSource {
	return &monitorDataSource{}
}

func (d *monitorDataSource) Metadata(_ context.Context, req datasource.MetadataRequest, resp *datasource.MetadataResponse) {
	resp.TypeName = req.ProviderTypeName + "_monitor"
}

func (d *monitorDataSource) Configure(_ context.Context, req datasource.ConfigureRequest, resp *datasource.ConfigureResponse) {
	if req.ProviderData == nil {
		return
	}
	c := providerData(req.ProviderData, &resp.Diagnostics)
	if resp.Diagnostics.HasError() {
		return
	}
	d.client = c
}

// monitorDataModel mirrors the monitor resource's read-only view,
// without the WriteOnly request_headers_json.
type monitorDataModel struct {
	ID                  types.Int64  `tfsdk:"id"`
	Name                types.String `tfsdk:"name"`
	URL                 types.String `tfsdk:"url"`
	Method              types.String `tfsdk:"method"`
	IntervalSeconds     types.Int64  `tfsdk:"interval_seconds"`
	TimeoutMs           types.Int64  `tfsdk:"timeout_ms"`
	ExpectedStatus      types.Int64  `tfsdk:"expected_status"`
	Keyword             types.String `tfsdk:"keyword"`
	MonitorType         types.String `tfsdk:"monitor_type"`
	DNSRecordType       types.String `tfsdk:"dns_record_type"`
	DNSExpectedValue    types.String `tfsdk:"dns_expected_value"`
	RequestBody         types.String `tfsdk:"request_body"`
	JSONPathAssertion   types.String `tfsdk:"json_path_assertion"`
	DegradedThresholdMs types.Int64  `tfsdk:"degraded_threshold_ms"`
	EscalationPolicyID  types.Int64  `tfsdk:"escalation_policy_id"`
	Regions             types.List   `tfsdk:"regions"`
	FailureThreshold    types.Int64  `tfsdk:"failure_threshold"`
	GroupID             types.Int64  `tfsdk:"group_id"`
	Tags                types.List   `tfsdk:"tags"`
	IsActive            types.Bool   `tfsdk:"is_active"`
	LastStatus          types.String `tfsdk:"last_status"`
	LastLatencyMs       types.Int64  `tfsdk:"last_latency_ms"`
	LastCheckedAt       types.String `tfsdk:"last_checked_at"`
	CreatedAt           types.String `tfsdk:"created_at"`
	SSLExpiryDays       types.Int64  `tfsdk:"ssl_expiry_days"`
}

func (d *monitorDataSource) Schema(_ context.Context, _ datasource.SchemaRequest, resp *datasource.SchemaResponse) {
	resp.Schema = schema.Schema{
		Description: "Reads one PulseGrid monitor by id. All attributes except id are computed. Request headers are never exposed.",
		Attributes: map[string]schema.Attribute{
			"id": schema.Int64Attribute{
				Description: "Monitor id.",
				Required:    true,
			},
			"name": schema.StringAttribute{
				Computed: true,
			},
			"url": schema.StringAttribute{
				Computed: true,
			},
			"method": schema.StringAttribute{
				Computed: true,
			},
			"interval_seconds": schema.Int64Attribute{
				Computed: true,
			},
			"timeout_ms": schema.Int64Attribute{
				Computed: true,
			},
			"expected_status": schema.Int64Attribute{
				Computed: true,
			},
			"keyword": schema.StringAttribute{
				Computed: true,
			},
			"monitor_type": schema.StringAttribute{
				Computed: true,
			},
			"dns_record_type": schema.StringAttribute{
				Computed: true,
			},
			"dns_expected_value": schema.StringAttribute{
				Computed: true,
			},
			"request_body": schema.StringAttribute{
				Computed: true,
			},
			"json_path_assertion": schema.StringAttribute{
				Computed: true,
			},
			"degraded_threshold_ms": schema.Int64Attribute{
				Computed: true,
			},
			"escalation_policy_id": schema.Int64Attribute{
				Computed: true,
			},
			"regions": schema.ListAttribute{
				ElementType: types.StringType,
				Computed:    true,
			},
			"failure_threshold": schema.Int64Attribute{
				Computed: true,
			},
			"group_id": schema.Int64Attribute{
				Computed: true,
			},
			"tags": schema.ListAttribute{
				ElementType: types.StringType,
				Computed:    true,
			},
			"is_active": schema.BoolAttribute{
				Computed: true,
			},
			"last_status": schema.StringAttribute{
				Computed: true,
			},
			"last_latency_ms": schema.Int64Attribute{
				Computed: true,
			},
			"last_checked_at": schema.StringAttribute{
				Computed: true,
			},
			"created_at": schema.StringAttribute{
				Computed: true,
			},
			"ssl_expiry_days": schema.Int64Attribute{
				Computed: true,
			},
		},
	}
}

func (d *monitorDataSource) Read(ctx context.Context, req datasource.ReadRequest, resp *datasource.ReadResponse) {
	var config monitorDataModel
	resp.Diagnostics.Append(req.Config.Get(ctx, &config)...)
	if resp.Diagnostics.HasError() {
		return
	}
	m, err := d.client.GetMonitor(ctx, config.ID.ValueInt64())
	if err != nil {
		if errors.Is(err, client.ErrNotFound) {
			resp.Diagnostics.AddError("Monitor not found", "No monitor with id "+config.ID.String()+" exists in this organization.")
			return
		}
		addClientError(&resp.Diagnostics, "read monitor", err)
		return
	}
	out := monitorDataModel{
		ID:                  types.Int64Value(m.ID),
		Name:                types.StringValue(m.Name),
		URL:                 types.StringValue(m.URL),
		Method:              types.StringValue(m.Method),
		IntervalSeconds:     types.Int64Value(m.IntervalSeconds),
		TimeoutMs:           types.Int64Value(m.TimeoutMs),
		ExpectedStatus:      types.Int64Value(m.ExpectedStatus),
		Keyword:             strValue(m.Keyword),
		MonitorType:         types.StringValue(m.MonitorType),
		DNSRecordType:       types.StringValue(m.DNSRecordType),
		DNSExpectedValue:    strValue(m.DNSExpectedValue),
		RequestBody:         strValue(m.RequestBody),
		JSONPathAssertion:   strValue(m.JSONPathAssertion),
		DegradedThresholdMs: intValue(m.DegradedThresholdMs),
		EscalationPolicyID:  intValue(m.EscalationPolicyID),
		Regions:             stringListValue(m.Regions),
		FailureThreshold:    types.Int64Value(m.FailureThreshold),
		GroupID:             intValue(m.GroupID),
		Tags:                stringListValue(m.Tags),
		IsActive:            boolValue(m.IsActive),
		LastStatus:          strValue(m.LastStatus),
		LastLatencyMs:       intValue(m.LastLatencyMs),
		LastCheckedAt:       strValue(m.LastCheckedAt),
		CreatedAt:           types.StringValue(m.CreatedAt),
		SSLExpiryDays:       intValue(m.SSLExpiryDays),
	}
	resp.Diagnostics.Append(resp.State.Set(ctx, out)...)
}
