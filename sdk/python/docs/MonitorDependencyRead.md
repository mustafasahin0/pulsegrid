# MonitorDependencyRead


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**created_at** | **datetime** |  | 
**depends_on_monitor_id** | **int** |  | 
**depends_on_monitor_name** | **str** |  | 
**depends_on_monitor_status** | **str** |  | [optional] 
**id** | **int** |  | 
**monitor_id** | **int** |  | 
**monitor_name** | **str** |  | 

## Example

```python
from pulsegrid_sdk.models.monitor_dependency_read import MonitorDependencyRead

# TODO update the JSON string below
json = "{}"
# create an instance of MonitorDependencyRead from a JSON string
monitor_dependency_read_instance = MonitorDependencyRead.from_json(json)
# print the JSON string representation of the object
print(MonitorDependencyRead.to_json())

# convert the object into a dict
monitor_dependency_read_dict = monitor_dependency_read_instance.to_dict()
# create an instance of MonitorDependencyRead from a dict
monitor_dependency_read_from_dict = MonitorDependencyRead.from_dict(monitor_dependency_read_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


