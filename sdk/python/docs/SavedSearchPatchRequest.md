# SavedSearchPatchRequest

Partial update — only the provided fields change.  Every column is NOT NULL, so an explicit null on any field is a client error.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**entity_types** | **List[str]** |  | [optional] 
**name** | **str** |  | [optional] 
**query** | **str** |  | [optional] 

## Example

```python
from pulsegrid_sdk.models.saved_search_patch_request import SavedSearchPatchRequest

# TODO update the JSON string below
json = "{}"
# create an instance of SavedSearchPatchRequest from a JSON string
saved_search_patch_request_instance = SavedSearchPatchRequest.from_json(json)
# print the JSON string representation of the object
print(SavedSearchPatchRequest.to_json())

# convert the object into a dict
saved_search_patch_request_dict = saved_search_patch_request_instance.to_dict()
# create an instance of SavedSearchPatchRequest from a dict
saved_search_patch_request_from_dict = SavedSearchPatchRequest.from_dict(saved_search_patch_request_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


