# ExternalDependencyPatchRequest

Partial update. ``name`` / ``provider`` are NOT NULL columns, so an explicit null on them is a 422; ``status_url`` / ``last_note`` are nullable and may be cleared with an explicit null.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**last_note** | **str** |  | [optional] 
**name** | **str** |  | [optional] 
**provider** | **str** |  | [optional] 
**status_url** | **str** |  | [optional] 

## Example

```python
from pulsegrid_sdk.models.external_dependency_patch_request import ExternalDependencyPatchRequest

# TODO update the JSON string below
json = "{}"
# create an instance of ExternalDependencyPatchRequest from a JSON string
external_dependency_patch_request_instance = ExternalDependencyPatchRequest.from_json(json)
# print the JSON string representation of the object
print(ExternalDependencyPatchRequest.to_json())

# convert the object into a dict
external_dependency_patch_request_dict = external_dependency_patch_request_instance.to_dict()
# create an instance of ExternalDependencyPatchRequest from a dict
external_dependency_patch_request_from_dict = ExternalDependencyPatchRequest.from_dict(external_dependency_patch_request_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


