# MfaStepUpRequest

Disable + backup-code regeneration: current password and factor.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**code** | **str** |  | 
**password** | **str** |  | 

## Example

```python
from pulsegrid_sdk.models.mfa_step_up_request import MfaStepUpRequest

# TODO update the JSON string below
json = "{}"
# create an instance of MfaStepUpRequest from a JSON string
mfa_step_up_request_instance = MfaStepUpRequest.from_json(json)
# print the JSON string representation of the object
print(MfaStepUpRequest.to_json())

# convert the object into a dict
mfa_step_up_request_dict = mfa_step_up_request_instance.to_dict()
# create an instance of MfaStepUpRequest from a dict
mfa_step_up_request_from_dict = MfaStepUpRequest.from_dict(mfa_step_up_request_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


