# MonitorGroupPatchRequest

Partial update — omitted fields are untouched. ``description`` can be cleared with null; ``name``, ``slug`` and ``color`` cannot (all three are NOT NULL columns on ``MonitorGroup`` — #133 added ``name`` to the guard, which previously covered only ``slug`` and ``color``).

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**color** | **str** |  | [optional] 
**description** | **str** |  | [optional] 
**name** | **str** |  | [optional] 
**slug** | **str** |  | [optional] 

## Example

```python
from pulsegrid_sdk.models.monitor_group_patch_request import MonitorGroupPatchRequest

# TODO update the JSON string below
json = "{}"
# create an instance of MonitorGroupPatchRequest from a JSON string
monitor_group_patch_request_instance = MonitorGroupPatchRequest.from_json(json)
# print the JSON string representation of the object
print(MonitorGroupPatchRequest.to_json())

# convert the object into a dict
monitor_group_patch_request_dict = monitor_group_patch_request_instance.to_dict()
# create an instance of MonitorGroupPatchRequest from a dict
monitor_group_patch_request_from_dict = MonitorGroupPatchRequest.from_dict(monitor_group_patch_request_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


