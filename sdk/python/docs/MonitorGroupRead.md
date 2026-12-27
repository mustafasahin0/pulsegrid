# MonitorGroupRead


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**color** | **str** |  | 
**created_at** | **datetime** |  | 
**description** | **str** |  | [optional] 
**id** | **int** |  | 
**name** | **str** |  | 
**org_id** | **int** |  | 
**slug** | **str** |  | 

## Example

```python
from pulsegrid_sdk.models.monitor_group_read import MonitorGroupRead

# TODO update the JSON string below
json = "{}"
# create an instance of MonitorGroupRead from a JSON string
monitor_group_read_instance = MonitorGroupRead.from_json(json)
# print the JSON string representation of the object
print(MonitorGroupRead.to_json())

# convert the object into a dict
monitor_group_read_dict = monitor_group_read_instance.to_dict()
# create an instance of MonitorGroupRead from a dict
monitor_group_read_from_dict = MonitorGroupRead.from_dict(monitor_group_read_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


