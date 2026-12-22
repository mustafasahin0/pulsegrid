# pulsegrid_sdk.ReportsApi

All URIs are relative to *http://localhost*

Method | HTTP request | Description
------------- | ------------- | -------------
[**export_sla_report_api_v1_reports_sla_get**](ReportsApi.md#export_sla_report_api_v1_reports_sla_get) | **GET** /api/v1/reports/sla | Export Sla Report


# **export_sla_report_api_v1_reports_sla_get**
> object export_sla_report_api_v1_reports_sla_get(days=days, format=format)

Export Sla Report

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
    api_instance = pulsegrid_sdk.ReportsApi(api_client)
    days = 30 # int |  (optional) (default to 30)
    format = 'csv' # str |  (optional) (default to 'csv')

    try:
        # Export Sla Report
        api_response = api_instance.export_sla_report_api_v1_reports_sla_get(days=days, format=format)
        print("The response of ReportsApi->export_sla_report_api_v1_reports_sla_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling ReportsApi->export_sla_report_api_v1_reports_sla_get: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **days** | **int**|  | [optional] [default to 30]
 **format** | **str**|  | [optional] [default to &#39;csv&#39;]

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

