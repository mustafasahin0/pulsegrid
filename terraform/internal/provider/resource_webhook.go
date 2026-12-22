package provider

import (
	"context"
	"errors"

	"github.com/hashicorp/terraform-plugin-framework/resource"
	"github.com/hashicorp/terraform-plugin-framework/resource/schema"
	"github.com/hashicorp/terraform-plugin-framework/resource/schema/booldefault"
	"github.com/hashicorp/terraform-plugin-framework/resource/schema/int64default"
	"github.com/hashicorp/terraform-plugin-framework/resource/schema/planmodifier"
	"github.com/hashicorp/terraform-plugin-framework/resource/schema/stringplanmodifier"
	"github.com/hashicorp/terraform-plugin-framework/types"

	"github.com/mustafasahin0/pulsegrid/terraform-provider-pulsegrid/internal/client"
)

type webhookResource struct {
	client *client.Client
}

func NewWebhookResource() resource.Resource {
	return &webhookResource{}
}

func (r *webhookResource) Metadata(_ context.Context, req resource.MetadataRequest, resp *resource.MetadataResponse) {
	resp.TypeName = req.ProviderTypeName + "_webhook"
}

func (r *webhookResource) Configure(_ context.Context, req resource.ConfigureRequest, resp *resource.ConfigureResponse) {
	if req.ProviderData == nil {
		return
	}
	c := providerData(req.ProviderData, &resp.Diagnostics)
	if resp.Diagnostics.HasError() {
		return
	}
	r.client = c
}

type webhookModel struct {
	ID          types.Int64  `tfsdk:"id"`
	URL         types.String `tfsdk:"url"`
	Name        types.String `tfsdk:"name"`
	Secret      types.String `tfsdk:"secret"`
	SecretHint  types.String `tfsdk:"secret_hint"`
	Events      types.List   `tfsdk:"events"`
	IsActive    types.Bool   `tfsdk:"is_active"`
	MaxAttempts types.Int64  `tfsdk:"max_attempts"`
	CreatedAt   types.String `tfsdk:"created_at"`
}

func (r *webhookResource) Schema(_ context.Context, _ resource.SchemaRequest, resp *resource.SchemaResponse) {
	resp.Schema = schema.Schema{
		Description: "An outgoing webhook endpoint. The signing secret is create-only (write-only, changing it forces replacement); the provider never calls the human-only secret reveal endpoint. API-key reads mask the URL, so the configured URL is preserved in state.",
		Attributes: map[string]schema.Attribute{
			"id": schema.Int64Attribute{
				Description: "Server-assigned webhook id.",
				Computed:    true,
			},
			"url": schema.StringAttribute{
				Description: "Destination URL.",
				Required:    true,
				Sensitive:   true,
			},
			"name": schema.StringAttribute{
				Description: "Optional webhook name.",
				Optional:    true,
			},
			"secret": schema.StringAttribute{
				Description: "Signing secret (create-only, max 128 chars). Write-only and sensitive: never stored in state and never returned by the API after creation. Changing it forces replacement.",
				Optional:    true,
				WriteOnly:   true,
				Sensitive:   true,
				PlanModifiers: []planmodifier.String{
					stringplanmodifier.RequiresReplace(),
				},
			},
			"secret_hint": schema.StringAttribute{
				Description: "Masked hint identifying the secret (computed).",
				Computed:    true,
			},
			"events": schema.ListAttribute{
				Description: "Event types to deliver. Null subscribes to every event; an empty list unsubscribes from all events.",
				ElementType: types.StringType,
				Optional:    true,
			},
			"is_active": schema.BoolAttribute{
				Description: "Whether the webhook is active.",
				Optional:    true,
				Computed:    true,
				Default:     booldefault.StaticBool(true),
			},
			"max_attempts": schema.Int64Attribute{
				Description: "Total delivery attempts per logical delivery (1-10).",
				Optional:    true,
				Computed:    true,
				Default:     int64default.StaticInt64(5),
			},
			"created_at": schema.StringAttribute{
				Description: "Creation timestamp (computed).",
				Computed:    true,
			},
		},
	}
}

func (r *webhookResource) ImportState(ctx context.Context, req resource.ImportStateRequest, resp *resource.ImportStateResponse) {
	importStateIntID(ctx, req, resp)
}

// webhookFromWire maps a wire Webhook into the model. The URL is
// masked for API-key reads; the prior value is preserved in that case.
// The WriteOnly secret is carried from prior (never read back).
func webhookFromWire(w *client.Webhook, prior *webhookModel) webhookModel {
	out := webhookModel{
		ID: types.Int64Value(w.ID),
		// preserveMasked only kicks in when a prior URL exists (managed
		// state); on a bare import there is no prior value and the
		// masked server value is stored as-is, since the real URL is
		// unrecoverable from API-key reads.
		URL: func() types.String {
			if prior != nil && !prior.URL.IsNull() {
				return preserveMasked(prior.URL, w.URL)
			}
			return types.StringValue(w.URL)
		}(),
		Name:        strValue(w.Name),
		SecretHint:  types.StringValue(w.SecretHint),
		Events:      stringListValue(w.Events),
		IsActive:    boolValue(w.IsActive),
		MaxAttempts: types.Int64Value(w.MaxAttempts),
		CreatedAt:   types.StringValue(w.CreatedAt),
	}
	if prior != nil {
		out.Secret = prior.Secret
	}
	return out
}

