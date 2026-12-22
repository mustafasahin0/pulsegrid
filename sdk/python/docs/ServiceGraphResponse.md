# ServiceGraphResponse

Nodes with computed health + edges + per-node downstream impact.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**edges** | [**List[ServiceGraphEdge]**](ServiceGraphEdge.md) |  | 
**nodes** | [**List[ServiceGraphNode]**](ServiceGraphNode.md) |  | 

## Example

```python
from pulsegrid_sdk.models.service_graph_response import ServiceGraphResponse

# TODO update the JSON string below
json = "{}"
# create an instance of ServiceGraphResponse from a JSON string
service_graph_response_instance = ServiceGraphResponse.from_json(json)
# print the JSON string representation of the object
print(ServiceGraphResponse.to_json())

# convert the object into a dict
service_graph_response_dict = service_graph_response_instance.to_dict()
# create an instance of ServiceGraphResponse from a dict
service_graph_response_from_dict = ServiceGraphResponse.from_dict(service_graph_response_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


