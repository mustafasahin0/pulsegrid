# ResponseLoginApiV1AuthLoginPost


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**access_token** | **str** |  | 
**refresh_token** | **str** |  | 
**token_type** | **str** |  | [optional] [default to 'bearer']
**challenge_token** | **str** |  | 
**expires_in** | **int** |  | 
**mfa_required** | **bool** |  | [optional] [default to True]

## Example

```python
from pulsegrid_sdk.models.response_login_api_v1_auth_login_post import ResponseLoginApiV1AuthLoginPost

# TODO update the JSON string below
json = "{}"
# create an instance of ResponseLoginApiV1AuthLoginPost from a JSON string
response_login_api_v1_auth_login_post_instance = ResponseLoginApiV1AuthLoginPost.from_json(json)
# print the JSON string representation of the object
print(ResponseLoginApiV1AuthLoginPost.to_json())

# convert the object into a dict
response_login_api_v1_auth_login_post_dict = response_login_api_v1_auth_login_post_instance.to_dict()
# create an instance of ResponseLoginApiV1AuthLoginPost from a dict
response_login_api_v1_auth_login_post_from_dict = ResponseLoginApiV1AuthLoginPost.from_dict(response_login_api_v1_auth_login_post_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


