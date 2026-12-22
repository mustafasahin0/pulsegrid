package provider

import (
	"context"
	"errors"

	"github.com/hashicorp/terraform-plugin-framework/diag"
	"github.com/hashicorp/terraform-plugin-framework/path"
	"github.com/hashicorp/terraform-plugin-framework/resource"
	"github.com/hashicorp/terraform-plugin-framework/resource/schema"
	"github.com/hashicorp/terraform-plugin-framework/resource/schema/booldefault"
	"github.com/hashicorp/terraform-plugin-framework/resource/schema/int64default"
	"github.com/hashicorp/terraform-plugin-framework/resource/schema/stringdefault"
	"github.com/hashicorp/terraform-plugin-framework/schema/validator"
	"github.com/hashicorp/terraform-plugin-framework/types"

	"github.com/mustafasahin0/pulsegrid/terraform-provider-pulsegrid/internal/client"
)

type maintenanceWindowResource struct {
	client *client.Client
}

func NewMaintenanceWindowResource() resource.Resource {
	return &maintenanceWindowResource{}
}

func (r *maintenanceWindowResource) Metadata(_ context.Context, req resource.MetadataRequest, resp *resource.MetadataResponse) {
	resp.TypeName = req.ProviderTypeName + "_maintenance_window"
}

func (r *maintenanceWindowResource) Configure(_ context.Context, req resource.ConfigureRequest, resp *resource.ConfigureResponse) {
	if req.ProviderData == nil {
		return
	}
	c := providerData(req.ProviderData, &resp.Diagnostics)
	if resp.Diagnostics.HasError() {
		return
	}
	r.client = c
}

type maintenanceWindowModel struct {
	ID                 types.Int64  `tfsdk:"id"`
	MonitorID          types.Int64  `tfsdk:"monitor_id"`
	Title              types.String `tfsdk:"title"`
	StartsAt           types.String `tfsdk:"starts_at"`
	EndsAt             types.String `tfsdk:"ends_at"`
	Recurrence         types.String `tfsdk:"recurrence"`
	RecurrenceInterval types.Int64  `tfsdk:"recurrence_interval"`
	RecurrenceDays     types.String `tfsdk:"recurrence_days"`
	RecurrenceUntil    types.String `tfsdk:"recurrence_until"`
	ParentID           types.Int64  `tfsdk:"parent_id"`
	NextOccurrenceAt   types.String `tfsdk:"next_occurrence_at"`
	IsPublic           types.Bool   `tfsdk:"is_public"`
	NotifySubscribers  types.Bool   `tfsdk:"notify_subscribers"`
	CreatedAt          types.String `tfsdk:"created_at"`
}

func (r *maintenanceWindowResource) Schema(_ context.Context, _ resource.SchemaRequest, resp *resource.SchemaResponse) {
	resp.Schema = schema.Schema{
		Description: "A PulseGrid maintenance window. Timestamps are RFC 3339 strings; they are normalized to UTC. A null monitor_id is org-wide. Recurrence fields only apply when recurrence is not \"none\".",
		Attributes: map[string]schema.Attribute{
			"id": schema.Int64Attribute{
				Description: "Server-assigned maintenance window id.",
				Computed:    true,
			},
			"monitor_id": schema.Int64Attribute{
				Description: "Monitor id to silence, or null for an org-wide window.",
				Optional:    true,
			},
			"title": schema.StringAttribute{
				Description: "Window title.",
				Required:    true,
			},
			"starts_at": schema.StringAttribute{
				Description: "Start timestamp (RFC 3339).",
				Required:    true,
			},
			"ends_at": schema.StringAttribute{
				Description: "End timestamp (RFC 3339), at most 30 days after starts_at.",
				Required:    true,
			},
			"recurrence": schema.StringAttribute{
				Description: "Recurrence rule.",
				Optional:    true,
				Computed:    true,
				Default:     stringdefault.StaticString("none"),
				Validators: []validator.String{
					oneOf("none", "daily", "weekly", "monthly"),
				},
			},
			"recurrence_interval": schema.Int64Attribute{
				Description: "Recurrence interval (1-12).",
				Optional:    true,
				Computed:    true,
				Default:     int64default.StaticInt64(1),
			},
			"recurrence_days": schema.StringAttribute{
				Description: "Comma-separated weekday tokens (mon,tue,wed,thu,fri,sat,sun) for weekly recurrence.",
				Optional:    true,
			},
			"recurrence_until": schema.StringAttribute{
				Description: "Inclusive last occurrence start (RFC 3339).",
				Optional:    true,
			},
			"parent_id": schema.Int64Attribute{
				Description: "Id of the series template when this is a materialized occurrence (computed).",
				Computed:    true,
			},
			"next_occurrence_at": schema.StringAttribute{
				Description: "Next occurrence start, when the series recurs (computed).",
				Computed:    true,
			},
			"is_public": schema.BoolAttribute{
				Description: "Whether the window is visible on public status pages.",
				Optional:    true,
				Computed:    true,
				Default:     booldefault.StaticBool(true),
			},
			"notify_subscribers": schema.BoolAttribute{
				Description: "Whether status-page subscribers are notified.",
				Optional:    true,
				Computed:    true,
				Default:     booldefault.StaticBool(false),
			},
			"created_at": schema.StringAttribute{
				Description: "Creation timestamp (computed).",
				Computed:    true,
			},
		},
	}
}

