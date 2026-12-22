# pulsegrid_sdk.MonitorDependenciesApi

All URIs are relative to *http://localhost*

Method | HTTP request | Description
------------- | ------------- | -------------
[**create_monitor_dependency_api_v1_monitors_monitor_id_dependencies_post**](MonitorDependenciesApi.md#create_monitor_dependency_api_v1_monitors_monitor_id_dependencies_post) | **POST** /api/v1/monitors/{monitor_id}/dependencies | Create Monitor Dependency
[**delete_monitor_dependency_api_v1_monitors_monitor_id_dependencies_delete**](MonitorDependenciesApi.md#delete_monitor_dependency_api_v1_monitors_monitor_id_dependencies_delete) | **DELETE** /api/v1/monitors/{monitor_id}/dependencies | Delete Monitor Dependency
[**list_monitor_dependencies_api_v1_monitors_monitor_id_dependencies_get**](MonitorDependenciesApi.md#list_monitor_dependencies_api_v1_monitors_monitor_id_dependencies_get) | **GET** /api/v1/monitors/{monitor_id}/dependencies | List Monitor Dependencies
[**monitor_dependency_graph_api_v1_monitor_dependencies_graph_get**](MonitorDependenciesApi.md#monitor_dependency_graph_api_v1_monitor_dependencies_graph_get) | **GET** /api/v1/monitor-dependencies/graph | Monitor Dependency Graph


# **create_monitor_dependency_api_v1_monitors_monitor_id_dependencies_post**
> MonitorDependencyRead create_monitor_dependency_api_v1_monitors_monitor_id_dependencies_post(monitor_id, monitor_dependency_create_request)

Create Monitor Dependency

Record that ``monitor_id`` depends on ``body.depends_on_monitor_id``.

Self-dependencies and edges that would close a cycle are rejected
with 422; duplicate edges with 409; a target monitor outside the org
with 404.

Concurrent duplicate creates are race-safe (#150): the INSERT runs
inside a SAVEPOINT, so the loser of a check-then-insert race collides
on ``uq_monitor_dependencies_pair``, rolls back only its own insert,
and returns the same 409 a sequential second create gets — never an
unhandled IntegrityError 500.

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.monitor_dependency_create_request import MonitorDependencyCreateRequest
from pulsegrid_sdk.models.monitor_dependency_read import MonitorDependencyRead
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
    api_instance = pulsegrid_sdk.MonitorDependenciesApi(api_client)
    monitor_id = 56 # int | 
    monitor_dependency_create_request = pulsegrid_sdk.MonitorDependencyCreateRequest() # MonitorDependencyCreateRequest | 

    try:
        # Create Monitor Dependency
        api_response = api_instance.create_monitor_dependency_api_v1_monitors_monitor_id_dependencies_post(monitor_id, monitor_dependency_create_request)
        print("The response of MonitorDependenciesApi->create_monitor_dependency_api_v1_monitors_monitor_id_dependencies_post:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling MonitorDependenciesApi->create_monitor_dependency_api_v1_monitors_monitor_id_dependencies_post: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **monitor_id** | **int**|  | 
 **monitor_dependency_create_request** | [**MonitorDependencyCreateRequest**](MonitorDependencyCreateRequest.md)|  | 

### Return type

[**MonitorDependencyRead**](MonitorDependencyRead.md)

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

# **delete_monitor_dependency_api_v1_monitors_monitor_id_dependencies_delete**
> delete_monitor_dependency_api_v1_monitors_monitor_id_dependencies_delete(monitor_id, depends_on_monitor_id)

Delete Monitor Dependency

Remove the edge ``monitor_id → depends_on_monitor_id`` (404 when
the edge doesn't exist in this org).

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
    api_instance = pulsegrid_sdk.MonitorDependenciesApi(api_client)
    monitor_id = 56 # int | 
    depends_on_monitor_id = 56 # int | 

    try:
        # Delete Monitor Dependency
        api_instance.delete_monitor_dependency_api_v1_monitors_monitor_id_dependencies_delete(monitor_id, depends_on_monitor_id)
    except Exception as e:
        print("Exception when calling MonitorDependenciesApi->delete_monitor_dependency_api_v1_monitors_monitor_id_dependencies_delete: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **monitor_id** | **int**|  | 
 **depends_on_monitor_id** | **int**|  | 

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

# **list_monitor_dependencies_api_v1_monitors_monitor_id_dependencies_get**
> MonitorDependencyList list_monitor_dependencies_api_v1_monitors_monitor_id_dependencies_get(monitor_id)

List Monitor Dependencies

Both directions for one monitor: ``depends_on`` (upstream) and
``used_by`` (downstream), each edge enriched with names + the
depended-on monitor's current status.

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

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

# Configure API key authorization: APIKeyHeader
configuration.api_key['APIKeyHeader'] = os.environ["API_KEY"]

# Uncomment below to setup prefix (e.g. Bearer) for API key, if needed
# configuration.api_key_prefix['APIKeyHeader'] = 'Bearer'

configuration.access_token = os.environ["ACCESS_TOKEN"]

# Enter a context with an instance of the API client
with pulsegrid_sdk.ApiClient(configuration) as api_client:
    # Create an instance of the API class
    api_instance = pulsegrid_sdk.MonitorDependenciesApi(api_client)
    monitor_id = 56 # int | 

    try:
        # List Monitor Dependencies
        api_response = api_instance.list_monitor_dependencies_api_v1_monitors_monitor_id_dependencies_get(monitor_id)
        print("The response of MonitorDependenciesApi->list_monitor_dependencies_api_v1_monitors_monitor_id_dependencies_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling MonitorDependenciesApi->list_monitor_dependencies_api_v1_monitors_monitor_id_dependencies_get: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **monitor_id** | **int**|  | 

### Return type

[**MonitorDependencyList**](MonitorDependencyList.md)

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

# **monitor_dependency_graph_api_v1_monitor_dependencies_graph_get**
> MonitorDependencyGraph monitor_dependency_graph_api_v1_monitor_dependencies_graph_get()

Monitor Dependency Graph

Org-wide dependency graph: every monitor referenced by at least
one edge (with name, current status and paused flag) plus the raw
directed edges. Monitors with no dependencies are omitted.

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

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

# Configure API key authorization: APIKeyHeader
configuration.api_key['APIKeyHeader'] = os.environ["API_KEY"]

# Uncomment below to setup prefix (e.g. Bearer) for API key, if needed
# configuration.api_key_prefix['APIKeyHeader'] = 'Bearer'

configuration.access_token = os.environ["ACCESS_TOKEN"]

# Enter a context with an instance of the API client
with pulsegrid_sdk.ApiClient(configuration) as api_client:
    # Create an instance of the API class
    api_instance = pulsegrid_sdk.MonitorDependenciesApi(api_client)

    try:
        # Monitor Dependency Graph
        api_response = api_instance.monitor_dependency_graph_api_v1_monitor_dependencies_graph_get()
        print("The response of MonitorDependenciesApi->monitor_dependency_graph_api_v1_monitor_dependencies_graph_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling MonitorDependenciesApi->monitor_dependency_graph_api_v1_monitor_dependencies_graph_get: %s\n" % e)
```



### Parameters

This endpoint does not need any parameter.

### Return type

[**MonitorDependencyGraph**](MonitorDependencyGraph.md)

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

