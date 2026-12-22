package provider

import (
	"context"
	"errors"

	"github.com/hashicorp/terraform-plugin-framework/path"
	"github.com/hashicorp/terraform-plugin-framework/resource"
	"github.com/hashicorp/terraform-plugin-framework/resource/schema"
	"github.com/hashicorp/terraform-plugin-framework/resource/schema/booldefault"
	"github.com/hashicorp/terraform-plugin-framework/resource/schema/int64default"
	"github.com/hashicorp/terraform-plugin-framework/types"

	"github.com/mustafasahin0/pulsegrid/terraform-provider-pulsegrid/internal/client"
)

type heartbeatResource struct {
	client *client.Client
}

func NewHeartbeatResource() resource.Resource {
	return &heartbeatResource{}
}

func (r *heartbeatResource) Metadata(_ context.Context, req resource.MetadataRequest, resp *resource.MetadataResponse) {
	resp.TypeName = req.ProviderTypeName + "_heartbeat"
}

func (r *heartbeatResource) Configure(_ context.Context, req resource.ConfigureRequest, resp *resource.ConfigureResponse) {
	if req.ProviderData == nil {
		return
	}
	c := providerData(req.ProviderData, &resp.Diagnostics)
	if resp.Diagnostics.HasError() {
		return
	}
	r.client = c
}

type heartbeatModel struct {
	ID                      types.Int64  `tfsdk:"id"`
	Name                    types.String `tfsdk:"name"`
	Token                   types.String `tfsdk:"token"`
	ExpectedIntervalSeconds types.Int64  `tfsdk:"expected_interval_seconds"`
	GraceSeconds            types.Int64  `tfsdk:"grace_seconds"`
	Status                  types.String `tfsdk:"status"`
	LastPingAt              types.String `tfsdk:"last_ping_at"`
	LastPingIP              types.String `tfsdk:"last_ping_ip"`
	LastPayload             types.String `tfsdk:"last_payload"`
	IsActive                types.Bool   `tfsdk:"is_active"`
	CreatedAt               types.String `tfsdk:"created_at"`
}

func (r *heartbeatResource) Schema(_ context.Context, _ resource.SchemaRequest, resp *resource.SchemaResponse) {
	resp.Schema = schema.Schema{
		Description: "A PulseGrid heartbeat (dead-man's-switch) check. The ping token is captured at creation and preserved in state, because API-key reads mask it.",
		Attributes: map[string]schema.Attribute{
			"id": schema.Int64Attribute{
				Description: "Server-assigned heartbeat id.",
				Computed:    true,
			},
			"name": schema.StringAttribute{
				Description: "Heartbeat name.",
				Required:    true,
			},
			"token": schema.StringAttribute{
				Description: "Ping token used in the ping URL. Sensitive; revealed only on creation, then masked on API-key reads, so the create-time value is preserved.",
				Computed:    true,
				Sensitive:   true,
			},
			"expected_interval_seconds": schema.Int64Attribute{
				Description: "Expected ping interval in seconds (30-31536000).",
				Optional:    true,
				Computed:    true,
				Default:     int64default.StaticInt64(3600),
			},
			"grace_seconds": schema.Int64Attribute{
				Description: "Grace period in seconds after the interval before the heartbeat is down (0-86400).",
				Optional:    true,
				Computed:    true,
				Default:     int64default.StaticInt64(60),
			},
			"status": schema.StringAttribute{
				Description: "Current status: pending, up, or down (computed).",
				Computed:    true,
			},
			"last_ping_at": schema.StringAttribute{
				Description: "Timestamp of the last ping (computed).",
				Computed:    true,
			},
			"last_ping_ip": schema.StringAttribute{
				Description: "IP address of the last ping (computed).",
				Computed:    true,
			},
			"last_payload": schema.StringAttribute{
				Description: "Payload of the last ping (computed).",
				Computed:    true,
			},
			"is_active": schema.BoolAttribute{
				Description: "Whether the heartbeat is active.",
				Optional:    true,
				Computed:    true,
				Default:     booldefault.StaticBool(true),
			},
			"created_at": schema.StringAttribute{
				Description: "Creation timestamp (computed).",
				Computed:    true,
			},
		},
	}
}

func (r *heartbeatResource) ImportState(ctx context.Context, req resource.ImportStateRequest, resp *resource.ImportStateResponse) {
	resource.ImportStatePassthroughID(ctx, path.Root("id"), req, resp)
}

