# pulsegrid_sdk.CrateApiUsageApi

All URIs are relative to *http://localhost*

Method | HTTP request | Description
------------- | ------------- | -------------
[**get_usage_summary**](CrateApiUsageApi.md#get_usage_summary) | **GET** /api/v1/usage/summary | 
[**update_quotas**](CrateApiUsageApi.md#update_quotas) | **PATCH** /api/v1/usage/quotas | 


# **get_usage_summary**
> UsageSummary get_usage_summary()

### Example


```python
import pulsegrid_sdk
from pulsegrid_sdk.models.usage_summary import UsageSummary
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
    api_instance = pulsegrid_sdk.CrateApiUsageApi(api_client)

    try:
        api_response = api_instance.get_usage_summary()
        print("The response of CrateApiUsageApi->get_usage_summary:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CrateApiUsageApi->get_usage_summary: %s\n" % e)
```



### Parameters

This endpoint does not need any parameter.

### Return type

[**UsageSummary**](UsageSummary.md)

### Authorization

No authorization required

### HTTP request headers

 - **Content-Type**: Not defined
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**200** | Usage summary |  -  |
**401** | Unauthorized |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **update_quotas**
> OrgQuotaRead update_quotas(body)

### Example


```python
import pulsegrid_sdk
from pulsegrid_sdk.models.org_quota_read import OrgQuotaRead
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
    api_instance = pulsegrid_sdk.CrateApiUsageApi(api_client)
    body = None # object | OrgQuotaPatchRequest

    try:
        api_response = api_instance.update_quotas(body)
        print("The response of CrateApiUsageApi->update_quotas:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CrateApiUsageApi->update_quotas: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **body** | **object**| OrgQuotaPatchRequest | 

### Return type

[**OrgQuotaRead**](OrgQuotaRead.md)

### Authorization

No authorization required

### HTTP request headers

 - **Content-Type**: application/json
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**200** | Updated quotas |  -  |
**403** | Requires role: owner, admin |  -  |
**422** | Validation error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

