# SloTargetCreateRequest


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**burn_rate_threshold** | **float** |  | [optional] [default to 2.0]
**monitor_id** | **int** |  | 
**name** | **str** |  | 
**target_pct** | **float** |  | 
**window_days** | **int** |  | [optional] [default to 30]

## Example

```python
from pulsegrid_sdk.models.slo_target_create_request import SloTargetCreateRequest

# TODO update the JSON string below
json = "{}"
# create an instance of SloTargetCreateRequest from a JSON string
slo_target_create_request_instance = SloTargetCreateRequest.from_json(json)
# print the JSON string representation of the object
print(SloTargetCreateRequest.to_json())

# convert the object into a dict
slo_target_create_request_dict = slo_target_create_request_instance.to_dict()
# create an instance of SloTargetCreateRequest from a dict
slo_target_create_request_from_dict = SloTargetCreateRequest.from_dict(slo_target_create_request_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


