# LoginChallengeResponse

Password verified, second factor still required (no tokens issued).

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**challenge_token** | **str** |  | 
**expires_in** | **int** |  | 
**mfa_required** | **bool** |  | [optional] [default to True]

## Example

```python
from pulsegrid_sdk.models.login_challenge_response import LoginChallengeResponse

# TODO update the JSON string below
json = "{}"
# create an instance of LoginChallengeResponse from a JSON string
login_challenge_response_instance = LoginChallengeResponse.from_json(json)
# print the JSON string representation of the object
print(LoginChallengeResponse.to_json())

# convert the object into a dict
login_challenge_response_dict = login_challenge_response_instance.to_dict()
# create an instance of LoginChallengeResponse from a dict
login_challenge_response_from_dict = LoginChallengeResponse.from_dict(login_challenge_response_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


