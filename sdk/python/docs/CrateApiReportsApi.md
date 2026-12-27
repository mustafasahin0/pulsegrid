# pulsegrid_sdk.CrateApiReportsApi

All URIs are relative to *http://localhost*

Method | HTTP request | Description
------------- | ------------- | -------------
[**export_sla_report**](CrateApiReportsApi.md#export_sla_report) | **GET** /api/v1/reports/sla | 


# **export_sla_report**
> export_sla_report(days=days, format=format)

### Example


```python
import pulsegrid_sdk
from pulsegrid_sdk.rest import ApiException
from pprint import pprint

# Defining the host is optional and defaults to http://localhost
# See configuration.py for a list of all supported configuration parameters.
configuration = pulsegrid_sdk.Configuration(
    host = "http://localhost"
)


# Enter a context with an instance of the API client
with pulsegrid_sdk.ApiClient(configuration) as api_client:
    # Create an instance of the API class
    api_instance = pulsegrid_sdk.CrateApiReportsApi(api_client)
    days = 56 # int | Window in days (1-365, default 30) (optional)
    format = 'format_example' # str | csv or json (default csv) (optional)

    try:
        api_instance.export_sla_report(days=days, format=format)
    except Exception as e:
        print("Exception when calling CrateApiReportsApi->export_sla_report: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **days** | **int**| Window in days (1-365, default 30) | [optional] 
 **format** | **str**| csv or json (default csv) | [optional] 

### Return type

void (empty response body)

### Authorization

No authorization required

### HTTP request headers

 - **Content-Type**: Not defined
 - **Accept**: Not defined

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**200** | SLA report (JSON body or CSV attachment) |  -  |
**401** | Unauthorized |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

