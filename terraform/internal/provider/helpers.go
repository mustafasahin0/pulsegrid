package provider

import (
	"context"
	"encoding/json"
	"fmt"
	"strconv"
	"time"

	"github.com/hashicorp/terraform-plugin-framework/attr"
	"github.com/hashicorp/terraform-plugin-framework/diag"
	"github.com/hashicorp/terraform-plugin-framework/path"
	"github.com/hashicorp/terraform-plugin-framework/resource"
	"github.com/hashicorp/terraform-plugin-framework/types"

	"github.com/mustafasahin0/pulsegrid/terraform-provider-pulsegrid/internal/client"
)

// importStateIntID sets the computed Int64 "id" attribute from the
// import ID string. ImportStatePassthroughID cannot be used: it passes
// the ID through as a Go string, which does not convert into an Int64
// attribute.
func importStateIntID(ctx context.Context, req resource.ImportStateRequest, resp *resource.ImportStateResponse) {
	id, err := strconv.ParseInt(req.ID, 10, 64)
	if err != nil {
		resp.Diagnostics.AddError(
			"Invalid Import ID",
			fmt.Sprintf("Import ID %q is not a valid integer PulseGrid resource ID.", req.ID),
		)
		return
	}
	resp.Diagnostics.Append(resp.State.SetAttribute(ctx, path.Root("id"), types.Int64Value(id))...)
}

// strPtr returns a *string for non-null values, nil otherwise. It maps
// Terraform null to the JSON null the API uses for clearable fields.
func strPtr(v types.String) *string {
	if v.IsNull() || v.IsUnknown() {
		return nil
	}
	s := v.ValueString()
	return &s
}

// intPtr returns a *int64 for non-null values, nil otherwise.
func intPtr(v types.Int64) *int64 {
	if v.IsNull() || v.IsUnknown() {
		return nil
	}
	i := v.ValueInt64()
	return &i
}

// strValue converts a *string wire field to types.String (null when nil).
func strValue(p *string) types.String {
	if p == nil {
		return types.StringNull()
	}
	return types.StringValue(*p)
}

// intValue converts a *int64 wire field to types.Int64 (null when nil).
func intValue(p *int64) types.Int64 {
	if p == nil {
		return types.Int64Null()
	}
	return types.Int64Value(*p)
}

// boolValue converts a bool to types.Bool.
func boolValue(b bool) types.Bool { return types.BoolValue(b) }

// stringListValue converts a []string to types.List, preserving null
// (nil slice) vs empty list distinction.
func stringListValue(items []string) types.List {
	if items == nil {
		return types.ListNull(types.StringType)
	}
	elems := make([]attr.Value, 0, len(items))
	for _, item := range items {
		elems = append(elems, types.StringValue(item))
	}
	list, diags := types.ListValue(types.StringType, elems)
	if diags.HasError() {
		return types.ListNull(types.StringType)
	}
	return list
}

// stringListSlice converts a types.List of strings to []string, or nil
// when the value is null/unknown.
func stringListSlice(v types.List) []string {
	if v.IsNull() || v.IsUnknown() {
		return nil
	}
	var out []string
	for _, e := range v.Elements() {
		s, ok := e.(types.String)
		if ok {
			out = append(out, s.ValueString())
		}
	}
	return out
}

// canonicalJSON parses a JSON string and re-encodes it with sorted
// object keys (encoding/json sorts map keys), so semantically equal
// JSON compares equal textually. Returns false when input is not
// valid JSON.
func canonicalJSON(s string) (string, bool) {
	var decoded any
	if err := json.Unmarshal([]byte(s), &decoded); err != nil {
		return "", false
	}
	encoded, err := json.Marshal(decoded)
	if err != nil {
		return "", false
	}
	return string(encoded), true
}

// decodeJSONObject decodes a JSON string into a map for API bodies.
// Returns a diagnostic on invalid JSON or non-object input.
func decodeJSONObject(s string, diags *diag.Diagnostics, what string) map[string]any {
	var decoded map[string]any
	if err := json.Unmarshal([]byte(s), &decoded); err != nil {
		diags.AddError("Invalid "+what, what+" must be a JSON object: "+err.Error())
		return nil
	}
	if decoded == nil {
		diags.AddError("Invalid "+what, what+" must be a JSON object, not null.")
		return nil
	}
	return decoded
}

