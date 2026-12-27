# pulsegrid_sdk.CrateApiAlertChannelsApi

All URIs are relative to *http://localhost*

Method | HTTP request | Description
------------- | ------------- | -------------
[**create_alert_channel**](CrateApiAlertChannelsApi.md#create_alert_channel) | **POST** /api/v1/alert-channels | 
[**delete_alert_channel**](CrateApiAlertChannelsApi.md#delete_alert_channel) | **DELETE** /api/v1/alert-channels/{channel_id} | 
[**list_alert_channels**](CrateApiAlertChannelsApi.md#list_alert_channels) | **GET** /api/v1/alert-channels | 
[**list_channel_deliveries**](CrateApiAlertChannelsApi.md#list_channel_deliveries) | **GET** /api/v1/alert-channels/{channel_id}/deliveries | 
[**retry_notification_delivery**](CrateApiAlertChannelsApi.md#retry_notification_delivery) | **POST** /api/v1/alert-channels/deliveries/{delivery_id}/retry | 
[**test_alert_channel**](CrateApiAlertChannelsApi.md#test_alert_channel) | **POST** /api/v1/alert-channels/{channel_id}/test | 
[**update_alert_channel**](CrateApiAlertChannelsApi.md#update_alert_channel) | **PATCH** /api/v1/alert-channels/{channel_id} | 


# **create_alert_channel**
> AlertChannelRead create_alert_channel(body)

### Example


```python
import pulsegrid_sdk
from pulsegrid_sdk.models.alert_channel_read import AlertChannelRead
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
    api_instance = pulsegrid_sdk.CrateApiAlertChannelsApi(api_client)
    body = None # object | AlertChannelCreateRequest

    try:
        api_response = api_instance.create_alert_channel(body)
        print("The response of CrateApiAlertChannelsApi->create_alert_channel:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CrateApiAlertChannelsApi->create_alert_channel: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **body** | **object**| AlertChannelCreateRequest | 

### Return type

[**AlertChannelRead**](AlertChannelRead.md)

### Authorization

No authorization required

### HTTP request headers

 - **Content-Type**: application/json
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**201** | Created alert channel |  -  |
**401** | Unauthorized |  -  |
**403** | Requires role: owner, admin |  -  |
**422** | Validation error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **delete_alert_channel**
> delete_alert_channel(channel_id)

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
    api_instance = pulsegrid_sdk.CrateApiAlertChannelsApi(api_client)
    channel_id = 56 # int | Channel id

    try:
        api_instance.delete_alert_channel(channel_id)
    except Exception as e:
        print("Exception when calling CrateApiAlertChannelsApi->delete_alert_channel: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **channel_id** | **int**| Channel id | 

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
**204** | Alert channel deleted |  -  |
**401** | Unauthorized |  -  |
**403** | Requires role: owner, admin |  -  |
**404** | Alert channel not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **list_alert_channels**
> List[AlertChannelRead] list_alert_channels()

### Example

* Api Key Authentication (ApiKeyHeader):
* Bearer (JWT) Authentication (bearer_auth):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.alert_channel_read import AlertChannelRead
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
    api_instance = pulsegrid_sdk.CrateApiAlertChannelsApi(api_client)

    try:
        api_response = api_instance.list_alert_channels()
        print("The response of CrateApiAlertChannelsApi->list_alert_channels:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CrateApiAlertChannelsApi->list_alert_channels: %s\n" % e)
```



### Parameters

This endpoint does not need any parameter.

### Return type

[**List[AlertChannelRead]**](AlertChannelRead.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

 - **Content-Type**: Not defined
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**200** | Alert channels for the current org |  -  |
**401** | Unauthorized |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **list_channel_deliveries**
> List[NotificationDeliveryRead] list_channel_deliveries(channel_id)

### Example


```python
import pulsegrid_sdk
from pulsegrid_sdk.models.notification_delivery_read import NotificationDeliveryRead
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
    api_instance = pulsegrid_sdk.CrateApiAlertChannelsApi(api_client)
    channel_id = 56 # int | Channel id

    try:
        api_response = api_instance.list_channel_deliveries(channel_id)
        print("The response of CrateApiAlertChannelsApi->list_channel_deliveries:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CrateApiAlertChannelsApi->list_channel_deliveries: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **channel_id** | **int**| Channel id | 

### Return type

[**List[NotificationDeliveryRead]**](NotificationDeliveryRead.md)

### Authorization

No authorization required

### HTTP request headers

 - **Content-Type**: Not defined
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**200** | Notification ledger for one channel |  -  |
**401** | Unauthorized |  -  |
**404** | Alert channel not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **retry_notification_delivery**
> NotificationDeliveryRead retry_notification_delivery(delivery_id)

### Example


```python
import pulsegrid_sdk
from pulsegrid_sdk.models.notification_delivery_read import NotificationDeliveryRead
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
    api_instance = pulsegrid_sdk.CrateApiAlertChannelsApi(api_client)
    delivery_id = 56 # int | Delivery id

    try:
        api_response = api_instance.retry_notification_delivery(delivery_id)
        print("The response of CrateApiAlertChannelsApi->retry_notification_delivery:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CrateApiAlertChannelsApi->retry_notification_delivery: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **delivery_id** | **int**| Delivery id | 

### Return type

[**NotificationDeliveryRead**](NotificationDeliveryRead.md)

### Authorization

No authorization required

### HTTP request headers

 - **Content-Type**: Not defined
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**200** | Replayed notification attempt |  -  |
**401** | Unauthorized |  -  |
**403** | Requires role: owner, admin |  -  |
**404** | Delivery not found |  -  |
**409** | Delivery cannot be replayed |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **test_alert_channel**
> AlertChannelTestResult test_alert_channel(channel_id)

### Example


```python
import pulsegrid_sdk
from pulsegrid_sdk.models.alert_channel_test_result import AlertChannelTestResult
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
    api_instance = pulsegrid_sdk.CrateApiAlertChannelsApi(api_client)
    channel_id = 56 # int | Channel id

    try:
        api_response = api_instance.test_alert_channel(channel_id)
        print("The response of CrateApiAlertChannelsApi->test_alert_channel:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CrateApiAlertChannelsApi->test_alert_channel: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **channel_id** | **int**| Channel id | 

### Return type

[**AlertChannelTestResult**](AlertChannelTestResult.md)

### Authorization

No authorization required

### HTTP request headers

 - **Content-Type**: Not defined
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**200** | Test delivery result |  -  |
**401** | Unauthorized |  -  |
**403** | Requires role: owner, admin |  -  |
**404** | Alert channel not found |  -  |
**422** | Test alerts are available for PagerDuty, Opsgenie, SMS and Web Push channels only |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **update_alert_channel**
> AlertChannelRead update_alert_channel(channel_id, body)

### Example


```python
import pulsegrid_sdk
from pulsegrid_sdk.models.alert_channel_read import AlertChannelRead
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
    api_instance = pulsegrid_sdk.CrateApiAlertChannelsApi(api_client)
    channel_id = 56 # int | Channel id
    body = None # object | AlertChannelPatchRequest

    try:
        api_response = api_instance.update_alert_channel(channel_id, body)
        print("The response of CrateApiAlertChannelsApi->update_alert_channel:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CrateApiAlertChannelsApi->update_alert_channel: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **channel_id** | **int**| Channel id | 
 **body** | **object**| AlertChannelPatchRequest | 

### Return type

[**AlertChannelRead**](AlertChannelRead.md)

### Authorization

No authorization required

### HTTP request headers

 - **Content-Type**: application/json
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**200** | Updated alert channel |  -  |
**401** | Unauthorized |  -  |
**403** | Requires role: owner, admin |  -  |
**404** | Alert channel not found |  -  |
**422** | Validation error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

