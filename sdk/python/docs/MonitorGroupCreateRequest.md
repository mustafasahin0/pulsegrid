# MonitorGroupCreateRequest


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**color** | **str** |  | [optional] [default to '#3b82f6']
**description** | **str** |  | [optional] 
**name** | **str** |  | 
**slug** | **str** |  | [optional] 

## Example

```python
from pulsegrid_sdk.models.monitor_group_create_request import MonitorGroupCreateRequest

# TODO update the JSON string below
json = "{}"
# create an instance of MonitorGroupCreateRequest from a JSON string
monitor_group_create_request_instance = MonitorGroupCreateRequest.from_json(json)
# print the JSON string representation of the object
print(MonitorGroupCreateRequest.to_json())

# convert the object into a dict
monitor_group_create_request_dict = monitor_group_create_request_instance.to_dict()
# create an instance of MonitorGroupCreateRequest from a dict
monitor_group_create_request_from_dict = MonitorGroupCreateRequest.from_dict(monitor_group_create_request_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


