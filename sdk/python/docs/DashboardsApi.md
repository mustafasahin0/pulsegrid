# pulsegrid_sdk.DashboardsApi

All URIs are relative to *http://localhost*

Method | HTTP request | Description
------------- | ------------- | -------------
[**create_dashboard_api_v1_dashboards_post**](DashboardsApi.md#create_dashboard_api_v1_dashboards_post) | **POST** /api/v1/dashboards | Create Dashboard
[**delete_dashboard_api_v1_dashboards_dashboard_id_delete**](DashboardsApi.md#delete_dashboard_api_v1_dashboards_dashboard_id_delete) | **DELETE** /api/v1/dashboards/{dashboard_id} | Delete Dashboard
[**get_dashboard_api_v1_dashboards_dashboard_id_get**](DashboardsApi.md#get_dashboard_api_v1_dashboards_dashboard_id_get) | **GET** /api/v1/dashboards/{dashboard_id} | Get Dashboard
[**get_dashboard_data_api_v1_dashboards_dashboard_id_data_get**](DashboardsApi.md#get_dashboard_data_api_v1_dashboards_dashboard_id_data_get) | **GET** /api/v1/dashboards/{dashboard_id}/data | Get Dashboard Data
[**get_public_dashboard_api_v1_public_dashboards_share_token_get**](DashboardsApi.md#get_public_dashboard_api_v1_public_dashboards_share_token_get) | **GET** /api/v1/public/dashboards/{share_token} | Get Public Dashboard
[**list_dashboards_api_v1_dashboards_get**](DashboardsApi.md#list_dashboards_api_v1_dashboards_get) | **GET** /api/v1/dashboards | List Dashboards
[**update_dashboard_api_v1_dashboards_dashboard_id_patch**](DashboardsApi.md#update_dashboard_api_v1_dashboards_dashboard_id_patch) | **PATCH** /api/v1/dashboards/{dashboard_id} | Update Dashboard


# **create_dashboard_api_v1_dashboards_post**
> CustomDashboardRead create_dashboard_api_v1_dashboards_post(custom_dashboard_create_request)

Create Dashboard

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.custom_dashboard_create_request import CustomDashboardCreateRequest
from pulsegrid_sdk.models.custom_dashboard_read import CustomDashboardRead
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
    api_instance = pulsegrid_sdk.DashboardsApi(api_client)
    custom_dashboard_create_request = pulsegrid_sdk.CustomDashboardCreateRequest() # CustomDashboardCreateRequest | 

    try:
        # Create Dashboard
        api_response = api_instance.create_dashboard_api_v1_dashboards_post(custom_dashboard_create_request)
        print("The response of DashboardsApi->create_dashboard_api_v1_dashboards_post:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling DashboardsApi->create_dashboard_api_v1_dashboards_post: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **custom_dashboard_create_request** | [**CustomDashboardCreateRequest**](CustomDashboardCreateRequest.md)|  | 

### Return type

[**CustomDashboardRead**](CustomDashboardRead.md)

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

# **delete_dashboard_api_v1_dashboards_dashboard_id_delete**
> delete_dashboard_api_v1_dashboards_dashboard_id_delete(dashboard_id)

Delete Dashboard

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
    api_instance = pulsegrid_sdk.DashboardsApi(api_client)
    dashboard_id = 56 # int | 

    try:
        # Delete Dashboard
        api_instance.delete_dashboard_api_v1_dashboards_dashboard_id_delete(dashboard_id)
    except Exception as e:
        print("Exception when calling DashboardsApi->delete_dashboard_api_v1_dashboards_dashboard_id_delete: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **dashboard_id** | **int**|  | 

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

# **get_dashboard_api_v1_dashboards_dashboard_id_get**
> CustomDashboardRead get_dashboard_api_v1_dashboards_dashboard_id_get(dashboard_id)

Get Dashboard

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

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
    api_instance = pulsegrid_sdk.DashboardsApi(api_client)
    dashboard_id = 56 # int | 

    try:
        # Get Dashboard
        api_response = api_instance.get_dashboard_api_v1_dashboards_dashboard_id_get(dashboard_id)
        print("The response of DashboardsApi->get_dashboard_api_v1_dashboards_dashboard_id_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling DashboardsApi->get_dashboard_api_v1_dashboards_dashboard_id_get: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **dashboard_id** | **int**|  | 

### Return type

[**CustomDashboardRead**](CustomDashboardRead.md)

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

# **get_dashboard_data_api_v1_dashboards_dashboard_id_data_get**
> DashboardDataResponse get_dashboard_data_api_v1_dashboards_dashboard_id_data_get(dashboard_id)

Get Dashboard Data

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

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
    api_instance = pulsegrid_sdk.DashboardsApi(api_client)
    dashboard_id = 56 # int | 

    try:
        # Get Dashboard Data
        api_response = api_instance.get_dashboard_data_api_v1_dashboards_dashboard_id_data_get(dashboard_id)
        print("The response of DashboardsApi->get_dashboard_data_api_v1_dashboards_dashboard_id_data_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling DashboardsApi->get_dashboard_data_api_v1_dashboards_dashboard_id_data_get: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **dashboard_id** | **int**|  | 

### Return type

[**DashboardDataResponse**](DashboardDataResponse.md)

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

# **get_public_dashboard_api_v1_public_dashboards_share_token_get**
> PublicDashboardResponse get_public_dashboard_api_v1_public_dashboards_share_token_get(share_token)

Get Public Dashboard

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
    api_instance = pulsegrid_sdk.DashboardsApi(api_client)
    share_token = 'share_token_example' # str | 

    try:
        # Get Public Dashboard
        api_response = api_instance.get_public_dashboard_api_v1_public_dashboards_share_token_get(share_token)
        print("The response of DashboardsApi->get_public_dashboard_api_v1_public_dashboards_share_token_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling DashboardsApi->get_public_dashboard_api_v1_public_dashboards_share_token_get: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **share_token** | **str**|  | 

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
**200** | Successful Response |  -  |
**422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **list_dashboards_api_v1_dashboards_get**
> List[CustomDashboardRead] list_dashboards_api_v1_dashboards_get()

List Dashboards

The org's dashboards — member-facing read.

Issue #92: ``share_token`` is masked for everyone but a human writer
role (a write-scoped key's synthetic admin membership is masked too).

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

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
    api_instance = pulsegrid_sdk.DashboardsApi(api_client)

    try:
        # List Dashboards
        api_response = api_instance.list_dashboards_api_v1_dashboards_get()
        print("The response of DashboardsApi->list_dashboards_api_v1_dashboards_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling DashboardsApi->list_dashboards_api_v1_dashboards_get: %s\n" % e)
```



### Parameters

This endpoint does not need any parameter.

### Return type

[**List[CustomDashboardRead]**](CustomDashboardRead.md)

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

# **update_dashboard_api_v1_dashboards_dashboard_id_patch**
> CustomDashboardRead update_dashboard_api_v1_dashboards_dashboard_id_patch(dashboard_id, custom_dashboard_patch_request)

Update Dashboard

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.custom_dashboard_patch_request import CustomDashboardPatchRequest
from pulsegrid_sdk.models.custom_dashboard_read import CustomDashboardRead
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
    api_instance = pulsegrid_sdk.DashboardsApi(api_client)
    dashboard_id = 56 # int | 
    custom_dashboard_patch_request = pulsegrid_sdk.CustomDashboardPatchRequest() # CustomDashboardPatchRequest | 

    try:
        # Update Dashboard
        api_response = api_instance.update_dashboard_api_v1_dashboards_dashboard_id_patch(dashboard_id, custom_dashboard_patch_request)
        print("The response of DashboardsApi->update_dashboard_api_v1_dashboards_dashboard_id_patch:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling DashboardsApi->update_dashboard_api_v1_dashboards_dashboard_id_patch: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **dashboard_id** | **int**|  | 
 **custom_dashboard_patch_request** | [**CustomDashboardPatchRequest**](CustomDashboardPatchRequest.md)|  | 

### Return type

[**CustomDashboardRead**](CustomDashboardRead.md)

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

