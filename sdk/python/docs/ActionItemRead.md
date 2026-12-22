# ActionItemRead

One structured action item.  ``owner_name`` is resolved server-side (full name, falling back to email) so list views render without a second fetch; null when the item is unassigned or the user row is gone.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**completed_at** | **datetime** |  | 
**created_at** | **datetime** |  | 
**description** | **str** |  | 
**due_date** | **date** |  | 
**id** | **int** |  | 
**incident_id** | **int** |  | 
**org_id** | **int** |  | 
**owner_name** | **str** |  | 
**owner_user_id** | **int** |  | 
**postmortem_id** | **int** |  | 
**priority** | **str** |  | 
**status** | **str** |  | 
**title** | **str** |  | 

## Example

```python
from pulsegrid_sdk.models.action_item_read import ActionItemRead

# TODO update the JSON string below
json = "{}"
# create an instance of ActionItemRead from a JSON string
action_item_read_instance = ActionItemRead.from_json(json)
# print the JSON string representation of the object
print(ActionItemRead.to_json())

# convert the object into a dict
action_item_read_dict = action_item_read_instance.to_dict()
# create an instance of ActionItemRead from a dict
action_item_read_from_dict = ActionItemRead.from_dict(action_item_read_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


