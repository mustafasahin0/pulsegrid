# OidcUnverifiedEmailResponse


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**status** | **str** |  | [optional] [default to 'unverified_email']

## Example

```python
from pulsegrid_sdk.models.oidc_unverified_email_response import OidcUnverifiedEmailResponse

# TODO update the JSON string below
json = "{}"
# create an instance of OidcUnverifiedEmailResponse from a JSON string
oidc_unverified_email_response_instance = OidcUnverifiedEmailResponse.from_json(json)
# print the JSON string representation of the object
print(OidcUnverifiedEmailResponse.to_json())

# convert the object into a dict
oidc_unverified_email_response_dict = oidc_unverified_email_response_instance.to_dict()
# create an instance of OidcUnverifiedEmailResponse from a dict
oidc_unverified_email_response_from_dict = OidcUnverifiedEmailResponse.from_dict(oidc_unverified_email_response_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


