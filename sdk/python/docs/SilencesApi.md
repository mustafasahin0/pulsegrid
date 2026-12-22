# pulsegrid_sdk.SilencesApi

All URIs are relative to *http://localhost*

Method | HTTP request | Description
------------- | ------------- | -------------
[**create_silence_api_v1_silences_post**](SilencesApi.md#create_silence_api_v1_silences_post) | **POST** /api/v1/silences | Create Silence
[**delete_silence_api_v1_silences_silence_id_delete**](SilencesApi.md#delete_silence_api_v1_silences_silence_id_delete) | **DELETE** /api/v1/silences/{silence_id} | Delete Silence
[**expire_silence_api_v1_silences_silence_id_expire_post**](SilencesApi.md#expire_silence_api_v1_silences_silence_id_expire_post) | **POST** /api/v1/silences/{silence_id}/expire | Expire Silence
[**list_active_silences_api_v1_silences_active_get**](SilencesApi.md#list_active_silences_api_v1_silences_active_get) | **GET** /api/v1/silences/active | List Active Silences
[**list_silences_api_v1_silences_get**](SilencesApi.md#list_silences_api_v1_silences_get) | **GET** /api/v1/silences | List Silences
[**update_silence_api_v1_silences_silence_id_patch**](SilencesApi.md#update_silence_api_v1_silences_silence_id_patch) | **PATCH** /api/v1/silences/{silence_id} | Update Silence


# **create_silence_api_v1_silences_post**
> AlertSilenceRead create_silence_api_v1_silences_post(alert_silence_create_request)

Create Silence

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.alert_silence_create_request import AlertSilenceCreateRequest
from pulsegrid_sdk.models.alert_silence_read import AlertSilenceRead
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
    api_instance = pulsegrid_sdk.SilencesApi(api_client)
    alert_silence_create_request = pulsegrid_sdk.AlertSilenceCreateRequest() # AlertSilenceCreateRequest | 

    try:
        # Create Silence
        api_response = api_instance.create_silence_api_v1_silences_post(alert_silence_create_request)
        print("The response of SilencesApi->create_silence_api_v1_silences_post:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling SilencesApi->create_silence_api_v1_silences_post: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **alert_silence_create_request** | [**AlertSilenceCreateRequest**](AlertSilenceCreateRequest.md)|  | 

### Return type

[**AlertSilenceRead**](AlertSilenceRead.md)

### Authorization

[APIKeyHeader](../README.md#APIKeyHeader), [OAuth2PasswordBearer](../README.md#OAuth2PasswordBearer)

### HTTP request headers

 - **Content-Type**: application/json
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**201** | Successful Response |  -  |
**422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **delete_silence_api_v1_silences_silence_id_delete**
> delete_silence_api_v1_silences_silence_id_delete(silence_id)

Delete Silence

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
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
    api_instance = pulsegrid_sdk.SilencesApi(api_client)
    silence_id = 56 # int | 

    try:
        # Delete Silence
        api_instance.delete_silence_api_v1_silences_silence_id_delete(silence_id)
    except Exception as e:
        print("Exception when calling SilencesApi->delete_silence_api_v1_silences_silence_id_delete: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **silence_id** | **int**|  | 

### Return type

void (empty response body)

### Authorization

[APIKeyHeader](../README.md#APIKeyHeader), [OAuth2PasswordBearer](../README.md#OAuth2PasswordBearer)

### HTTP request headers

 - **Content-Type**: Not defined
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**204** | Successful Response |  -  |
**422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **expire_silence_api_v1_silences_silence_id_expire_post**
> AlertSilenceRead expire_silence_api_v1_silences_silence_id_expire_post(silence_id)

Expire Silence

Deactivate a silence early — stops suppressing immediately.

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.alert_silence_read import AlertSilenceRead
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
    api_instance = pulsegrid_sdk.SilencesApi(api_client)
    silence_id = 56 # int | 

    try:
        # Expire Silence
        api_response = api_instance.expire_silence_api_v1_silences_silence_id_expire_post(silence_id)
        print("The response of SilencesApi->expire_silence_api_v1_silences_silence_id_expire_post:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling SilencesApi->expire_silence_api_v1_silences_silence_id_expire_post: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **silence_id** | **int**|  | 

### Return type

[**AlertSilenceRead**](AlertSilenceRead.md)

### Authorization

[APIKeyHeader](../README.md#APIKeyHeader), [OAuth2PasswordBearer](../README.md#OAuth2PasswordBearer)

### HTTP request headers

 - **Content-Type**: Not defined
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**200** | Successful Response |  -  |
**422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **list_active_silences_api_v1_silences_active_get**
> List[AlertSilenceRead] list_active_silences_api_v1_silences_active_get()

List Active Silences

Silences suppressing right now: active and window covering ``now``.

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.alert_silence_read import AlertSilenceRead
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
    api_instance = pulsegrid_sdk.SilencesApi(api_client)

    try:
        # List Active Silences
        api_response = api_instance.list_active_silences_api_v1_silences_active_get()
        print("The response of SilencesApi->list_active_silences_api_v1_silences_active_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling SilencesApi->list_active_silences_api_v1_silences_active_get: %s\n" % e)
```



### Parameters

This endpoint does not need any parameter.

### Return type

[**List[AlertSilenceRead]**](AlertSilenceRead.md)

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

# **list_silences_api_v1_silences_get**
> List[AlertSilenceRead] list_silences_api_v1_silences_get()

List Silences

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.alert_silence_read import AlertSilenceRead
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
    api_instance = pulsegrid_sdk.SilencesApi(api_client)

    try:
        # List Silences
        api_response = api_instance.list_silences_api_v1_silences_get()
        print("The response of SilencesApi->list_silences_api_v1_silences_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling SilencesApi->list_silences_api_v1_silences_get: %s\n" % e)
```



### Parameters

This endpoint does not need any parameter.

### Return type

[**List[AlertSilenceRead]**](AlertSilenceRead.md)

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

# **update_silence_api_v1_silences_silence_id_patch**
> AlertSilenceRead update_silence_api_v1_silences_silence_id_patch(silence_id, alert_silence_patch_request)

Update Silence

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.alert_silence_patch_request import AlertSilencePatchRequest
from pulsegrid_sdk.models.alert_silence_read import AlertSilenceRead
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
    api_instance = pulsegrid_sdk.SilencesApi(api_client)
    silence_id = 56 # int | 
    alert_silence_patch_request = pulsegrid_sdk.AlertSilencePatchRequest() # AlertSilencePatchRequest | 

    try:
        # Update Silence
        api_response = api_instance.update_silence_api_v1_silences_silence_id_patch(silence_id, alert_silence_patch_request)
        print("The response of SilencesApi->update_silence_api_v1_silences_silence_id_patch:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling SilencesApi->update_silence_api_v1_silences_silence_id_patch: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **silence_id** | **int**|  | 
 **alert_silence_patch_request** | [**AlertSilencePatchRequest**](AlertSilencePatchRequest.md)|  | 

### Return type

[**AlertSilenceRead**](AlertSilenceRead.md)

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

