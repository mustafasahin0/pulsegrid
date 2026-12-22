// Package client is a thin net/http client for the PulseGrid /api/v1
// surface the provider manages.
//
// The client authenticates with an org-bound API key sent as the
// X-API-Key header on every request. It never sends X-Org-Slug: API
// keys are bound to their organization server-side, and the header is
// ignored for key principals. The key is held in memory only and never
// logged.
package client

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net/http"
	"strconv"
	"strings"
	"time"
)

// MaskedValue is the sentinel the API substitutes for secret-bearing
// fields (webhook URLs, heartbeat ping tokens, request headers) when
// the caller is not a human writer — including write-scoped API keys.
// The provider must never store this value as if it were real, and
// must never send it back on a PATCH.
const MaskedValue = "********"

// ErrNotFound is returned when a resource lookup hits a 404, or when a
// list-and-filter lookup finds no row with the requested id. Resource
// Read functions translate it into state removal.
var ErrNotFound = errors.New("pulsegrid: resource not found")

// APIError is a non-2xx API response. Detail is the server's "detail"
// string when present; it never contains request bodies, so diagnostics
// built from it cannot leak secrets the provider sent.
type APIError struct {
	StatusCode int
	Detail     string
}

func (e *APIError) Error() string {
	if e.Detail != "" {
		return fmt.Sprintf("pulsegrid API error %d: %s", e.StatusCode, e.Detail)
	}
	return fmt.Sprintf("pulsegrid API error %d", e.StatusCode)
}

// IsAuth reports whether the error is a 401/403 auth failure.
func (e *APIError) IsAuth() bool { return e.StatusCode == 401 || e.StatusCode == 403 }

// IsValidation reports whether the error is a 422 validation failure.
func (e *APIError) IsValidation() bool { return e.StatusCode == 422 }

// Client talks to one PulseGrid instance.
type Client struct {
	baseURL    string
	apiKey     string
	httpClient *http.Client
}

// New returns a Client for baseURL (e.g. "http://localhost:8000") using
// apiKey for X-API-Key authentication.
func New(baseURL, apiKey string) *Client {
	return &Client{
		baseURL:    strings.TrimRight(baseURL, "/"),
		apiKey:     apiKey,
		httpClient: &http.Client{Timeout: 30 * time.Second},
	}
}

// BaseURL returns the configured base URL.
func (c *Client) BaseURL() string { return c.baseURL }

// doJSON performs one JSON request. body may be nil (no body) or a
// value to encode; pass an explicit map for PATCH bodies so nil values
// encode as JSON null (clearable fields). out, when non-nil, receives
// the decoded response body. A 404 yields ErrNotFound.
func (c *Client) doJSON(ctx context.Context, method, path string, body any, out any) error {
	var reader io.Reader
	if body != nil {
		encoded, err := json.Marshal(body)
		if err != nil {
			return fmt.Errorf("encode request: %w", err)
		}
		reader = bytes.NewReader(encoded)
	}
	req, err := http.NewRequestWithContext(ctx, method, c.baseURL+"/api/v1"+path, reader)
	if err != nil {
		return fmt.Errorf("build request: %w", err)
	}
	req.Header.Set("X-API-Key", c.apiKey)
	if body != nil {
		req.Header.Set("Content-Type", "application/json")
	}
	req.Header.Set("Accept", "application/json")

	resp, err := c.httpClient.Do(req)
	if err != nil {
		return fmt.Errorf("request %s %s: %w", method, path, err)
	}
	defer resp.Body.Close()

	if resp.StatusCode == http.StatusNotFound {
		_, _ = io.Copy(io.Discard, resp.Body)
		return ErrNotFound
	}
	if resp.StatusCode < 200 || resp.StatusCode >= 300 {
		return c.apiError(resp)
	}
	if out == nil || resp.StatusCode == http.StatusNoContent {
		_, _ = io.Copy(io.Discard, resp.Body)
		return nil
	}
	if err := json.NewDecoder(resp.Body).Decode(out); err != nil {
		return fmt.Errorf("decode response: %w", err)
	}
	return nil
}

