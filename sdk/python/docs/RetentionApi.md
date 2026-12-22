# pulsegrid_sdk.RetentionApi

All URIs are relative to *http://localhost*

Method | HTTP request | Description
------------- | ------------- | -------------
[**get_retention_settings_api_v1_retention_settings_get**](RetentionApi.md#get_retention_settings_api_v1_retention_settings_get) | **GET** /api/v1/retention/settings | Get Retention Settings
[**patch_retention_settings_api_v1_retention_settings_patch**](RetentionApi.md#patch_retention_settings_api_v1_retention_settings_patch) | **PATCH** /api/v1/retention/settings | Patch Retention Settings


# **get_retention_settings_api_v1_retention_settings_get**
> OrgRetentionSettingsRead get_retention_settings_api_v1_retention_settings_get()

Get Retention Settings

Stored windows plus effective (global-default-resolved) values.

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.org_retention_settings_read import OrgRetentionSettingsRead
from pulsegrid_sdk.rest import ApiException
from pprint import pprint

# Defining the host is optional and defaults to http://localhost
# See configuration.py for a list of all supported configuration parameters.
configuration = pulsegrid_sdk.Configuration(
    host = "http://localhost"
)

# The client must configure the authentication and authorization parameters
# in accordance with the API server security policy.
# Examples for each auth method are provided below, use the example that
# satisfies your auth use case.

# Configure API key authorization: APIKeyHeader
configuration.api_key['APIKeyHeader'] = os.environ["API_KEY"]

# Uncomment below to setup prefix (e.g. Bearer) for API key, if needed
# configuration.api_key_prefix['APIKeyHeader'] = 'Bearer'

configuration.access_token = os.environ["ACCESS_TOKEN"]

# Enter a context with an instance of the API client
with pulsegrid_sdk.ApiClient(configuration) as api_client:
    # Create an instance of the API class
    api_instance = pulsegrid_sdk.RetentionApi(api_client)

    try:
        # Get Retention Settings
        api_response = api_instance.get_retention_settings_api_v1_retention_settings_get()
        print("The response of RetentionApi->get_retention_settings_api_v1_retention_settings_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling RetentionApi->get_retention_settings_api_v1_retention_settings_get: %s\n" % e)
```



### Parameters

This endpoint does not need any parameter.

### Return type

[**OrgRetentionSettingsRead**](OrgRetentionSettingsRead.md)

### Authorization

[APIKeyHeader](../README.md#APIKeyHeader), [OAuth2PasswordBearer](../README.md#OAuth2PasswordBearer)

### HTTP request headers

 - **Content-Type**: Not defined
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**200** | Successful Response |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **patch_retention_settings_api_v1_retention_settings_patch**
> OrgRetentionSettingsRead patch_retention_settings_api_v1_retention_settings_patch(org_retention_settings_patch_request)

Patch Retention Settings

Partial update; explicit null resets a window to inherit.

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.org_retention_settings_patch_request import OrgRetentionSettingsPatchRequest
from pulsegrid_sdk.models.org_retention_settings_read import OrgRetentionSettingsRead
from pulsegrid_sdk.rest import ApiException
from pprint import pprint

# Defining the host is optional and defaults to http://localhost
# See configuration.py for a list of all supported configuration parameters.
configuration = pulsegrid_sdk.Configuration(
    host = "http://localhost"
)

# The client must configure the authentication and authorization parameters
# in accordance with the API server security policy.
# Examples for each auth method are provided below, use the example that
# satisfies your auth use case.

# Configure API key authorization: APIKeyHeader
configuration.api_key['APIKeyHeader'] = os.environ["API_KEY"]

# Uncomment below to setup prefix (e.g. Bearer) for API key, if needed
# configuration.api_key_prefix['APIKeyHeader'] = 'Bearer'

configuration.access_token = os.environ["ACCESS_TOKEN"]

# Enter a context with an instance of the API client
with pulsegrid_sdk.ApiClient(configuration) as api_client:
    # Create an instance of the API class
    api_instance = pulsegrid_sdk.RetentionApi(api_client)
    org_retention_settings_patch_request = pulsegrid_sdk.OrgRetentionSettingsPatchRequest() # OrgRetentionSettingsPatchRequest | 

    try:
        # Patch Retention Settings
        api_response = api_instance.patch_retention_settings_api_v1_retention_settings_patch(org_retention_settings_patch_request)
        print("The response of RetentionApi->patch_retention_settings_api_v1_retention_settings_patch:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling RetentionApi->patch_retention_settings_api_v1_retention_settings_patch: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **org_retention_settings_patch_request** | [**OrgRetentionSettingsPatchRequest**](OrgRetentionSettingsPatchRequest.md)|  | 

### Return type

[**OrgRetentionSettingsRead**](OrgRetentionSettingsRead.md)

### Authorization

[APIKeyHeader](../README.md#APIKeyHeader), [OAuth2PasswordBearer](../README.md#OAuth2PasswordBearer)

### HTTP request headers

 - **Content-Type**: application/json
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**200** | Successful Response |  -  |
**422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

