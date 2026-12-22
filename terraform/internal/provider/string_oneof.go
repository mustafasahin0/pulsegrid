package provider

import (
	"context"
	"fmt"
	"slices"
	"strings"

	"github.com/hashicorp/terraform-plugin-framework/schema/validator"
)

// oneOfStringValidator restricts a string attribute to a set of
// values. terraform-plugin-framework v1.19.0 no longer ships the
// built-in validator/stringvalidator package, so this implements the
// validator.String interface directly.
type oneOfStringValidator struct {
	values []string
}

func oneOf(values ...string) validator.String {
	return oneOfStringValidator{values: values}
}

func (v oneOfStringValidator) Description(_ context.Context) string {
	return fmt.Sprintf("value must be one of: %s", strings.Join(v.values, ", "))
}

func (v oneOfStringValidator) MarkdownDescription(_ context.Context) string {
	return v.Description(context.Background())
}

func (v oneOfStringValidator) ValidateString(_ context.Context, req validator.StringRequest, resp *validator.StringResponse) {
	if req.ConfigValue.IsNull() || req.ConfigValue.IsUnknown() {
		return
	}
	if !slices.Contains(v.values, req.ConfigValue.ValueString()) {
		resp.Diagnostics.AddAttributeError(
			req.Path,
			"Invalid attribute value",
			fmt.Sprintf("value must be one of: %s, got %q", strings.Join(v.values, ", "), req.ConfigValue.ValueString()),
		)
	}
}
