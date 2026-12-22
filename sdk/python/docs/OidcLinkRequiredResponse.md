# OidcLinkRequiredResponse


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**expires_in** | **int** |  | 
**link_token** | **str** |  | 
**status** | **str** |  | [optional] [default to 'link_required']

## Example

```python
from pulsegrid_sdk.models.oidc_link_required_response import OidcLinkRequiredResponse

# TODO update the JSON string below
json = "{}"
# create an instance of OidcLinkRequiredResponse from a JSON string
oidc_link_required_response_instance = OidcLinkRequiredResponse.from_json(json)
# print the JSON string representation of the object
print(OidcLinkRequiredResponse.to_json())

# convert the object into a dict
oidc_link_required_response_dict = oidc_link_required_response_instance.to_dict()
# create an instance of OidcLinkRequiredResponse from a dict
oidc_link_required_response_from_dict = OidcLinkRequiredResponse.from_dict(oidc_link_required_response_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


