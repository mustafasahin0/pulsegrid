# MfaBackupCodesResponse


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**backup_codes** | **List[str]** |  | 

## Example

```python
from pulsegrid_sdk.models.mfa_backup_codes_response import MfaBackupCodesResponse

# TODO update the JSON string below
json = "{}"
# create an instance of MfaBackupCodesResponse from a JSON string
mfa_backup_codes_response_instance = MfaBackupCodesResponse.from_json(json)
# print the JSON string representation of the object
print(MfaBackupCodesResponse.to_json())

# convert the object into a dict
mfa_backup_codes_response_dict = mfa_backup_codes_response_instance.to_dict()
# create an instance of MfaBackupCodesResponse from a dict
mfa_backup_codes_response_from_dict = MfaBackupCodesResponse.from_dict(mfa_backup_codes_response_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