func (r *maintenanceWindowResource) ImportState(ctx context.Context, req resource.ImportStateRequest, resp *resource.ImportStateResponse) {
	resource.ImportStatePassthroughID(ctx, path.Root("id"), req, resp)
}

// normalizeOptionalTime returns the normalized timestamp, nil when
// the value is null/unknown, and a diagnostic when unparseable.
func normalizeOptionalTime(v types.String, diags *diag.Diagnostics, what string) *string {
	if v.IsNull() || v.IsUnknown() {
		return nil
	}
	n, err := normalizeTime(v.ValueString())
	if err != nil {
		diags.AddError("Invalid "+what, what+" must be an RFC 3339 timestamp: "+err.Error())
		return nil
	}
	return &n
}

func maintenanceWindowFromWire(w *client.MaintenanceWindow) maintenanceWindowModel {
	return maintenanceWindowModel{
		ID:                 types.Int64Value(w.ID),
		MonitorID:          intValue(w.MonitorID),
		Title:              types.StringValue(w.Title),
		StartsAt:           normOrRaw(w.StartsAt),
		EndsAt:             normOrRaw(w.EndsAt),
		Recurrence:         types.StringValue(w.Recurrence),
		RecurrenceInterval: types.Int64Value(w.RecurrenceInterval),
		RecurrenceDays:     strValue(w.RecurrenceDays),
		RecurrenceUntil:    strValuePtr(w.RecurrenceUntil),
		ParentID:           intValue(w.ParentID),
		NextOccurrenceAt:   strValuePtr(w.NextOccurrenceAt),
		IsPublic:           boolValue(w.IsPublic),
		NotifySubscribers:  boolValue(w.NotifySubscribers),
		CreatedAt:          types.StringValue(w.CreatedAt),
	}
}

// normOrRaw normalizes a server timestamp to UTC RFC 3339Nano, falling
// back to the raw string when unparseable.
func normOrRaw(s string) types.String {
	if n, err := normalizeTime(s); err == nil {
		return types.StringValue(n)
	}
	return types.StringValue(s)
}

// strValuePtr is strValue for optional timestamp pointers, normalized.
func strValuePtr(p *string) types.String {
	if p == nil {
		return types.StringNull()
	}
	return normOrRaw(*p)
}

func (r *maintenanceWindowResource) Create(ctx context.Context, req resource.CreateRequest, resp *resource.CreateResponse) {
	var plan maintenanceWindowModel
	resp.Diagnostics.Append(req.Plan.Get(ctx, &plan)...)
	if resp.Diagnostics.HasError() {
		return
	}
	startsAt := normalizeOptionalTime(plan.StartsAt, &resp.Diagnostics, "starts_at")
	endsAt := normalizeOptionalTime(plan.EndsAt, &resp.Diagnostics, "ends_at")
	until := normalizeOptionalTime(plan.RecurrenceUntil, &resp.Diagnostics, "recurrence_until")
	if resp.Diagnostics.HasError() {
		return
	}
	body := map[string]any{
		"title":               plan.Title.ValueString(),
		"starts_at":           *startsAt,
		"ends_at":             *endsAt,
		"recurrence":          plan.Recurrence.ValueString(),
		"recurrence_interval": plan.RecurrenceInterval.ValueInt64(),
		"is_public":           plan.IsPublic.ValueBool(),
		"notify_subscribers":  plan.NotifySubscribers.ValueBool(),
	}
	if v := intPtr(plan.MonitorID); v != nil {
		body["monitor_id"] = *v
	}
	if v := strPtr(plan.RecurrenceDays); v != nil {
		body["recurrence_days"] = *v
	}
	if until != nil {
		body["recurrence_until"] = *until
	}

	created, err := r.client.CreateMaintenanceWindow(ctx, body)
	if err != nil {
		addClientError(&resp.Diagnostics, "create maintenance window", err)
		return
	}
	resp.Diagnostics.Append(resp.State.Set(ctx, maintenanceWindowFromWire(created))...)
}

