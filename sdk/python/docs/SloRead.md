# SloRead


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**burn_rate** | **float** |  | 
**burn_rate_threshold** | **float** |  | 
**created_at** | **datetime** |  | 
**current_uptime_pct** | **float** |  | [optional] 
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
from pulsegrid_sdk.models.slo_read import SloRead

# TODO update the JSON string below
json = "{}"
# create an instance of SloRead from a JSON string
slo_read_instance = SloRead.from_json(json)
# print the JSON string representation of the object
print(SloRead.to_json())

# convert the object into a dict
slo_read_dict = slo_read_instance.to_dict()
# create an instance of SloRead from a dict
slo_read_from_dict = SloRead.from_dict(slo_read_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


