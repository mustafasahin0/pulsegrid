# OidcProviderTestResult

Discovery-test result. A failed test is a result (HTTP 200), not an error; ``error`` is a sanitized reason enum, never a URL/body.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**authorization_endpoint_present** | **bool** |  | [optional] [default to False]
**discovery_verified_at** | **datetime** |  | [optional] 
**error** | **str** |  | [optional] 
**issuer** | **str** |  | [optional] 
**jwks_uri_present** | **bool** |  | [optional] [default to False]
**ok** | **bool** |  | 
**token_endpoint_present** | **bool** |  | [optional] [default to False]

## Example

```python
from pulsegrid_sdk.models.oidc_provider_test_result import OidcProviderTestResult

# TODO update the JSON string below
json = "{}"
# create an instance of OidcProviderTestResult from a JSON string
oidc_provider_test_result_instance = OidcProviderTestResult.from_json(json)
# print the JSON string representation of the object
print(OidcProviderTestResult.to_json())

# convert the object into a dict
oidc_provider_test_result_dict = oidc_provider_test_result_instance.to_dict()
# create an instance of OidcProviderTestResult from a dict
oidc_provider_test_result_from_dict = OidcProviderTestResult.from_dict(oidc_provider_test_result_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


