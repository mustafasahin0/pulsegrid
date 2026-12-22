# MonitorDependencyList

``GET /monitors/{id}/dependencies`` — both directions.  ``depends_on``: monitors this one depends on (upstream). ``used_by``: monitors that depend on this one (downstream).

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**depends_on** | [**List[MonitorDependencyRead]**](MonitorDependencyRead.md) |  | 
**used_by** | [**List[MonitorDependencyRead]**](MonitorDependencyRead.md) |  | 

## Example

```python
from pulsegrid_sdk.models.monitor_dependency_list import MonitorDependencyList

# TODO update the JSON string below
json = "{}"
# create an instance of MonitorDependencyList from a JSON string
monitor_dependency_list_instance = MonitorDependencyList.from_json(json)
# print the JSON string representation of the object
print(MonitorDependencyList.to_json())

# convert the object into a dict
monitor_dependency_list_dict = monitor_dependency_list_instance.to_dict()
# create an instance of MonitorDependencyList from a dict
monitor_dependency_list_from_dict = MonitorDependencyList.from_dict(monitor_dependency_list_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


