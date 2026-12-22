# PostmortemRead


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**action_items** | [**List[ActionItem]**](ActionItem.md) |  | [optional] [default to []]
**created_at** | **datetime** |  | 
**id** | **int** |  | 
**impact** | **str** |  | [optional] 
**incident_id** | **int** |  | 
**is_public** | **bool** |  | 
**org_id** | **int** |  | 
**published_at** | **datetime** |  | [optional] 
**root_cause** | **str** |  | [optional] 
**summary** | **str** |  | [optional] 
**updated_at** | **datetime** |  | 

## Example

```python
from pulsegrid_sdk.models.postmortem_read import PostmortemRead

# TODO update the JSON string below
json = "{}"
# create an instance of PostmortemRead from a JSON string
postmortem_read_instance = PostmortemRead.from_json(json)
# print the JSON string representation of the object
print(PostmortemRead.to_json())

# convert the object into a dict
postmortem_read_dict = postmortem_read_instance.to_dict()
# create an instance of PostmortemRead from a dict
postmortem_read_from_dict = PostmortemRead.from_dict(postmortem_read_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


