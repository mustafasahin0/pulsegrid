# pulsegrid_sdk.CrateApiSearchApi

All URIs are relative to *http://localhost*

Method | HTTP request | Description
------------- | ------------- | -------------
[**create_saved_search**](CrateApiSearchApi.md#create_saved_search) | **POST** /api/v1/search/saved | 
[**delete_saved_search**](CrateApiSearchApi.md#delete_saved_search) | **DELETE** /api/v1/search/saved/{saved_id} | 
[**get_saved_search**](CrateApiSearchApi.md#get_saved_search) | **GET** /api/v1/search/saved/{saved_id} | 
[**global_search**](CrateApiSearchApi.md#global_search) | **GET** /api/v1/search | 
[**list_saved_searches**](CrateApiSearchApi.md#list_saved_searches) | **GET** /api/v1/search/saved | 
[**update_saved_search**](CrateApiSearchApi.md#update_saved_search) | **PATCH** /api/v1/search/saved/{saved_id} | 


# **create_saved_search**
> create_saved_search(body)

### Example


```python
import pulsegrid_sdk
from pulsegrid_sdk.rest import ApiException
from pprint import pprint

# Defining the host is optional and defaults to http://localhost
# See configuration.py for a list of all supported configuration parameters.
configuration = pulsegrid_sdk.Configuration(
    host = "http://localhost"
)


# Enter a context with an instance of the API client
with pulsegrid_sdk.ApiClient(configuration) as api_client:
    # Create an instance of the API class
    api_instance = pulsegrid_sdk.CrateApiSearchApi(api_client)
    body = None # object | SavedSearchCreateRequest

    try:
        api_instance.create_saved_search(body)
    except Exception as e:
        print("Exception when calling CrateApiSearchApi->create_saved_search: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **body** | **object**| SavedSearchCreateRequest | 

### Return type

void (empty response body)

### Authorization

No authorization required

### HTTP request headers

 - **Content-Type**: application/json
 - **Accept**: Not defined

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**401** | Unauthorized |  -  |
**403** | Requires a writer role |  -  |
**410** | Manual saved-search creation is deprecated; use the copilot&#39;s natural-language search intent |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **delete_saved_search**
> delete_saved_search(saved_id)

### Example


```python
import pulsegrid_sdk
from pulsegrid_sdk.rest import ApiException
from pprint import pprint

# Defining the host is optional and defaults to http://localhost
# See configuration.py for a list of all supported configuration parameters.
configuration = pulsegrid_sdk.Configuration(
    host = "http://localhost"
)


# Enter a context with an instance of the API client
with pulsegrid_sdk.ApiClient(configuration) as api_client:
    # Create an instance of the API class
    api_instance = pulsegrid_sdk.CrateApiSearchApi(api_client)
    saved_id = 56 # int | Saved search id

    try:
        api_instance.delete_saved_search(saved_id)
    except Exception as e:
        print("Exception when calling CrateApiSearchApi->delete_saved_search: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **saved_id** | **int**| Saved search id | 

### Return type

void (empty response body)

### Authorization

No authorization required

### HTTP request headers

 - **Content-Type**: Not defined
 - **Accept**: Not defined

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**401** | Unauthorized |  -  |
**403** | Requires a writer role |  -  |
**404** | Saved search not found |  -  |
**410** | Manual saved-search deletion is deprecated; use the copilot&#39;s natural-language search intent |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **get_saved_search**
> SavedSearchRead get_saved_search(saved_id)

### Example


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


# Enter a context with an instance of the API client
with pulsegrid_sdk.ApiClient(configuration) as api_client:
    # Create an instance of the API class
    api_instance = pulsegrid_sdk.CrateApiSearchApi(api_client)
    saved_id = 56 # int | Saved search id

    try:
        api_response = api_instance.get_saved_search(saved_id)
        print("The response of CrateApiSearchApi->get_saved_search:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CrateApiSearchApi->get_saved_search: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **saved_id** | **int**| Saved search id | 

### Return type

[**SavedSearchRead**](SavedSearchRead.md)

### Authorization

No authorization required

### HTTP request headers

 - **Content-Type**: Not defined
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**200** | Saved query |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **global_search**
> GlobalSearchResponse global_search(q, types=types)

### Example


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


# Enter a context with an instance of the API client
with pulsegrid_sdk.ApiClient(configuration) as api_client:
    # Create an instance of the API class
    api_instance = pulsegrid_sdk.CrateApiSearchApi(api_client)
    q = 'q_example' # str | Search text (1-200 chars)
    types = 'types_example' # str | Comma-separated entity types (optional)

    try:
        api_response = api_instance.global_search(q, types=types)
        print("The response of CrateApiSearchApi->global_search:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CrateApiSearchApi->global_search: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **q** | **str**| Search text (1-200 chars) | 
 **types** | **str**| Comma-separated entity types | [optional] 

### Return type

[**GlobalSearchResponse**](GlobalSearchResponse.md)

### Authorization

No authorization required

### HTTP request headers

 - **Content-Type**: Not defined
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**200** | Grouped search results |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **list_saved_searches**
> List[SavedSearchRead] list_saved_searches()

### Example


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


# Enter a context with an instance of the API client
with pulsegrid_sdk.ApiClient(configuration) as api_client:
    # Create an instance of the API class
    api_instance = pulsegrid_sdk.CrateApiSearchApi(api_client)

    try:
        api_response = api_instance.list_saved_searches()
        print("The response of CrateApiSearchApi->list_saved_searches:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CrateApiSearchApi->list_saved_searches: %s\n" % e)
```



### Parameters

This endpoint does not need any parameter.

### Return type

[**List[SavedSearchRead]**](SavedSearchRead.md)

### Authorization

No authorization required

### HTTP request headers

 - **Content-Type**: Not defined
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**200** | Caller&#39;s saved queries |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **update_saved_search**
> update_saved_search(saved_id, body)

### Example


```python
import pulsegrid_sdk
from pulsegrid_sdk.rest import ApiException
from pprint import pprint

# Defining the host is optional and defaults to http://localhost
# See configuration.py for a list of all supported configuration parameters.
configuration = pulsegrid_sdk.Configuration(
    host = "http://localhost"
)


# Enter a context with an instance of the API client
with pulsegrid_sdk.ApiClient(configuration) as api_client:
    # Create an instance of the API class
    api_instance = pulsegrid_sdk.CrateApiSearchApi(api_client)
    saved_id = 56 # int | Saved search id
    body = None # object | SavedSearchPatchRequest

    try:
        api_instance.update_saved_search(saved_id, body)
    except Exception as e:
        print("Exception when calling CrateApiSearchApi->update_saved_search: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **saved_id** | **int**| Saved search id | 
 **body** | **object**| SavedSearchPatchRequest | 

### Return type

void (empty response body)

### Authorization

No authorization required

### HTTP request headers

 - **Content-Type**: application/json
 - **Accept**: Not defined

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**401** | Unauthorized |  -  |
**403** | Requires a writer role |  -  |
**404** | Saved search not found |  -  |
**410** | Manual saved-search edits are deprecated; use the copilot&#39;s natural-language search intent |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

