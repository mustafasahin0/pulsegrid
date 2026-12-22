# MfaConfirmRequest


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**code** | **str** |  | 

## Example

```python
from pulsegrid_sdk.models.mfa_confirm_request import MfaConfirmRequest

# TODO update the JSON string below
json = "{}"
# create an instance of MfaConfirmRequest from a JSON string
mfa_confirm_request_instance = MfaConfirmRequest.from_json(json)
# print the JSON string representation of the object
print(MfaConfirmRequest.to_json())

# convert the object into a dict
mfa_confirm_request_dict = mfa_confirm_request_instance.to_dict()
# create an instance of MfaConfirmRequest from a dict
mfa_confirm_request_from_dict = MfaConfirmRequest.from_dict(mfa_confirm_request_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


