# OidcCallbackRequest


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**code** | **str** |  | 
**state** | **str** |  | 

## Example

```python
from pulsegrid_sdk.models.oidc_callback_request import OidcCallbackRequest

# TODO update the JSON string below
json = "{}"
# create an instance of OidcCallbackRequest from a JSON string
oidc_callback_request_instance = OidcCallbackRequest.from_json(json)
# print the JSON string representation of the object
print(OidcCallbackRequest.to_json())

# convert the object into a dict
oidc_callback_request_dict = oidc_callback_request_instance.to_dict()
# create an instance of OidcCallbackRequest from a dict
oidc_callback_request_from_dict = OidcCallbackRequest.from_dict(oidc_callback_request_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


