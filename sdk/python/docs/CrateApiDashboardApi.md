# pulsegrid_sdk.CrateApiDashboardApi

All URIs are relative to *http://localhost*

Method | HTTP request | Description
------------- | ------------- | -------------
[**dashboard_stats**](CrateApiDashboardApi.md#dashboard_stats) | **GET** /api/v1/dashboard/stats | 


# **dashboard_stats**
> DashboardStats dashboard_stats()

### Example


```python
import pulsegrid_sdk
from pulsegrid_sdk.models.dashboard_stats import DashboardStats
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
    api_instance = pulsegrid_sdk.CrateApiDashboardApi(api_client)

    try:
        api_response = api_instance.dashboard_stats()
        print("The response of CrateApiDashboardApi->dashboard_stats:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CrateApiDashboardApi->dashboard_stats: %s\n" % e)
```



### Parameters

This endpoint does not need any parameter.

### Return type

[**DashboardStats**](DashboardStats.md)

### Authorization

No authorization required

### HTTP request headers

 - **Content-Type**: Not defined
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**200** | Dashboard aggregates |  -  |
**401** | Unauthorized |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

