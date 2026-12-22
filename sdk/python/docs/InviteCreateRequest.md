# InviteCreateRequest


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**email** | **str** |  | 
**role** | **str** |  | [optional] [default to 'member']

## Example

```python
from pulsegrid_sdk.models.invite_create_request import InviteCreateRequest

# TODO update the JSON string below
json = "{}"
# create an instance of InviteCreateRequest from a JSON string
invite_create_request_instance = InviteCreateRequest.from_json(json)
# print the JSON string representation of the object
print(InviteCreateRequest.to_json())

# convert the object into a dict
invite_create_request_dict = invite_create_request_instance.to_dict()
# create an instance of InviteCreateRequest from a dict
invite_create_request_from_dict = InviteCreateRequest.from_dict(invite_create_request_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


