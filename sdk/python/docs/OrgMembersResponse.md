# OrgMembersResponse


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**members** | [**List[MemberRead]**](MemberRead.md) |  | 
**pending_invites** | [**List[PendingInviteRead]**](PendingInviteRead.md) |  | 

## Example

```python
from pulsegrid_sdk.models.org_members_response import OrgMembersResponse

# TODO update the JSON string below
json = "{}"
# create an instance of OrgMembersResponse from a JSON string
org_members_response_instance = OrgMembersResponse.from_json(json)
# print the JSON string representation of the object
print(OrgMembersResponse.to_json())

# convert the object into a dict
org_members_response_dict = org_members_response_instance.to_dict()
# create an instance of OrgMembersResponse from a dict
org_members_response_from_dict = OrgMembersResponse.from_dict(org_members_response_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


