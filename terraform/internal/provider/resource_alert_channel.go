package provider

import (
	"context"
	"errors"

	"github.com/hashicorp/terraform-plugin-framework/path"
	"github.com/hashicorp/terraform-plugin-framework/resource"
	"github.com/hashicorp/terraform-plugin-framework/resource/schema"
	"github.com/hashicorp/terraform-plugin-framework/resource/schema/booldefault"
	"github.com/hashicorp/terraform-plugin-framework/resource/schema/planmodifier"
	"github.com/hashicorp/terraform-plugin-framework/resource/schema/stringplanmodifier"
	"github.com/hashicorp/terraform-plugin-framework/types"

	"github.com/mustafasahin0/pulsegrid/terraform-provider-pulsegrid/internal/client"
)

type alertChannelResource struct {
	client *client.Client
}

func NewAlertChannelResource() resource.Resource {
	return &alertChannelResource{}
}

func (r *alertChannelResource) Metadata(_ context.Context, req resource.MetadataRequest, resp *resource.MetadataResponse) {
	resp.TypeName = req.ProviderTypeName + "_alert_channel"
}

func (r *alertChannelResource) Configure(_ context.Context, req resource.ConfigureRequest, resp *resource.ConfigureResponse) {
	if req.ProviderData == nil {
		return
	}
	c := providerData(req.ProviderData, &resp.Diagnostics)
	if resp.Diagnostics.HasError() {
		return
	}
	r.client = c
}

type alertChannelModel struct {
	ID          types.Int64  `tfsdk:"id"`
	Type        types.String `tfsdk:"type"`
	Config      types.String `tfsdk:"config"`
	ActiveHours types.String `tfsdk:"active_hours"`
	IsActive    types.Bool   `tfsdk:"is_active"`
	CreatedAt   types.String `tfsdk:"created_at"`
}

