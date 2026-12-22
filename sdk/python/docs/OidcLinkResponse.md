# OidcLinkResponse


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**status** | **str** |  | [optional] [default to 'linked']

## Example

```python
from pulsegrid_sdk.models.oidc_link_response import OidcLinkResponse

# TODO update the JSON string below
json = "{}"
# create an instance of OidcLinkResponse from a JSON string
oidc_link_response_instance = OidcLinkResponse.from_json(json)
# print the JSON string representation of the object
print(OidcLinkResponse.to_json())

# convert the object into a dict
oidc_link_response_dict = oidc_link_response_instance.to_dict()
# create an instance of OidcLinkResponse from a dict
oidc_link_response_from_dict = OidcLinkResponse.from_dict(oidc_link_response_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


