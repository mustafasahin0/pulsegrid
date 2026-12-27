# pulsegrid_sdk.CrateApiRetentionApi

All URIs are relative to *http://localhost*

Method | HTTP request | Description
------------- | ------------- | -------------
[**get_retention_settings**](CrateApiRetentionApi.md#get_retention_settings) | **GET** /api/v1/retention/settings | 
[**patch_retention_settings**](CrateApiRetentionApi.md#patch_retention_settings) | **PATCH** /api/v1/retention/settings | 


# **get_retention_settings**
> object get_retention_settings()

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
    api_instance = pulsegrid_sdk.CrateApiRetentionApi(api_client)

    try:
        api_response = api_instance.get_retention_settings()
        print("The response of CrateApiRetentionApi->get_retention_settings:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CrateApiRetentionApi->get_retention_settings: %s\n" % e)
```



### Parameters

This endpoint does not need any parameter.

### Return type

**object**

### Authorization

No authorization required

### HTTP request headers

 - **Content-Type**: Not defined
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**200** | Stored windows plus effective values |  -  |
**401** | Unauthenticated |  -  |
**404** | Organization not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **patch_retention_settings**
> object patch_retention_settings(body)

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
    api_instance = pulsegrid_sdk.CrateApiRetentionApi(api_client)
    body = None # object | 

    try:
        api_response = api_instance.patch_retention_settings(body)
        print("The response of CrateApiRetentionApi->patch_retention_settings:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CrateApiRetentionApi->patch_retention_settings: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **body** | **object**|  | 

### Return type

**object**

### Authorization

No authorization required

### HTTP request headers

 - **Content-Type**: application/json
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**200** | Updated retention settings |  -  |
**401** | Unauthenticated |  -  |
**403** | Requires a human owner/admin |  -  |
**422** | Validation error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

