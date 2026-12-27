# OidcProviderCreateResponse


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**client_id** | **str** |  | 
**created_at** | **datetime** |  | 
**discovery_verified_at** | **datetime** |  | [optional] 
**display_name** | **str** |  | 
**enabled** | **bool** |  | 
**has_client_secret** | **bool** |  | 
**id** | **int** |  | 
**issuer_url** | **str** |  | 
**org_id** | **int** |  | 
**scopes** | **str** |  | 
**slug** | **str** |  | 
**updated_at** | **datetime** |  | 
**client_secret** | **str** | Shown exactly once, on create. Never exposed on reads. | 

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


