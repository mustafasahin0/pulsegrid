# pulsegrid_sdk.CrateApiMaintenanceApi

All URIs are relative to *http://localhost*

Method | HTTP request | Description
------------- | ------------- | -------------
[**create_maintenance_window**](CrateApiMaintenanceApi.md#create_maintenance_window) | **POST** /api/v1/maintenance-windows | Create a maintenance window. Session-authenticated callers get 410 before any body parsing or insert; API-key callers (Terraform) create normally. The copilot bypasses this gate via &#x60;insert_window_in_tx&#x60;.
[**delete_maintenance_window**](CrateApiMaintenanceApi.md#delete_maintenance_window) | **DELETE** /api/v1/maintenance-windows/{window_id} | Delete a maintenance window. The org-owned row resolves first (404), then session-authenticated callers get 410 — no transaction, delete, or audit row follows on the 410 path. API-key callers (Terraform) delete normally; the copilot bypasses via &#x60;delete_window_in_tx&#x60;.
[**list_maintenance_notices**](CrateApiMaintenanceApi.md#list_maintenance_notices) | **GET** /api/v1/maintenance-windows/notices | 
[**list_maintenance_windows**](CrateApiMaintenanceApi.md#list_maintenance_windows) | **GET** /api/v1/maintenance-windows | 
[**maintenance_calendar**](CrateApiMaintenanceApi.md#maintenance_calendar) | **GET** /api/v1/maintenance-windows/calendar | 
[**patch_maintenance_window**](CrateApiMaintenanceApi.md#patch_maintenance_window) | **PATCH** /api/v1/maintenance-windows/{window_id} | Patch a maintenance window. The org-owned row resolves first (404), then session-authenticated callers get 410 — no body parsing, update, or audit row follows on the 410 path. API-key callers (Terraform) patch normally; the copilot bypasses via &#x60;patch_window_in_tx&#x60;.
[**preview_maintenance_occurrences**](CrateApiMaintenanceApi.md#preview_maintenance_occurrences) | **GET** /api/v1/maintenance-windows/{window_id}/occurrences | 


# **create_maintenance_window**
> MaintenanceWindowRead create_maintenance_window(body)

Create a maintenance window. Session-authenticated callers get 410 before any body parsing or insert; API-key callers (Terraform) create normally. The copilot bypasses this gate via `insert_window_in_tx`.

### Example

* Api Key Authentication (ApiKeyHeader):
* Bearer (JWT) Authentication (bearer_auth):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.maintenance_window_read import MaintenanceWindowRead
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
    api_instance = pulsegrid_sdk.CrateApiMaintenanceApi(api_client)
    body = None # object | 

    try:
        # Create a maintenance window. Session-authenticated callers get 410 before any body parsing or insert; API-key callers (Terraform) create normally. The copilot bypasses this gate via `insert_window_in_tx`.
        api_response = api_instance.create_maintenance_window(body)
        print("The response of CrateApiMaintenanceApi->create_maintenance_window:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CrateApiMaintenanceApi->create_maintenance_window: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **body** | **object**|  | 

### Return type

[**MaintenanceWindowRead**](MaintenanceWindowRead.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

 - **Content-Type**: application/json
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**201** | Created (API-key callers only) |  -  |
**401** | Unauthenticated |  -  |
**403** | Requires a writer role |  -  |
**410** | Manual maintenance-window creation is deprecated for session callers; use the AI copilot |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **delete_maintenance_window**
> delete_maintenance_window(window_id)

Delete a maintenance window. The org-owned row resolves first (404), then session-authenticated callers get 410 — no transaction, delete, or audit row follows on the 410 path. API-key callers (Terraform) delete normally; the copilot bypasses via `delete_window_in_tx`.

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
    api_instance = pulsegrid_sdk.CrateApiMaintenanceApi(api_client)
    window_id = 56 # int | 

    try:
        # Delete a maintenance window. The org-owned row resolves first (404), then session-authenticated callers get 410 — no transaction, delete, or audit row follows on the 410 path. API-key callers (Terraform) delete normally; the copilot bypasses via `delete_window_in_tx`.
        api_instance.delete_maintenance_window(window_id)
    except Exception as e:
        print("Exception when calling CrateApiMaintenanceApi->delete_maintenance_window: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **window_id** | **int**|  | 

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
**204** | Deleted (API-key callers only) |  -  |
**401** | Unauthenticated |  -  |
**403** | Requires a writer role |  -  |
**404** | Resource not found |  -  |
**410** | Manual maintenance-window deletion is deprecated for session callers; use the AI copilot |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **list_maintenance_notices**
> List[MaintenanceNoticeRead] list_maintenance_notices()

### Example

* Api Key Authentication (ApiKeyHeader):
* Bearer (JWT) Authentication (bearer_auth):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.maintenance_notice_read import MaintenanceNoticeRead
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
    api_instance = pulsegrid_sdk.CrateApiMaintenanceApi(api_client)

    try:
        api_response = api_instance.list_maintenance_notices()
        print("The response of CrateApiMaintenanceApi->list_maintenance_notices:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CrateApiMaintenanceApi->list_maintenance_notices: %s\n" % e)
```



### Parameters

This endpoint does not need any parameter.

### Return type

[**List[MaintenanceNoticeRead]**](MaintenanceNoticeRead.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

 - **Content-Type**: Not defined
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**200** | Planned maintenance notices |  -  |
**401** | Unauthenticated |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **list_maintenance_windows**
> List[MaintenanceWindowRead] list_maintenance_windows()

### Example

* Api Key Authentication (ApiKeyHeader):
* Bearer (JWT) Authentication (bearer_auth):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.maintenance_window_read import MaintenanceWindowRead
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
    api_instance = pulsegrid_sdk.CrateApiMaintenanceApi(api_client)

    try:
        api_response = api_instance.list_maintenance_windows()
        print("The response of CrateApiMaintenanceApi->list_maintenance_windows:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CrateApiMaintenanceApi->list_maintenance_windows: %s\n" % e)
```



### Parameters

This endpoint does not need any parameter.

### Return type

[**List[MaintenanceWindowRead]**](MaintenanceWindowRead.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

 - **Content-Type**: Not defined
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**200** | Maintenance windows |  -  |
**401** | Unauthenticated |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **maintenance_calendar**
> List[MaintenanceCalendarEvent] maintenance_calendar()

### Example

* Api Key Authentication (ApiKeyHeader):
* Bearer (JWT) Authentication (bearer_auth):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.maintenance_calendar_event import MaintenanceCalendarEvent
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
    api_instance = pulsegrid_sdk.CrateApiMaintenanceApi(api_client)

    try:
        api_response = api_instance.maintenance_calendar()
        print("The response of CrateApiMaintenanceApi->maintenance_calendar:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CrateApiMaintenanceApi->maintenance_calendar: %s\n" % e)
```



### Parameters

This endpoint does not need any parameter.

### Return type

[**List[MaintenanceCalendarEvent]**](MaintenanceCalendarEvent.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

 - **Content-Type**: Not defined
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**200** | Calendar events |  -  |
**401** | Unauthenticated |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **patch_maintenance_window**
> MaintenanceWindowRead patch_maintenance_window(window_id, body)

Patch a maintenance window. The org-owned row resolves first (404), then session-authenticated callers get 410 — no body parsing, update, or audit row follows on the 410 path. API-key callers (Terraform) patch normally; the copilot bypasses via `patch_window_in_tx`.

### Example

* Api Key Authentication (ApiKeyHeader):
* Bearer (JWT) Authentication (bearer_auth):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.maintenance_window_read import MaintenanceWindowRead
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
    api_instance = pulsegrid_sdk.CrateApiMaintenanceApi(api_client)
    window_id = 56 # int | 
    body = None # object | 

    try:
        # Patch a maintenance window. The org-owned row resolves first (404), then session-authenticated callers get 410 — no body parsing, update, or audit row follows on the 410 path. API-key callers (Terraform) patch normally; the copilot bypasses via `patch_window_in_tx`.
        api_response = api_instance.patch_maintenance_window(window_id, body)
        print("The response of CrateApiMaintenanceApi->patch_maintenance_window:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CrateApiMaintenanceApi->patch_maintenance_window: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **window_id** | **int**|  | 
 **body** | **object**|  | 

### Return type

[**MaintenanceWindowRead**](MaintenanceWindowRead.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

 - **Content-Type**: application/json
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**200** | Updated (API-key callers only) |  -  |
**401** | Unauthenticated |  -  |
**403** | Requires a writer role |  -  |
**404** | Resource not found |  -  |
**410** | Manual maintenance-window edits are deprecated for session callers; use the AI copilot |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **preview_maintenance_occurrences**
> List[MaintenanceOccurrencePreview] preview_maintenance_occurrences(window_id)

### Example

* Api Key Authentication (ApiKeyHeader):
* Bearer (JWT) Authentication (bearer_auth):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.maintenance_occurrence_preview import MaintenanceOccurrencePreview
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
    api_instance = pulsegrid_sdk.CrateApiMaintenanceApi(api_client)
    window_id = 56 # int | 

    try:
        api_response = api_instance.preview_maintenance_occurrences(window_id)
        print("The response of CrateApiMaintenanceApi->preview_maintenance_occurrences:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CrateApiMaintenanceApi->preview_maintenance_occurrences: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **window_id** | **int**|  | 

### Return type

[**List[MaintenanceOccurrencePreview]**](MaintenanceOccurrencePreview.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

 - **Content-Type**: Not defined
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**200** | Occurrence preview |  -  |
**401** | Unauthenticated |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