func (c *Client) apiError(resp *http.Response) error {
	raw, _ := io.ReadAll(io.LimitReader(resp.Body, 16<<10))
	apiErr := &APIError{StatusCode: resp.StatusCode}
	// FastAPI returns "detail" as a string for HTTPException but as a
	// list of {loc, msg, type} objects for request validation (422).
	var body struct {
		Detail json.RawMessage `json:"detail"`
	}
	if err := json.Unmarshal(raw, &body); err != nil || len(body.Detail) == 0 {
		return apiErr
	}
	var asString string
	if err := json.Unmarshal(body.Detail, &asString); err == nil {
		apiErr.Detail = asString
		return apiErr
	}
	var asList []struct {
		Loc []any  `json:"loc"`
		Msg string `json:"msg"`
	}
	if err := json.Unmarshal(body.Detail, &asList); err == nil && len(asList) > 0 {
		parts := make([]string, 0, len(asList))
		for _, item := range asList {
			field := ""
			for _, step := range item.Loc {
				if s, ok := step.(string); ok {
					field = s
				}
			}
			if field != "" {
				parts = append(parts, field+": "+item.Msg)
			} else {
				parts = append(parts, item.Msg)
			}
		}
		apiErr.Detail = strings.Join(parts, "; ")
	}
	return apiErr
}

// idPath joins a collection path with an id, e.g. "/monitors/42".
func idPath(collection string, id int64) string {
	return collection + "/" + strconv.FormatInt(id, 10)
}

// findByID returns the first row with the given id, or ErrNotFound.
// Only monitors expose GET /{id}; the other collections are read by
// listing and filtering client-side.
func findByID[T any](items []T, idOf func(T) int64, id int64) (T, error) {
	for _, item := range items {
		if idOf(item) == id {
			return item, nil
		}
	}
	var zero T
	return zero, ErrNotFound
}

// --- Wire types -----------------------------------------------------------

// Monitor mirrors MonitorRead. Create/Update bodies are built as
// explicit maps by the resource so PATCH sends only changed fields.
type Monitor struct {
	ID                  int64    `json:"id"`
	Name                string   `json:"name"`
	URL                 string   `json:"url"`
	Method              string   `json:"method"`
	IntervalSeconds     int64    `json:"interval_seconds"`
	TimeoutMs           int64    `json:"timeout_ms"`
	ExpectedStatus      int64    `json:"expected_status"`
	Keyword             *string  `json:"keyword"`
	MonitorType         string   `json:"monitor_type"`
	DNSRecordType       string   `json:"dns_record_type"`
	DNSExpectedValue    *string  `json:"dns_expected_value"`
	RequestHeadersJSON  *string  `json:"request_headers_json"`
	RequestBody         *string  `json:"request_body"`
	JSONPathAssertion   *string  `json:"json_path_assertion"`
	DegradedThresholdMs *int64   `json:"degraded_threshold_ms"`
	EscalationPolicyID  *int64   `json:"escalation_policy_id"`
	Regions             []string `json:"regions"`
	FailureThreshold    int64    `json:"failure_threshold"`
	GroupID             *int64   `json:"group_id"`
	Tags                []string `json:"tags"`
	IsActive            bool     `json:"is_active"`
	LastStatus          *string  `json:"last_status,omitempty"`
	LastLatencyMs       *int64   `json:"last_latency_ms,omitempty"`
	LastCheckedAt       *string  `json:"last_checked_at,omitempty"`
	CreatedAt           string   `json:"created_at"`
	SSLExpiryDays       *int64   `json:"ssl_expiry_days,omitempty"`
	ProbeAgentName      *string  `json:"probe_agent_name,omitempty"`
}

