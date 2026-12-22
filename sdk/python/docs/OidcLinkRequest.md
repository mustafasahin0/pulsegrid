# OidcLinkRequest


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**link_token** | **str** |  | 

## Example

```python
from pulsegrid_sdk.models.oidc_link_request import OidcLinkRequest

# TODO update the JSON string below
json = "{}"
# create an instance of OidcLinkRequest from a JSON string
oidc_link_request_instance = OidcLinkRequest.from_json(json)
# print the JSON string representation of the object
print(OidcLinkRequest.to_json())

# convert the object into a dict
oidc_link_request_dict = oidc_link_request_instance.to_dict()
# create an instance of OidcLinkRequest from a dict
oidc_link_request_from_dict = OidcLinkRequest.from_dict(oidc_link_request_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


