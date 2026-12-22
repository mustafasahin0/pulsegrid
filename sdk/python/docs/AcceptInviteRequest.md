# AcceptInviteRequest

Accept an org invite.  Two modes: new users post ``password`` (plus optional ``name``) to create their account and join in one step; existing users call the endpoint with a Bearer token instead (their email must match the invite).

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**name** | **str** |  | [optional] 
**password** | **str** |  | [optional] 
**token** | **str** |  | 

## Example

```python
from pulsegrid_sdk.models.accept_invite_request import AcceptInviteRequest

# TODO update the JSON string below
json = "{}"
# create an instance of AcceptInviteRequest from a JSON string
accept_invite_request_instance = AcceptInviteRequest.from_json(json)
# print the JSON string representation of the object
print(AcceptInviteRequest.to_json())

# convert the object into a dict
accept_invite_request_dict = accept_invite_request_instance.to_dict()
# create an instance of AcceptInviteRequest from a dict
accept_invite_request_from_dict = AcceptInviteRequest.from_dict(accept_invite_request_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


