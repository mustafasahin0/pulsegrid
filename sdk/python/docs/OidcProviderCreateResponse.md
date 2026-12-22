# OidcProviderCreateResponse

Create (and rotation) response — the ONLY form carrying the secret.  ``client_secret`` is returned exactly once, here. Subsequent reads omit it entirely; only ``has_client_secret`` is exposed.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**client_id** | **str** |  | 
**client_secret** | **str** |  | 
**created_at** | **datetime** |  | 
**discovery_verified_at** | **datetime** |  | [optional] 
**display_name** | **str** |  | 
**enabled** | **bool** |  | 
**has_client_secret** | **bool** |  | [optional] [default to True]
**id** | **int** |  | 
**issuer_url** | **str** |  | 
**org_id** | **int** |  | 
**scopes** | **str** |  | 
**slug** | **str** |  | 
**updated_at** | **datetime** |  | 

## Example

```python
from pulsegrid_sdk.models.oidc_provider_create_response import OidcProviderCreateResponse

# TODO update the JSON string below
json = "{}"
# create an instance of OidcProviderCreateResponse from a JSON string
oidc_provider_create_response_instance = OidcProviderCreateResponse.from_json(json)
# print the JSON string representation of the object
print(OidcProviderCreateResponse.to_json())

# convert the object into a dict
oidc_provider_create_response_dict = oidc_provider_create_response_instance.to_dict()
# create an instance of OidcProviderCreateResponse from a dict
oidc_provider_create_response_from_dict = OidcProviderCreateResponse.from_dict(oidc_provider_create_response_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


