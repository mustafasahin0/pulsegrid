# ServiceGraphNode

One node of the service graph.  ``dependencies`` / ``dependents`` are the outgoing / incoming edge endpoint ids; ``impacted_services`` lists the transitive dependents affected *right now* (non-empty only while the node is down or degraded).

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**dependencies** | **List[int]** |  | 
**dependents** | **List[int]** |  | 
**health** | [**ServiceHealth**](ServiceHealth.md) |  | 
**id** | **int** |  | 
**impacted_services** | **List[int]** |  | 
**name** | **str** |  | 
**slug** | **str** |  | 
**tier** | **str** |  | 

## Example

```python
from pulsegrid_sdk.models.service_graph_node import ServiceGraphNode

# TODO update the JSON string below
json = "{}"
# create an instance of ServiceGraphNode from a JSON string
service_graph_node_instance = ServiceGraphNode.from_json(json)
# print the JSON string representation of the object
print(ServiceGraphNode.to_json())

# convert the object into a dict
service_graph_node_dict = service_graph_node_instance.to_dict()
# create an instance of ServiceGraphNode from a dict
service_graph_node_from_dict = ServiceGraphNode.from_dict(service_graph_node_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


