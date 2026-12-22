# OrgQuotaPatchRequest

Partial update of the org's metering limits (``PATCH /usage/quotas``).  Every field is optional; an omitted field is left untouched. The columns are all NOT NULL, so an *explicit* null is rejected — there is no &ldquo;clear a limit&rdquo; semantics here (unlike the V9.3 routing-rule filters, which are nullable by design).  Issue #93 / #61: ``plan_tier`` and ``max_monitors`` are deliberately absent — the plan tier and the enforced monitor limit are billing-owned (``Organization.plan`` / ``Organization.max_monitors``) and not tenant-writable. ``extra=\"forbid\"`` makes attempts to send them fail with 422 instead of silently rewriting a displayed limit.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**max_members** | **int** |  | [optional] 
**max_status_subscribers** | **int** |  | [optional] 
**max_webhooks** | **int** |  | [optional] 

## Example

```python
from pulsegrid_sdk.models.org_quota_patch_request import OrgQuotaPatchRequest

# TODO update the JSON string below
json = "{}"
# create an instance of OrgQuotaPatchRequest from a JSON string
org_quota_patch_request_instance = OrgQuotaPatchRequest.from_json(json)
# print the JSON string representation of the object
print(OrgQuotaPatchRequest.to_json())

# convert the object into a dict
org_quota_patch_request_dict = org_quota_patch_request_instance.to_dict()
# create an instance of OrgQuotaPatchRequest from a dict
org_quota_patch_request_from_dict = OrgQuotaPatchRequest.from_dict(org_quota_patch_request_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