// GetMonitor returns one monitor by id.
func (c *Client) GetMonitor(ctx context.Context, id int64) (*Monitor, error) {
	var m Monitor
	if err := c.doJSON(ctx, http.MethodGet, idPath("/monitors", id), nil, &m); err != nil {
		return nil, err
	}
	return &m, nil
}

// ListMonitors returns all monitors in the key's organization.
func (c *Client) ListMonitors(ctx context.Context) ([]Monitor, error) {
	var items []Monitor
	if err := c.doJSON(ctx, http.MethodGet, "/monitors", nil, &items); err != nil {
		return nil, err
	}
	return items, nil
}

// CreateMonitor creates a monitor from an explicit JSON body map.
func (c *Client) CreateMonitor(ctx context.Context, body map[string]any) (*Monitor, error) {
	var m Monitor
	if err := c.doJSON(ctx, http.MethodPost, "/monitors", body, &m); err != nil {
		return nil, err
	}
	return &m, nil
}

// UpdateMonitor PATCHes a monitor with an explicit JSON body map.
func (c *Client) UpdateMonitor(ctx context.Context, id int64, body map[string]any) (*Monitor, error) {
	var m Monitor
	if err := c.doJSON(ctx, http.MethodPatch, idPath("/monitors", id), body, &m); err != nil {
		return nil, err
	}
	return &m, nil
}

// DeleteMonitor deletes a monitor; an already-missing monitor is not
// an error (delete is idempotent from the provider's perspective).
func (c *Client) DeleteMonitor(ctx context.Context, id int64) error {
	if err := c.doJSON(ctx, http.MethodDelete, idPath("/monitors", id), nil, nil); err != nil {
		if errors.Is(err, ErrNotFound) {
			return nil
		}
		return err
	}
	return nil
}

// AlertChannel mirrors AlertChannelRead. Config is kept as raw JSON so
// the provider can pass the user's object through without losing
// non-string values; secret-bearing keys inside it are never read back
// by the provider (the schema marks config WriteOnly).
type AlertChannel struct {
	ID          int64           `json:"id"`
	Type        string          `json:"type"`
	Config      json.RawMessage `json:"config"`
	ActiveHours json.RawMessage `json:"active_hours"`
	IsActive    bool            `json:"is_active"`
	CreatedAt   string          `json:"created_at"`
}

// GetAlertChannel reads one channel via the collection list.
func (c *Client) GetAlertChannel(ctx context.Context, id int64) (*AlertChannel, error) {
	items, err := c.ListAlertChannels(ctx)
	if err != nil {
		return nil, err
	}
	found, err := findByID(items, func(ch AlertChannel) int64 { return ch.ID }, id)
	if err != nil {
		return nil, err
	}
	return &found, nil
}

// ListAlertChannels returns all alert channels in the key's org.
func (c *Client) ListAlertChannels(ctx context.Context) ([]AlertChannel, error) {
	var items []AlertChannel
	if err := c.doJSON(ctx, http.MethodGet, "/alert-channels", nil, &items); err != nil {
		return nil, err
	}
	return items, nil
}

// CreateAlertChannel creates a channel from an explicit JSON body map.
func (c *Client) CreateAlertChannel(ctx context.Context, body map[string]any) (*AlertChannel, error) {
	var ch AlertChannel
	if err := c.doJSON(ctx, http.MethodPost, "/alert-channels", body, &ch); err != nil {
		return nil, err
	}
	return &ch, nil
}

// UpdateAlertChannel PATCHes a channel with an explicit body map.
func (c *Client) UpdateAlertChannel(ctx context.Context, id int64, body map[string]any) (*AlertChannel, error) {
	var ch AlertChannel
	if err := c.doJSON(ctx, http.MethodPatch, idPath("/alert-channels", id), body, &ch); err != nil {
		return nil, err
	}
	return &ch, nil
}

