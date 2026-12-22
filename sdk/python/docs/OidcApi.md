# pulsegrid_sdk.OidcApi

All URIs are relative to *http://localhost*

Method | HTTP request | Description
------------- | ------------- | -------------
[**create_provider_api_v1_oidc_providers_post**](OidcApi.md#create_provider_api_v1_oidc_providers_post) | **POST** /api/v1/oidc-providers | Create Provider
[**delete_provider_api_v1_oidc_providers_provider_id_delete**](OidcApi.md#delete_provider_api_v1_oidc_providers_provider_id_delete) | **DELETE** /api/v1/oidc-providers/{provider_id} | Delete Provider
[**get_provider_api_v1_oidc_providers_provider_id_get**](OidcApi.md#get_provider_api_v1_oidc_providers_provider_id_get) | **GET** /api/v1/oidc-providers/{provider_id} | Get Provider
[**list_providers_api_v1_oidc_providers_get**](OidcApi.md#list_providers_api_v1_oidc_providers_get) | **GET** /api/v1/oidc-providers | List Providers
[**test_provider_api_v1_oidc_providers_provider_id_test_post**](OidcApi.md#test_provider_api_v1_oidc_providers_provider_id_test_post) | **POST** /api/v1/oidc-providers/{provider_id}/test | Test Provider
[**update_provider_api_v1_oidc_providers_provider_id_patch**](OidcApi.md#update_provider_api_v1_oidc_providers_provider_id_patch) | **PATCH** /api/v1/oidc-providers/{provider_id} | Update Provider


# **create_provider_api_v1_oidc_providers_post**
> OidcProviderCreateResponse create_provider_api_v1_oidc_providers_post(oidc_provider_create)

Create Provider

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.oidc_provider_create import OidcProviderCreate
from pulsegrid_sdk.models.oidc_provider_create_response import OidcProviderCreateResponse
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
    api_instance = pulsegrid_sdk.OidcApi(api_client)
    oidc_provider_create = pulsegrid_sdk.OidcProviderCreate() # OidcProviderCreate | 

    try:
        # Create Provider
        api_response = api_instance.create_provider_api_v1_oidc_providers_post(oidc_provider_create)
        print("The response of OidcApi->create_provider_api_v1_oidc_providers_post:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling OidcApi->create_provider_api_v1_oidc_providers_post: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **oidc_provider_create** | [**OidcProviderCreate**](OidcProviderCreate.md)|  | 

### Return type

[**OidcProviderCreateResponse**](OidcProviderCreateResponse.md)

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

# **delete_provider_api_v1_oidc_providers_provider_id_delete**
> delete_provider_api_v1_oidc_providers_provider_id_delete(provider_id)

Delete Provider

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
    api_instance = pulsegrid_sdk.OidcApi(api_client)
    provider_id = 56 # int | 

    try:
        # Delete Provider
        api_instance.delete_provider_api_v1_oidc_providers_provider_id_delete(provider_id)
    except Exception as e:
        print("Exception when calling OidcApi->delete_provider_api_v1_oidc_providers_provider_id_delete: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **provider_id** | **int**|  | 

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

# **get_provider_api_v1_oidc_providers_provider_id_get**
> OidcProviderRead get_provider_api_v1_oidc_providers_provider_id_get(provider_id)

Get Provider

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.oidc_provider_read import OidcProviderRead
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
    api_instance = pulsegrid_sdk.OidcApi(api_client)
    provider_id = 56 # int | 

    try:
        # Get Provider
        api_response = api_instance.get_provider_api_v1_oidc_providers_provider_id_get(provider_id)
        print("The response of OidcApi->get_provider_api_v1_oidc_providers_provider_id_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling OidcApi->get_provider_api_v1_oidc_providers_provider_id_get: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **provider_id** | **int**|  | 

### Return type

[**OidcProviderRead**](OidcProviderRead.md)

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

# **list_providers_api_v1_oidc_providers_get**
> OidcProviderListResponse list_providers_api_v1_oidc_providers_get(limit=limit, offset=offset)

List Providers

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.oidc_provider_list_response import OidcProviderListResponse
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
    api_instance = pulsegrid_sdk.OidcApi(api_client)
    limit = 50 # int |  (optional) (default to 50)
    offset = 0 # int |  (optional) (default to 0)

    try:
        # List Providers
        api_response = api_instance.list_providers_api_v1_oidc_providers_get(limit=limit, offset=offset)
        print("The response of OidcApi->list_providers_api_v1_oidc_providers_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling OidcApi->list_providers_api_v1_oidc_providers_get: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **limit** | **int**|  | [optional] [default to 50]
 **offset** | **int**|  | [optional] [default to 0]

### Return type

[**OidcProviderListResponse**](OidcProviderListResponse.md)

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

# **test_provider_api_v1_oidc_providers_provider_id_test_post**
> OidcProviderTestResult test_provider_api_v1_oidc_providers_provider_id_test_post(provider_id)

Test Provider

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.oidc_provider_test_result import OidcProviderTestResult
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
    api_instance = pulsegrid_sdk.OidcApi(api_client)
    provider_id = 56 # int | 

    try:
        # Test Provider
        api_response = api_instance.test_provider_api_v1_oidc_providers_provider_id_test_post(provider_id)
        print("The response of OidcApi->test_provider_api_v1_oidc_providers_provider_id_test_post:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling OidcApi->test_provider_api_v1_oidc_providers_provider_id_test_post: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **provider_id** | **int**|  | 

### Return type

[**OidcProviderTestResult**](OidcProviderTestResult.md)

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

# **update_provider_api_v1_oidc_providers_provider_id_patch**
> OidcProviderRead update_provider_api_v1_oidc_providers_provider_id_patch(provider_id, oidc_provider_update)

Update Provider

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.oidc_provider_read import OidcProviderRead
from pulsegrid_sdk.models.oidc_provider_update import OidcProviderUpdate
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
    api_instance = pulsegrid_sdk.OidcApi(api_client)
    provider_id = 56 # int | 
    oidc_provider_update = pulsegrid_sdk.OidcProviderUpdate() # OidcProviderUpdate | 

    try:
        # Update Provider
        api_response = api_instance.update_provider_api_v1_oidc_providers_provider_id_patch(provider_id, oidc_provider_update)
        print("The response of OidcApi->update_provider_api_v1_oidc_providers_provider_id_patch:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling OidcApi->update_provider_api_v1_oidc_providers_provider_id_patch: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **provider_id** | **int**|  | 
 **oidc_provider_update** | [**OidcProviderUpdate**](OidcProviderUpdate.md)|  | 

### Return type

[**OidcProviderRead**](OidcProviderRead.md)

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

