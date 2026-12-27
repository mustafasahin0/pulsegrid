# MonitorDependencyGraphEdge


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**depends_on_monitor_id** | **int** |  | 
**monitor_id** | **int** |  | 

## Example

```python
from pulsegrid_sdk.models.monitor_dependency_graph_edge import MonitorDependencyGraphEdge

# TODO update the JSON string below
json = "{}"
# create an instance of MonitorDependencyGraphEdge from a JSON string
monitor_dependency_graph_edge_instance = MonitorDependencyGraphEdge.from_json(json)
# print the JSON string representation of the object
print(MonitorDependencyGraphEdge.to_json())

# convert the object into a dict
monitor_dependency_graph_edge_dict = monitor_dependency_graph_edge_instance.to_dict()
# create an instance of MonitorDependencyGraphEdge from a dict
monitor_dependency_graph_edge_from_dict = MonitorDependencyGraphEdge.from_dict(monitor_dependency_graph_edge_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


