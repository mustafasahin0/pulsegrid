# ActionItemPatchRequest

``PATCH /action-items/{id}`` body — only the fields present change.  Moving ``status`` to ``done`` stamps ``completed_at``; moving away from ``done`` clears it. Explicit nulls clear the optional links, owner and due date.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**description** | **str** |  | [optional] 
**due_date** | **date** |  | [optional] 
**incident_id** | **int** |  | [optional] 
**owner_user_id** | **int** |  | [optional] 
**postmortem_id** | **int** |  | [optional] 
**priority** | **str** |  | [optional] 
**status** | **str** |  | [optional] 
**title** | **str** |  | [optional] 

## Example

```python
from pulsegrid_sdk.models.action_item_patch_request import ActionItemPatchRequest

# TODO update the JSON string below
json = "{}"
# create an instance of ActionItemPatchRequest from a JSON string
action_item_patch_request_instance = ActionItemPatchRequest.from_json(json)
# print the JSON string representation of the object
print(ActionItemPatchRequest.to_json())

# convert the object into a dict
action_item_patch_request_dict = action_item_patch_request_instance.to_dict()
# create an instance of ActionItemPatchRequest from a dict
action_item_patch_request_from_dict = ActionItemPatchRequest.from_dict(action_item_patch_request_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


