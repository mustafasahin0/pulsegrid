# ServicePatchRequest

Partial update — only the fields present in the payload change.  ``owner_email`` / ``repo_url`` / ``description`` can be cleared with null; ``name`` / ``slug`` / ``tier`` cannot (NOT NULL).

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**description** | **str** |  | [optional] 
**name** | **str** |  | [optional] 
**owner_email** | **str** |  | [optional] 
**repo_url** | **str** |  | [optional] 
**slug** | **str** |  | [optional] 
**tier** | **str** |  | [optional] 

## Example

```python
from pulsegrid_sdk.models.service_patch_request import ServicePatchRequest

# TODO update the JSON string below
json = "{}"
# create an instance of ServicePatchRequest from a JSON string
service_patch_request_instance = ServicePatchRequest.from_json(json)
# print the JSON string representation of the object
print(ServicePatchRequest.to_json())

# convert the object into a dict
service_patch_request_dict = service_patch_request_instance.to_dict()
# create an instance of ServicePatchRequest from a dict
service_patch_request_from_dict = ServicePatchRequest.from_dict(service_patch_request_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


