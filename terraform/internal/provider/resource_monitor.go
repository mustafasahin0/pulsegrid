package provider

import (
	"context"
	"errors"
	"slices"

	"github.com/hashicorp/terraform-plugin-framework/attr"
	"github.com/hashicorp/terraform-plugin-framework/path"
	"github.com/hashicorp/terraform-plugin-framework/resource"
	"github.com/hashicorp/terraform-plugin-framework/resource/schema"
	"github.com/hashicorp/terraform-plugin-framework/resource/schema/booldefault"
	"github.com/hashicorp/terraform-plugin-framework/resource/schema/int64default"
	"github.com/hashicorp/terraform-plugin-framework/resource/schema/listdefault"
	"github.com/hashicorp/terraform-plugin-framework/resource/schema/stringdefault"
	"github.com/hashicorp/terraform-plugin-framework/schema/validator"
	"github.com/hashicorp/terraform-plugin-framework/types"

	"github.com/mustafasahin0/pulsegrid/terraform-provider-pulsegrid/internal/client"
)

type monitorResource struct {
	client *client.Client
}

func NewMonitorResource() resource.Resource {
	return &monitorResource{}
}

func (r *monitorResource) Metadata(_ context.Context, req resource.MetadataRequest, resp *resource.MetadataResponse) {
	resp.TypeName = req.ProviderTypeName + "_monitor"
}

func (r *monitorResource) Configure(_ context.Context, req resource.ConfigureRequest, resp *resource.ConfigureResponse) {
	if req.ProviderData == nil {
		return
	}
	c := providerData(req.ProviderData, &resp.Diagnostics)
	if resp.Diagnostics.HasError() {
		return
	}
	r.client = c
}