// DeleteAlertChannel deletes a channel; 404 is not an error.
func (c *Client) DeleteAlertChannel(ctx context.Context, id int64) error {
	if err := c.doJSON(ctx, http.MethodDelete, idPath("/alert-channels", id), nil, nil); err != nil {
		if errors.Is(err, ErrNotFound) {
			return nil
		}
		return err
	}
	return nil
}

// MaintenanceWindow mirrors MaintenanceWindowRead.
type MaintenanceWindow struct {
	ID                 int64   `json:"id"`
	MonitorID          *int64  `json:"monitor_id"`
	Title              string  `json:"title"`
	StartsAt           string  `json:"starts_at"`
	EndsAt             string  `json:"ends_at"`
	Recurrence         string  `json:"recurrence"`
	RecurrenceInterval int64   `json:"recurrence_interval"`
	RecurrenceDays     *string `json:"recurrence_days"`
	RecurrenceUntil    *string `json:"recurrence_until"`
	ParentID           *int64  `json:"parent_id"`
	NextOccurrenceAt   *string `json:"next_occurrence_at,omitempty"`
	IsPublic           bool    `json:"is_public"`
	NotifySubscribers  bool    `json:"notify_subscribers"`
	CreatedAt          string  `json:"created_at"`
}

// GetMaintenanceWindow reads one window via the collection list.
func (c *Client) GetMaintenanceWindow(ctx context.Context, id int64) (*MaintenanceWindow, error) {
	items, err := c.ListMaintenanceWindows(ctx)
	if err != nil {
		return nil, err
	}
	found, err := findByID(items, func(w MaintenanceWindow) int64 { return w.ID }, id)
	if err != nil {
		return nil, err
	}
	return &found, nil
}

// ListMaintenanceWindows returns template windows (occurrences are
// excluded by default server-side).
func (c *Client) ListMaintenanceWindows(ctx context.Context) ([]MaintenanceWindow, error) {
	var items []MaintenanceWindow
	if err := c.doJSON(ctx, http.MethodGet, "/maintenance-windows", nil, &items); err != nil {
		return nil, err
	}
	return items, nil
}

// CreateMaintenanceWindow creates a window from an explicit body map.
func (c *Client) CreateMaintenanceWindow(ctx context.Context, body map[string]any) (*MaintenanceWindow, error) {
	var w MaintenanceWindow
	if err := c.doJSON(ctx, http.MethodPost, "/maintenance-windows", body, &w); err != nil {
		return nil, err
	}
	return &w, nil
}

// UpdateMaintenanceWindow PATCHes a window with an explicit body map.
func (c *Client) UpdateMaintenanceWindow(ctx context.Context, id int64, body map[string]any) (*MaintenanceWindow, error) {
	var w MaintenanceWindow
	if err := c.doJSON(ctx, http.MethodPatch, idPath("/maintenance-windows", id), body, &w); err != nil {
		return nil, err
	}
	return &w, nil
}

// DeleteMaintenanceWindow deletes a window; 404 is not an error.
func (c *Client) DeleteMaintenanceWindow(ctx context.Context, id int64) error {
	if err := c.doJSON(ctx, http.MethodDelete, idPath("/maintenance-windows", id), nil, nil); err != nil {
		if errors.Is(err, ErrNotFound) {
			return nil
		}
		return err
	}
	return nil
}

// OnCallParticipant mirrors OnCallParticipant.
type OnCallParticipant struct {
	Name  string `json:"name"`
	Email string `json:"email"`
}

// OnCallSchedule mirrors OnCallScheduleRead.
type OnCallSchedule struct {
	ID               int64               `json:"id"`
	Name             string              `json:"name"`
	Timezone         string              `json:"timezone"`
	RotationType     string              `json:"rotation_type"`
	HandoffHourUTC   int64               `json:"handoff_hour_utc"`
	Participants     []OnCallParticipant `json:"participants"`
	HasCalendarToken bool                `json:"has_calendar_token"`
	CreatedAt        string              `json:"created_at"`
}

