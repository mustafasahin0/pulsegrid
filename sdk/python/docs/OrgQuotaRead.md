# OrgQuotaRead

The org's metering limits as stored (response of ``PATCH /usage/quotas``).  Issue #93: no ``plan_tier`` / ``max_monitors`` — the plan tier and the enforced monitor limit live on the billing-owned Organization row and are surfaced by ``GET /usage/summary`` / ``GET /orgs/current``, not by this quotas-row view.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**id** | **int** |  | 
**max_members** | **int** |  | 
**max_status_subscribers** | **int** |  | 
**max_webhooks** | **int** |  | 
**org_id** | **int** |  | 
**updated_at** | **datetime** |  | 

## Example

```python
from pulsegrid_sdk.models.org_quota_read import OrgQuotaRead

# TODO update the JSON string below
json = "{}"
# create an instance of OrgQuotaRead from a JSON string
org_quota_read_instance = OrgQuotaRead.from_json(json)
# print the JSON string representation of the object
print(OrgQuotaRead.to_json())

# convert the object into a dict
org_quota_read_dict = org_quota_read_instance.to_dict()
# create an instance of OrgQuotaRead from a dict
org_quota_read_from_dict = OrgQuotaRead.from_dict(org_quota_read_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


