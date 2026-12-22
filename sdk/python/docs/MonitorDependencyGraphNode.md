# MonitorDependencyGraphNode

One monitor in the org-wide dependency graph.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**id** | **int** |  | 
**is_active** | **bool** |  | 
**last_status** | **str** |  | 
**name** | **str** |  | 

## Example

```python
from pulsegrid_sdk.models.monitor_dependency_graph_node import MonitorDependencyGraphNode

# TODO update the JSON string below
json = "{}"
# create an instance of MonitorDependencyGraphNode from a JSON string
monitor_dependency_graph_node_instance = MonitorDependencyGraphNode.from_json(json)
# print the JSON string representation of the object
print(MonitorDependencyGraphNode.to_json())

# convert the object into a dict
monitor_dependency_graph_node_dict = monitor_dependency_graph_node_instance.to_dict()
# create an instance of MonitorDependencyGraphNode from a dict
monitor_dependency_graph_node_from_dict = MonitorDependencyGraphNode.from_dict(monitor_dependency_graph_node_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