// heartbeatFromWire maps a wire Heartbeat into the model, preserving
// the prior token when the server returns the mask (all API-key reads
// after the create capture moment).
func heartbeatFromWire(h *client.Heartbeat, prior *heartbeatModel) heartbeatModel {
	var token types.String
	if prior != nil {
		token = preserveMasked(prior.Token, h.Token)
	} else {
		token = types.StringValue(h.Token)
	}
	return heartbeatModel{
		ID:                      types.Int64Value(h.ID),
		Name:                    types.StringValue(h.Name),
		Token:                   token,
		ExpectedIntervalSeconds: types.Int64Value(h.ExpectedIntervalSeconds),
		GraceSeconds:            types.Int64Value(h.GraceSeconds),
		Status:                  types.StringValue(h.Status),
		LastPingAt:              strValuePtr(h.LastPingAt),
		LastPingIP:              strValue(h.LastPingIP),
		LastPayload:             strValue(h.LastPayload),
		IsActive:                boolValue(h.IsActive),
		CreatedAt:               types.StringValue(h.CreatedAt),
	}
}

func (r *heartbeatResource) Create(ctx context.Context, req resource.CreateRequest, resp *resource.CreateResponse) {
	var plan heartbeatModel
	resp.Diagnostics.Append(req.Plan.Get(ctx, &plan)...)
	if resp.Diagnostics.HasError() {
		return
	}
	body := map[string]any{
		"name":                      plan.Name.ValueString(),
		"expected_interval_seconds": plan.ExpectedIntervalSeconds.ValueInt64(),
		"grace_seconds":             plan.GraceSeconds.ValueInt64(),
	}
	created, err := r.client.CreateHeartbeat(ctx, body)
	if err != nil {
		addClientError(&resp.Diagnostics, "create heartbeat", err)
		return
	}
	resp.Diagnostics.Append(resp.State.Set(ctx, heartbeatFromWire(created, nil))...)
}

func (r *heartbeatResource) Read(ctx context.Context, req resource.ReadRequest, resp *resource.ReadResponse) {
	var state heartbeatModel
	resp.Diagnostics.Append(req.State.Get(ctx, &state)...)
	if resp.Diagnostics.HasError() {
		return
	}
	heartbeat, err := r.client.GetHeartbeat(ctx, state.ID.ValueInt64())
	if err != nil {
		if errors.Is(err, client.ErrNotFound) {
			resp.State.RemoveResource(ctx)
			return
		}
		addClientError(&resp.Diagnostics, "read heartbeat", err)
		return
	}
	resp.Diagnostics.Append(resp.State.Set(ctx, heartbeatFromWire(heartbeat, &state))...)
}

func (r *heartbeatResource) Update(ctx context.Context, req resource.UpdateRequest, resp *resource.UpdateResponse) {
	var plan, state heartbeatModel
	resp.Diagnostics.Append(req.Plan.Get(ctx, &plan)...)
	resp.Diagnostics.Append(req.State.Get(ctx, &state)...)
	if resp.Diagnostics.HasError() {
		return
	}
	body := map[string]any{}
	if plan.Name != state.Name {
		body["name"] = plan.Name.ValueString()
	}
	if plan.ExpectedIntervalSeconds != state.ExpectedIntervalSeconds {
		body["expected_interval_seconds"] = plan.ExpectedIntervalSeconds.ValueInt64()
	}
	if plan.GraceSeconds != state.GraceSeconds {
		body["grace_seconds"] = plan.GraceSeconds.ValueInt64()
	}
	if plan.IsActive != state.IsActive {
		body["is_active"] = plan.IsActive.ValueBool()
	}
	if len(body) == 0 {
		resp.Diagnostics.Append(resp.State.Set(ctx, state)...)
		return
	}
	updated, err := r.client.UpdateHeartbeat(ctx, state.ID.ValueInt64(), body)
	if err != nil {
		addClientError(&resp.Diagnostics, "update heartbeat", err)
		return
	}
	// Preserve the prior token: the plan's computed token is unknown.
	resp.Diagnostics.Append(resp.State.Set(ctx, heartbeatFromWire(updated, &state))...)
}

func (r *heartbeatResource) Delete(ctx context.Context, req resource.DeleteRequest, resp *resource.DeleteResponse) {
	var state heartbeatModel
	resp.Diagnostics.Append(req.State.Get(ctx, &state)...)
	if resp.Diagnostics.HasError() {
		return
	}
	if err := r.client.DeleteHeartbeat(ctx, state.ID.ValueInt64()); err != nil {
		addClientError(&resp.Diagnostics, "delete heartbeat", err)
		return
	}
	resp.State.RemoveResource(ctx)
}
