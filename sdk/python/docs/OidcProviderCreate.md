# OidcProviderCreate


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**client_id** | **str** |  | 
**client_secret** | **str** |  | 
**display_name** | **str** |  | 
**issuer_url** | **str** |  | 
**scopes** | **str** |  | [optional] [default to 'openid email profile']
**slug** | **str** |  | 

## Example

```python
from pulsegrid_sdk.models.oidc_provider_create import OidcProviderCreate

# TODO update the JSON string below
json = "{}"
# create an instance of OidcProviderCreate from a JSON string
oidc_provider_create_instance = OidcProviderCreate.from_json(json)
# print the JSON string representation of the object
print(OidcProviderCreate.to_json())

# convert the object into a dict
oidc_provider_create_dict = oidc_provider_create_instance.to_dict()
# create an instance of OidcProviderCreate from a dict
oidc_provider_create_from_dict = OidcProviderCreate.from_dict(oidc_provider_create_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


