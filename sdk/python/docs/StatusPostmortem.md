# StatusPostmortem

Published postmortem as shown on the public status page (V4.4).

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**action_items** | [**List[ActionItem]**](ActionItem.md) |  | [optional] [default to []]
**id** | **int** |  | 
**impact** | **str** |  | [optional] 
**incident_id** | **int** |  | 
**incident_title** | **str** |  | 
**published_at** | **datetime** |  | [optional] 
**root_cause** | **str** |  | [optional] 
**severity** | **str** |  | 
**summary** | **str** |  | [optional] 

## Example

```python
from pulsegrid_sdk.models.status_postmortem import StatusPostmortem

# TODO update the JSON string below
json = "{}"
# create an instance of StatusPostmortem from a JSON string
status_postmortem_instance = StatusPostmortem.from_json(json)
# print the JSON string representation of the object
print(StatusPostmortem.to_json())

# convert the object into a dict
status_postmortem_dict = status_postmortem_instance.to_dict()
# create an instance of StatusPostmortem from a dict
status_postmortem_from_dict = StatusPostmortem.from_dict(status_postmortem_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


