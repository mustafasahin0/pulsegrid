# ServiceDependencyCreateRequest


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**depends_on_service_id** | **int** |  | 
**relationship_type** | **str** |  | [optional] [default to 'hard']

## Example

```python
from pulsegrid_sdk.models.service_dependency_create_request import ServiceDependencyCreateRequest

# TODO update the JSON string below
json = "{}"
# create an instance of ServiceDependencyCreateRequest from a JSON string
service_dependency_create_request_instance = ServiceDependencyCreateRequest.from_json(json)
# print the JSON string representation of the object
print(ServiceDependencyCreateRequest.to_json())

# convert the object into a dict
service_dependency_create_request_dict = service_dependency_create_request_instance.to_dict()
# create an instance of ServiceDependencyCreateRequest from a dict
service_dependency_create_request_from_dict = ServiceDependencyCreateRequest.from_dict(service_dependency_create_request_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


