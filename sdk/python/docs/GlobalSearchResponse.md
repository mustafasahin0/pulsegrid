# GlobalSearchResponse

GET /search — grouped, org-scoped hits across entity types.  ``results`` contains only the requested types; ``total`` is the sum of the per-type counts (each capped at 50 matches).

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**query** | **str** |  | 
**results** | [**Dict[str, SearchTypeResults]**](SearchTypeResults.md) |  | 
**total** | **int** |  | 

## Example

```python
from pulsegrid_sdk.models.global_search_response import GlobalSearchResponse

# TODO update the JSON string below
json = "{}"
# create an instance of GlobalSearchResponse from a JSON string
global_search_response_instance = GlobalSearchResponse.from_json(json)
# print the JSON string representation of the object
print(GlobalSearchResponse.to_json())

# convert the object into a dict
global_search_response_dict = global_search_response_instance.to_dict()
# create an instance of GlobalSearchResponse from a dict
global_search_response_from_dict = GlobalSearchResponse.from_dict(global_search_response_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


