# OidcProviderUpdate

Partial update. ``slug`` is immutable (authorize URLs embed it).  ``client_secret`` omitted keeps the stored value; a new value rotates it. Submitting the masked sentinel (``********``) is rejected 422.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**client_id** | **str** |  | [optional] 
**client_secret** | **str** |  | [optional] 
**display_name** | **str** |  | [optional] 
**enabled** | **bool** |  | [optional] 
**issuer_url** | **str** |  | [optional] 
**scopes** | **str** |  | [optional] 

## Example

```python
from pulsegrid_sdk.models.oidc_provider_update import OidcProviderUpdate

# TODO update the JSON string below
json = "{}"
# create an instance of OidcProviderUpdate from a JSON string
oidc_provider_update_instance = OidcProviderUpdate.from_json(json)
# print the JSON string representation of the object
print(OidcProviderUpdate.to_json())

# convert the object into a dict
oidc_provider_update_dict = oidc_provider_update_instance.to_dict()
# create an instance of OidcProviderUpdate from a dict
oidc_provider_update_from_dict = OidcProviderUpdate.from_dict(oidc_provider_update_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


