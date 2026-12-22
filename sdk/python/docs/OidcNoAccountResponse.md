# OidcNoAccountResponse


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**status** | **str** |  | [optional] [default to 'no_account']

## Example

```python
from pulsegrid_sdk.models.oidc_no_account_response import OidcNoAccountResponse

# TODO update the JSON string below
json = "{}"
# create an instance of OidcNoAccountResponse from a JSON string
oidc_no_account_response_instance = OidcNoAccountResponse.from_json(json)
# print the JSON string representation of the object
print(OidcNoAccountResponse.to_json())

# convert the object into a dict
oidc_no_account_response_dict = oidc_no_account_response_instance.to_dict()
# create an instance of OidcNoAccountResponse from a dict
oidc_no_account_response_from_dict = OidcNoAccountResponse.from_dict(oidc_no_account_response_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


