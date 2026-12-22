# pulsegrid_sdk.SearchApi

All URIs are relative to *http://localhost*

Method | HTTP request | Description
------------- | ------------- | -------------
[**create_saved_search_api_v1_search_saved_post**](SearchApi.md#create_saved_search_api_v1_search_saved_post) | **POST** /api/v1/search/saved | Create Saved Search
[**delete_saved_search_api_v1_search_saved_saved_id_delete**](SearchApi.md#delete_saved_search_api_v1_search_saved_saved_id_delete) | **DELETE** /api/v1/search/saved/{saved_id} | Delete Saved Search
[**get_saved_search_api_v1_search_saved_saved_id_get**](SearchApi.md#get_saved_search_api_v1_search_saved_saved_id_get) | **GET** /api/v1/search/saved/{saved_id} | Get Saved Search
[**global_search_api_v1_search_get**](SearchApi.md#global_search_api_v1_search_get) | **GET** /api/v1/search | Global Search
[**list_saved_searches_api_v1_search_saved_get**](SearchApi.md#list_saved_searches_api_v1_search_saved_get) | **GET** /api/v1/search/saved | List Saved Searches
[**update_saved_search_api_v1_search_saved_saved_id_patch**](SearchApi.md#update_saved_search_api_v1_search_saved_saved_id_patch) | **PATCH** /api/v1/search/saved/{saved_id} | Update Saved Search


# **create_saved_search_api_v1_search_saved_post**
> SavedSearchRead create_saved_search_api_v1_search_saved_post(saved_search_create_request)

Create Saved Search

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.saved_search_create_request import SavedSearchCreateRequest
from pulsegrid_sdk.models.saved_search_read import SavedSearchRead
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
    api_instance = pulsegrid_sdk.SearchApi(api_client)
    saved_search_create_request = pulsegrid_sdk.SavedSearchCreateRequest() # SavedSearchCreateRequest | 

    try:
        # Create Saved Search
        api_response = api_instance.create_saved_search_api_v1_search_saved_post(saved_search_create_request)
        print("The response of SearchApi->create_saved_search_api_v1_search_saved_post:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling SearchApi->create_saved_search_api_v1_search_saved_post: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **saved_search_create_request** | [**SavedSearchCreateRequest**](SavedSearchCreateRequest.md)|  | 

### Return type

[**SavedSearchRead**](SavedSearchRead.md)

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

# **delete_saved_search_api_v1_search_saved_saved_id_delete**
> delete_saved_search_api_v1_search_saved_saved_id_delete(saved_id)

Delete Saved Search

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
    api_instance = pulsegrid_sdk.SearchApi(api_client)
    saved_id = 56 # int | 

    try:
        # Delete Saved Search
        api_instance.delete_saved_search_api_v1_search_saved_saved_id_delete(saved_id)
    except Exception as e:
        print("Exception when calling SearchApi->delete_saved_search_api_v1_search_saved_saved_id_delete: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **saved_id** | **int**|  | 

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

# **get_saved_search_api_v1_search_saved_saved_id_get**
> SavedSearchRead get_saved_search_api_v1_search_saved_saved_id_get(saved_id)

Get Saved Search

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.saved_search_read import SavedSearchRead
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
    api_instance = pulsegrid_sdk.SearchApi(api_client)
    saved_id = 56 # int | 

    try:
        # Get Saved Search
        api_response = api_instance.get_saved_search_api_v1_search_saved_saved_id_get(saved_id)
        print("The response of SearchApi->get_saved_search_api_v1_search_saved_saved_id_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling SearchApi->get_saved_search_api_v1_search_saved_saved_id_get: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **saved_id** | **int**|  | 

### Return type

[**SavedSearchRead**](SavedSearchRead.md)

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

# **global_search_api_v1_search_get**
> GlobalSearchResponse global_search_api_v1_search_get(q, types=types)

Global Search

Case-insensitive, org-scoped search grouped by entity type.

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.global_search_response import GlobalSearchResponse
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
    api_instance = pulsegrid_sdk.SearchApi(api_client)
    q = 'q_example' # str | 
    types = 'types_example' # str |  (optional)

    try:
        # Global Search
        api_response = api_instance.global_search_api_v1_search_get(q, types=types)
        print("The response of SearchApi->global_search_api_v1_search_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling SearchApi->global_search_api_v1_search_get: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **q** | **str**|  | 
 **types** | **str**|  | [optional] 

### Return type

[**GlobalSearchResponse**](GlobalSearchResponse.md)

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

# **list_saved_searches_api_v1_search_saved_get**
> List[SavedSearchRead] list_saved_searches_api_v1_search_saved_get()

List Saved Searches

The caller's saved queries — alphabetical by name.

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.saved_search_read import SavedSearchRead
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
    api_instance = pulsegrid_sdk.SearchApi(api_client)

    try:
        # List Saved Searches
        api_response = api_instance.list_saved_searches_api_v1_search_saved_get()
        print("The response of SearchApi->list_saved_searches_api_v1_search_saved_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling SearchApi->list_saved_searches_api_v1_search_saved_get: %s\n" % e)
```



### Parameters

This endpoint does not need any parameter.

### Return type

[**List[SavedSearchRead]**](SavedSearchRead.md)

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

# **update_saved_search_api_v1_search_saved_saved_id_patch**
> SavedSearchRead update_saved_search_api_v1_search_saved_saved_id_patch(saved_id, saved_search_patch_request)

Update Saved Search

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.saved_search_patch_request import SavedSearchPatchRequest
from pulsegrid_sdk.models.saved_search_read import SavedSearchRead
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
    api_instance = pulsegrid_sdk.SearchApi(api_client)
    saved_id = 56 # int | 
    saved_search_patch_request = pulsegrid_sdk.SavedSearchPatchRequest() # SavedSearchPatchRequest | 

    try:
        # Update Saved Search
        api_response = api_instance.update_saved_search_api_v1_search_saved_saved_id_patch(saved_id, saved_search_patch_request)
        print("The response of SearchApi->update_saved_search_api_v1_search_saved_saved_id_patch:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling SearchApi->update_saved_search_api_v1_search_saved_saved_id_patch: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **saved_id** | **int**|  | 
 **saved_search_patch_request** | [**SavedSearchPatchRequest**](SavedSearchPatchRequest.md)|  | 

### Return type

[**SavedSearchRead**](SavedSearchRead.md)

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

