package provider

import (
	"context"
	"errors"
	"reflect"

	"github.com/hashicorp/terraform-plugin-framework/attr"
	"github.com/hashicorp/terraform-plugin-framework/path"
	"github.com/hashicorp/terraform-plugin-framework/resource"
	"github.com/hashicorp/terraform-plugin-framework/resource/schema"
	"github.com/hashicorp/terraform-plugin-framework/resource/schema/int64default"
	"github.com/hashicorp/terraform-plugin-framework/resource/schema/stringdefault"
	"github.com/hashicorp/terraform-plugin-framework/schema/validator"
	"github.com/hashicorp/terraform-plugin-framework/types"

	"github.com/mustafasahin0/pulsegrid/terraform-provider-pulsegrid/internal/client"
)

type onCallScheduleResource struct {
	client *client.Client
}

func NewOnCallScheduleResource() resource.Resource {
	return &onCallScheduleResource{}
}

func (r *onCallScheduleResource) Metadata(_ context.Context, req resource.MetadataRequest, resp *resource.MetadataResponse) {
	resp.TypeName = req.ProviderTypeName + "_oncall_schedule"
}

func (r *onCallScheduleResource) Configure(_ context.Context, req resource.ConfigureRequest, resp *resource.ConfigureResponse) {
	if req.ProviderData == nil {
		return
	}
	c := providerData(req.ProviderData, &resp.Diagnostics)
	if resp.Diagnostics.HasError() {
		return
	}
	r.client = c
}

type onCallParticipantModel struct {
	Name  types.String `tfsdk:"name"`
	Email types.String `tfsdk:"email"`
}

type onCallScheduleModel struct {
	ID               types.Int64  `tfsdk:"id"`
	Name             types.String `tfsdk:"name"`
	Timezone         types.String `tfsdk:"timezone"`
	RotationType     types.String `tfsdk:"rotation_type"`
	HandoffHourUTC   types.Int64  `tfsdk:"handoff_hour_utc"`
	Participants     types.List   `tfsdk:"participants"`
	HasCalendarToken types.Bool   `tfsdk:"has_calendar_token"`
	CreatedAt        types.String `tfsdk:"created_at"`
}

func (r *onCallScheduleResource) Schema(_ context.Context, _ resource.SchemaRequest, resp *resource.SchemaResponse) {
	resp.Schema = schema.Schema{
		Description: "An on-call rotation schedule. The participants roster is replaced wholesale on update.",
		Attributes: map[string]schema.Attribute{
			"id": schema.Int64Attribute{
				Description: "Server-assigned schedule id.",
				Computed:    true,
			},
			"name": schema.StringAttribute{
				Description: "Schedule name.",
				Required:    true,
			},
			"timezone": schema.StringAttribute{
				Description: "Display timezone (rotation math is anchored in UTC).",
				Optional:    true,
				Computed:    true,
				Default:     stringdefault.StaticString("UTC"),
			},
			"rotation_type": schema.StringAttribute{
				Description: "Rotation cadence.",
				Optional:    true,
				Computed:    true,
				Default:     stringdefault.StaticString("weekly"),
				Validators: []validator.String{
					oneOf("daily", "weekly"),
				},
			},
			"handoff_hour_utc": schema.Int64Attribute{
				Description: "Hour of day (0-23, UTC) at which the rotation hands off.",
				Optional:    true,
				Computed:    true,
				Default:     int64default.StaticInt64(9),
			},
			"participants": schema.ListNestedAttribute{
				Description: "Rotation participants (1-20). Replaced wholesale on update.",
				Required:    true,
				NestedObject: schema.NestedAttributeObject{
					Attributes: map[string]schema.Attribute{
						"name": schema.StringAttribute{
							Description: "Participant name.",
							Required:    true,
						},
						"email": schema.StringAttribute{
							Description: "Participant email.",
							Required:    true,
						},
					},
				},
			},
			"has_calendar_token": schema.BoolAttribute{
				Description: "Whether a public calendar feed token exists (computed).",
				Computed:    true,
			},
			"created_at": schema.StringAttribute{
				Description: "Creation timestamp (computed).",
				Computed:    true,
			},
		},
	}
}

func (r *onCallScheduleResource) ImportState(ctx context.Context, req resource.ImportStateRequest, resp *resource.ImportStateResponse) {
	resource.ImportStatePassthroughID(ctx, path.Root("id"), req, resp)
}

// participantsFromWire converts wire participants into a Terraform list.
func participantsFromWire(items []client.OnCallParticipant) types.List {
	if items == nil {
		return types.ListNull(types.ObjectType{AttrTypes: participantAttrTypes()})
	}
	elems := make([]types.Object, 0, len(items))
	for _, p := range items {
		obj, _ := types.ObjectValue(participantAttrTypes(), map[string]attr.Value{
			"name":  types.StringValue(p.Name),
			"email": types.StringValue(p.Email),
		})
		elems = append(elems, obj)
	}
	list, diags := types.ListValue(types.ObjectType{AttrTypes: participantAttrTypes()}, toAttrValues(elems))
	if diags.HasError() {
		return types.ListNull(types.ObjectType{AttrTypes: participantAttrTypes()})
	}
	return list
}

func participantAttrTypes() map[string]attr.Type {
	return map[string]attr.Type{
		"name":  types.StringType,
		"email": types.StringType,
	}
}

func toAttrValues(objs []types.Object) []attr.Value {
	out := make([]attr.Value, 0, len(objs))
	for _, o := range objs {
		out = append(out, o)
	}
	return out
}

