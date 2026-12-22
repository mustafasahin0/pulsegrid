# OidcLoginChallengeResponse


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**challenge_token** | **str** |  | 
**expires_in** | **int** |  | 
**status** | **str** |  | [optional] [default to 'login_challenge']

## Example

```python
from pulsegrid_sdk.models.oidc_login_challenge_response import OidcLoginChallengeResponse

# TODO update the JSON string below
json = "{}"
# create an instance of OidcLoginChallengeResponse from a JSON string
oidc_login_challenge_response_instance = OidcLoginChallengeResponse.from_json(json)
# print the JSON string representation of the object
print(OidcLoginChallengeResponse.to_json())

# convert the object into a dict
oidc_login_challenge_response_dict = oidc_login_challenge_response_instance.to_dict()
# create an instance of OidcLoginChallengeResponse from a dict
oidc_login_challenge_response_from_dict = OidcLoginChallengeResponse.from_dict(oidc_login_challenge_response_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


