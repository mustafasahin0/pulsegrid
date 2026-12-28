# pulsegrid_sdk.CrateApiScheduledReportsApi

All URIs are relative to *http://localhost*

Method | HTTP request | Description
------------- | ------------- | -------------
[**create_scheduled_report**](CrateApiScheduledReportsApi.md#create_scheduled_report) | **POST** /api/v1/scheduled-reports | 
[**delete_scheduled_report**](CrateApiScheduledReportsApi.md#delete_scheduled_report) | **DELETE** /api/v1/scheduled-reports/{report_id} | 
[**get_scheduled_report**](CrateApiScheduledReportsApi.md#get_scheduled_report) | **GET** /api/v1/scheduled-reports/{report_id} | 
[**list_report_runs**](CrateApiScheduledReportsApi.md#list_report_runs) | **GET** /api/v1/scheduled-reports/{report_id}/runs | 
[**list_scheduled_reports**](CrateApiScheduledReportsApi.md#list_scheduled_reports) | **GET** /api/v1/scheduled-reports | 
[**patch_scheduled_report**](CrateApiScheduledReportsApi.md#patch_scheduled_report) | **PATCH** /api/v1/scheduled-reports/{report_id} | 
[**run_scheduled_report**](CrateApiScheduledReportsApi.md#run_scheduled_report) | **POST** /api/v1/scheduled-reports/{report_id}/run | 


# **create_scheduled_report**
> ScheduledReportRead create_scheduled_report(body)

### Example

* Api Key Authentication (ApiKeyHeader):
* Bearer (JWT) Authentication (bearer_auth):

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
    api_instance = pulsegrid_sdk.CrateApiScheduledReportsApi(api_client)
    body = None # object | ScheduledReportCreateRequest

    try:
        api_response = api_instance.create_scheduled_report(body)
        print("The response of CrateApiScheduledReportsApi->create_scheduled_report:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CrateApiScheduledReportsApi->create_scheduled_report: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **body** | **object**| ScheduledReportCreateRequest | 

### Return type

[**ScheduledReportRead**](ScheduledReportRead.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

 - **Content-Type**: application/json
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**201** | Created |  -  |
**403** | Requires role: owner, admin |  -  |
**410** | Scheduled reports are deprecated and read-only; use AI briefings |  -  |
**422** | Validation error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **delete_scheduled_report**
> delete_scheduled_report(report_id)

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
    api_instance = pulsegrid_sdk.CrateApiScheduledReportsApi(api_client)
    report_id = 56 # int | Scheduled report id

    try:
        api_instance.delete_scheduled_report(report_id)
    except Exception as e:
        print("Exception when calling CrateApiScheduledReportsApi->delete_scheduled_report: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **report_id** | **int**| Scheduled report id | 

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
**204** | Deleted |  -  |
**403** | Requires role: owner, admin |  -  |
**404** | Scheduled report not found |  -  |
**410** | Scheduled reports are deprecated and read-only; use AI briefings |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **get_scheduled_report**
> ScheduledReportRead get_scheduled_report(report_id)

### Example

* Api Key Authentication (ApiKeyHeader):
* Bearer (JWT) Authentication (bearer_auth):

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
    api_instance = pulsegrid_sdk.CrateApiScheduledReportsApi(api_client)
    report_id = 56 # int | Scheduled report id

    try:
        api_response = api_instance.get_scheduled_report(report_id)
        print("The response of CrateApiScheduledReportsApi->get_scheduled_report:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CrateApiScheduledReportsApi->get_scheduled_report: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **report_id** | **int**| Scheduled report id | 

### Return type

[**ScheduledReportRead**](ScheduledReportRead.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

 - **Content-Type**: Not defined
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**200** | Scheduled report |  -  |
**404** | Scheduled report not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **list_report_runs**
> List[ReportRunRead] list_report_runs(report_id, limit=limit, offset=offset)

### Example

* Api Key Authentication (ApiKeyHeader):
* Bearer (JWT) Authentication (bearer_auth):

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
    api_instance = pulsegrid_sdk.CrateApiScheduledReportsApi(api_client)
    report_id = 56 # int | Scheduled report id
    limit = 56 # int | Page size (1-200, default 50) (optional)
    offset = 56 # int | Row offset (default 0) (optional)

    try:
        api_response = api_instance.list_report_runs(report_id, limit=limit, offset=offset)
        print("The response of CrateApiScheduledReportsApi->list_report_runs:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CrateApiScheduledReportsApi->list_report_runs: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **report_id** | **int**| Scheduled report id | 
 **limit** | **int**| Page size (1-200, default 50) | [optional] 
 **offset** | **int**| Row offset (default 0) | [optional] 

### Return type

[**List[ReportRunRead]**](ReportRunRead.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

 - **Content-Type**: Not defined
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**200** | Report runs, newest first |  -  |
**404** | Scheduled report not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **list_scheduled_reports**
> List[ScheduledReportRead] list_scheduled_reports()

### Example

* Api Key Authentication (ApiKeyHeader):
* Bearer (JWT) Authentication (bearer_auth):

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
    api_instance = pulsegrid_sdk.CrateApiScheduledReportsApi(api_client)

    try:
        api_response = api_instance.list_scheduled_reports()
        print("The response of CrateApiScheduledReportsApi->list_scheduled_reports:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CrateApiScheduledReportsApi->list_scheduled_reports: %s\n" % e)
```



### Parameters

This endpoint does not need any parameter.

### Return type

[**List[ScheduledReportRead]**](ScheduledReportRead.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

 - **Content-Type**: Not defined
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**200** | Scheduled reports |  -  |
**401** | Unauthorized |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **patch_scheduled_report**
> ScheduledReportRead patch_scheduled_report(report_id, body)

### Example

* Api Key Authentication (ApiKeyHeader):
* Bearer (JWT) Authentication (bearer_auth):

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
    api_instance = pulsegrid_sdk.CrateApiScheduledReportsApi(api_client)
    report_id = 56 # int | Scheduled report id
    body = None # object | ScheduledReportPatchRequest

    try:
        api_response = api_instance.patch_scheduled_report(report_id, body)
        print("The response of CrateApiScheduledReportsApi->patch_scheduled_report:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CrateApiScheduledReportsApi->patch_scheduled_report: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **report_id** | **int**| Scheduled report id | 
 **body** | **object**| ScheduledReportPatchRequest | 

### Return type

[**ScheduledReportRead**](ScheduledReportRead.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

 - **Content-Type**: application/json
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**200** | Updated |  -  |
**403** | Requires role: owner, admin |  -  |
**404** | Scheduled report not found |  -  |
**410** | Scheduled reports are deprecated and read-only; use AI briefings |  -  |
**422** | Validation error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **run_scheduled_report**
> ReportRunRead run_scheduled_report(report_id)

### Example

* Api Key Authentication (ApiKeyHeader):
* Bearer (JWT) Authentication (bearer_auth):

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
    api_instance = pulsegrid_sdk.CrateApiScheduledReportsApi(api_client)
    report_id = 56 # int | Scheduled report id

    try:
        api_response = api_instance.run_scheduled_report(report_id)
        print("The response of CrateApiScheduledReportsApi->run_scheduled_report:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CrateApiScheduledReportsApi->run_scheduled_report: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **report_id** | **int**| Scheduled report id | 

### Return type

[**ReportRunRead**](ReportRunRead.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

 - **Content-Type**: Not defined
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**200** | Report run |  -  |
**403** | Requires role: owner, admin |  -  |
**404** | Scheduled report not found |  -  |
**410** | Scheduled reports are deprecated and read-only; use AI briefings |  -  |
**502** | Failed to deliver the report digest |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

