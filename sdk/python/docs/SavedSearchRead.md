# SavedSearchRead


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**created_at** | **datetime** |  | 
**entity_types** | **List[str]** |  | 
**id** | **int** |  | 
**name** | **str** |  | 
**org_id** | **int** |  | 
**query** | **str** |  | 
**user_id** | **int** |  | 

## Example

```python
from pulsegrid_sdk.models.saved_search_read import SavedSearchRead

# TODO update the JSON string below
json = "{}"
# create an instance of SavedSearchRead from a JSON string
saved_search_read_instance = SavedSearchRead.from_json(json)
# print the JSON string representation of the object
print(SavedSearchRead.to_json())

# convert the object into a dict
saved_search_read_dict = saved_search_read_instance.to_dict()
# create an instance of SavedSearchRead from a dict
saved_search_read_from_dict = SavedSearchRead.from_dict(saved_search_read_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


