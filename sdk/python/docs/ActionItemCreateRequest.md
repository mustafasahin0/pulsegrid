# ActionItemCreateRequest

``POST /action-items`` body.  ``incident_id`` / ``postmortem_id`` must reference rows in the caller's org (404 otherwise) and ``owner_user_id`` must be an org member. A body arriving with ``status=\"done\"`` is stamped ``completed_at`` immediately — the column is never accepted from the client.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**description** | **str** |  | [optional] 
**due_date** | **date** |  | [optional] 
**incident_id** | **int** |  | [optional] 
**owner_user_id** | **int** |  | [optional] 
**postmortem_id** | **int** |  | [optional] 
**priority** | **str** |  | [optional] [default to 'medium']
**status** | **str** |  | [optional] [default to 'open']
**title** | **str** |  | 

## Example

```python
from pulsegrid_sdk.models.action_item_create_request import ActionItemCreateRequest

# TODO update the JSON string below
json = "{}"
# create an instance of ActionItemCreateRequest from a JSON string
action_item_create_request_instance = ActionItemCreateRequest.from_json(json)
# print the JSON string representation of the object
print(ActionItemCreateRequest.to_json())

# convert the object into a dict
action_item_create_request_dict = action_item_create_request_instance.to_dict()
# create an instance of ActionItemCreateRequest from a dict
action_item_create_request_from_dict = ActionItemCreateRequest.from_dict(action_item_create_request_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


