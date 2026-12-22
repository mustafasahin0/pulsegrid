# MonitorDependencyRead

One dependency edge with both endpoints resolved.  ``depends_on_monitor_status`` is the *depended-on* monitor's current ``last_status`` (\"up\" | \"down\" | \"degraded\" | None) — the same signal the worker consults for cascade suppression. Built manually by the router (names come from a batched monitor lookup, not the edge row).

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**created_at** | **datetime** |  | 
**depends_on_monitor_id** | **int** |  | 
**depends_on_monitor_name** | **str** |  | 
**depends_on_monitor_status** | **str** |  | 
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


