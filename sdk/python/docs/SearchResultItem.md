# SearchResultItem

One hit in the grouped search response.  ``subtitle`` / ``status`` / ``severity`` are type-specific display hints (monitor URL, incident status/severity, deployment status, service tier, ...) and ``timestamp`` is the row's display time (created / started / deployed) — any of them may be null.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**id** | **int** |  | 
**severity** | **str** |  | [optional] 
**status** | **str** |  | [optional] 
**subtitle** | **str** |  | [optional] 
**timestamp** | **datetime** |  | [optional] 
**title** | **str** |  | 

## Example

```python
from pulsegrid_sdk.models.search_result_item import SearchResultItem

# TODO update the JSON string below
json = "{}"
# create an instance of SearchResultItem from a JSON string
search_result_item_instance = SearchResultItem.from_json(json)
# print the JSON string representation of the object
print(SearchResultItem.to_json())

# convert the object into a dict
search_result_item_dict = search_result_item_instance.to_dict()
# create an instance of SearchResultItem from a dict
search_result_item_from_dict = SearchResultItem.from_dict(search_result_item_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


