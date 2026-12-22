# pulsegrid_sdk.SlosApi

All URIs are relative to *http://localhost*

Method | HTTP request | Description
------------- | ------------- | -------------
[**create_slo_api_v1_slos_post**](SlosApi.md#create_slo_api_v1_slos_post) | **POST** /api/v1/slos | Create Slo
[**delete_slo_api_v1_slos_slo_id_delete**](SlosApi.md#delete_slo_api_v1_slos_slo_id_delete) | **DELETE** /api/v1/slos/{slo_id} | Delete Slo
[**list_slos_api_v1_slos_get**](SlosApi.md#list_slos_api_v1_slos_get) | **GET** /api/v1/slos | List Slos
[**update_slo_api_v1_slos_slo_id_patch**](SlosApi.md#update_slo_api_v1_slos_slo_id_patch) | **PATCH** /api/v1/slos/{slo_id} | Update Slo


# **create_slo_api_v1_slos_post**
> SloTargetRead create_slo_api_v1_slos_post(slo_target_create_request)

Create Slo

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.slo_target_create_request import SloTargetCreateRequest
from pulsegrid_sdk.models.slo_target_read import SloTargetRead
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
    api_instance = pulsegrid_sdk.SlosApi(api_client)
    slo_target_create_request = pulsegrid_sdk.SloTargetCreateRequest() # SloTargetCreateRequest | 

    try:
        # Create Slo
        api_response = api_instance.create_slo_api_v1_slos_post(slo_target_create_request)
        print("The response of SlosApi->create_slo_api_v1_slos_post:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling SlosApi->create_slo_api_v1_slos_post: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **slo_target_create_request** | [**SloTargetCreateRequest**](SloTargetCreateRequest.md)|  | 

### Return type

[**SloTargetRead**](SloTargetRead.md)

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

# **delete_slo_api_v1_slos_slo_id_delete**
> delete_slo_api_v1_slos_slo_id_delete(slo_id)

Delete Slo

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
    api_instance = pulsegrid_sdk.SlosApi(api_client)
    slo_id = 56 # int | 

    try:
        # Delete Slo
        api_instance.delete_slo_api_v1_slos_slo_id_delete(slo_id)
    except Exception as e:
        print("Exception when calling SlosApi->delete_slo_api_v1_slos_slo_id_delete: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **slo_id** | **int**|  | 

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

# **list_slos_api_v1_slos_get**
> List[SloTargetRead] list_slos_api_v1_slos_get()

List Slos

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.slo_target_read import SloTargetRead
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
    api_instance = pulsegrid_sdk.SlosApi(api_client)

    try:
        # List Slos
        api_response = api_instance.list_slos_api_v1_slos_get()
        print("The response of SlosApi->list_slos_api_v1_slos_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling SlosApi->list_slos_api_v1_slos_get: %s\n" % e)
```



### Parameters

This endpoint does not need any parameter.

### Return type

[**List[SloTargetRead]**](SloTargetRead.md)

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

# **update_slo_api_v1_slos_slo_id_patch**
> SloTargetRead update_slo_api_v1_slos_slo_id_patch(slo_id, slo_target_update_request)

Update Slo

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.slo_target_read import SloTargetRead
from pulsegrid_sdk.models.slo_target_update_request import SloTargetUpdateRequest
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
    api_instance = pulsegrid_sdk.SlosApi(api_client)
    slo_id = 56 # int | 
    slo_target_update_request = pulsegrid_sdk.SloTargetUpdateRequest() # SloTargetUpdateRequest | 

    try:
        # Update Slo
        api_response = api_instance.update_slo_api_v1_slos_slo_id_patch(slo_id, slo_target_update_request)
        print("The response of SlosApi->update_slo_api_v1_slos_slo_id_patch:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling SlosApi->update_slo_api_v1_slos_slo_id_patch: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **slo_id** | **int**|  | 
 **slo_target_update_request** | [**SloTargetUpdateRequest**](SloTargetUpdateRequest.md)|  | 

### Return type

[**SloTargetRead**](SloTargetRead.md)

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