type monitorModel struct {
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
	RequestHeadersJSON  types.String `tfsdk:"request_headers_json"`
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

func (r *monitorResource) Schema(_ context.Context, _ resource.SchemaRequest, resp *resource.SchemaResponse) {
	resp.Schema = schema.Schema{
		Description: "A PulseGrid uptime monitor (http, tcp, or dns). Phase 1 covers http/tcp/dns; grpc, udp, and browser monitors are not supported yet.",
		Attributes: map[string]schema.Attribute{
			"id": schema.Int64Attribute{
				Description: "Server-assigned monitor id.",
				Computed:    true,
			},
			"name": schema.StringAttribute{
				Description: "Monitor name.",
				Required:    true,
			},
			"url": schema.StringAttribute{
				Description: "URL to check (http/https) or host:port (tcp).",
				Required:    true,
			},
			"method": schema.StringAttribute{
				Description: "HTTP method.",
				Optional:    true,
				Computed:    true,
				Default:     stringdefault.StaticString("GET"),
				Validators: []validator.String{
					oneOf("GET", "POST", "PUT", "PATCH", "DELETE", "HEAD"),
				},
			},
			"interval_seconds": schema.Int64Attribute{
				Description: "Check interval in seconds (30-86400).",
				Optional:    true,
				Computed:    true,
				Default:     int64default.StaticInt64(60),
			},
			"timeout_ms": schema.Int64Attribute{
				Description: "Request timeout in milliseconds (100-60000).",
				Optional:    true,
				Computed:    true,
				Default:     int64default.StaticInt64(10000),
			},
			"expected_status": schema.Int64Attribute{
				Description: "Expected HTTP status code (100-599).",
				Optional:    true,
				Computed:    true,
				Default:     int64default.StaticInt64(200),
			},
			"keyword": schema.StringAttribute{
				Description: "Optional keyword that must appear in the response body.",
				Optional:    true,
			},
			"monitor_type": schema.StringAttribute{
				Description: "Monitor type. Phase 1 supports http, tcp, and dns.",
				Optional:    true,
				Computed:    true,
				Default:     stringdefault.StaticString("http"),
				Validators: []validator.String{
					oneOf("http", "tcp", "dns"),
				},
			},
			"dns_record_type": schema.StringAttribute{
				Description: "DNS record type to query (dns monitors only).",
				Optional:    true,
				Computed:    true,
				Default:     stringdefault.StaticString("A"),
				Validators: []validator.String{
					oneOf("A", "AAAA", "CNAME", "MX", "TXT", "NS"),
				},
			},
			"dns_expected_value": schema.StringAttribute{
				Description: "Expected DNS record value (dns monitors only).",
				Optional:    true,
			},
			"request_headers_json": schema.StringAttribute{
				Description: "Request headers as a JSON object string, e.g. `{\"Authorization\": \"Bearer ...\"}`. Write-only: values may carry credentials, are masked on API-key reads, and are never stored in state. Removing this attribute does not clear headers server-side; set it to `{}` to clear them.",
				Optional:    true,
				WriteOnly:   true,
				Sensitive:   true,
			},
			"request_body": schema.StringAttribute{
				Description: "Optional request body for non-GET methods.",
				Optional:    true,
			},
			"json_path_assertion": schema.StringAttribute{
				Description: "Optional JSON path assertion on the response body.",
				Optional:    true,
			},
			"degraded_threshold_ms": schema.Int64Attribute{
				Description: "Latency above which the monitor is degraded (ms).",
				Optional:    true,
			},
			"escalation_policy_id": schema.Int64Attribute{
				Description: "Escalation policy id to apply to this monitor's incidents.",
				Optional:    true,
			},
			"regions": schema.ListAttribute{
				Description: "Regions to probe from. Must contain at least one region.",
				ElementType: types.StringType,
				Optional:    true,
				Computed:    true,
				Default: listdefault.StaticValue(
					types.ListValueMust(types.StringType, []attr.Value{types.StringValue("us-east")}),
				),
			},
			"failure_threshold": schema.Int64Attribute{
				Description: "Consecutive failures before an incident opens (1-100).",
				Optional:    true,
				Computed:    true,
				Default:     int64default.StaticInt64(1),
			},
			"group_id": schema.Int64Attribute{
				Description: "Monitor group id (null = ungrouped).",
				Optional:    true,
			},
			"tags": schema.ListAttribute{
				Description: "Free-form tags.",
				ElementType: types.StringType,
				Optional:    true,
			},
			"is_active": schema.BoolAttribute{
				Description: "Whether the monitor is active.",
				Optional:    true,
				Computed:    true,
				Default:     booldefault.StaticBool(true),
			},
			"last_status": schema.StringAttribute{
				Description: "Last check status (computed).",
				Computed:    true,
			},
			"last_latency_ms": schema.Int64Attribute{
				Description: "Last check latency in milliseconds (computed).",
				Computed:    true,
			},
			"last_checked_at": schema.StringAttribute{
				Description: "Timestamp of the last check (computed).",
				Computed:    true,
			},
			"created_at": schema.StringAttribute{
				Description: "Creation timestamp (computed).",
				Computed:    true,
			},
			"ssl_expiry_days": schema.Int64Attribute{
				Description: "Days until the TLS certificate expires, when known (computed).",
				Computed:    true,
			},
		},
	}
}

func (r *monitorResource) ImportState(ctx context.Context, req resource.ImportStateRequest, resp *resource.ImportStateResponse) {
	resource.ImportStatePassthroughID(ctx, path.Root("id"), req, resp)
}

// monitorFromWire maps a wire Monitor into the Terraform model. The
// WriteOnly request_headers_json is deliberately not mapped: API-key
// reads mask it, and it must never enter state.
func monitorFromWire(m *client.Monitor, prior *monitorModel) monitorModel {
	out := monitorModel{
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
	if prior != nil {
		out.RequestHeadersJSON = prior.RequestHeadersJSON
		// Optional-only attributes are not Computed: the wire may
		// normalize an unset value (e.g. tags [] instead of null), but
		// state must keep the plan's null or Terraform rejects the
		// apply as an inconsistent result. Preserve nulls from prior;
		// when prior has a value, the wire value is authoritative.
		if prior.Keyword.IsNull() {
			out.Keyword = types.StringNull()
		}
		if prior.DNSExpectedValue.IsNull() {
			out.DNSExpectedValue = types.StringNull()
		}
		if prior.RequestBody.IsNull() {
			out.RequestBody = types.StringNull()
		}
		if prior.JSONPathAssertion.IsNull() {
			out.JSONPathAssertion = types.StringNull()
		}
		if prior.DegradedThresholdMs.IsNull() {
			out.DegradedThresholdMs = types.Int64Null()
		}
		if prior.EscalationPolicyID.IsNull() {
			out.EscalationPolicyID = types.Int64Null()
		}
		if prior.GroupID.IsNull() {
			out.GroupID = types.Int64Null()
		}
		if prior.Tags.IsNull() {
			out.Tags = types.ListNull(types.StringType)
		}
	}
	return out
}

func (r *monitorResource) Create(ctx context.Context, req resource.CreateRequest, resp *resource.CreateResponse) {
	var plan, config monitorModel
	resp.Diagnostics.Append(req.Plan.Get(ctx, &plan)...)
	// WriteOnly attributes are nullified in the plan; their values are
	// only available from the raw configuration at apply time.
	resp.Diagnostics.Append(req.Config.Get(ctx, &config)...)
	if resp.Diagnostics.HasError() {
		return
	}
	body := map[string]any{
		"name":              plan.Name.ValueString(),
		"url":               plan.URL.ValueString(),
		"method":            plan.Method.ValueString(),
		"interval_seconds":  plan.IntervalSeconds.ValueInt64(),
		"timeout_ms":        plan.TimeoutMs.ValueInt64(),
		"expected_status":   plan.ExpectedStatus.ValueInt64(),
		"monitor_type":      plan.MonitorType.ValueString(),
		"dns_record_type":   plan.DNSRecordType.ValueString(),
		"regions":           stringListSlice(plan.Regions),
		"failure_threshold": plan.FailureThreshold.ValueInt64(),
		"is_active":         plan.IsActive.ValueBool(),
	}
	if v := strPtr(plan.Keyword); v != nil {
		body["keyword"] = *v
	}
	if v := strPtr(plan.DNSExpectedValue); v != nil {
		body["dns_expected_value"] = *v
	}
	if !config.RequestHeadersJSON.IsNull() && !config.RequestHeadersJSON.IsUnknown() {
		body["request_headers_json"] = config.RequestHeadersJSON.ValueString()
	}
	if v := strPtr(plan.RequestBody); v != nil {
		body["request_body"] = *v
	}
	if v := strPtr(plan.JSONPathAssertion); v != nil {
		body["json_path_assertion"] = *v
	}
	if v := intPtr(plan.DegradedThresholdMs); v != nil {
		body["degraded_threshold_ms"] = *v
	}
	if v := intPtr(plan.EscalationPolicyID); v != nil {
		body["escalation_policy_id"] = *v
	}
	if v := intPtr(plan.GroupID); v != nil {
		body["group_id"] = *v
	}
	if !plan.Tags.IsNull() {
		body["tags"] = stringListSlice(plan.Tags)
	}

	created, err := r.client.CreateMonitor(ctx, body)
	if err != nil {
		addClientError(&resp.Diagnostics, "create monitor", err)
		return
	}
	state := monitorFromWire(created, &plan)
	resp.Diagnostics.Append(resp.State.Set(ctx, state)...)
}

func (r *monitorResource) Read(ctx context.Context, req resource.ReadRequest, resp *resource.ReadResponse) {
	var state monitorModel
	resp.Diagnostics.Append(req.State.Get(ctx, &state)...)
	if resp.Diagnostics.HasError() {
		return
	}
	monitor, err := r.client.GetMonitor(ctx, state.ID.ValueInt64())
	if err != nil {
		if errors.Is(err, client.ErrNotFound) {
			resp.State.RemoveResource(ctx)
			return
		}
		addClientError(&resp.Diagnostics, "read monitor", err)
		return
	}
	updated := monitorFromWire(monitor, &state)
	resp.Diagnostics.Append(resp.State.Set(ctx, updated)...)
}

// listChanged reports whether a string list attribute changed between
// plan and state, distinguishing null from empty list.
func listChanged(plan, state types.List) bool {
	if plan.IsNull() != state.IsNull() {
		return true
	}
	if plan.IsNull() {
		return false
	}
	return !slices.Equal(stringListSlice(plan), stringListSlice(state))
}

func (r *monitorResource) Update(ctx context.Context, req resource.UpdateRequest, resp *resource.UpdateResponse) {
	var plan, state, config monitorModel
	resp.Diagnostics.Append(req.Plan.Get(ctx, &plan)...)
	resp.Diagnostics.Append(req.State.Get(ctx, &state)...)
	resp.Diagnostics.Append(req.Config.Get(ctx, &config)...)
	if resp.Diagnostics.HasError() {
		return
	}
	body := map[string]any{}
	if plan.Name != state.Name {
		body["name"] = plan.Name.ValueString()
	}
	if plan.URL != state.URL {
		body["url"] = plan.URL.ValueString()
	}
	if plan.Method != state.Method {
		body["method"] = plan.Method.ValueString()
	}
	if plan.IntervalSeconds != state.IntervalSeconds {
		body["interval_seconds"] = plan.IntervalSeconds.ValueInt64()
	}
	if plan.TimeoutMs != state.TimeoutMs {
		body["timeout_ms"] = plan.TimeoutMs.ValueInt64()
	}
	if plan.ExpectedStatus != state.ExpectedStatus {
		body["expected_status"] = plan.ExpectedStatus.ValueInt64()
	}
	if plan.Keyword != state.Keyword {
		body["keyword"] = strPtr(plan.Keyword)
	}
	if plan.MonitorType != state.MonitorType {
		body["monitor_type"] = plan.MonitorType.ValueString()
	}
	if plan.DNSRecordType != state.DNSRecordType {
		body["dns_record_type"] = plan.DNSRecordType.ValueString()
	}
	if plan.DNSExpectedValue != state.DNSExpectedValue {
		body["dns_expected_value"] = strPtr(plan.DNSExpectedValue)
	}
	// WriteOnly: send whenever the user has it set (read from the raw
	// configuration, since the plan nullifies it). Removing the
	// attribute from configuration does not produce a diff (WriteOnly
	// values are never stored), so removal never clears headers
	// server-side; use "{}" to clear them.
	if !config.RequestHeadersJSON.IsNull() && !config.RequestHeadersJSON.IsUnknown() {
		body["request_headers_json"] = config.RequestHeadersJSON.ValueString()
	}
	if plan.RequestBody != state.RequestBody {
		body["request_body"] = strPtr(plan.RequestBody)
	}
	if plan.JSONPathAssertion != state.JSONPathAssertion {
		body["json_path_assertion"] = strPtr(plan.JSONPathAssertion)
	}
	if plan.DegradedThresholdMs != state.DegradedThresholdMs {
		body["degraded_threshold_ms"] = intPtr(plan.DegradedThresholdMs)
	}
	if plan.EscalationPolicyID != state.EscalationPolicyID {
		body["escalation_policy_id"] = intPtr(plan.EscalationPolicyID)
	}
	if listChanged(plan.Regions, state.Regions) {
		if plan.Regions.IsNull() {
			body["regions"] = nil
		} else {
			body["regions"] = stringListSlice(plan.Regions)
		}
	}
	if plan.FailureThreshold != state.FailureThreshold {
		body["failure_threshold"] = plan.FailureThreshold.ValueInt64()
	}
	if plan.GroupID != state.GroupID {
		body["group_id"] = intPtr(plan.GroupID)
	}
	if listChanged(plan.Tags, state.Tags) {
		if plan.Tags.IsNull() {
			body["tags"] = nil
		} else {
			body["tags"] = stringListSlice(plan.Tags)
		}
	}
	if plan.IsActive != state.IsActive {
		body["is_active"] = plan.IsActive.ValueBool()
	}

	if len(body) == 0 {
		// Only WriteOnly headers (or nothing) changed; nothing to send.
		resp.Diagnostics.Append(resp.State.Set(ctx, state)...)
		return
	}
	updated, err := r.client.UpdateMonitor(ctx, state.ID.ValueInt64(), body)
	if err != nil {
		addClientError(&resp.Diagnostics, "update monitor", err)
		return
	}
	// Keep the plan's WriteOnly headers value (never read back).
	newState := monitorFromWire(updated, &plan)
	resp.Diagnostics.Append(resp.State.Set(ctx, newState)...)
}

func (r *monitorResource) Delete(ctx context.Context, req resource.DeleteRequest, resp *resource.DeleteResponse) {
	var state monitorModel
	resp.Diagnostics.Append(req.State.Get(ctx, &state)...)
	if resp.Diagnostics.HasError() {
		return
	}
	if err := r.client.DeleteMonitor(ctx, state.ID.ValueInt64()); err != nil {
		addClientError(&resp.Diagnostics, "delete monitor", err)
		return
	}
	resp.State.RemoveResource(ctx)
}
