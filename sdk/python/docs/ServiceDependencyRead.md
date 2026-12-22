# ServiceDependencyRead

One dependency edge, with both endpoint service names for display.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**depends_on_name** | **str** |  | 
**depends_on_service_id** | **int** |  | 
**id** | **int** |  | 
**relationship_type** | **str** |  | 
**service_id** | **int** |  | 
**service_name** | **str** |  | 

## Example

```python
from pulsegrid_sdk.models.service_dependency_read import ServiceDependencyRead

# TODO update the JSON string below
json = "{}"
# create an instance of ServiceDependencyRead from a JSON string
service_dependency_read_instance = ServiceDependencyRead.from_json(json)
# print the JSON string representation of the object
print(ServiceDependencyRead.to_json())

# convert the object into a dict
service_dependency_read_dict = service_dependency_read_instance.to_dict()
# create an instance of ServiceDependencyRead from a dict
service_dependency_read_from_dict = ServiceDependencyRead.from_dict(service_dependency_read_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


