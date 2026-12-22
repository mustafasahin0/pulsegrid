# OidcAuthenticatedResponse


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**access_token** | **str** |  | 
**refresh_token** | **str** |  | 
**status** | **str** |  | [optional] [default to 'authenticated']
**token_type** | **str** |  | [optional] [default to 'bearer']

## Example

```python
from pulsegrid_sdk.models.oidc_authenticated_response import OidcAuthenticatedResponse

# TODO update the JSON string below
json = "{}"
# create an instance of OidcAuthenticatedResponse from a JSON string
oidc_authenticated_response_instance = OidcAuthenticatedResponse.from_json(json)
# print the JSON string representation of the object
print(OidcAuthenticatedResponse.to_json())

# convert the object into a dict
oidc_authenticated_response_dict = oidc_authenticated_response_instance.to_dict()
# create an instance of OidcAuthenticatedResponse from a dict
oidc_authenticated_response_from_dict = OidcAuthenticatedResponse.from_dict(oidc_authenticated_response_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


