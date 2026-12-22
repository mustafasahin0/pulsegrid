# OidcProviderRead

Admin read form — never carries the client secret.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**client_id** | **str** |  | 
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
from pulsegrid_sdk.models.oidc_provider_read import OidcProviderRead

# TODO update the JSON string below
json = "{}"
# create an instance of OidcProviderRead from a JSON string
oidc_provider_read_instance = OidcProviderRead.from_json(json)
# print the JSON string representation of the object
print(OidcProviderRead.to_json())

# convert the object into a dict
oidc_provider_read_dict = oidc_provider_read_instance.to_dict()
# create an instance of OidcProviderRead from a dict
oidc_provider_read_from_dict = OidcProviderRead.from_dict(oidc_provider_read_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


