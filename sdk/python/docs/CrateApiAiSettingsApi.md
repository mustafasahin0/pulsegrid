# pulsegrid_sdk.CrateApiAiSettingsApi

All URIs are relative to *http://localhost*

Method | HTTP request | Description
------------- | ------------- | -------------
[**clear_ai_byok_key**](CrateApiAiSettingsApi.md#clear_ai_byok_key) | **DELETE** /api/v1/ai-settings/byok | 
[**get_ai_settings**](CrateApiAiSettingsApi.md#get_ai_settings) | **GET** /api/v1/ai-settings | 
[**set_ai_byok_key**](CrateApiAiSettingsApi.md#set_ai_byok_key) | **POST** /api/v1/ai-settings/byok | 
[**update_ai_settings**](CrateApiAiSettingsApi.md#update_ai_settings) | **PATCH** /api/v1/ai-settings | 


# **clear_ai_byok_key**
> AiByokStatus clear_ai_byok_key()

### Example

* Bearer (JWT) Authentication (bearer_auth):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.ai_byok_status import AiByokStatus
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

# Configure Bearer authorization (JWT): bearer_auth
configuration = pulsegrid_sdk.Configuration(
    access_token = os.environ["BEARER_TOKEN"]
)

# Enter a context with an instance of the API client
with pulsegrid_sdk.ApiClient(configuration) as api_client:
    # Create an instance of the API class
    api_instance = pulsegrid_sdk.CrateApiAiSettingsApi(api_client)

    try:
        api_response = api_instance.clear_ai_byok_key()
        print("The response of CrateApiAiSettingsApi->clear_ai_byok_key:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CrateApiAiSettingsApi->clear_ai_byok_key: %s\n" % e)
```



### Parameters

This endpoint does not need any parameter.

### Return type

[**AiByokStatus**](AiByokStatus.md)

### Authorization

[bearer_auth](../README.md#bearer_auth)

### HTTP request headers

 - **Content-Type**: Not defined
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**200** | BYOK key cleared |  -  |
**403** | Requires human owner/admin |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **get_ai_settings**
> AiSettingsRead get_ai_settings()

### Example

* Api Key Authentication (ApiKeyHeader):
* Bearer (JWT) Authentication (bearer_auth):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.ai_settings_read import AiSettingsRead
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

# Configure API key authorization: ApiKeyHeader
configuration.api_key['ApiKeyHeader'] = os.environ["API_KEY"]

# Uncomment below to setup prefix (e.g. Bearer) for API key, if needed
# configuration.api_key_prefix['ApiKeyHeader'] = 'Bearer'

# Configure Bearer authorization (JWT): bearer_auth
configuration = pulsegrid_sdk.Configuration(
    access_token = os.environ["BEARER_TOKEN"]
)

# Enter a context with an instance of the API client
with pulsegrid_sdk.ApiClient(configuration) as api_client:
    # Create an instance of the API class
    api_instance = pulsegrid_sdk.CrateApiAiSettingsApi(api_client)

    try:
        api_response = api_instance.get_ai_settings()
        print("The response of CrateApiAiSettingsApi->get_ai_settings:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CrateApiAiSettingsApi->get_ai_settings: %s\n" % e)
```



### Parameters

This endpoint does not need any parameter.

### Return type

[**AiSettingsRead**](AiSettingsRead.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

 - **Content-Type**: Not defined
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**200** | AI settings for the current org |  -  |
**401** | Unauthorized |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **set_ai_byok_key**
> AiByokStatus set_ai_byok_key(body)

### Example

* Bearer (JWT) Authentication (bearer_auth):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.ai_byok_status import AiByokStatus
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

# Configure Bearer authorization (JWT): bearer_auth
configuration = pulsegrid_sdk.Configuration(
    access_token = os.environ["BEARER_TOKEN"]
)

# Enter a context with an instance of the API client
with pulsegrid_sdk.ApiClient(configuration) as api_client:
    # Create an instance of the API class
    api_instance = pulsegrid_sdk.CrateApiAiSettingsApi(api_client)
    body = None # object | BYOK API key (stored hash-only, never returned again)

    try:
        api_response = api_instance.set_ai_byok_key(body)
        print("The response of CrateApiAiSettingsApi->set_ai_byok_key:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CrateApiAiSettingsApi->set_ai_byok_key: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **body** | **object**| BYOK API key (stored hash-only, never returned again) | 

### Return type

[**AiByokStatus**](AiByokStatus.md)

### Authorization

[bearer_auth](../README.md#bearer_auth)

### HTTP request headers

 - **Content-Type**: application/json
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**200** | BYOK key stored |  -  |
**403** | Requires human owner/admin |  -  |
**422** | Validation error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **update_ai_settings**
> AiSettingsRead update_ai_settings(body)

### Example

* Bearer (JWT) Authentication (bearer_auth):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.ai_settings_read import AiSettingsRead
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

# Configure Bearer authorization (JWT): bearer_auth
configuration = pulsegrid_sdk.Configuration(
    access_token = os.environ["BEARER_TOKEN"]
)

# Enter a context with an instance of the API client
with pulsegrid_sdk.ApiClient(configuration) as api_client:
    # Create an instance of the API class
    api_instance = pulsegrid_sdk.CrateApiAiSettingsApi(api_client)
    body = None # object | Partial AI settings update

    try:
        api_response = api_instance.update_ai_settings(body)
        print("The response of CrateApiAiSettingsApi->update_ai_settings:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CrateApiAiSettingsApi->update_ai_settings: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **body** | **object**| Partial AI settings update | 

### Return type

[**AiSettingsRead**](AiSettingsRead.md)

### Authorization

[bearer_auth](../README.md#bearer_auth)

### HTTP request headers

 - **Content-Type**: application/json
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**200** | Updated AI settings |  -  |
**403** | Requires human owner/admin |  -  |
**422** | Validation error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