func (r *alertChannelResource) Schema(_ context.Context, _ resource.SchemaRequest, resp *resource.SchemaResponse) {
	resp.Schema = schema.Schema{
		Description: "An alert notification channel. The channel `type` is immutable; changing it forces replacement. `config` holds the channel's settings as a JSON object string (e.g. `{\"webhook_url\": \"https://...\"}`); it is write-only because it may carry credentials (bot tokens, routing keys, API keys) that the API masks on reads, and is never stored in state.",
		Attributes: map[string]schema.Attribute{
			"id": schema.Int64Attribute{
				Description: "Server-assigned alert channel id.",
				Computed:    true,
			},
			"type": schema.StringAttribute{
				Description: "Channel type, e.g. webhook, slack, pagerduty, opsgenie, sms. Immutable.",
				Required:    true,
				PlanModifiers: []planmodifier.String{
					stringplanmodifier.RequiresReplace(),
				},
			},
			"config": schema.StringAttribute{
				Description: "Channel configuration as a JSON object string. Write-only and sensitive: never stored in state. On update the config replaces the server's config wholesale, except that stored secrets for native channels (pagerduty routing_key, opsgenie api_key, sms account_sid/auth_token) are preserved when omitted.",
				Required:    true,
				WriteOnly:   true,
				Sensitive:   true,
			},
			"active_hours": schema.StringAttribute{
				Description: "Receiving schedule as a JSON array string. Null/omitted means always active.",
				Optional:    true,
				Computed:    true,
			},
			"is_active": schema.BoolAttribute{
				Description: "Whether the channel is active.",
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

func (r *alertChannelResource) ImportState(ctx context.Context, req resource.ImportStateRequest, resp *resource.ImportStateResponse) {
	resource.ImportStatePassthroughID(ctx, path.Root("id"), req, resp)
}

// alertChannelFromWire maps a wire AlertChannel into the model. Config
// is WriteOnly and never read back; the prior value is carried through
// unchanged. Active hours are stored in the server's canonical form.
func alertChannelFromWire(ch *client.AlertChannel, prior *alertChannelModel) alertChannelModel {
	out := alertChannelModel{
		ID:          types.Int64Value(ch.ID),
		Type:        types.StringValue(ch.Type),
		ActiveHours: jsonValue(ch.ActiveHours),
		IsActive:    boolValue(ch.IsActive),
		CreatedAt:   types.StringValue(ch.CreatedAt),
	}
	if prior != nil {
		out.Config = prior.Config
	}
	return out
}

func (r *alertChannelResource) Create(ctx context.Context, req resource.CreateRequest, resp *resource.CreateResponse) {
	var plan, config alertChannelModel
	resp.Diagnostics.Append(req.Plan.Get(ctx, &plan)...)
	// WriteOnly attributes are nullified in the plan; their values are
	// only available from the raw configuration at apply time.
	resp.Diagnostics.Append(req.Config.Get(ctx, &config)...)
	if resp.Diagnostics.HasError() {
		return
	}
	cfg := decodeJSONObject(config.Config.ValueString(), &resp.Diagnostics, "config")
	if resp.Diagnostics.HasError() {
		return
	}
	body := map[string]any{
		"type":   plan.Type.ValueString(),
		"config": cfg,
	}
	if v, ok := decodeOptionalJSONArray(plan.ActiveHours, &resp.Diagnostics, "active_hours"); ok {
		body["active_hours"] = v
	}
	if resp.Diagnostics.HasError() {
		return
	}
	created, err := r.client.CreateAlertChannel(ctx, body)
	if err != nil {
		addClientError(&resp.Diagnostics, "create alert channel", err)
		return
	}
	state := alertChannelFromWire(created, &plan)
	resp.Diagnostics.Append(resp.State.Set(ctx, state)...)
}

func (r *alertChannelResource) Read(ctx context.Context, req resource.ReadRequest, resp *resource.ReadResponse) {
	var state alertChannelModel
	resp.Diagnostics.Append(req.State.Get(ctx, &state)...)
	if resp.Diagnostics.HasError() {
		return
	}
	channel, err := r.client.GetAlertChannel(ctx, state.ID.ValueInt64())
	if err != nil {
		if errors.Is(err, client.ErrNotFound) {
			resp.State.RemoveResource(ctx)
			return
		}
		addClientError(&resp.Diagnostics, "read alert channel", err)
		return
	}
	updated := alertChannelFromWire(channel, &state)
	resp.Diagnostics.Append(resp.State.Set(ctx, updated)...)
}

func (r *alertChannelResource) Update(ctx context.Context, req resource.UpdateRequest, resp *resource.UpdateResponse) {
	var plan, state, config alertChannelModel
	resp.Diagnostics.Append(req.Plan.Get(ctx, &plan)...)
	resp.Diagnostics.Append(req.State.Get(ctx, &state)...)
	resp.Diagnostics.Append(req.Config.Get(ctx, &config)...)
	if resp.Diagnostics.HasError() {
		return
	}
	body := map[string]any{}
	if plan.IsActive != state.IsActive {
		body["is_active"] = plan.IsActive.ValueBool()
	}
	// WriteOnly config is re-sent whenever set (read from the raw
	// configuration, since the plan nullifies it): the server replaces
	// config wholesale but preserves stored native secrets omitted
	// from the new config.
	if !config.Config.IsNull() && !config.Config.IsUnknown() {
		cfg := decodeJSONObject(config.Config.ValueString(), &resp.Diagnostics, "config")
		if resp.Diagnostics.HasError() {
			return
		}
		body["config"] = cfg
	}
	if !jsonStringsEqual(plan.ActiveHours, state.ActiveHours) {
		if plan.ActiveHours.IsNull() {
			body["active_hours"] = nil
		} else if v, ok := decodeOptionalJSONArray(plan.ActiveHours, &resp.Diagnostics, "active_hours"); ok {
			body["active_hours"] = v
		}
	}
	if resp.Diagnostics.HasError() {
		return
	}
	if len(body) == 0 {
		resp.Diagnostics.Append(resp.State.Set(ctx, state)...)
		return
	}
	updated, err := r.client.UpdateAlertChannel(ctx, state.ID.ValueInt64(), body)
	if err != nil {
		addClientError(&resp.Diagnostics, "update alert channel", err)
		return
	}
	newState := alertChannelFromWire(updated, &plan)
	resp.Diagnostics.Append(resp.State.Set(ctx, newState)...)
}

func (r *alertChannelResource) Delete(ctx context.Context, req resource.DeleteRequest, resp *resource.DeleteResponse) {
	var state alertChannelModel
	resp.Diagnostics.Append(req.State.Get(ctx, &state)...)
	if resp.Diagnostics.HasError() {
		return
	}
	if err := r.client.DeleteAlertChannel(ctx, state.ID.ValueInt64()); err != nil {
		addClientError(&resp.Diagnostics, "delete alert channel", err)
		return
	}
	resp.State.RemoveResource(ctx)
}
