# PostmortemUpsertRequest


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**action_items** | [**List[ActionItem]**](ActionItem.md) |  | [optional] [default to []]
**impact** | **str** |  | [optional] 
**is_public** | **bool** |  | [optional] [default to False]
**root_cause** | **str** |  | [optional] 
**summary** | **str** |  | [optional] 

## Example

```python
from pulsegrid_sdk.models.postmortem_upsert_request import PostmortemUpsertRequest

# TODO update the JSON string below
json = "{}"
# create an instance of PostmortemUpsertRequest from a JSON string
postmortem_upsert_request_instance = PostmortemUpsertRequest.from_json(json)
# print the JSON string representation of the object
print(PostmortemUpsertRequest.to_json())

# convert the object into a dict
postmortem_upsert_request_dict = postmortem_upsert_request_instance.to_dict()
# create an instance of PostmortemUpsertRequest from a dict
postmortem_upsert_request_from_dict = PostmortemUpsertRequest.from_dict(postmortem_upsert_request_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


