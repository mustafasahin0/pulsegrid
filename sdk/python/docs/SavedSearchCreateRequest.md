# SavedSearchCreateRequest

Save the current search for later (personal to the caller).  ``entity_types`` defaults to the four browseable types (the same default as the column's server default); empty or unknown selections are rejected.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**entity_types** | **List[str]** |  | [optional] 
**name** | **str** |  | 
**query** | **str** |  | 

## Example

```python
from pulsegrid_sdk.models.saved_search_create_request import SavedSearchCreateRequest

# TODO update the JSON string below
json = "{}"
# create an instance of SavedSearchCreateRequest from a JSON string
saved_search_create_request_instance = SavedSearchCreateRequest.from_json(json)
# print the JSON string representation of the object
print(SavedSearchCreateRequest.to_json())

# convert the object into a dict
saved_search_create_request_dict = saved_search_create_request_instance.to_dict()
# create an instance of SavedSearchCreateRequest from a dict
saved_search_create_request_from_dict = SavedSearchCreateRequest.from_dict(saved_search_create_request_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


