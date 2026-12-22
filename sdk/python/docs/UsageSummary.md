# UsageSummary

The org's plan tier plus every metered resource's utilization.  Issue #93: ``plan_tier`` is the org's billing-owned plan (derived from ``Organization.plan`` — the same value ``GET /orgs/current`` reports), and the monitors resource's limit is ``Organization.max_monitors``, the column monitor creation enforces. The other limits are the informational metering values from the org's ``org_quotas`` row.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**plan_tier** | **str** |  | 
**resources** | [**List[UsageResource]**](UsageResource.md) |  | 
**updated_at** | **datetime** |  | 

## Example

```python
from pulsegrid_sdk.models.usage_summary import UsageSummary

# TODO update the JSON string below
json = "{}"
# create an instance of UsageSummary from a JSON string
usage_summary_instance = UsageSummary.from_json(json)
# print the JSON string representation of the object
print(UsageSummary.to_json())

# convert the object into a dict
usage_summary_dict = usage_summary_instance.to_dict()
# create an instance of UsageSummary from a dict
usage_summary_from_dict = UsageSummary.from_dict(usage_summary_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