// GetOnCallSchedule reads one schedule via the collection list.
func (c *Client) GetOnCallSchedule(ctx context.Context, id int64) (*OnCallSchedule, error) {
	items, err := c.ListOnCallSchedules(ctx)
	if err != nil {
		return nil, err
	}
	found, err := findByID(items, func(s OnCallSchedule) int64 { return s.ID }, id)
	if err != nil {
		return nil, err
	}
	return &found, nil
}

// ListOnCallSchedules returns all schedules in the key's org.
func (c *Client) ListOnCallSchedules(ctx context.Context) ([]OnCallSchedule, error) {
	var items []OnCallSchedule
	if err := c.doJSON(ctx, http.MethodGet, "/oncall-schedules", nil, &items); err != nil {
		return nil, err
	}
	return items, nil
}

// CreateOnCallSchedule creates a schedule from an explicit body map.
func (c *Client) CreateOnCallSchedule(ctx context.Context, body map[string]any) (*OnCallSchedule, error) {
	var s OnCallSchedule
	if err := c.doJSON(ctx, http.MethodPost, "/oncall-schedules", body, &s); err != nil {
		return nil, err
	}
	return &s, nil
}

// UpdateOnCallSchedule PATCHes a schedule with an explicit body map.
func (c *Client) UpdateOnCallSchedule(ctx context.Context, id int64, body map[string]any) (*OnCallSchedule, error) {
	var s OnCallSchedule
	if err := c.doJSON(ctx, http.MethodPatch, idPath("/oncall-schedules", id), body, &s); err != nil {
		return nil, err
	}
	return &s, nil
}

// DeleteOnCallSchedule deletes a schedule; 404 is not an error.
func (c *Client) DeleteOnCallSchedule(ctx context.Context, id int64) error {
	if err := c.doJSON(ctx, http.MethodDelete, idPath("/oncall-schedules", id), nil, nil); err != nil {
		if errors.Is(err, ErrNotFound) {
			return nil
		}
		return err
	}
	return nil
}

// Webhook mirrors WebhookRead. URL is masked to MaskedValue on reads
// for API-key principals; the provider preserves prior state in that
// case and never sends the mask back. Secret is never read back — the
// API returns only secret_hint.
type Webhook struct {
	ID          int64    `json:"id"`
	URL         string   `json:"url"`
	Name        *string  `json:"name"`
	SecretHint  string   `json:"secret_hint"`
	Events      []string `json:"events"`
	IsActive    bool     `json:"is_active"`
	MaxAttempts int64    `json:"max_attempts"`
	CreatedAt   string   `json:"created_at"`
}

// GetWebhook reads one webhook via the collection list.
func (c *Client) GetWebhook(ctx context.Context, id int64) (*Webhook, error) {
	items, err := c.ListWebhooks(ctx)
	if err != nil {
		return nil, err
	}
	found, err := findByID(items, func(w Webhook) int64 { return w.ID }, id)
	if err != nil {
		return nil, err
	}
	return &found, nil
}

// ListWebhooks returns all webhooks in the key's org.
func (c *Client) ListWebhooks(ctx context.Context) ([]Webhook, error) {
	var items []Webhook
	if err := c.doJSON(ctx, http.MethodGet, "/webhooks", nil, &items); err != nil {
		return nil, err
	}
	return items, nil
}

// CreateWebhook creates a webhook from an explicit body map.
func (c *Client) CreateWebhook(ctx context.Context, body map[string]any) (*Webhook, error) {
	var w Webhook
	if err := c.doJSON(ctx, http.MethodPost, "/webhooks", body, &w); err != nil {
		return nil, err
	}
	return &w, nil
}

// UpdateWebhook PATCHes a webhook with an explicit body map. There is
// no PATCH path for the secret; changing it requires replacement.
func (c *Client) UpdateWebhook(ctx context.Context, id int64, body map[string]any) (*Webhook, error) {
	var w Webhook
	if err := c.doJSON(ctx, http.MethodPatch, idPath("/webhooks", id), body, &w); err != nil {
		return nil, err
	}
	return &w, nil
}