func (r *maintenanceWindowResource) Read(ctx context.Context, req resource.ReadRequest, resp *resource.ReadResponse) {
	var state maintenanceWindowModel
	resp.Diagnostics.Append(req.State.Get(ctx, &state)...)
	if resp.Diagnostics.HasError() {
		return
	}
	window, err := r.client.GetMaintenanceWindow(ctx, state.ID.ValueInt64())
	if err != nil {
		if errors.Is(err, client.ErrNotFound) {
			resp.State.RemoveResource(ctx)
			return
		}
		addClientError(&resp.Diagnostics, "read maintenance window", err)
		return
	}
	resp.Diagnostics.Append(resp.State.Set(ctx, maintenanceWindowFromWire(window))...)
}

func (r *maintenanceWindowResource) Update(ctx context.Context, req resource.UpdateRequest, resp *resource.UpdateResponse) {
	var plan, state maintenanceWindowModel
	resp.Diagnostics.Append(req.Plan.Get(ctx, &plan)...)
	resp.Diagnostics.Append(req.State.Get(ctx, &state)...)
	if resp.Diagnostics.HasError() {
		return
	}
	body := map[string]any{}
	if plan.Title != state.Title {
		body["title"] = plan.Title.ValueString()
	}
	if plan.MonitorID != state.MonitorID {
		body["monitor_id"] = intPtr(plan.MonitorID)
	}
	if !timesEqual(stringValue(plan.StartsAt), stringValue(state.StartsAt)) {
		n := normalizeOptionalTime(plan.StartsAt, &resp.Diagnostics, "starts_at")
		if resp.Diagnostics.HasError() {
			return
		}
		body["starts_at"] = *n
	}
	if !timesEqual(stringValue(plan.EndsAt), stringValue(state.EndsAt)) {
		n := normalizeOptionalTime(plan.EndsAt, &resp.Diagnostics, "ends_at")
		if resp.Diagnostics.HasError() {
			return
		}
		body["ends_at"] = *n
	}
	if plan.Recurrence != state.Recurrence {
		body["recurrence"] = plan.Recurrence.ValueString()
	}
	if plan.RecurrenceInterval != state.RecurrenceInterval {
		body["recurrence_interval"] = plan.RecurrenceInterval.ValueInt64()
	}
	if plan.RecurrenceDays != state.RecurrenceDays {
		body["recurrence_days"] = strPtr(plan.RecurrenceDays)
	}
	// recurrence_until is nullable: compare instants, send null to clear.
	if plan.RecurrenceUntil.IsNull() != state.RecurrenceUntil.IsNull() ||
		(!plan.RecurrenceUntil.IsNull() && !state.RecurrenceUntil.IsNull() &&
			!timesEqual(stringValue(plan.RecurrenceUntil), stringValue(state.RecurrenceUntil))) {
		if n := normalizeOptionalTime(plan.RecurrenceUntil, &resp.Diagnostics, "recurrence_until"); resp.Diagnostics.HasError() {
			return
		} else {
			body["recurrence_until"] = n
		}
	}
	if plan.IsPublic != state.IsPublic {
		body["is_public"] = plan.IsPublic.ValueBool()
	}
	if plan.NotifySubscribers != state.NotifySubscribers {
		body["notify_subscribers"] = plan.NotifySubscribers.ValueBool()
	}

	if len(body) == 0 {
		resp.Diagnostics.Append(resp.State.Set(ctx, state)...)
		return
	}
	updated, err := r.client.UpdateMaintenanceWindow(ctx, state.ID.ValueInt64(), body)
	if err != nil {
		addClientError(&resp.Diagnostics, "update maintenance window", err)
		return
	}
	resp.Diagnostics.Append(resp.State.Set(ctx, maintenanceWindowFromWire(updated))...)
}

func (r *maintenanceWindowResource) Delete(ctx context.Context, req resource.DeleteRequest, resp *resource.DeleteResponse) {
	var state maintenanceWindowModel
	resp.Diagnostics.Append(req.State.Get(ctx, &state)...)
	if resp.Diagnostics.HasError() {
		return
	}
	if err := r.client.DeleteMaintenanceWindow(ctx, state.ID.ValueInt64()); err != nil {
		addClientError(&resp.Diagnostics, "delete maintenance window", err)
		return
	}
	resp.State.RemoveResource(ctx)
}
