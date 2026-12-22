# PendingInviteRead

Token-free pending-invite view for the members listing (#75).  ``GET /orgs/members`` is open to every human org member, including the read-only ``member`` role. Serializing the invite token there let a read-only member steal a pending admin invite and escalate; the token is returned exactly once, in the WriterRole-gated creation response.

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

## Example

```python
from pulsegrid_sdk.models.pending_invite_read import PendingInviteRead

# TODO update the JSON string below
json = "{}"
# create an instance of PendingInviteRead from a JSON string
pending_invite_read_instance = PendingInviteRead.from_json(json)
# print the JSON string representation of the object
print(PendingInviteRead.to_json())

# convert the object into a dict
pending_invite_read_dict = pending_invite_read_instance.to_dict()
# create an instance of PendingInviteRead from a dict
pending_invite_read_from_dict = PendingInviteRead.from_dict(pending_invite_read_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