// DeleteWebhook deletes a webhook; 404 is not an error.
func (c *Client) DeleteWebhook(ctx context.Context, id int64) error {
	if err := c.doJSON(ctx, http.MethodDelete, idPath("/webhooks", id), nil, nil); err != nil {
		if errors.Is(err, ErrNotFound) {
			return nil
		}
		return err
	}
	return nil
}

// Heartbeat mirrors HeartbeatRead. Token is masked to MaskedValue on
// reads for API-key principals (except the create capture moment); the
// provider preserves the create-time value and never sends the mask.
type Heartbeat struct {
	ID                      int64   `json:"id"`
	Name                    string  `json:"name"`
	Token                   string  `json:"token"`
	ExpectedIntervalSeconds int64   `json:"expected_interval_seconds"`
	GraceSeconds            int64   `json:"grace_seconds"`
	Status                  string  `json:"status"`
	LastPingAt              *string `json:"last_ping_at"`
	LastPingIP              *string `json:"last_ping_ip"`
	LastPayload             *string `json:"last_payload"`
	IsActive                bool    `json:"is_active"`
	CreatedAt               string  `json:"created_at"`
}

// GetHeartbeat reads one heartbeat via the collection list.
func (c *Client) GetHeartbeat(ctx context.Context, id int64) (*Heartbeat, error) {
	items, err := c.ListHeartbeats(ctx)
	if err != nil {
		return nil, err
	}
	found, err := findByID(items, func(h Heartbeat) int64 { return h.ID }, id)
	if err != nil {
		return nil, err
	}
	return &found, nil
}

// ListHeartbeats returns all heartbeats in the key's org.
func (c *Client) ListHeartbeats(ctx context.Context) ([]Heartbeat, error) {
	var items []Heartbeat
	if err := c.doJSON(ctx, http.MethodGet, "/heartbeats", nil, &items); err != nil {
		return nil, err
	}
	return items, nil
}

// CreateHeartbeat creates a heartbeat from an explicit body map.
func (c *Client) CreateHeartbeat(ctx context.Context, body map[string]any) (*Heartbeat, error) {
	var h Heartbeat
	if err := c.doJSON(ctx, http.MethodPost, "/heartbeats", body, &h); err != nil {
		return nil, err
	}
	return &h, nil
}

// UpdateHeartbeat PATCHes a heartbeat with an explicit body map.
func (c *Client) UpdateHeartbeat(ctx context.Context, id int64, body map[string]any) (*Heartbeat, error) {
	var h Heartbeat
	if err := c.doJSON(ctx, http.MethodPatch, idPath("/heartbeats", id), body, &h); err != nil {
		return nil, err
	}
	return &h, nil
}

// DeleteHeartbeat deletes a heartbeat; 404 is not an error.
func (c *Client) DeleteHeartbeat(ctx context.Context, id int64) error {
	if err := c.doJSON(ctx, http.MethodDelete, idPath("/heartbeats", id), nil, nil); err != nil {
		if errors.Is(err, ErrNotFound) {
			return nil
		}
		return err
	}
	return nil
}

// Org mirrors OrgRead (GET /orgs/current).
type Org struct {
	ID                 int64   `json:"id"`
	Name               string  `json:"name"`
	Slug               string  `json:"slug"`
	Plan               string  `json:"plan"`
	MaxMonitors        int64   `json:"max_monitors"`
	BrandColor         *string `json:"brand_color"`
	LogoURL            *string `json:"logo_url"`
	AnnouncementBanner *string `json:"announcement_banner"`
	CreatedAt          string  `json:"created_at"`
}

// GetOrg returns the organization bound to the API key.
func (c *Client) GetOrg(ctx context.Context) (*Org, error) {
	var o Org
	if err := c.doJSON(ctx, http.MethodGet, "/orgs/current", nil, &o); err != nil {
		return nil, err
	}
	return &o, nil
}
