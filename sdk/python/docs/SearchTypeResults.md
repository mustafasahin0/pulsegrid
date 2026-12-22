# SearchTypeResults

Matches for one entity type (capped at 50 hits per type).

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**count** | **int** |  | 
**items** | [**List[SearchResultItem]**](SearchResultItem.md) |  | 

## Example

```python
from pulsegrid_sdk.models.search_type_results import SearchTypeResults

# TODO update the JSON string below
json = "{}"
# create an instance of SearchTypeResults from a JSON string
search_type_results_instance = SearchTypeResults.from_json(json)
# print the JSON string representation of the object
print(SearchTypeResults.to_json())

# convert the object into a dict
search_type_results_dict = search_type_results_instance.to_dict()
# create an instance of SearchTypeResults from a dict
search_type_results_from_dict = SearchTypeResults.from_dict(search_type_results_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


