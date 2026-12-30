# pulsegrid_sdk.CrateApiMonitorRevisionsApi

All URIs are relative to *http://localhost*

Method | HTTP request | Description
------------- | ------------- | -------------
[**diff_revisions**](CrateApiMonitorRevisionsApi.md#diff_revisions) | **GET** /api/v1/monitors/{monitor_id}/revisions/diff | 
[**get_revision**](CrateApiMonitorRevisionsApi.md#get_revision) | **GET** /api/v1/monitors/{monitor_id}/revisions/{revision_id} | 
[**list_revisions**](CrateApiMonitorRevisionsApi.md#list_revisions) | **GET** /api/v1/monitors/{monitor_id}/revisions | 
[**restore_revision**](CrateApiMonitorRevisionsApi.md#restore_revision) | **POST** /api/v1/monitors/{monitor_id}/revisions/{revision_id}/restore | Restore one revision over its monitor, revalidating the snapshot against the effective row. Mirrors &#x60;restore_revision&#x60; in the Python router. Session callers get 410 (use the AI copilot); API-key callers restore normally.


# **diff_revisions**
> RevisionDiffResponse diff_revisions(monitor_id)

### Example

* Api Key Authentication (ApiKeyHeader):
* Bearer (JWT) Authentication (bearer_auth):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.revision_diff_response import RevisionDiffResponse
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
    api_instance = pulsegrid_sdk.CrateApiMonitorRevisionsApi(api_client)
    monitor_id = 56 # int | 

    try:
        api_response = api_instance.diff_revisions(monitor_id)
        print("The response of CrateApiMonitorRevisionsApi->diff_revisions:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CrateApiMonitorRevisionsApi->diff_revisions: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **monitor_id** | **int**|  | 

### Return type

[**RevisionDiffResponse**](RevisionDiffResponse.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

 - **Content-Type**: Not defined
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**200** | Diff revisions |  -  |
**401** | Unauthorized |  -  |
**404** | Resource not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **get_revision**
> MonitorRevisionRead get_revision(monitor_id, revision_id)

### Example

* Api Key Authentication (ApiKeyHeader):
* Bearer (JWT) Authentication (bearer_auth):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.monitor_revision_read import MonitorRevisionRead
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
    api_instance = pulsegrid_sdk.CrateApiMonitorRevisionsApi(api_client)
    monitor_id = 56 # int | 
    revision_id = 56 # int | 

    try:
        api_response = api_instance.get_revision(monitor_id, revision_id)
        print("The response of CrateApiMonitorRevisionsApi->get_revision:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CrateApiMonitorRevisionsApi->get_revision: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **monitor_id** | **int**|  | 
 **revision_id** | **int**|  | 

### Return type

[**MonitorRevisionRead**](MonitorRevisionRead.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

 - **Content-Type**: Not defined
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**200** | Get revision |  -  |
**401** | Unauthorized |  -  |
**404** | Resource not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **list_revisions**
> List[MonitorRevisionRead] list_revisions(monitor_id)

### Example

* Api Key Authentication (ApiKeyHeader):
* Bearer (JWT) Authentication (bearer_auth):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.monitor_revision_read import MonitorRevisionRead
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
    api_instance = pulsegrid_sdk.CrateApiMonitorRevisionsApi(api_client)
    monitor_id = 56 # int | 

    try:
        api_response = api_instance.list_revisions(monitor_id)
        print("The response of CrateApiMonitorRevisionsApi->list_revisions:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CrateApiMonitorRevisionsApi->list_revisions: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **monitor_id** | **int**|  | 

### Return type

[**List[MonitorRevisionRead]**](MonitorRevisionRead.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

 - **Content-Type**: Not defined
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**200** | List revisions |  -  |
**401** | Unauthorized |  -  |
**404** | Resource not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **restore_revision**
> MonitorRead restore_revision(monitor_id, revision_id)

Restore one revision over its monitor, revalidating the snapshot against the effective row. Mirrors `restore_revision` in the Python router. Session callers get 410 (use the AI copilot); API-key callers restore normally.

### Example

* Api Key Authentication (ApiKeyHeader):
* Bearer (JWT) Authentication (bearer_auth):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.monitor_read import MonitorRead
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
    api_instance = pulsegrid_sdk.CrateApiMonitorRevisionsApi(api_client)
    monitor_id = 56 # int | 
    revision_id = 56 # int | 

    try:
        # Restore one revision over its monitor, revalidating the snapshot against the effective row. Mirrors `restore_revision` in the Python router. Session callers get 410 (use the AI copilot); API-key callers restore normally.
        api_response = api_instance.restore_revision(monitor_id, revision_id)
        print("The response of CrateApiMonitorRevisionsApi->restore_revision:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CrateApiMonitorRevisionsApi->restore_revision: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **monitor_id** | **int**|  | 
 **revision_id** | **int**|  | 

### Return type

[**MonitorRead**](MonitorRead.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

 - **Content-Type**: Not defined
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**200** | Monitor restored from the revision (API-key callers only) |  -  |
**401** | Unauthorized |  -  |
**403** | Forbidden |  -  |
**404** | Monitor or revision not found |  -  |
**409** | Name conflict or revision race |  -  |
**410** | Manual revision restore is deprecated for session callers; use the AI copilot |  -  |
**422** | Invalid revision snapshot |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

