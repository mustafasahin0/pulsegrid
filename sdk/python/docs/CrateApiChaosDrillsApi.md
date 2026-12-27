# pulsegrid_sdk.CrateApiChaosDrillsApi

All URIs are relative to *http://localhost*

Method | HTTP request | Description
------------- | ------------- | -------------
[**complete_drill**](CrateApiChaosDrillsApi.md#complete_drill) | **POST** /api/v1/chaos-drills/{drill_id}/complete | 
[**create_drill**](CrateApiChaosDrillsApi.md#create_drill) | **POST** /api/v1/chaos-drills | 
[**delete_drill**](CrateApiChaosDrillsApi.md#delete_drill) | **DELETE** /api/v1/chaos-drills/{drill_id} | 
[**drill_summary**](CrateApiChaosDrillsApi.md#drill_summary) | **GET** /api/v1/chaos-drills/summary | 
[**get_drill**](CrateApiChaosDrillsApi.md#get_drill) | **GET** /api/v1/chaos-drills/{drill_id} | 
[**list_drills**](CrateApiChaosDrillsApi.md#list_drills) | **GET** /api/v1/chaos-drills | 
[**start_drill**](CrateApiChaosDrillsApi.md#start_drill) | **POST** /api/v1/chaos-drills/{drill_id}/start | 
[**update_drill**](CrateApiChaosDrillsApi.md#update_drill) | **PATCH** /api/v1/chaos-drills/{drill_id} | 


# **complete_drill**
> ChaosDrillRow complete_drill(drill_id, body)

### Example


```python
import pulsegrid_sdk
from pulsegrid_sdk.models.chaos_drill_row import ChaosDrillRow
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
    api_instance = pulsegrid_sdk.CrateApiChaosDrillsApi(api_client)
    drill_id = 56 # int | 
    body = None # object | 

    try:
        api_response = api_instance.complete_drill(drill_id, body)
        print("The response of CrateApiChaosDrillsApi->complete_drill:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CrateApiChaosDrillsApi->complete_drill: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **drill_id** | **int**|  | 
 **body** | **object**|  | 

### Return type

[**ChaosDrillRow**](ChaosDrillRow.md)

### Authorization

No authorization required

### HTTP request headers

 - **Content-Type**: application/json
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**200** | Completed drill |  -  |
**401** | Unauthenticated |  -  |
**403** | Requires a writer role |  -  |
**404** | Chaos drill not found |  -  |
**409** | Drill is not running |  -  |
**422** | Validation error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **create_drill**
> ChaosDrillRow create_drill(body)

### Example


```python
import pulsegrid_sdk
from pulsegrid_sdk.models.chaos_drill_row import ChaosDrillRow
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
    api_instance = pulsegrid_sdk.CrateApiChaosDrillsApi(api_client)
    body = None # object | 

    try:
        api_response = api_instance.create_drill(body)
        print("The response of CrateApiChaosDrillsApi->create_drill:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CrateApiChaosDrillsApi->create_drill: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **body** | **object**|  | 

### Return type

[**ChaosDrillRow**](ChaosDrillRow.md)

### Authorization

No authorization required

### HTTP request headers

 - **Content-Type**: application/json
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**201** | Created drill |  -  |
**401** | Unauthenticated |  -  |
**403** | Requires a writer role |  -  |
**404** | Service not found |  -  |
**422** | Validation error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **delete_drill**
> delete_drill(drill_id)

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
    api_instance = pulsegrid_sdk.CrateApiChaosDrillsApi(api_client)
    drill_id = 56 # int | 

    try:
        api_instance.delete_drill(drill_id)
    except Exception as e:
        print("Exception when calling CrateApiChaosDrillsApi->delete_drill: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **drill_id** | **int**|  | 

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
**204** | Deleted |  -  |
**401** | Unauthenticated |  -  |
**403** | Requires a writer role |  -  |
**404** | Chaos drill not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **drill_summary**
> ChaosDrillSummary drill_summary()

### Example


```python
import pulsegrid_sdk
from pulsegrid_sdk.models.chaos_drill_summary import ChaosDrillSummary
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
    api_instance = pulsegrid_sdk.CrateApiChaosDrillsApi(api_client)

    try:
        api_response = api_instance.drill_summary()
        print("The response of CrateApiChaosDrillsApi->drill_summary:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CrateApiChaosDrillsApi->drill_summary: %s\n" % e)
```



### Parameters

This endpoint does not need any parameter.

### Return type

[**ChaosDrillSummary**](ChaosDrillSummary.md)

### Authorization

No authorization required

### HTTP request headers

 - **Content-Type**: Not defined
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**200** | Drill statistics |  -  |
**401** | Unauthenticated |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **get_drill**
> ChaosDrillRow get_drill(drill_id)

### Example


```python
import pulsegrid_sdk
from pulsegrid_sdk.models.chaos_drill_row import ChaosDrillRow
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
    api_instance = pulsegrid_sdk.CrateApiChaosDrillsApi(api_client)
    drill_id = 56 # int | 

    try:
        api_response = api_instance.get_drill(drill_id)
        print("The response of CrateApiChaosDrillsApi->get_drill:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CrateApiChaosDrillsApi->get_drill: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **drill_id** | **int**|  | 

### Return type

[**ChaosDrillRow**](ChaosDrillRow.md)

### Authorization

No authorization required

### HTTP request headers

 - **Content-Type**: Not defined
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**200** | Drill |  -  |
**401** | Unauthenticated |  -  |
**404** | Chaos drill not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **list_drills**
> List[ChaosDrillRow] list_drills()

### Example


```python
import pulsegrid_sdk
from pulsegrid_sdk.models.chaos_drill_row import ChaosDrillRow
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
    api_instance = pulsegrid_sdk.CrateApiChaosDrillsApi(api_client)

    try:
        api_response = api_instance.list_drills()
        print("The response of CrateApiChaosDrillsApi->list_drills:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CrateApiChaosDrillsApi->list_drills: %s\n" % e)
```



### Parameters

This endpoint does not need any parameter.

### Return type

[**List[ChaosDrillRow]**](ChaosDrillRow.md)

### Authorization

No authorization required

### HTTP request headers

 - **Content-Type**: Not defined
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**200** | Drills, newest first |  -  |
**401** | Unauthenticated |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **start_drill**
> ChaosDrillRow start_drill(drill_id)

### Example


```python
import pulsegrid_sdk
from pulsegrid_sdk.models.chaos_drill_row import ChaosDrillRow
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
    api_instance = pulsegrid_sdk.CrateApiChaosDrillsApi(api_client)
    drill_id = 56 # int | 

    try:
        api_response = api_instance.start_drill(drill_id)
        print("The response of CrateApiChaosDrillsApi->start_drill:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CrateApiChaosDrillsApi->start_drill: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **drill_id** | **int**|  | 

### Return type

[**ChaosDrillRow**](ChaosDrillRow.md)

### Authorization

No authorization required

### HTTP request headers

 - **Content-Type**: Not defined
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**200** | Running drill |  -  |
**401** | Unauthenticated |  -  |
**403** | Requires a writer role |  -  |
**404** | Chaos drill not found |  -  |
**409** | Drill is not planned |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **update_drill**
> ChaosDrillRow update_drill(drill_id, body)

### Example


```python
import pulsegrid_sdk
from pulsegrid_sdk.models.chaos_drill_row import ChaosDrillRow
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
    api_instance = pulsegrid_sdk.CrateApiChaosDrillsApi(api_client)
    drill_id = 56 # int | 
    body = None # object | 

    try:
        api_response = api_instance.update_drill(drill_id, body)
        print("The response of CrateApiChaosDrillsApi->update_drill:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CrateApiChaosDrillsApi->update_drill: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **drill_id** | **int**|  | 
 **body** | **object**|  | 

### Return type

[**ChaosDrillRow**](ChaosDrillRow.md)

### Authorization

No authorization required

### HTTP request headers

 - **Content-Type**: application/json
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**200** | Updated drill |  -  |
**401** | Unauthenticated |  -  |
**403** | Requires a writer role |  -  |
**404** | Not found |  -  |
**422** | Validation error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

