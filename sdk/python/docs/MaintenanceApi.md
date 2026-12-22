# pulsegrid_sdk.MaintenanceApi

All URIs are relative to *http://localhost*

Method | HTTP request | Description
------------- | ------------- | -------------
[**create_maintenance_window_api_v1_maintenance_windows_post**](MaintenanceApi.md#create_maintenance_window_api_v1_maintenance_windows_post) | **POST** /api/v1/maintenance-windows | Create Maintenance Window
[**delete_maintenance_window_api_v1_maintenance_windows_window_id_delete**](MaintenanceApi.md#delete_maintenance_window_api_v1_maintenance_windows_window_id_delete) | **DELETE** /api/v1/maintenance-windows/{window_id} | Delete Maintenance Window
[**list_maintenance_notices_api_v1_maintenance_windows_notices_get**](MaintenanceApi.md#list_maintenance_notices_api_v1_maintenance_windows_notices_get) | **GET** /api/v1/maintenance-windows/notices | List Maintenance Notices
[**list_maintenance_windows_api_v1_maintenance_windows_get**](MaintenanceApi.md#list_maintenance_windows_api_v1_maintenance_windows_get) | **GET** /api/v1/maintenance-windows | List Maintenance Windows
[**maintenance_calendar_api_v1_maintenance_windows_calendar_get**](MaintenanceApi.md#maintenance_calendar_api_v1_maintenance_windows_calendar_get) | **GET** /api/v1/maintenance-windows/calendar | Maintenance Calendar
[**patch_maintenance_window_api_v1_maintenance_windows_window_id_patch**](MaintenanceApi.md#patch_maintenance_window_api_v1_maintenance_windows_window_id_patch) | **PATCH** /api/v1/maintenance-windows/{window_id} | Patch Maintenance Window
[**preview_maintenance_occurrences_api_v1_maintenance_windows_window_id_occurrences_get**](MaintenanceApi.md#preview_maintenance_occurrences_api_v1_maintenance_windows_window_id_occurrences_get) | **GET** /api/v1/maintenance-windows/{window_id}/occurrences | Preview Maintenance Occurrences


# **create_maintenance_window_api_v1_maintenance_windows_post**
> MaintenanceWindowRead create_maintenance_window_api_v1_maintenance_windows_post(maintenance_window_create_request)

Create Maintenance Window

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.maintenance_window_create_request import MaintenanceWindowCreateRequest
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

# Configure API key authorization: APIKeyHeader
configuration.api_key['APIKeyHeader'] = os.environ["API_KEY"]

# Uncomment below to setup prefix (e.g. Bearer) for API key, if needed
# configuration.api_key_prefix['APIKeyHeader'] = 'Bearer'

configuration.access_token = os.environ["ACCESS_TOKEN"]

# Enter a context with an instance of the API client
with pulsegrid_sdk.ApiClient(configuration) as api_client:
    # Create an instance of the API class
    api_instance = pulsegrid_sdk.MaintenanceApi(api_client)
    maintenance_window_create_request = pulsegrid_sdk.MaintenanceWindowCreateRequest() # MaintenanceWindowCreateRequest | 

    try:
        # Create Maintenance Window
        api_response = api_instance.create_maintenance_window_api_v1_maintenance_windows_post(maintenance_window_create_request)
        print("The response of MaintenanceApi->create_maintenance_window_api_v1_maintenance_windows_post:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling MaintenanceApi->create_maintenance_window_api_v1_maintenance_windows_post: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **maintenance_window_create_request** | [**MaintenanceWindowCreateRequest**](MaintenanceWindowCreateRequest.md)|  | 

### Return type

[**MaintenanceWindowRead**](MaintenanceWindowRead.md)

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

# **delete_maintenance_window_api_v1_maintenance_windows_window_id_delete**
> delete_maintenance_window_api_v1_maintenance_windows_window_id_delete(window_id)

Delete Maintenance Window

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
    api_instance = pulsegrid_sdk.MaintenanceApi(api_client)
    window_id = 56 # int | 

    try:
        # Delete Maintenance Window
        api_instance.delete_maintenance_window_api_v1_maintenance_windows_window_id_delete(window_id)
    except Exception as e:
        print("Exception when calling MaintenanceApi->delete_maintenance_window_api_v1_maintenance_windows_window_id_delete: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **window_id** | **int**|  | 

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

# **list_maintenance_notices_api_v1_maintenance_windows_notices_get**
> List[MaintenanceNoticeRead] list_maintenance_notices_api_v1_maintenance_windows_notices_get(window_id=window_id, status=status, limit=limit)

List Maintenance Notices

Planned maintenance notices for the org, newest first (V13.2).

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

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

# Configure API key authorization: APIKeyHeader
configuration.api_key['APIKeyHeader'] = os.environ["API_KEY"]

# Uncomment below to setup prefix (e.g. Bearer) for API key, if needed
# configuration.api_key_prefix['APIKeyHeader'] = 'Bearer'

configuration.access_token = os.environ["ACCESS_TOKEN"]

# Enter a context with an instance of the API client
with pulsegrid_sdk.ApiClient(configuration) as api_client:
    # Create an instance of the API class
    api_instance = pulsegrid_sdk.MaintenanceApi(api_client)
    window_id = 56 # int | Filter by window (optional)
    status = 'status_example' # str | Filter by delivery status (pending|sent|failed|skipped) (optional)
    limit = 50 # int |  (optional) (default to 50)

    try:
        # List Maintenance Notices
        api_response = api_instance.list_maintenance_notices_api_v1_maintenance_windows_notices_get(window_id=window_id, status=status, limit=limit)
        print("The response of MaintenanceApi->list_maintenance_notices_api_v1_maintenance_windows_notices_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling MaintenanceApi->list_maintenance_notices_api_v1_maintenance_windows_notices_get: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **window_id** | **int**| Filter by window | [optional] 
 **status** | **str**| Filter by delivery status (pending|sent|failed|skipped) | [optional] 
 **limit** | **int**|  | [optional] [default to 50]

### Return type

[**List[MaintenanceNoticeRead]**](MaintenanceNoticeRead.md)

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

# **list_maintenance_windows_api_v1_maintenance_windows_get**
> List[MaintenanceWindowRead] list_maintenance_windows_api_v1_maintenance_windows_get(include_occurrences=include_occurrences)

List Maintenance Windows

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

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

# Configure API key authorization: APIKeyHeader
configuration.api_key['APIKeyHeader'] = os.environ["API_KEY"]

# Uncomment below to setup prefix (e.g. Bearer) for API key, if needed
# configuration.api_key_prefix['APIKeyHeader'] = 'Bearer'

configuration.access_token = os.environ["ACCESS_TOKEN"]

# Enter a context with an instance of the API client
with pulsegrid_sdk.ApiClient(configuration) as api_client:
    # Create an instance of the API class
    api_instance = pulsegrid_sdk.MaintenanceApi(api_client)
    include_occurrences = False # bool | Include materialized occurrences of recurring templates (optional) (default to False)

    try:
        # List Maintenance Windows
        api_response = api_instance.list_maintenance_windows_api_v1_maintenance_windows_get(include_occurrences=include_occurrences)
        print("The response of MaintenanceApi->list_maintenance_windows_api_v1_maintenance_windows_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling MaintenanceApi->list_maintenance_windows_api_v1_maintenance_windows_get: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **include_occurrences** | **bool**| Include materialized occurrences of recurring templates | [optional] [default to False]

### Return type

[**List[MaintenanceWindowRead]**](MaintenanceWindowRead.md)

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

# **maintenance_calendar_api_v1_maintenance_windows_calendar_get**
> List[MaintenanceCalendarEvent] maintenance_calendar_api_v1_maintenance_windows_calendar_get(start=start, end=end)

Maintenance Calendar

Every maintenance occurrence overlapping ``start..end`` (V13.3).

One-off windows contribute a single event; recurring templates
contribute their materialized occurrences *plus* a virtual expansion of
the rule, so the calendar is correct even before the worker has
materialized the series. Events are deduped by start time, enriched
with the monitor name, and sorted chronologically.

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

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

# Configure API key authorization: APIKeyHeader
configuration.api_key['APIKeyHeader'] = os.environ["API_KEY"]

# Uncomment below to setup prefix (e.g. Bearer) for API key, if needed
# configuration.api_key_prefix['APIKeyHeader'] = 'Bearer'

configuration.access_token = os.environ["ACCESS_TOKEN"]

# Enter a context with an instance of the API client
with pulsegrid_sdk.ApiClient(configuration) as api_client:
    # Create an instance of the API class
    api_instance = pulsegrid_sdk.MaintenanceApi(api_client)
    start = '2013-10-20T19:20:30+01:00' # datetime | Range start (defaults to the first of the current month) (optional)
    end = '2013-10-20T19:20:30+01:00' # datetime | Range end (defaults to the first of the next month) (optional)

    try:
        # Maintenance Calendar
        api_response = api_instance.maintenance_calendar_api_v1_maintenance_windows_calendar_get(start=start, end=end)
        print("The response of MaintenanceApi->maintenance_calendar_api_v1_maintenance_windows_calendar_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling MaintenanceApi->maintenance_calendar_api_v1_maintenance_windows_calendar_get: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **start** | **datetime**| Range start (defaults to the first of the current month) | [optional] 
 **end** | **datetime**| Range end (defaults to the first of the next month) | [optional] 

### Return type

[**List[MaintenanceCalendarEvent]**](MaintenanceCalendarEvent.md)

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

# **patch_maintenance_window_api_v1_maintenance_windows_window_id_patch**
> MaintenanceWindowRead patch_maintenance_window_api_v1_maintenance_windows_window_id_patch(window_id, maintenance_window_patch_request)

Patch Maintenance Window

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.maintenance_window_patch_request import MaintenanceWindowPatchRequest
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

# Configure API key authorization: APIKeyHeader
configuration.api_key['APIKeyHeader'] = os.environ["API_KEY"]

# Uncomment below to setup prefix (e.g. Bearer) for API key, if needed
# configuration.api_key_prefix['APIKeyHeader'] = 'Bearer'

configuration.access_token = os.environ["ACCESS_TOKEN"]

# Enter a context with an instance of the API client
with pulsegrid_sdk.ApiClient(configuration) as api_client:
    # Create an instance of the API class
    api_instance = pulsegrid_sdk.MaintenanceApi(api_client)
    window_id = 56 # int | 
    maintenance_window_patch_request = pulsegrid_sdk.MaintenanceWindowPatchRequest() # MaintenanceWindowPatchRequest | 

    try:
        # Patch Maintenance Window
        api_response = api_instance.patch_maintenance_window_api_v1_maintenance_windows_window_id_patch(window_id, maintenance_window_patch_request)
        print("The response of MaintenanceApi->patch_maintenance_window_api_v1_maintenance_windows_window_id_patch:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling MaintenanceApi->patch_maintenance_window_api_v1_maintenance_windows_window_id_patch: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **window_id** | **int**|  | 
 **maintenance_window_patch_request** | [**MaintenanceWindowPatchRequest**](MaintenanceWindowPatchRequest.md)|  | 

### Return type

[**MaintenanceWindowRead**](MaintenanceWindowRead.md)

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

# **preview_maintenance_occurrences_api_v1_maintenance_windows_window_id_occurrences_get**
> List[MaintenanceOccurrencePreview] preview_maintenance_occurrences_api_v1_maintenance_windows_window_id_occurrences_get(window_id, until=until, limit=limit)

Preview Maintenance Occurrences

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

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

# Configure API key authorization: APIKeyHeader
configuration.api_key['APIKeyHeader'] = os.environ["API_KEY"]

# Uncomment below to setup prefix (e.g. Bearer) for API key, if needed
# configuration.api_key_prefix['APIKeyHeader'] = 'Bearer'

configuration.access_token = os.environ["ACCESS_TOKEN"]

# Enter a context with an instance of the API client
with pulsegrid_sdk.ApiClient(configuration) as api_client:
    # Create an instance of the API class
    api_instance = pulsegrid_sdk.MaintenanceApi(api_client)
    window_id = 56 # int | 
    until = '2013-10-20T19:20:30+01:00' # datetime | Only return occurrences starting at or before this time (at most 365 days ahead) (optional)
    limit = 50 # int |  (optional) (default to 50)

    try:
        # Preview Maintenance Occurrences
        api_response = api_instance.preview_maintenance_occurrences_api_v1_maintenance_windows_window_id_occurrences_get(window_id, until=until, limit=limit)
        print("The response of MaintenanceApi->preview_maintenance_occurrences_api_v1_maintenance_windows_window_id_occurrences_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling MaintenanceApi->preview_maintenance_occurrences_api_v1_maintenance_windows_window_id_occurrences_get: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **window_id** | **int**|  | 
 **until** | **datetime**| Only return occurrences starting at or before this time (at most 365 days ahead) | [optional] 
 **limit** | **int**|  | [optional] [default to 50]

### Return type

[**List[MaintenanceOccurrencePreview]**](MaintenanceOccurrencePreview.md)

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

