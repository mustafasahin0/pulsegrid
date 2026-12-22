# ExternalDependencyCreateRequest


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**name** | **str** |  | 
**provider** | **str** |  | [optional] [default to 'custom']
**status_url** | **str** |  | [optional] 

## Example

```python
from pulsegrid_sdk.models.external_dependency_create_request import ExternalDependencyCreateRequest

# TODO update the JSON string below
json = "{}"
# create an instance of ExternalDependencyCreateRequest from a JSON string
external_dependency_create_request_instance = ExternalDependencyCreateRequest.from_json(json)
# print the JSON string representation of the object
print(ExternalDependencyCreateRequest.to_json())

# convert the object into a dict
external_dependency_create_request_dict = external_dependency_create_request_instance.to_dict()
# create an instance of ExternalDependencyCreateRequest from a dict
external_dependency_create_request_from_dict = ExternalDependencyCreateRequest.from_dict(external_dependency_create_request_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


