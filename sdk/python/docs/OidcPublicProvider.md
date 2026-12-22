# OidcPublicProvider

Unauthenticated login-page listing: enabled providers only.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**display_name** | **str** |  | 
**org_slug** | **str** |  | 
**provider_slug** | **str** |  | 

## Example

```python
from pulsegrid_sdk.models.oidc_public_provider import OidcPublicProvider

# TODO update the JSON string below
json = "{}"
# create an instance of OidcPublicProvider from a JSON string
oidc_public_provider_instance = OidcPublicProvider.from_json(json)
# print the JSON string representation of the object
print(OidcPublicProvider.to_json())

# convert the object into a dict
oidc_public_provider_dict = oidc_public_provider_instance.to_dict()
# create an instance of OidcPublicProvider from a dict
oidc_public_provider_from_dict = OidcPublicProvider.from_dict(oidc_public_provider_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


