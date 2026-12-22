# SloTargetRead

SLO configuration plus live error-budget metrics.  Built explicitly in the API layer (the computed fields are not ORM attributes). Uptime counts ``degraded`` checks as good and estimates downtime as down checks x monitor interval — the same conventions as the V3.4 SLA report. ``current_uptime_pct`` is None when the window holds no checks.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**burn_rate** | **float** |  | 
**burn_rate_threshold** | **float** |  | 
**created_at** | **datetime** |  | 
**current_uptime_pct** | **float** |  | 
**error_budget_remaining_minutes** | **float** |  | 
**error_budget_remaining_pct** | **float** |  | 
**error_budget_total_minutes** | **float** |  | 
**id** | **int** |  | 
**monitor_id** | **int** |  | 
**monitor_name** | **str** |  | 
**name** | **str** |  | 
**org_id** | **int** |  | 
**status** | **str** |  | 
**target_pct** | **float** |  | 
**window_days** | **int** |  | 

## Example

```python
from pulsegrid_sdk.models.slo_target_read import SloTargetRead

# TODO update the JSON string below
json = "{}"
# create an instance of SloTargetRead from a JSON string
slo_target_read_instance = SloTargetRead.from_json(json)
# print the JSON string representation of the object
print(SloTargetRead.to_json())

# convert the object into a dict
slo_target_read_dict = slo_target_read_instance.to_dict()
# create an instance of SloTargetRead from a dict
slo_target_read_from_dict = SloTargetRead.from_dict(slo_target_read_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


