# OidcProviderListResponse


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**items** | [**List[OidcProviderRead]**](OidcProviderRead.md) |  | 
**limit** | **int** |  | 
**offset** | **int** |  | 
**total** | **int** |  | 

## Example

```python
from pulsegrid_sdk.models.oidc_provider_list_response import OidcProviderListResponse

# TODO update the JSON string below
json = "{}"
# create an instance of OidcProviderListResponse from a JSON string
oidc_provider_list_response_instance = OidcProviderListResponse.from_json(json)
# print the JSON string representation of the object
print(OidcProviderListResponse.to_json())

# convert the object into a dict
oidc_provider_list_response_dict = oidc_provider_list_response_instance.to_dict()
# create an instance of OidcProviderListResponse from a dict
oidc_provider_list_response_from_dict = OidcProviderListResponse.from_dict(oidc_provider_list_response_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


