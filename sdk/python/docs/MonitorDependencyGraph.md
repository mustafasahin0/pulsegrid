# MonitorDependencyGraph

``GET /monitor-dependencies/graph`` — org-scoped nodes + edges.  Nodes cover every monitor referenced by at least one edge (monitors with no dependencies are omitted — the graph shows the dependency structure, not the full monitor inventory).

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**edges** | [**List[MonitorDependencyEdge]**](MonitorDependencyEdge.md) |  | 
**nodes** | [**List[MonitorDependencyGraphNode]**](MonitorDependencyGraphNode.md) |  | 

## Example

```python
from pulsegrid_sdk.models.monitor_dependency_graph import MonitorDependencyGraph

# TODO update the JSON string below
json = "{}"
# create an instance of MonitorDependencyGraph from a JSON string
monitor_dependency_graph_instance = MonitorDependencyGraph.from_json(json)
# print the JSON string representation of the object
print(MonitorDependencyGraph.to_json())

# convert the object into a dict
monitor_dependency_graph_dict = monitor_dependency_graph_instance.to_dict()
# create an instance of MonitorDependencyGraph from a dict
monitor_dependency_graph_from_dict = MonitorDependencyGraph.from_dict(monitor_dependency_graph_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


