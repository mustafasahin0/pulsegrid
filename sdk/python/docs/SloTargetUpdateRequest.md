# SloTargetUpdateRequest


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**burn_rate_threshold** | **float** |  | [optional] 
**monitor_id** | **int** |  | [optional] 
**name** | **str** |  | [optional] 
**target_pct** | **float** |  | [optional] 
**window_days** | **int** |  | [optional] 

## Example

```python
from pulsegrid_sdk.models.slo_target_update_request import SloTargetUpdateRequest

# TODO update the JSON string below
json = "{}"
# create an instance of SloTargetUpdateRequest from a JSON string
slo_target_update_request_instance = SloTargetUpdateRequest.from_json(json)
# print the JSON string representation of the object
print(SloTargetUpdateRequest.to_json())

# convert the object into a dict
slo_target_update_request_dict = slo_target_update_request_instance.to_dict()
# create an instance of SloTargetUpdateRequest from a dict
slo_target_update_request_from_dict = SloTargetUpdateRequest.from_dict(slo_target_update_request_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


