# pulsegrid_sdk.MonitorsApi

All URIs are relative to *http://localhost*

Method | HTTP request | Description
------------- | ------------- | -------------
[**bulk_monitors_api_v1_monitors_bulk_post**](MonitorsApi.md#bulk_monitors_api_v1_monitors_bulk_post) | **POST** /api/v1/monitors/bulk | Bulk Monitors
[**check_now_api_v1_monitors_monitor_id_check_now_post**](MonitorsApi.md#check_now_api_v1_monitors_monitor_id_check_now_post) | **POST** /api/v1/monitors/{monitor_id}/check-now | Check Now
[**create_monitor_api_v1_monitors_post**](MonitorsApi.md#create_monitor_api_v1_monitors_post) | **POST** /api/v1/monitors | Create Monitor
[**delete_monitor_api_v1_monitors_monitor_id_delete**](MonitorsApi.md#delete_monitor_api_v1_monitors_monitor_id_delete) | **DELETE** /api/v1/monitors/{monitor_id} | Delete Monitor
[**diff_revisions_api_v1_monitors_monitor_id_revisions_diff_get**](MonitorsApi.md#diff_revisions_api_v1_monitors_monitor_id_revisions_diff_get) | **GET** /api/v1/monitors/{monitor_id}/revisions/diff | Diff Revisions
[**get_monitor_api_v1_monitors_monitor_id_get**](MonitorsApi.md#get_monitor_api_v1_monitors_monitor_id_get) | **GET** /api/v1/monitors/{monitor_id} | Get Monitor
[**get_revision_api_v1_monitors_monitor_id_revisions_revision_id_get**](MonitorsApi.md#get_revision_api_v1_monitors_monitor_id_revisions_revision_id_get) | **GET** /api/v1/monitors/{monitor_id}/revisions/{revision_id} | Get Revision
[**list_monitors_api_v1_monitors_get**](MonitorsApi.md#list_monitors_api_v1_monitors_get) | **GET** /api/v1/monitors | List Monitors
[**list_revisions_api_v1_monitors_monitor_id_revisions_get**](MonitorsApi.md#list_revisions_api_v1_monitors_monitor_id_revisions_get) | **GET** /api/v1/monitors/{monitor_id}/revisions | List Revisions
[**monitor_browser_run_screenshot_api_v1_monitors_monitor_id_browser_runs_run_id_screenshot_get**](MonitorsApi.md#monitor_browser_run_screenshot_api_v1_monitors_monitor_id_browser_runs_run_id_screenshot_get) | **GET** /api/v1/monitors/{monitor_id}/browser-runs/{run_id}/screenshot | Monitor Browser Run Screenshot
[**monitor_browser_runs_api_v1_monitors_monitor_id_browser_runs_get**](MonitorsApi.md#monitor_browser_runs_api_v1_monitors_monitor_id_browser_runs_get) | **GET** /api/v1/monitors/{monitor_id}/browser-runs | Monitor Browser Runs
[**monitor_history_api_v1_monitors_monitor_id_history_get**](MonitorsApi.md#monitor_history_api_v1_monitors_monitor_id_history_get) | **GET** /api/v1/monitors/{monitor_id}/history | Monitor History
[**monitor_metrics_api_v1_monitors_monitor_id_metrics_get**](MonitorsApi.md#monitor_metrics_api_v1_monitors_monitor_id_metrics_get) | **GET** /api/v1/monitors/{monitor_id}/metrics | Monitor Metrics
[**monitor_stats_api_v1_monitors_monitor_id_stats_get**](MonitorsApi.md#monitor_stats_api_v1_monitors_monitor_id_stats_get) | **GET** /api/v1/monitors/{monitor_id}/stats | Monitor Stats
[**restore_revision_api_v1_monitors_monitor_id_revisions_revision_id_restore_post**](MonitorsApi.md#restore_revision_api_v1_monitors_monitor_id_revisions_revision_id_restore_post) | **POST** /api/v1/monitors/{monitor_id}/revisions/{revision_id}/restore | Restore Revision
[**update_monitor_api_v1_monitors_monitor_id_patch**](MonitorsApi.md#update_monitor_api_v1_monitors_monitor_id_patch) | **PATCH** /api/v1/monitors/{monitor_id} | Update Monitor


# **bulk_monitors_api_v1_monitors_bulk_post**
> MonitorBulkResult bulk_monitors_api_v1_monitors_bulk_post(monitor_bulk_request)

Bulk Monitors

V6.2: one action over many monitors — pause / resume / assign_group /
add_tag / delete. Every id must belong to the org (404 otherwise; there
is no partial application). The whole batch commits in one transaction
and is recorded as a single ``monitor.bulk`` audit row.

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.monitor_bulk_request import MonitorBulkRequest
from pulsegrid_sdk.models.monitor_bulk_result import MonitorBulkResult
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
    api_instance = pulsegrid_sdk.MonitorsApi(api_client)
    monitor_bulk_request = pulsegrid_sdk.MonitorBulkRequest() # MonitorBulkRequest | 

    try:
        # Bulk Monitors
        api_response = api_instance.bulk_monitors_api_v1_monitors_bulk_post(monitor_bulk_request)
        print("The response of MonitorsApi->bulk_monitors_api_v1_monitors_bulk_post:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling MonitorsApi->bulk_monitors_api_v1_monitors_bulk_post: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **monitor_bulk_request** | [**MonitorBulkRequest**](MonitorBulkRequest.md)|  | 

### Return type

[**MonitorBulkResult**](MonitorBulkResult.md)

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

# **check_now_api_v1_monitors_monitor_id_check_now_post**
> CheckResultRead check_now_api_v1_monitors_monitor_id_check_now_post(monitor_id)

Check Now

Run one synthetic check per region immediately and record the results.

V4.3: every per-region row is persisted (visible via /history); the
response carries the aggregated worst-region outcome.

V16.4 fix: agent-assigned monitors are rejected (422) — check-now
executes cloud-side, which would (a) duplicate the agent's
execution and (b) turn a save-time-SSRF-exempt private assigned
target into a cloud-side fetch vector. Assigned monitors are
checked by their agent; poll/post via /probe-agents/me/* instead.

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.check_result_read import CheckResultRead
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
    api_instance = pulsegrid_sdk.MonitorsApi(api_client)
    monitor_id = 56 # int | 

    try:
        # Check Now
        api_response = api_instance.check_now_api_v1_monitors_monitor_id_check_now_post(monitor_id)
        print("The response of MonitorsApi->check_now_api_v1_monitors_monitor_id_check_now_post:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling MonitorsApi->check_now_api_v1_monitors_monitor_id_check_now_post: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **monitor_id** | **int**|  | 

### Return type

[**CheckResultRead**](CheckResultRead.md)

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

# **create_monitor_api_v1_monitors_post**
> MonitorRead create_monitor_api_v1_monitors_post(monitor_create_request)

Create Monitor

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.monitor_create_request import MonitorCreateRequest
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

# Configure API key authorization: APIKeyHeader
configuration.api_key['APIKeyHeader'] = os.environ["API_KEY"]

# Uncomment below to setup prefix (e.g. Bearer) for API key, if needed
# configuration.api_key_prefix['APIKeyHeader'] = 'Bearer'

configuration.access_token = os.environ["ACCESS_TOKEN"]

# Enter a context with an instance of the API client
with pulsegrid_sdk.ApiClient(configuration) as api_client:
    # Create an instance of the API class
    api_instance = pulsegrid_sdk.MonitorsApi(api_client)
    monitor_create_request = pulsegrid_sdk.MonitorCreateRequest() # MonitorCreateRequest | 

    try:
        # Create Monitor
        api_response = api_instance.create_monitor_api_v1_monitors_post(monitor_create_request)
        print("The response of MonitorsApi->create_monitor_api_v1_monitors_post:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling MonitorsApi->create_monitor_api_v1_monitors_post: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **monitor_create_request** | [**MonitorCreateRequest**](MonitorCreateRequest.md)|  | 

### Return type

[**MonitorRead**](MonitorRead.md)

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

# **delete_monitor_api_v1_monitors_monitor_id_delete**
> delete_monitor_api_v1_monitors_monitor_id_delete(monitor_id)

Delete Monitor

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
    api_instance = pulsegrid_sdk.MonitorsApi(api_client)
    monitor_id = 56 # int | 

    try:
        # Delete Monitor
        api_instance.delete_monitor_api_v1_monitors_monitor_id_delete(monitor_id)
    except Exception as e:
        print("Exception when calling MonitorsApi->delete_monitor_api_v1_monitors_monitor_id_delete: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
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

# **diff_revisions_api_v1_monitors_monitor_id_revisions_diff_get**
> RevisionDiffResponse diff_revisions_api_v1_monitors_monitor_id_revisions_diff_get(monitor_id, var_from, to)

Diff Revisions

Field-level diff between two revisions (``?from=&to=`` versions).

``changes`` lists only the fields whose values differ, in
``MONITOR_CONFIG_FIELDS`` order; the direction is from → to, so
swapping the two versions swaps the ``from_value`` / ``to_value``
columns. Identical versions (or identical configs) yield an empty
``changes`` list.

Issue #112: member-facing read — for everyone but a human writer
role the credential field's ``from_value`` / ``to_value`` are
masked. The changed-field list itself stays truthful (a member may
learn that headers changed, never to or from what), and change
detection runs against the raw snapshots, so masking never alters
which fields are reported.

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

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

# Configure API key authorization: APIKeyHeader
configuration.api_key['APIKeyHeader'] = os.environ["API_KEY"]

# Uncomment below to setup prefix (e.g. Bearer) for API key, if needed
# configuration.api_key_prefix['APIKeyHeader'] = 'Bearer'

configuration.access_token = os.environ["ACCESS_TOKEN"]

# Enter a context with an instance of the API client
with pulsegrid_sdk.ApiClient(configuration) as api_client:
    # Create an instance of the API class
    api_instance = pulsegrid_sdk.MonitorsApi(api_client)
    monitor_id = 56 # int | 
    var_from = 56 # int | 
    to = 56 # int | 

    try:
        # Diff Revisions
        api_response = api_instance.diff_revisions_api_v1_monitors_monitor_id_revisions_diff_get(monitor_id, var_from, to)
        print("The response of MonitorsApi->diff_revisions_api_v1_monitors_monitor_id_revisions_diff_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling MonitorsApi->diff_revisions_api_v1_monitors_monitor_id_revisions_diff_get: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **monitor_id** | **int**|  | 
 **var_from** | **int**|  | 
 **to** | **int**|  | 

### Return type

[**RevisionDiffResponse**](RevisionDiffResponse.md)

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

# **get_monitor_api_v1_monitors_monitor_id_get**
> MonitorRead get_monitor_api_v1_monitors_monitor_id_get(monitor_id)

Get Monitor

Member-facing read — header credentials masked for non-writers (#70).

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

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

# Configure API key authorization: APIKeyHeader
configuration.api_key['APIKeyHeader'] = os.environ["API_KEY"]

# Uncomment below to setup prefix (e.g. Bearer) for API key, if needed
# configuration.api_key_prefix['APIKeyHeader'] = 'Bearer'

configuration.access_token = os.environ["ACCESS_TOKEN"]

# Enter a context with an instance of the API client
with pulsegrid_sdk.ApiClient(configuration) as api_client:
    # Create an instance of the API class
    api_instance = pulsegrid_sdk.MonitorsApi(api_client)
    monitor_id = 56 # int | 

    try:
        # Get Monitor
        api_response = api_instance.get_monitor_api_v1_monitors_monitor_id_get(monitor_id)
        print("The response of MonitorsApi->get_monitor_api_v1_monitors_monitor_id_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling MonitorsApi->get_monitor_api_v1_monitors_monitor_id_get: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **monitor_id** | **int**|  | 

### Return type

[**MonitorRead**](MonitorRead.md)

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

# **get_revision_api_v1_monitors_monitor_id_revisions_revision_id_get**
> MonitorRevisionRead get_revision_api_v1_monitors_monitor_id_revisions_revision_id_get(monitor_id, revision_id)

Get Revision

One revision, snapshot included.

Issue #112: member-facing read — snapshot header credentials are
masked for everyone but a human writer role (see ``_revision_read``).

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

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

# Configure API key authorization: APIKeyHeader
configuration.api_key['APIKeyHeader'] = os.environ["API_KEY"]

# Uncomment below to setup prefix (e.g. Bearer) for API key, if needed
# configuration.api_key_prefix['APIKeyHeader'] = 'Bearer'

configuration.access_token = os.environ["ACCESS_TOKEN"]

# Enter a context with an instance of the API client
with pulsegrid_sdk.ApiClient(configuration) as api_client:
    # Create an instance of the API class
    api_instance = pulsegrid_sdk.MonitorsApi(api_client)
    monitor_id = 56 # int | 
    revision_id = 56 # int | 

    try:
        # Get Revision
        api_response = api_instance.get_revision_api_v1_monitors_monitor_id_revisions_revision_id_get(monitor_id, revision_id)
        print("The response of MonitorsApi->get_revision_api_v1_monitors_monitor_id_revisions_revision_id_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling MonitorsApi->get_revision_api_v1_monitors_monitor_id_revisions_revision_id_get: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **monitor_id** | **int**|  | 
 **revision_id** | **int**|  | 

### Return type

[**MonitorRevisionRead**](MonitorRevisionRead.md)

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

# **list_monitors_api_v1_monitors_get**
> List[MonitorRead] list_monitors_api_v1_monitors_get(group_id=group_id, tag=tag)

List Monitors

V6.2: optional ``group_id`` / ``tag`` filters.

``group_id`` filters in SQL (indexed column); ``tag`` matches one tag
exactly in Python — tags live in a JSON string column, and parsing per
row keeps the match exact and dialect-independent.

Issue #70: member-facing read — custom-header credentials are
masked for everyone but a human writer role that configures them.

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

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

# Configure API key authorization: APIKeyHeader
configuration.api_key['APIKeyHeader'] = os.environ["API_KEY"]

# Uncomment below to setup prefix (e.g. Bearer) for API key, if needed
# configuration.api_key_prefix['APIKeyHeader'] = 'Bearer'

configuration.access_token = os.environ["ACCESS_TOKEN"]

# Enter a context with an instance of the API client
with pulsegrid_sdk.ApiClient(configuration) as api_client:
    # Create an instance of the API class
    api_instance = pulsegrid_sdk.MonitorsApi(api_client)
    group_id = 56 # int |  (optional)
    tag = 'tag_example' # str |  (optional)

    try:
        # List Monitors
        api_response = api_instance.list_monitors_api_v1_monitors_get(group_id=group_id, tag=tag)
        print("The response of MonitorsApi->list_monitors_api_v1_monitors_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling MonitorsApi->list_monitors_api_v1_monitors_get: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **group_id** | **int**|  | [optional] 
 **tag** | **str**|  | [optional] 

### Return type

[**List[MonitorRead]**](MonitorRead.md)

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

# **list_revisions_api_v1_monitors_monitor_id_revisions_get**
> List[MonitorRevisionRead] list_revisions_api_v1_monitors_monitor_id_revisions_get(monitor_id, limit=limit)

List Revisions

Revision history for one monitor, newest first.

``limit`` caps the page — revisions accumulate one row per
effective update, so long-lived monitors can have many.

Issue #112: member-facing read — snapshot header credentials are
masked for everyone but a human writer role (a write-scoped key's
synthetic admin membership is masked too).

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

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

# Configure API key authorization: APIKeyHeader
configuration.api_key['APIKeyHeader'] = os.environ["API_KEY"]

# Uncomment below to setup prefix (e.g. Bearer) for API key, if needed
# configuration.api_key_prefix['APIKeyHeader'] = 'Bearer'

configuration.access_token = os.environ["ACCESS_TOKEN"]

# Enter a context with an instance of the API client
with pulsegrid_sdk.ApiClient(configuration) as api_client:
    # Create an instance of the API class
    api_instance = pulsegrid_sdk.MonitorsApi(api_client)
    monitor_id = 56 # int | 
    limit = 100 # int |  (optional) (default to 100)

    try:
        # List Revisions
        api_response = api_instance.list_revisions_api_v1_monitors_monitor_id_revisions_get(monitor_id, limit=limit)
        print("The response of MonitorsApi->list_revisions_api_v1_monitors_monitor_id_revisions_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling MonitorsApi->list_revisions_api_v1_monitors_monitor_id_revisions_get: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **monitor_id** | **int**|  | 
 **limit** | **int**|  | [optional] [default to 100]

### Return type

[**List[MonitorRevisionRead]**](MonitorRevisionRead.md)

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

# **monitor_browser_run_screenshot_api_v1_monitors_monitor_id_browser_runs_run_id_screenshot_get**
> object monitor_browser_run_screenshot_api_v1_monitors_monitor_id_browser_runs_run_id_screenshot_get(monitor_id, run_id)

Monitor Browser Run Screenshot

V18: failure screenshot for a browser run (writers only).

Screenshots are secret-bearing (page content may show filled
credentials), so API-key principals are rejected even when they hold
a writer role, and the response is ``private, no-store``.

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
    api_instance = pulsegrid_sdk.MonitorsApi(api_client)
    monitor_id = 56 # int | 
    run_id = 56 # int | 

    try:
        # Monitor Browser Run Screenshot
        api_response = api_instance.monitor_browser_run_screenshot_api_v1_monitors_monitor_id_browser_runs_run_id_screenshot_get(monitor_id, run_id)
        print("The response of MonitorsApi->monitor_browser_run_screenshot_api_v1_monitors_monitor_id_browser_runs_run_id_screenshot_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling MonitorsApi->monitor_browser_run_screenshot_api_v1_monitors_monitor_id_browser_runs_run_id_screenshot_get: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **monitor_id** | **int**|  | 
 **run_id** | **int**|  | 

### Return type

**object**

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

# **monitor_browser_runs_api_v1_monitors_monitor_id_browser_runs_get**
> List[BrowserRunRead] monitor_browser_runs_api_v1_monitors_monitor_id_browser_runs_get(monitor_id, limit=limit)

Monitor Browser Runs

V18: recent browser runs for a monitor (readable by any member).

Step results never carry fill values, and the screenshot blob is
deliberately not serialized here — fetch it through the gated
screenshot endpoint instead.

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.browser_run_read import BrowserRunRead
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
    api_instance = pulsegrid_sdk.MonitorsApi(api_client)
    monitor_id = 56 # int | 
    limit = 50 # int |  (optional) (default to 50)

    try:
        # Monitor Browser Runs
        api_response = api_instance.monitor_browser_runs_api_v1_monitors_monitor_id_browser_runs_get(monitor_id, limit=limit)
        print("The response of MonitorsApi->monitor_browser_runs_api_v1_monitors_monitor_id_browser_runs_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling MonitorsApi->monitor_browser_runs_api_v1_monitors_monitor_id_browser_runs_get: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **monitor_id** | **int**|  | 
 **limit** | **int**|  | [optional] [default to 50]

### Return type

[**List[BrowserRunRead]**](BrowserRunRead.md)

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

# **monitor_history_api_v1_monitors_monitor_id_history_get**
> List[CheckResultRead] monitor_history_api_v1_monitors_monitor_id_history_get(monitor_id, limit=limit)

Monitor History

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.check_result_read import CheckResultRead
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
    api_instance = pulsegrid_sdk.MonitorsApi(api_client)
    monitor_id = 56 # int | 
    limit = 100 # int |  (optional) (default to 100)

    try:
        # Monitor History
        api_response = api_instance.monitor_history_api_v1_monitors_monitor_id_history_get(monitor_id, limit=limit)
        print("The response of MonitorsApi->monitor_history_api_v1_monitors_monitor_id_history_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling MonitorsApi->monitor_history_api_v1_monitors_monitor_id_history_get: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **monitor_id** | **int**|  | 
 **limit** | **int**|  | [optional] [default to 100]

### Return type

[**List[CheckResultRead]**](CheckResultRead.md)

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

# **monitor_metrics_api_v1_monitors_monitor_id_metrics_get**
> MonitorMetrics monitor_metrics_api_v1_monitors_monitor_id_metrics_get(monitor_id, days=days)

Monitor Metrics

V4.3: p50/p95/p99 latency & uptime over the last N days.

Reported overall (all regions pooled) and per probe region.

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.monitor_metrics import MonitorMetrics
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
    api_instance = pulsegrid_sdk.MonitorsApi(api_client)
    monitor_id = 56 # int | 
    days = 7 # int |  (optional) (default to 7)

    try:
        # Monitor Metrics
        api_response = api_instance.monitor_metrics_api_v1_monitors_monitor_id_metrics_get(monitor_id, days=days)
        print("The response of MonitorsApi->monitor_metrics_api_v1_monitors_monitor_id_metrics_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling MonitorsApi->monitor_metrics_api_v1_monitors_monitor_id_metrics_get: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **monitor_id** | **int**|  | 
 **days** | **int**|  | [optional] [default to 7]

### Return type

[**MonitorMetrics**](MonitorMetrics.md)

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

# **monitor_stats_api_v1_monitors_monitor_id_stats_get**
> MonitorStats monitor_stats_api_v1_monitors_monitor_id_stats_get(monitor_id)

Monitor Stats

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.monitor_stats import MonitorStats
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
    api_instance = pulsegrid_sdk.MonitorsApi(api_client)
    monitor_id = 56 # int | 

    try:
        # Monitor Stats
        api_response = api_instance.monitor_stats_api_v1_monitors_monitor_id_stats_get(monitor_id)
        print("The response of MonitorsApi->monitor_stats_api_v1_monitors_monitor_id_stats_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling MonitorsApi->monitor_stats_api_v1_monitors_monitor_id_stats_get: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **monitor_id** | **int**|  | 

### Return type

[**MonitorStats**](MonitorStats.md)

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

# **restore_revision_api_v1_monitors_monitor_id_revisions_revision_id_restore_post**
> MonitorRead restore_revision_api_v1_monitors_monitor_id_revisions_revision_id_restore_post(monitor_id, revision_id)

Restore Revision

Re-apply a revision's snapshot to the monitor.

The restore itself is recorded as a new revision
(``Restored from vN``) and audited (``monitor.restore``), so the
history stays a truthful timeline. FK targets in the snapshot
(escalation policy, group, probe agent) must still exist in the
org — a 400 otherwise, never a dangling id.

The effective restored row (snapshot over stored values) is
validated before it is applied: a snapshot that would leave a
``dns`` monitor agent-assigned is a 422, the same invariant create
and PATCH enforce (issue #205), and the row is left completely
unchanged.

The response carries the restored monitor's header credentials
masked for everyone but a human writer role — the same policy as the
revision reads above and ``monitors._monitor_read`` (issue #227).

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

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

# Configure API key authorization: APIKeyHeader
configuration.api_key['APIKeyHeader'] = os.environ["API_KEY"]

# Uncomment below to setup prefix (e.g. Bearer) for API key, if needed
# configuration.api_key_prefix['APIKeyHeader'] = 'Bearer'

configuration.access_token = os.environ["ACCESS_TOKEN"]

# Enter a context with an instance of the API client
with pulsegrid_sdk.ApiClient(configuration) as api_client:
    # Create an instance of the API class
    api_instance = pulsegrid_sdk.MonitorsApi(api_client)
    monitor_id = 56 # int | 
    revision_id = 56 # int | 

    try:
        # Restore Revision
        api_response = api_instance.restore_revision_api_v1_monitors_monitor_id_revisions_revision_id_restore_post(monitor_id, revision_id)
        print("The response of MonitorsApi->restore_revision_api_v1_monitors_monitor_id_revisions_revision_id_restore_post:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling MonitorsApi->restore_revision_api_v1_monitors_monitor_id_revisions_revision_id_restore_post: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **monitor_id** | **int**|  | 
 **revision_id** | **int**|  | 

### Return type

[**MonitorRead**](MonitorRead.md)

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

# **update_monitor_api_v1_monitors_monitor_id_patch**
> MonitorRead update_monitor_api_v1_monitors_monitor_id_patch(monitor_id, monitor_update_request)

Update Monitor

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.monitor_read import MonitorRead
from pulsegrid_sdk.models.monitor_update_request import MonitorUpdateRequest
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
    api_instance = pulsegrid_sdk.MonitorsApi(api_client)
    monitor_id = 56 # int | 
    monitor_update_request = pulsegrid_sdk.MonitorUpdateRequest() # MonitorUpdateRequest | 

    try:
        # Update Monitor
        api_response = api_instance.update_monitor_api_v1_monitors_monitor_id_patch(monitor_id, monitor_update_request)
        print("The response of MonitorsApi->update_monitor_api_v1_monitors_monitor_id_patch:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling MonitorsApi->update_monitor_api_v1_monitors_monitor_id_patch: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **monitor_id** | **int**|  | 
 **monitor_update_request** | [**MonitorUpdateRequest**](MonitorUpdateRequest.md)|  | 

### Return type

[**MonitorRead**](MonitorRead.md)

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

