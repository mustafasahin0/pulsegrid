# pulsegrid_sdk.CrateApiMonitorDependenciesApi

All URIs are relative to *http://localhost*

Method | HTTP request | Description
------------- | ------------- | -------------
[**create_monitor_dependency**](CrateApiMonitorDependenciesApi.md#create_monitor_dependency) | **POST** /api/v1/monitors/{monitor_id}/dependencies | 
[**delete_monitor_dependency**](CrateApiMonitorDependenciesApi.md#delete_monitor_dependency) | **DELETE** /api/v1/monitors/{monitor_id}/dependencies | 
[**list_monitor_dependencies**](CrateApiMonitorDependenciesApi.md#list_monitor_dependencies) | **GET** /api/v1/monitors/{monitor_id}/dependencies | 
[**monitor_dependency_graph**](CrateApiMonitorDependenciesApi.md#monitor_dependency_graph) | **GET** /api/v1/monitor-dependencies/graph | 
[**monitor_dependency_suggestions**](CrateApiMonitorDependenciesApi.md#monitor_dependency_suggestions) | **GET** /api/v1/monitor-dependencies/suggestions | Read-only, computed dependency suggestions for the org. Emits only stated, inspectable signals — a shared service first, then a shared host — for ordered pairs that have no existing edge in either direction considered (an existing edge in the same direction suppresses the suggestion; the reverse direction stays suggestible and the copilot&#39;s cycle check is the write-time guard). Deterministic order by &#x60;(monitor_id, depends_on_monitor_id)&#x60;, capped at 50. Never stored, never auto-applied, no audit, no cycle check.


# **create_monitor_dependency**
> create_monitor_dependency(monitor_id, body)

### Example

* Api Key Authentication (ApiKeyHeader):
* Bearer (JWT) Authentication (bearer_auth):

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
    api_instance = pulsegrid_sdk.CrateApiMonitorDependenciesApi(api_client)
    monitor_id = 56 # int | 
    body = None # object | Create monitor dependency request

    try:
        api_instance.create_monitor_dependency(monitor_id, body)
    except Exception as e:
        print("Exception when calling CrateApiMonitorDependenciesApi->create_monitor_dependency: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **monitor_id** | **int**|  | 
 **body** | **object**| Create monitor dependency request | 

### Return type

void (empty response body)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

 - **Content-Type**: application/json
 - **Accept**: Not defined

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**401** | Unauthorized |  -  |
**403** | Requires a writer role |  -  |
**404** | Resource not found |  -  |
**410** | Manual dependency creation is deprecated; use the AI copilot |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **delete_monitor_dependency**
> delete_monitor_dependency(monitor_id)

### Example

* Api Key Authentication (ApiKeyHeader):
* Bearer (JWT) Authentication (bearer_auth):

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
    api_instance = pulsegrid_sdk.CrateApiMonitorDependenciesApi(api_client)
    monitor_id = 56 # int | 

    try:
        api_instance.delete_monitor_dependency(monitor_id)
    except Exception as e:
        print("Exception when calling CrateApiMonitorDependenciesApi->delete_monitor_dependency: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **monitor_id** | **int**|  | 

### Return type

void (empty response body)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

 - **Content-Type**: Not defined
 - **Accept**: Not defined

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**401** | Unauthorized |  -  |
**403** | Requires a writer role |  -  |
**404** | Resource not found |  -  |
**410** | Manual dependency deletion is deprecated; use the AI copilot |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **list_monitor_dependencies**
> MonitorDependencyList list_monitor_dependencies(monitor_id)

### Example

* Api Key Authentication (ApiKeyHeader):
* Bearer (JWT) Authentication (bearer_auth):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.monitor_dependency_list import MonitorDependencyList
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
    api_instance = pulsegrid_sdk.CrateApiMonitorDependenciesApi(api_client)
    monitor_id = 56 # int | 

    try:
        api_response = api_instance.list_monitor_dependencies(monitor_id)
        print("The response of CrateApiMonitorDependenciesApi->list_monitor_dependencies:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CrateApiMonitorDependenciesApi->list_monitor_dependencies: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **monitor_id** | **int**|  | 

### Return type

[**MonitorDependencyList**](MonitorDependencyList.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

 - **Content-Type**: Not defined
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**200** | List monitor dependencies |  -  |
**401** | Unauthorized |  -  |
**404** | Resource not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **monitor_dependency_graph**
> MonitorDependencyGraph monitor_dependency_graph()

### Example

* Api Key Authentication (ApiKeyHeader):
* Bearer (JWT) Authentication (bearer_auth):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.monitor_dependency_graph import MonitorDependencyGraph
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
    api_instance = pulsegrid_sdk.CrateApiMonitorDependenciesApi(api_client)

    try:
        api_response = api_instance.monitor_dependency_graph()
        print("The response of CrateApiMonitorDependenciesApi->monitor_dependency_graph:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CrateApiMonitorDependenciesApi->monitor_dependency_graph: %s\n" % e)
```



### Parameters

This endpoint does not need any parameter.

### Return type

[**MonitorDependencyGraph**](MonitorDependencyGraph.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

 - **Content-Type**: Not defined
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**200** | Monitor dependency graph |  -  |
**401** | Unauthorized |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **monitor_dependency_suggestions**
> List[MonitorDependencySuggestion] monitor_dependency_suggestions()

Read-only, computed dependency suggestions for the org. Emits only stated, inspectable signals — a shared service first, then a shared host — for ordered pairs that have no existing edge in either direction considered (an existing edge in the same direction suppresses the suggestion; the reverse direction stays suggestible and the copilot's cycle check is the write-time guard). Deterministic order by `(monitor_id, depends_on_monitor_id)`, capped at 50. Never stored, never auto-applied, no audit, no cycle check.

### Example

* Api Key Authentication (ApiKeyHeader):
* Bearer (JWT) Authentication (bearer_auth):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.monitor_dependency_suggestion import MonitorDependencySuggestion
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
    api_instance = pulsegrid_sdk.CrateApiMonitorDependenciesApi(api_client)

    try:
        # Read-only, computed dependency suggestions for the org. Emits only stated, inspectable signals — a shared service first, then a shared host — for ordered pairs that have no existing edge in either direction considered (an existing edge in the same direction suppresses the suggestion; the reverse direction stays suggestible and the copilot's cycle check is the write-time guard). Deterministic order by `(monitor_id, depends_on_monitor_id)`, capped at 50. Never stored, never auto-applied, no audit, no cycle check.
        api_response = api_instance.monitor_dependency_suggestions()
        print("The response of CrateApiMonitorDependenciesApi->monitor_dependency_suggestions:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CrateApiMonitorDependenciesApi->monitor_dependency_suggestions: %s\n" % e)
```



### Parameters

This endpoint does not need any parameter.

### Return type

[**List[MonitorDependencySuggestion]**](MonitorDependencySuggestion.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

 - **Content-Type**: Not defined
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**200** | Suggested monitor dependencies |  -  |
**401** | Unauthorized |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

