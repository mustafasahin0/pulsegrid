# ServiceGraphEdge


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**depends_on_service_id** | **int** |  | 
**id** | **int** |  | 
**relationship_type** | **str** |  | 
**service_id** | **int** |  | 

## Example

```python
from pulsegrid_sdk.models.service_graph_edge import ServiceGraphEdge

# TODO update the JSON string below
json = "{}"
# create an instance of ServiceGraphEdge from a JSON string
service_graph_edge_instance = ServiceGraphEdge.from_json(json)
# print the JSON string representation of the object
print(ServiceGraphEdge.to_json())

# convert the object into a dict
service_graph_edge_dict = service_graph_edge_instance.to_dict()
# create an instance of ServiceGraphEdge from a dict
service_graph_edge_from_dict = ServiceGraphEdge.from_dict(service_graph_edge_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


