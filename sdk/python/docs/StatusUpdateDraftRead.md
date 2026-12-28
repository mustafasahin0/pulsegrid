# StatusUpdateDraftRead


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**created_at** | **datetime** |  | 
**created_by** | **int** |  | [optional] 
**id** | **int** |  | 
**incident_id** | **int** |  | 
**is_public** | **bool** |  | 
**message** | **str** |  | 
**org_id** | **int** |  | 
**source** | **str** |  | 
**status** | **str** |  | 
**updated_at** | **datetime** |  | 

## Example

```python
from pulsegrid_sdk.models.status_update_draft_read import StatusUpdateDraftRead

# TODO update the JSON string below
json = "{}"
# create an instance of StatusUpdateDraftRead from a JSON string
status_update_draft_read_instance = StatusUpdateDraftRead.from_json(json)
# print the JSON string representation of the object
print(StatusUpdateDraftRead.to_json())

# convert the object into a dict
status_update_draft_read_dict = status_update_draft_read_instance.to_dict()
# create an instance of StatusUpdateDraftRead from a dict
status_update_draft_read_from_dict = StatusUpdateDraftRead.from_dict(status_update_draft_read_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


