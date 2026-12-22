# InviteRead

Creation response only (WriterRole-gated): carries the token once.  #75: the token is the shareable secret — it must never appear in member-facing listings. Use ``PendingInviteRead`` for those.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**accepted_at** | **datetime** |  | 
**created_at** | **datetime** |  | 
**email** | **str** |  | 
**expires_at** | **datetime** |  | 
**id** | **int** |  | 
**org_id** | **int** |  | 
**role** | **str** |  | 
**token** | **str** |  | 

## Example

```python
from pulsegrid_sdk.models.invite_read import InviteRead

# TODO update the JSON string below
json = "{}"
# create an instance of InviteRead from a JSON string
invite_read_instance = InviteRead.from_json(json)
# print the JSON string representation of the object
print(InviteRead.to_json())

# convert the object into a dict
invite_read_dict = invite_read_instance.to_dict()
# create an instance of InviteRead from a dict
invite_read_from_dict = InviteRead.from_dict(invite_read_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