// participantsToWire converts a Terraform participants list into wire
// participants.
func participantsToWire(v types.List) []client.OnCallParticipant {
	var models []onCallParticipantModel
	if d := v.ElementsAs(context.Background(), &models, false); d.HasError() {
		return nil
	}
	out := make([]client.OnCallParticipant, 0, len(models))
	for _, m := range models {
		out = append(out, client.OnCallParticipant{Name: m.Name.ValueString(), Email: m.Email.ValueString()})
	}
	return out
}

func participantsEqual(a, b types.List) bool {
	if a.IsNull() != b.IsNull() || a.IsUnknown() != b.IsUnknown() {
		return a.IsNull() == b.IsNull() && a.IsUnknown() == b.IsUnknown()
	}
	if a.IsNull() || a.IsUnknown() {
		return true
	}
	aw := participantsToWire(a)
	bw := participantsToWire(b)
	return reflect.DeepEqual(aw, bw)
}

func onCallScheduleFromWire(s *client.OnCallSchedule) onCallScheduleModel {
	return onCallScheduleModel{
		ID:               types.Int64Value(s.ID),
		Name:             types.StringValue(s.Name),
		Timezone:         types.StringValue(s.Timezone),
		RotationType:     types.StringValue(s.RotationType),
		HandoffHourUTC:   types.Int64Value(s.HandoffHourUTC),
		Participants:     participantsFromWire(s.Participants),
		HasCalendarToken: boolValue(s.HasCalendarToken),
		CreatedAt:        types.StringValue(s.CreatedAt),
	}
}

func (r *onCallScheduleResource) Create(ctx context.Context, req resource.CreateRequest, resp *resource.CreateResponse) {
	var plan onCallScheduleModel
	resp.Diagnostics.Append(req.Plan.Get(ctx, &plan)...)
	if resp.Diagnostics.HasError() {
		return
	}
	participants := participantsToWire(plan.Participants)
	if participants == nil {
		resp.Diagnostics.AddError("Invalid participants", "participants must be a list of {name, email} objects.")
		return
	}
	body := map[string]any{
		"name":             plan.Name.ValueString(),
		"timezone":         plan.Timezone.ValueString(),
		"rotation_type":    plan.RotationType.ValueString(),
		"handoff_hour_utc": plan.HandoffHourUTC.ValueInt64(),
		"participants":     participants,
	}
	created, err := r.client.CreateOnCallSchedule(ctx, body)
	if err != nil {
		addClientError(&resp.Diagnostics, "create on-call schedule", err)
		return
	}
	resp.Diagnostics.Append(resp.State.Set(ctx, onCallScheduleFromWire(created))...)
}

func (r *onCallScheduleResource) Read(ctx context.Context, req resource.ReadRequest, resp *resource.ReadResponse) {
	var state onCallScheduleModel
	resp.Diagnostics.Append(req.State.Get(ctx, &state)...)
	if resp.Diagnostics.HasError() {
		return
	}
	schedule, err := r.client.GetOnCallSchedule(ctx, state.ID.ValueInt64())
	if err != nil {
		if errors.Is(err, client.ErrNotFound) {
			resp.State.RemoveResource(ctx)
			return
		}
		addClientError(&resp.Diagnostics, "read on-call schedule", err)
		return
	}
	resp.Diagnostics.Append(resp.State.Set(ctx, onCallScheduleFromWire(schedule))...)
}

func (r *onCallScheduleResource) Update(ctx context.Context, req resource.UpdateRequest, resp *resource.UpdateResponse) {
	var plan, state onCallScheduleModel
	resp.Diagnostics.Append(req.Plan.Get(ctx, &plan)...)
	resp.Diagnostics.Append(req.State.Get(ctx, &state)...)
	if resp.Diagnostics.HasError() {
		return
	}
	body := map[string]any{}
	if plan.Name != state.Name {
		body["name"] = plan.Name.ValueString()
	}
	if plan.Timezone != state.Timezone {
		body["timezone"] = plan.Timezone.ValueString()
	}
	if plan.RotationType != state.RotationType {
		body["rotation_type"] = plan.RotationType.ValueString()
	}
	if plan.HandoffHourUTC != state.HandoffHourUTC {
		body["handoff_hour_utc"] = plan.HandoffHourUTC.ValueInt64()
	}
	if !participantsEqual(plan.Participants, state.Participants) {
		participants := participantsToWire(plan.Participants)
		if participants == nil {
			resp.Diagnostics.AddError("Invalid participants", "participants must be a list of {name, email} objects.")
			return
		}
		body["participants"] = participants
	}
	if len(body) == 0 {
		resp.Diagnostics.Append(resp.State.Set(ctx, state)...)
		return
	}
	updated, err := r.client.UpdateOnCallSchedule(ctx, state.ID.ValueInt64(), body)
	if err != nil {
		addClientError(&resp.Diagnostics, "update on-call schedule", err)
		return
	}
	resp.Diagnostics.Append(resp.State.Set(ctx, onCallScheduleFromWire(updated))...)
}

func (r *onCallScheduleResource) Delete(ctx context.Context, req resource.DeleteRequest, resp *resource.DeleteResponse) {
	var state onCallScheduleModel
	resp.Diagnostics.Append(req.State.Get(ctx, &state)...)
	if resp.Diagnostics.HasError() {
		return
	}
	if err := r.client.DeleteOnCallSchedule(ctx, state.ID.ValueInt64()); err != nil {
		addClientError(&resp.Diagnostics, "delete on-call schedule", err)
		return
	}
	resp.State.RemoveResource(ctx)
}
