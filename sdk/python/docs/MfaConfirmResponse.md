# MfaConfirmResponse


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**backup_codes** | **List[str]** |  | 
**mfa_enabled** | **bool** |  | [optional] [default to True]

## Example

```python
from pulsegrid_sdk.models.mfa_confirm_response import MfaConfirmResponse

# TODO update the JSON string below
json = "{}"
# create an instance of MfaConfirmResponse from a JSON string
mfa_confirm_response_instance = MfaConfirmResponse.from_json(json)
# print the JSON string representation of the object
print(MfaConfirmResponse.to_json())

# convert the object into a dict
mfa_confirm_response_dict = mfa_confirm_response_instance.to_dict()
# create an instance of MfaConfirmResponse from a dict
mfa_confirm_response_from_dict = MfaConfirmResponse.from_dict(mfa_confirm_response_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


