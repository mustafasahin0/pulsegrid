# ResponseCallbackApiV1AuthOidcCallbackPost


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**access_token** | **str** |  | 
**refresh_token** | **str** |  | 
**status** | **str** |  | [optional] [default to 'unverified_email']
**token_type** | **str** |  | [optional] [default to 'bearer']
**expires_in** | **int** |  | 
**link_token** | **str** |  | 
**challenge_token** | **str** |  | 

## Example

```python
from pulsegrid_sdk.models.response_callback_api_v1_auth_oidc_callback_post import ResponseCallbackApiV1AuthOidcCallbackPost

# TODO update the JSON string below
json = "{}"
# create an instance of ResponseCallbackApiV1AuthOidcCallbackPost from a JSON string
response_callback_api_v1_auth_oidc_callback_post_instance = ResponseCallbackApiV1AuthOidcCallbackPost.from_json(json)
# print the JSON string representation of the object
print(ResponseCallbackApiV1AuthOidcCallbackPost.to_json())

# convert the object into a dict
response_callback_api_v1_auth_oidc_callback_post_dict = response_callback_api_v1_auth_oidc_callback_post_instance.to_dict()
# create an instance of ResponseCallbackApiV1AuthOidcCallbackPost from a dict
response_callback_api_v1_auth_oidc_callback_post_from_dict = ResponseCallbackApiV1AuthOidcCallbackPost.from_dict(response_callback_api_v1_auth_oidc_callback_post_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