// decodeOptionalJSONArray decodes an optional JSON array string into
// an any for API bodies. ok is false when the value is null/unknown
// (omit the field) or invalid (a diagnostic was added).
func decodeOptionalJSONArray(v types.String, diags *diag.Diagnostics, what string) (any, bool) {
	if v.IsNull() || v.IsUnknown() {
		return nil, false
	}
	var decoded any
	if err := json.Unmarshal([]byte(v.ValueString()), &decoded); err != nil {
		diags.AddError("Invalid "+what, what+" must be a JSON array string: "+err.Error())
		return nil, false
	}
	arr, ok := decoded.([]any)
	if !ok {
		diags.AddError("Invalid "+what, what+" must be a JSON array string.")
		return nil, false
	}
	return arr, true
}

// jsonStringsEqual compares two optional JSON string values by
// canonical form, so `{"a":1}` and `{ "a" : 1 }` compare equal.
// Null equals null; null never equals a value.
func jsonStringsEqual(a, b types.String) bool {
	if a.IsNull() || b.IsNull() {
		return a.IsNull() == b.IsNull()
	}
	if a.IsUnknown() || b.IsUnknown() {
		return false
	}
	ca, okA := canonicalJSON(a.ValueString())
	cb, okB := canonicalJSON(b.ValueString())
	if !okA || !okB {
		return a.ValueString() == b.ValueString()
	}
	return ca == cb
}

// jsonValue decodes raw JSON (from a wire response) into a canonical
// string, preserving null when the server returned JSON null or the
// field was absent.
func jsonValue(raw json.RawMessage) types.String {
	if len(raw) == 0 || string(raw) == "null" {
		return types.StringNull()
	}
	canonical, ok := canonicalJSON(string(raw))
	if !ok {
		return types.StringNull()
	}
	return types.StringValue(canonical)
}

// normalizeTime parses an RFC 3339 timestamp and returns its UTC
// RFC 3339Nano form. Server timestamps and user-supplied values are
// canonicalized through this so refreshes do not produce perpetual
// diffs over offset representation.
func normalizeTime(s string) (string, error) {
	t, err := time.Parse(time.RFC3339Nano, s)
	if err != nil {
		return "", fmt.Errorf("parse %q: %w", s, err)
	}
	return t.UTC().Format(time.RFC3339Nano), nil
}

// timesEqual reports whether two RFC 3339 timestamps denote the same
// instant (representation-independent comparison).
func timesEqual(a, b string) bool {
	ta, errA := time.Parse(time.RFC3339Nano, a)
	tb, errB := time.Parse(time.RFC3339Nano, b)
	if errA != nil || errB != nil {
		return a == b
	}
	return ta.Equal(tb)
}

// preserveMasked returns prior when the server returned the mask
// sentinel (API-key reads mask secret-bearing fields), so the real
// value is never overwritten with "********" in state. A null prior
// (fresh import) stays null.
func preserveMasked(prior types.String, server string) types.String {
	if server == client.MaskedValue {
		return prior
	}
	return types.StringValue(server)
}

// rawJSON returns the raw JSON encoding of a decoded JSON string value
// for API bodies, or nil for null/unknown.
func rawJSON(v types.String) any {
	if v.IsNull() || v.IsUnknown() {
		return nil
	}
	var decoded any
	if err := json.Unmarshal([]byte(v.ValueString()), &decoded); err != nil {
		return nil
	}
	return decoded
}

// int64Value returns the int64 for non-null values.
func int64Value(v types.Int64) int64 {
	if v.IsNull() || v.IsUnknown() {
		return 0
	}
	return v.ValueInt64()
}

// stringValue returns the string for non-null values.
func stringValue(v types.String) string {
	if v.IsNull() || v.IsUnknown() {
		return ""
	}
	return v.ValueString()
}
