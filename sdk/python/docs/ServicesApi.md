# pulsegrid_sdk.ServicesApi

All URIs are relative to *http://localhost*

Method | HTTP request | Description
------------- | ------------- | -------------
[**create_dependency_api_v1_services_service_id_dependencies_post**](ServicesApi.md#create_dependency_api_v1_services_service_id_dependencies_post) | **POST** /api/v1/services/{service_id}/dependencies | Create Dependency
[**create_service_api_v1_services_post**](ServicesApi.md#create_service_api_v1_services_post) | **POST** /api/v1/services | Create Service
[**delete_dependency_api_v1_services_service_id_dependencies_dep_id_delete**](ServicesApi.md#delete_dependency_api_v1_services_service_id_dependencies_dep_id_delete) | **DELETE** /api/v1/services/{service_id}/dependencies/{dep_id} | Delete Dependency
[**delete_service_api_v1_services_service_id_delete**](ServicesApi.md#delete_service_api_v1_services_service_id_delete) | **DELETE** /api/v1/services/{service_id} | Delete Service
[**get_service_api_v1_services_service_id_get**](ServicesApi.md#get_service_api_v1_services_service_id_get) | **GET** /api/v1/services/{service_id} | Get Service
[**get_service_graph_api_v1_services_graph_get**](ServicesApi.md#get_service_graph_api_v1_services_graph_get) | **GET** /api/v1/services/graph | Get Service Graph
[**link_monitor_api_v1_services_service_id_monitors_monitor_id_post**](ServicesApi.md#link_monitor_api_v1_services_service_id_monitors_monitor_id_post) | **POST** /api/v1/services/{service_id}/monitors/{monitor_id} | Link Monitor
[**list_services_api_v1_services_get**](ServicesApi.md#list_services_api_v1_services_get) | **GET** /api/v1/services | List Services
[**unlink_monitor_api_v1_services_service_id_monitors_monitor_id_delete**](ServicesApi.md#unlink_monitor_api_v1_services_service_id_monitors_monitor_id_delete) | **DELETE** /api/v1/services/{service_id}/monitors/{monitor_id} | Unlink Monitor
[**update_service_api_v1_services_service_id_patch**](ServicesApi.md#update_service_api_v1_services_service_id_patch) | **PATCH** /api/v1/services/{service_id} | Update Service


# **create_dependency_api_v1_services_service_id_dependencies_post**
> ServiceDependencyRead create_dependency_api_v1_services_service_id_dependencies_post(service_id, service_dependency_create_request)

Create Dependency

Record that ``service_id`` depends on ``body.depends_on_service_id``.

Self-dependencies and edges that would close a cycle are rejected
with 422; duplicate edges with 409.

Concurrent creates are race-safe (#153): both endpoint service rows
are locked (ordered by id) for the lifetime of the transaction, so two
opposite-edge creates (A→B and B→A) serialize — the second racer's
cycle probe and the post-flush re-check below run only after the first
racer commits, and the cycle is rejected with the documented 422.
Duplicate same-edge creates collide on ``uq_service_dependencies_pair``
(migration 0060) inside a SAVEPOINT and translate to the documented
409 (#150's pattern).

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.service_dependency_create_request import ServiceDependencyCreateRequest
from pulsegrid_sdk.models.service_dependency_read import ServiceDependencyRead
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
    api_instance = pulsegrid_sdk.ServicesApi(api_client)
    service_id = 56 # int | 
    service_dependency_create_request = pulsegrid_sdk.ServiceDependencyCreateRequest() # ServiceDependencyCreateRequest | 

    try:
        # Create Dependency
        api_response = api_instance.create_dependency_api_v1_services_service_id_dependencies_post(service_id, service_dependency_create_request)
        print("The response of ServicesApi->create_dependency_api_v1_services_service_id_dependencies_post:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling ServicesApi->create_dependency_api_v1_services_service_id_dependencies_post: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **service_id** | **int**|  | 
 **service_dependency_create_request** | [**ServiceDependencyCreateRequest**](ServiceDependencyCreateRequest.md)|  | 

### Return type

[**ServiceDependencyRead**](ServiceDependencyRead.md)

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

# **create_service_api_v1_services_post**
> ServiceRead create_service_api_v1_services_post(service_create_request)

Create Service

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.service_create_request import ServiceCreateRequest
from pulsegrid_sdk.models.service_read import ServiceRead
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
    api_instance = pulsegrid_sdk.ServicesApi(api_client)
    service_create_request = pulsegrid_sdk.ServiceCreateRequest() # ServiceCreateRequest | 

    try:
        # Create Service
        api_response = api_instance.create_service_api_v1_services_post(service_create_request)
        print("The response of ServicesApi->create_service_api_v1_services_post:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling ServicesApi->create_service_api_v1_services_post: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **service_create_request** | [**ServiceCreateRequest**](ServiceCreateRequest.md)|  | 

### Return type

[**ServiceRead**](ServiceRead.md)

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

# **delete_dependency_api_v1_services_service_id_dependencies_dep_id_delete**
> delete_dependency_api_v1_services_service_id_dependencies_dep_id_delete(service_id, dep_id)

Delete Dependency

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
    api_instance = pulsegrid_sdk.ServicesApi(api_client)
    service_id = 56 # int | 
    dep_id = 56 # int | 

    try:
        # Delete Dependency
        api_instance.delete_dependency_api_v1_services_service_id_dependencies_dep_id_delete(service_id, dep_id)
    except Exception as e:
        print("Exception when calling ServicesApi->delete_dependency_api_v1_services_service_id_dependencies_dep_id_delete: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **service_id** | **int**|  | 
 **dep_id** | **int**|  | 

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

# **delete_service_api_v1_services_service_id_delete**
> delete_service_api_v1_services_service_id_delete(service_id)

Delete Service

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
    api_instance = pulsegrid_sdk.ServicesApi(api_client)
    service_id = 56 # int | 

    try:
        # Delete Service
        api_instance.delete_service_api_v1_services_service_id_delete(service_id)
    except Exception as e:
        print("Exception when calling ServicesApi->delete_service_api_v1_services_service_id_delete: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **service_id** | **int**|  | 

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

# **get_service_api_v1_services_service_id_get**
> ServiceRead get_service_api_v1_services_service_id_get(service_id)

Get Service

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.service_read import ServiceRead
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
    api_instance = pulsegrid_sdk.ServicesApi(api_client)
    service_id = 56 # int | 

    try:
        # Get Service
        api_response = api_instance.get_service_api_v1_services_service_id_get(service_id)
        print("The response of ServicesApi->get_service_api_v1_services_service_id_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling ServicesApi->get_service_api_v1_services_service_id_get: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **service_id** | **int**|  | 

### Return type

[**ServiceRead**](ServiceRead.md)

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

# **get_service_graph_api_v1_services_graph_get**
> ServiceGraphResponse get_service_graph_api_v1_services_graph_get()

Get Service Graph

All services with computed health, dependency edges, and impact.

``impacted_services`` on a node lists the transitive dependents
affected *right now* — non-empty only while the node is down or
degraded.

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.service_graph_response import ServiceGraphResponse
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
    api_instance = pulsegrid_sdk.ServicesApi(api_client)

    try:
        # Get Service Graph
        api_response = api_instance.get_service_graph_api_v1_services_graph_get()
        print("The response of ServicesApi->get_service_graph_api_v1_services_graph_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling ServicesApi->get_service_graph_api_v1_services_graph_get: %s\n" % e)
```



### Parameters

This endpoint does not need any parameter.

### Return type

[**ServiceGraphResponse**](ServiceGraphResponse.md)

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

# **link_monitor_api_v1_services_service_id_monitors_monitor_id_post**
> ServiceMonitorRead link_monitor_api_v1_services_service_id_monitors_monitor_id_post(service_id, monitor_id)

Link Monitor

Link one of the org's monitors to a service (409 if already on).

Concurrent duplicate links are race-safe (#153): the probe below is
check-then-act, so the INSERT runs inside a SAVEPOINT (mirroring
#150's dependency-create fix) and collides on
``uq_service_monitors_pair`` (migration 0060) — the loser rolls back
only its own insert, re-reads the pair, and returns the same 409 a
sequential second link gets, never an unhandled IntegrityError 500 and
never a silently committed twin row.

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.service_monitor_read import ServiceMonitorRead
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
    api_instance = pulsegrid_sdk.ServicesApi(api_client)
    service_id = 56 # int | 
    monitor_id = 56 # int | 

    try:
        # Link Monitor
        api_response = api_instance.link_monitor_api_v1_services_service_id_monitors_monitor_id_post(service_id, monitor_id)
        print("The response of ServicesApi->link_monitor_api_v1_services_service_id_monitors_monitor_id_post:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling ServicesApi->link_monitor_api_v1_services_service_id_monitors_monitor_id_post: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **service_id** | **int**|  | 
 **monitor_id** | **int**|  | 

### Return type

[**ServiceMonitorRead**](ServiceMonitorRead.md)

### Authorization

[APIKeyHeader](../README.md#APIKeyHeader), [OAuth2PasswordBearer](../README.md#OAuth2PasswordBearer)

### HTTP request headers

 - **Content-Type**: Not defined
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**201** | Successful Response |  -  |
**422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **list_services_api_v1_services_get**
> List[ServiceRead] list_services_api_v1_services_get()

List Services

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.service_read import ServiceRead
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
    api_instance = pulsegrid_sdk.ServicesApi(api_client)

    try:
        # List Services
        api_response = api_instance.list_services_api_v1_services_get()
        print("The response of ServicesApi->list_services_api_v1_services_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling ServicesApi->list_services_api_v1_services_get: %s\n" % e)
```



### Parameters

This endpoint does not need any parameter.

### Return type

[**List[ServiceRead]**](ServiceRead.md)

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

# **unlink_monitor_api_v1_services_service_id_monitors_monitor_id_delete**
> unlink_monitor_api_v1_services_service_id_monitors_monitor_id_delete(service_id, monitor_id)

Unlink Monitor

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
    api_instance = pulsegrid_sdk.ServicesApi(api_client)
    service_id = 56 # int | 
    monitor_id = 56 # int | 

    try:
        # Unlink Monitor
        api_instance.unlink_monitor_api_v1_services_service_id_monitors_monitor_id_delete(service_id, monitor_id)
    except Exception as e:
        print("Exception when calling ServicesApi->unlink_monitor_api_v1_services_service_id_monitors_monitor_id_delete: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **service_id** | **int**|  | 
 **monitor_id** | **int**|  | 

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

# **update_service_api_v1_services_service_id_patch**
> ServiceRead update_service_api_v1_services_service_id_patch(service_id, service_patch_request)

Update Service

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.service_patch_request import ServicePatchRequest
from pulsegrid_sdk.models.service_read import ServiceRead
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
    api_instance = pulsegrid_sdk.ServicesApi(api_client)
    service_id = 56 # int | 
    service_patch_request = pulsegrid_sdk.ServicePatchRequest() # ServicePatchRequest | 

    try:
        # Update Service
        api_response = api_instance.update_service_api_v1_services_service_id_patch(service_id, service_patch_request)
        print("The response of ServicesApi->update_service_api_v1_services_service_id_patch:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling ServicesApi->update_service_api_v1_services_service_id_patch: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **service_id** | **int**|  | 
 **service_patch_request** | [**ServicePatchRequest**](ServicePatchRequest.md)|  | 

### Return type

[**ServiceRead**](ServiceRead.md)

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

