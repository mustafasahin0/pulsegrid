# pulsegrid_sdk.ScheduledReportsApi

All URIs are relative to *http://localhost*

Method | HTTP request | Description
------------- | ------------- | -------------
[**create_scheduled_report_api_v1_scheduled_reports_post**](ScheduledReportsApi.md#create_scheduled_report_api_v1_scheduled_reports_post) | **POST** /api/v1/scheduled-reports | Create Scheduled Report
[**delete_scheduled_report_api_v1_scheduled_reports_report_id_delete**](ScheduledReportsApi.md#delete_scheduled_report_api_v1_scheduled_reports_report_id_delete) | **DELETE** /api/v1/scheduled-reports/{report_id} | Delete Scheduled Report
[**get_scheduled_report_api_v1_scheduled_reports_report_id_get**](ScheduledReportsApi.md#get_scheduled_report_api_v1_scheduled_reports_report_id_get) | **GET** /api/v1/scheduled-reports/{report_id} | Get Scheduled Report
[**list_report_runs_api_v1_scheduled_reports_report_id_runs_get**](ScheduledReportsApi.md#list_report_runs_api_v1_scheduled_reports_report_id_runs_get) | **GET** /api/v1/scheduled-reports/{report_id}/runs | List Report Runs
[**list_scheduled_reports_api_v1_scheduled_reports_get**](ScheduledReportsApi.md#list_scheduled_reports_api_v1_scheduled_reports_get) | **GET** /api/v1/scheduled-reports | List Scheduled Reports
[**patch_scheduled_report_api_v1_scheduled_reports_report_id_patch**](ScheduledReportsApi.md#patch_scheduled_report_api_v1_scheduled_reports_report_id_patch) | **PATCH** /api/v1/scheduled-reports/{report_id} | Patch Scheduled Report
[**run_scheduled_report_api_v1_scheduled_reports_report_id_run_post**](ScheduledReportsApi.md#run_scheduled_report_api_v1_scheduled_reports_report_id_run_post) | **POST** /api/v1/scheduled-reports/{report_id}/run | Run Scheduled Report


# **create_scheduled_report_api_v1_scheduled_reports_post**
> ScheduledReportRead create_scheduled_report_api_v1_scheduled_reports_post(scheduled_report_create_request)

Create Scheduled Report

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.scheduled_report_create_request import ScheduledReportCreateRequest
from pulsegrid_sdk.models.scheduled_report_read import ScheduledReportRead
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
    api_instance = pulsegrid_sdk.ScheduledReportsApi(api_client)
    scheduled_report_create_request = pulsegrid_sdk.ScheduledReportCreateRequest() # ScheduledReportCreateRequest | 

    try:
        # Create Scheduled Report
        api_response = api_instance.create_scheduled_report_api_v1_scheduled_reports_post(scheduled_report_create_request)
        print("The response of ScheduledReportsApi->create_scheduled_report_api_v1_scheduled_reports_post:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling ScheduledReportsApi->create_scheduled_report_api_v1_scheduled_reports_post: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **scheduled_report_create_request** | [**ScheduledReportCreateRequest**](ScheduledReportCreateRequest.md)|  | 

### Return type

[**ScheduledReportRead**](ScheduledReportRead.md)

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

# **delete_scheduled_report_api_v1_scheduled_reports_report_id_delete**
> delete_scheduled_report_api_v1_scheduled_reports_report_id_delete(report_id)

Delete Scheduled Report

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
    api_instance = pulsegrid_sdk.ScheduledReportsApi(api_client)
    report_id = 56 # int | 

    try:
        # Delete Scheduled Report
        api_instance.delete_scheduled_report_api_v1_scheduled_reports_report_id_delete(report_id)
    except Exception as e:
        print("Exception when calling ScheduledReportsApi->delete_scheduled_report_api_v1_scheduled_reports_report_id_delete: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **report_id** | **int**|  | 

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

# **get_scheduled_report_api_v1_scheduled_reports_report_id_get**
> ScheduledReportRead get_scheduled_report_api_v1_scheduled_reports_report_id_get(report_id)

Get Scheduled Report

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.scheduled_report_read import ScheduledReportRead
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
    api_instance = pulsegrid_sdk.ScheduledReportsApi(api_client)
    report_id = 56 # int | 

    try:
        # Get Scheduled Report
        api_response = api_instance.get_scheduled_report_api_v1_scheduled_reports_report_id_get(report_id)
        print("The response of ScheduledReportsApi->get_scheduled_report_api_v1_scheduled_reports_report_id_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling ScheduledReportsApi->get_scheduled_report_api_v1_scheduled_reports_report_id_get: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **report_id** | **int**|  | 

### Return type

[**ScheduledReportRead**](ScheduledReportRead.md)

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

# **list_report_runs_api_v1_scheduled_reports_report_id_runs_get**
> List[ReportRunRead] list_report_runs_api_v1_scheduled_reports_report_id_runs_get(report_id, limit=limit, offset=offset)

List Report Runs

Recent runs for *report_id*, newest first (drives the history drawer).

Issue #217: ``limit`` / ``offset`` bound the page. ``ReportRun`` rows are
appended one per manual run and nothing in ``backend/app`` prunes them
(only the parent's ``ON DELETE CASCADE`` removes any), so the unbounded
list made one GET cost the sum of the whole run history — and every row
carries ``summary_json``, the full rendered digest (per-monitor uptime
stats, incident counts, summary JSON). The bounds mirror
``GET /audit-logs`` and #208's config-snapshot list: same parameter
names, same default 50 and maximum 200, and the same
``created_at`` desc + ``id`` desc ordering that ``offset`` pages through.

The default is 50 rather than the tighter 20/100 shape used by
``list_workflow_runs`` deliberately: the reports-page drawer has no
pagination UI, so a small default would silently hide history users can
see today. 50 keeps every realistic history intact on the first page.

``summary_json`` deliberately stays on the row. The issue's second
suggestion (metadata-only list, digest served from a per-run fetch) is a
response-schema change with a far wider blast radius than the defect
requires, and #208 is the in-repo precedent for why it is unsafe: a
credential-redaction test reads the payload field off the LIST endpoint.
So this fix bounds the transfer and changes nothing about what a row
contains — ``test_every_row_keeps_summary`` pins that.

The tenant predicate is untouched: ``_get_org_report`` still 404s a
foreign ``report_id`` before any row is read.

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.report_run_read import ReportRunRead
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
    api_instance = pulsegrid_sdk.ScheduledReportsApi(api_client)
    report_id = 56 # int | 
    limit = 50 # int |  (optional) (default to 50)
    offset = 0 # int |  (optional) (default to 0)

    try:
        # List Report Runs
        api_response = api_instance.list_report_runs_api_v1_scheduled_reports_report_id_runs_get(report_id, limit=limit, offset=offset)
        print("The response of ScheduledReportsApi->list_report_runs_api_v1_scheduled_reports_report_id_runs_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling ScheduledReportsApi->list_report_runs_api_v1_scheduled_reports_report_id_runs_get: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **report_id** | **int**|  | 
 **limit** | **int**|  | [optional] [default to 50]
 **offset** | **int**|  | [optional] [default to 0]

### Return type

[**List[ReportRunRead]**](ReportRunRead.md)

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

# **list_scheduled_reports_api_v1_scheduled_reports_get**
> List[ScheduledReportRead] list_scheduled_reports_api_v1_scheduled_reports_get()

List Scheduled Reports

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.scheduled_report_read import ScheduledReportRead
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
    api_instance = pulsegrid_sdk.ScheduledReportsApi(api_client)

    try:
        # List Scheduled Reports
        api_response = api_instance.list_scheduled_reports_api_v1_scheduled_reports_get()
        print("The response of ScheduledReportsApi->list_scheduled_reports_api_v1_scheduled_reports_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling ScheduledReportsApi->list_scheduled_reports_api_v1_scheduled_reports_get: %s\n" % e)
```



### Parameters

This endpoint does not need any parameter.

### Return type

[**List[ScheduledReportRead]**](ScheduledReportRead.md)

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

# **patch_scheduled_report_api_v1_scheduled_reports_report_id_patch**
> ScheduledReportRead patch_scheduled_report_api_v1_scheduled_reports_report_id_patch(report_id, scheduled_report_patch_request)

Patch Scheduled Report

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.scheduled_report_patch_request import ScheduledReportPatchRequest
from pulsegrid_sdk.models.scheduled_report_read import ScheduledReportRead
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
    api_instance = pulsegrid_sdk.ScheduledReportsApi(api_client)
    report_id = 56 # int | 
    scheduled_report_patch_request = pulsegrid_sdk.ScheduledReportPatchRequest() # ScheduledReportPatchRequest | 

    try:
        # Patch Scheduled Report
        api_response = api_instance.patch_scheduled_report_api_v1_scheduled_reports_report_id_patch(report_id, scheduled_report_patch_request)
        print("The response of ScheduledReportsApi->patch_scheduled_report_api_v1_scheduled_reports_report_id_patch:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling ScheduledReportsApi->patch_scheduled_report_api_v1_scheduled_reports_report_id_patch: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **report_id** | **int**|  | 
 **scheduled_report_patch_request** | [**ScheduledReportPatchRequest**](ScheduledReportPatchRequest.md)|  | 

### Return type

[**ScheduledReportRead**](ScheduledReportRead.md)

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

# **run_scheduled_report_api_v1_scheduled_reports_report_id_run_post**
> ReportRunRead run_scheduled_report_api_v1_scheduled_reports_report_id_run_post(report_id)

Run Scheduled Report

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.report_run_read import ReportRunRead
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
    api_instance = pulsegrid_sdk.ScheduledReportsApi(api_client)
    report_id = 56 # int | 

    try:
        # Run Scheduled Report
        api_response = api_instance.run_scheduled_report_api_v1_scheduled_reports_report_id_run_post(report_id)
        print("The response of ScheduledReportsApi->run_scheduled_report_api_v1_scheduled_reports_report_id_run_post:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling ScheduledReportsApi->run_scheduled_report_api_v1_scheduled_reports_report_id_run_post: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **report_id** | **int**|  | 

### Return type

[**ReportRunRead**](ReportRunRead.md)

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

