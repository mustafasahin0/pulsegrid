# UserOrgRead

One of the caller's org memberships (issue #80 org switcher).  Returned by ``GET /auth/orgs``; the ``organization.slug`` is what the ``X-Org-Slug`` header (and the WS ``?org=`` parameter) select on.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**organization** | [**OrgRead**](OrgRead.md) |  | 
**role** | **str** |  | 

## Example

```python
from pulsegrid_sdk.models.user_org_read import UserOrgRead

# TODO update the JSON string below
json = "{}"
# create an instance of UserOrgRead from a JSON string
user_org_read_instance = UserOrgRead.from_json(json)
# print the JSON string representation of the object
print(UserOrgRead.to_json())

# convert the object into a dict
user_org_read_dict = user_org_read_instance.to_dict()
# create an instance of UserOrgRead from a dict
user_org_read_from_dict = UserOrgRead.from_dict(user_org_read_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