func (r *webhookResource) Create(ctx context.Context, req resource.CreateRequest, resp *resource.CreateResponse) {
	var plan, config webhookModel
	resp.Diagnostics.Append(req.Plan.Get(ctx, &plan)...)
	// WriteOnly attributes are nullified in the plan; their values are
	// only available from the raw configuration at apply time.
	resp.Diagnostics.Append(req.Config.Get(ctx, &config)...)
	if resp.Diagnostics.HasError() {
		return
	}
	body := map[string]any{
		"url":          plan.URL.ValueString(),
		"is_active":    plan.IsActive.ValueBool(),
		"max_attempts": plan.MaxAttempts.ValueInt64(),
	}
	if v := strPtr(plan.Name); v != nil {
		body["name"] = *v
	}
	if !config.Secret.IsNull() && !config.Secret.IsUnknown() {
		body["secret"] = config.Secret.ValueString()
	}
	if !plan.Events.IsNull() {
		body["events"] = stringListSlice(plan.Events)
	}

	created, err := r.client.CreateWebhook(ctx, body)
	if err != nil {
		addClientError(&resp.Diagnostics, "create webhook", err)
		return
	}
	resp.Diagnostics.Append(resp.State.Set(ctx, webhookFromWire(created, &plan))...)
}

func (r *webhookResource) Read(ctx context.Context, req resource.ReadRequest, resp *resource.ReadResponse) {
	var state webhookModel
	resp.Diagnostics.Append(req.State.Get(ctx, &state)...)
	if resp.Diagnostics.HasError() {
		return
	}
	webhook, err := r.client.GetWebhook(ctx, state.ID.ValueInt64())
	if err != nil {
		if errors.Is(err, client.ErrNotFound) {
			resp.State.RemoveResource(ctx)
			return
		}
		addClientError(&resp.Diagnostics, "read webhook", err)
		return
	}
	resp.Diagnostics.Append(resp.State.Set(ctx, webhookFromWire(webhook, &state))...)
}

func (r *webhookResource) Update(ctx context.Context, req resource.UpdateRequest, resp *resource.UpdateResponse) {
	var plan, state webhookModel
	resp.Diagnostics.Append(req.Plan.Get(ctx, &plan)...)
	resp.Diagnostics.Append(req.State.Get(ctx, &state)...)
	if resp.Diagnostics.HasError() {
		return
	}
	body := map[string]any{}
	if plan.URL != state.URL {
		// Only send a real URL; never echo the mask back.
		if plan.URL.ValueString() != client.MaskedValue {
			body["url"] = plan.URL.ValueString()
		}
	}
	if plan.Name != state.Name {
		body["name"] = strPtr(plan.Name)
	}
	if listChanged(plan.Events, state.Events) {
		if plan.Events.IsNull() {
			body["events"] = nil
		} else {
			body["events"] = stringListSlice(plan.Events)
		}
	}
	if plan.IsActive != state.IsActive {
		body["is_active"] = plan.IsActive.ValueBool()
	}
	if plan.MaxAttempts != state.MaxAttempts {
		body["max_attempts"] = plan.MaxAttempts.ValueInt64()
	}
	if len(body) == 0 {
		resp.Diagnostics.Append(resp.State.Set(ctx, state)...)
		return
	}
	updated, err := r.client.UpdateWebhook(ctx, state.ID.ValueInt64(), body)
	if err != nil {
		addClientError(&resp.Diagnostics, "update webhook", err)
		return
	}
	// Preserve the plan's URL (the real configured value, which the
	// API-key read masks); passing &state here would re-store the
	// mask when state came from an import, causing a perpetual diff.
	// Only URL and the WriteOnly secret are taken from the prior, so
	// the plan's unknown computed values are not carried into state.
	resp.Diagnostics.Append(resp.State.Set(ctx, webhookFromWire(updated, &plan))...)
}

func (r *webhookResource) Delete(ctx context.Context, req resource.DeleteRequest, resp *resource.DeleteResponse) {
	var state webhookModel
	resp.Diagnostics.Append(req.State.Get(ctx, &state)...)
	if resp.Diagnostics.HasError() {
		return
	}
	if err := r.client.DeleteWebhook(ctx, state.ID.ValueInt64()); err != nil {
		addClientError(&resp.Diagnostics, "delete webhook", err)
		return
	}
	resp.State.RemoveResource(ctx)
}
