# pulsegrid_sdk.CrateApiDashboardsApi

All URIs are relative to *http://localhost*

Method | HTTP request | Description
------------- | ------------- | -------------
[**create_dashboard**](CrateApiDashboardsApi.md#create_dashboard) | **POST** /api/v1/dashboards | 
[**delete_dashboard**](CrateApiDashboardsApi.md#delete_dashboard) | **DELETE** /api/v1/dashboards/{dashboard_id} | 
[**get_dashboard**](CrateApiDashboardsApi.md#get_dashboard) | **GET** /api/v1/dashboards/{dashboard_id} | 
[**get_dashboard_data**](CrateApiDashboardsApi.md#get_dashboard_data) | **GET** /api/v1/dashboards/{dashboard_id}/data | 
[**get_public_dashboard**](CrateApiDashboardsApi.md#get_public_dashboard) | **GET** /api/v1/public/dashboards/{share_token} | 
[**list_dashboards**](CrateApiDashboardsApi.md#list_dashboards) | **GET** /api/v1/dashboards | 
[**update_dashboard**](CrateApiDashboardsApi.md#update_dashboard) | **PATCH** /api/v1/dashboards/{dashboard_id} | 


# **create_dashboard**
> CustomDashboardRead create_dashboard(body)

### Example


```python
import pulsegrid_sdk
from pulsegrid_sdk.models.custom_dashboard_read import CustomDashboardRead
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
    api_instance = pulsegrid_sdk.CrateApiDashboardsApi(api_client)
    body = None # object | CustomDashboardCreateRequest

    try:
        api_response = api_instance.create_dashboard(body)
        print("The response of CrateApiDashboardsApi->create_dashboard:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CrateApiDashboardsApi->create_dashboard: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **body** | **object**| CustomDashboardCreateRequest | 

### Return type

[**CustomDashboardRead**](CustomDashboardRead.md)

### Authorization

No authorization required

### HTTP request headers

 - **Content-Type**: application/json
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**201** | Created dashboard |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **delete_dashboard**
> delete_dashboard(dashboard_id)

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
    api_instance = pulsegrid_sdk.CrateApiDashboardsApi(api_client)
    dashboard_id = 56 # int | Dashboard id

    try:
        api_instance.delete_dashboard(dashboard_id)
    except Exception as e:
        print("Exception when calling CrateApiDashboardsApi->delete_dashboard: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **dashboard_id** | **int**| Dashboard id | 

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
**204** | Deleted |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **get_dashboard**
> CustomDashboardRead get_dashboard(dashboard_id)

### Example


```python
import pulsegrid_sdk
from pulsegrid_sdk.models.custom_dashboard_read import CustomDashboardRead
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
    api_instance = pulsegrid_sdk.CrateApiDashboardsApi(api_client)
    dashboard_id = 56 # int | Dashboard id

    try:
        api_response = api_instance.get_dashboard(dashboard_id)
        print("The response of CrateApiDashboardsApi->get_dashboard:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CrateApiDashboardsApi->get_dashboard: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **dashboard_id** | **int**| Dashboard id | 

### Return type

[**CustomDashboardRead**](CustomDashboardRead.md)

### Authorization

No authorization required

### HTTP request headers

 - **Content-Type**: Not defined
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**200** | Dashboard |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **get_dashboard_data**
> DashboardDataResponse get_dashboard_data(dashboard_id)

### Example


```python
import pulsegrid_sdk
from pulsegrid_sdk.models.dashboard_data_response import DashboardDataResponse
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
    api_instance = pulsegrid_sdk.CrateApiDashboardsApi(api_client)
    dashboard_id = 56 # int | Dashboard id

    try:
        api_response = api_instance.get_dashboard_data(dashboard_id)
        print("The response of CrateApiDashboardsApi->get_dashboard_data:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CrateApiDashboardsApi->get_dashboard_data: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **dashboard_id** | **int**| Dashboard id | 

### Return type

[**DashboardDataResponse**](DashboardDataResponse.md)

### Authorization

No authorization required

### HTTP request headers

 - **Content-Type**: Not defined
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**200** | Computed widget data |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **get_public_dashboard**
> PublicDashboardResponse get_public_dashboard(share_token)

### Example


```python
import pulsegrid_sdk
from pulsegrid_sdk.models.public_dashboard_response import PublicDashboardResponse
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
    api_instance = pulsegrid_sdk.CrateApiDashboardsApi(api_client)
    share_token = 'share_token_example' # str | Public share token

    try:
        api_response = api_instance.get_public_dashboard(share_token)
        print("The response of CrateApiDashboardsApi->get_public_dashboard:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CrateApiDashboardsApi->get_public_dashboard: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **share_token** | **str**| Public share token | 

### Return type

[**PublicDashboardResponse**](PublicDashboardResponse.md)

### Authorization

No authorization required

### HTTP request headers

 - **Content-Type**: Not defined
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**200** | Public dashboard view |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **list_dashboards**
> List[CustomDashboardRead] list_dashboards()

### Example


```python
import pulsegrid_sdk
from pulsegrid_sdk.models.custom_dashboard_read import CustomDashboardRead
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
    api_instance = pulsegrid_sdk.CrateApiDashboardsApi(api_client)

    try:
        api_response = api_instance.list_dashboards()
        print("The response of CrateApiDashboardsApi->list_dashboards:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CrateApiDashboardsApi->list_dashboards: %s\n" % e)
```



### Parameters

This endpoint does not need any parameter.

### Return type

[**List[CustomDashboardRead]**](CustomDashboardRead.md)

### Authorization

No authorization required

### HTTP request headers

 - **Content-Type**: Not defined
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**200** | Org dashboards |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **update_dashboard**
> CustomDashboardRead update_dashboard(dashboard_id, body)

### Example


```python
import pulsegrid_sdk
from pulsegrid_sdk.models.custom_dashboard_read import CustomDashboardRead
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
    api_instance = pulsegrid_sdk.CrateApiDashboardsApi(api_client)
    dashboard_id = 56 # int | Dashboard id
    body = None # object | CustomDashboardPatchRequest

    try:
        api_response = api_instance.update_dashboard(dashboard_id, body)
        print("The response of CrateApiDashboardsApi->update_dashboard:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CrateApiDashboardsApi->update_dashboard: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **dashboard_id** | **int**| Dashboard id | 
 **body** | **object**| CustomDashboardPatchRequest | 

### Return type

[**CustomDashboardRead**](CustomDashboardRead.md)

### Authorization

No authorization required

### HTTP request headers

 - **Content-Type**: application/json
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**200** | Updated dashboard |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

