# pulsegrid_sdk.DashboardApi

All URIs are relative to *http://localhost*

Method | HTTP request | Description
------------- | ------------- | -------------
[**dashboard_stats_api_v1_dashboard_stats_get**](DashboardApi.md#dashboard_stats_api_v1_dashboard_stats_get) | **GET** /api/v1/dashboard/stats | Dashboard Stats


# **dashboard_stats_api_v1_dashboard_stats_get**
> DashboardStats dashboard_stats_api_v1_dashboard_stats_get()

Dashboard Stats

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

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
    api_instance = pulsegrid_sdk.DashboardApi(api_client)

    try:
        # Dashboard Stats
        api_response = api_instance.dashboard_stats_api_v1_dashboard_stats_get()
        print("The response of DashboardApi->dashboard_stats_api_v1_dashboard_stats_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling DashboardApi->dashboard_stats_api_v1_dashboard_stats_get: %s\n" % e)
```



### Parameters

This endpoint does not need any parameter.

### Return type

[**DashboardStats**](DashboardStats.md)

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

