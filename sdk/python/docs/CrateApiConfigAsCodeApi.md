# pulsegrid_sdk.CrateApiConfigAsCodeApi

All URIs are relative to *http://localhost*

Method | HTTP request | Description
------------- | ------------- | -------------
[**export_config**](CrateApiConfigAsCodeApi.md#export_config) | **GET** /api/v1/config/export | 
[**import_config**](CrateApiConfigAsCodeApi.md#import_config) | **POST** /api/v1/config/import | 
[**list_config_snapshots**](CrateApiConfigAsCodeApi.md#list_config_snapshots) | **GET** /api/v1/config/snapshots | 


# **export_config**
> object export_config()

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
    api_instance = pulsegrid_sdk.CrateApiConfigAsCodeApi(api_client)

    try:
        api_response = api_instance.export_config()
        print("The response of CrateApiConfigAsCodeApi->export_config:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CrateApiConfigAsCodeApi->export_config: %s\n" % e)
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
**200** | Config export document |  -  |
**401** | Unauthenticated |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **import_config**
> object import_config(body)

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
    api_instance = pulsegrid_sdk.CrateApiConfigAsCodeApi(api_client)
    body = None # object | 

    try:
        api_response = api_instance.import_config(body)
        print("The response of CrateApiConfigAsCodeApi->import_config:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CrateApiConfigAsCodeApi->import_config: %s\n" % e)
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
**200** | Import plan / result |  -  |
**401** | Unauthenticated |  -  |
**403** | Writer role required |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **list_config_snapshots**
> object list_config_snapshots()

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
    api_instance = pulsegrid_sdk.CrateApiConfigAsCodeApi(api_client)

    try:
        api_response = api_instance.list_config_snapshots()
        print("The response of CrateApiConfigAsCodeApi->list_config_snapshots:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CrateApiConfigAsCodeApi->list_config_snapshots: %s\n" % e)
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
**200** | Config snapshots |  -  |
**401** | Unauthenticated |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

