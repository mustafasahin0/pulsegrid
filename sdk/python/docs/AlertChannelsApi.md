# pulsegrid_sdk.AlertChannelsApi

All URIs are relative to *http://localhost*

Method | HTTP request | Description
------------- | ------------- | -------------
[**create_alert_channel_api_v1_alert_channels_post**](AlertChannelsApi.md#create_alert_channel_api_v1_alert_channels_post) | **POST** /api/v1/alert-channels | Create Alert Channel
[**delete_alert_channel_api_v1_alert_channels_channel_id_delete**](AlertChannelsApi.md#delete_alert_channel_api_v1_alert_channels_channel_id_delete) | **DELETE** /api/v1/alert-channels/{channel_id} | Delete Alert Channel
[**list_alert_channels_api_v1_alert_channels_get**](AlertChannelsApi.md#list_alert_channels_api_v1_alert_channels_get) | **GET** /api/v1/alert-channels | List Alert Channels
[**list_channel_deliveries_api_v1_alert_channels_channel_id_deliveries_get**](AlertChannelsApi.md#list_channel_deliveries_api_v1_alert_channels_channel_id_deliveries_get) | **GET** /api/v1/alert-channels/{channel_id}/deliveries | List Channel Deliveries
[**retry_notification_delivery_api_v1_alert_channels_deliveries_delivery_id_retry_post**](AlertChannelsApi.md#retry_notification_delivery_api_v1_alert_channels_deliveries_delivery_id_retry_post) | **POST** /api/v1/alert-channels/deliveries/{delivery_id}/retry | Retry Notification Delivery
[**test_alert_channel_api_v1_alert_channels_channel_id_test_post**](AlertChannelsApi.md#test_alert_channel_api_v1_alert_channels_channel_id_test_post) | **POST** /api/v1/alert-channels/{channel_id}/test | Test Alert Channel
[**update_alert_channel_api_v1_alert_channels_channel_id_patch**](AlertChannelsApi.md#update_alert_channel_api_v1_alert_channels_channel_id_patch) | **PATCH** /api/v1/alert-channels/{channel_id} | Update Alert Channel


# **create_alert_channel_api_v1_alert_channels_post**
> AlertChannelRead create_alert_channel_api_v1_alert_channels_post(alert_channel_create_request)

Create Alert Channel

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.alert_channel_create_request import AlertChannelCreateRequest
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

# Configure API key authorization: APIKeyHeader
configuration.api_key['APIKeyHeader'] = os.environ["API_KEY"]

# Uncomment below to setup prefix (e.g. Bearer) for API key, if needed
# configuration.api_key_prefix['APIKeyHeader'] = 'Bearer'

configuration.access_token = os.environ["ACCESS_TOKEN"]

# Enter a context with an instance of the API client
with pulsegrid_sdk.ApiClient(configuration) as api_client:
    # Create an instance of the API class
    api_instance = pulsegrid_sdk.AlertChannelsApi(api_client)
    alert_channel_create_request = pulsegrid_sdk.AlertChannelCreateRequest() # AlertChannelCreateRequest | 

    try:
        # Create Alert Channel
        api_response = api_instance.create_alert_channel_api_v1_alert_channels_post(alert_channel_create_request)
        print("The response of AlertChannelsApi->create_alert_channel_api_v1_alert_channels_post:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling AlertChannelsApi->create_alert_channel_api_v1_alert_channels_post: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **alert_channel_create_request** | [**AlertChannelCreateRequest**](AlertChannelCreateRequest.md)|  | 

### Return type

[**AlertChannelRead**](AlertChannelRead.md)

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

# **delete_alert_channel_api_v1_alert_channels_channel_id_delete**
> delete_alert_channel_api_v1_alert_channels_channel_id_delete(channel_id)

Delete Alert Channel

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
    api_instance = pulsegrid_sdk.AlertChannelsApi(api_client)
    channel_id = 56 # int | 

    try:
        # Delete Alert Channel
        api_instance.delete_alert_channel_api_v1_alert_channels_channel_id_delete(channel_id)
    except Exception as e:
        print("Exception when calling AlertChannelsApi->delete_alert_channel_api_v1_alert_channels_channel_id_delete: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **channel_id** | **int**|  | 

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

# **list_alert_channels_api_v1_alert_channels_get**
> List[AlertChannelRead] list_alert_channels_api_v1_alert_channels_get()

List Alert Channels

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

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

# Configure API key authorization: APIKeyHeader
configuration.api_key['APIKeyHeader'] = os.environ["API_KEY"]

# Uncomment below to setup prefix (e.g. Bearer) for API key, if needed
# configuration.api_key_prefix['APIKeyHeader'] = 'Bearer'

configuration.access_token = os.environ["ACCESS_TOKEN"]

# Enter a context with an instance of the API client
with pulsegrid_sdk.ApiClient(configuration) as api_client:
    # Create an instance of the API class
    api_instance = pulsegrid_sdk.AlertChannelsApi(api_client)

    try:
        # List Alert Channels
        api_response = api_instance.list_alert_channels_api_v1_alert_channels_get()
        print("The response of AlertChannelsApi->list_alert_channels_api_v1_alert_channels_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling AlertChannelsApi->list_alert_channels_api_v1_alert_channels_get: %s\n" % e)
```



### Parameters

This endpoint does not need any parameter.

### Return type

[**List[AlertChannelRead]**](AlertChannelRead.md)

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

# **list_channel_deliveries_api_v1_alert_channels_channel_id_deliveries_get**
> List[NotificationDeliveryRead] list_channel_deliveries_api_v1_alert_channels_channel_id_deliveries_get(channel_id, limit=limit)

List Channel Deliveries

V14.2 notification ledger for one channel, newest first (any member).

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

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
    api_instance = pulsegrid_sdk.AlertChannelsApi(api_client)
    channel_id = 56 # int | 
    limit = 50 # int |  (optional) (default to 50)

    try:
        # List Channel Deliveries
        api_response = api_instance.list_channel_deliveries_api_v1_alert_channels_channel_id_deliveries_get(channel_id, limit=limit)
        print("The response of AlertChannelsApi->list_channel_deliveries_api_v1_alert_channels_channel_id_deliveries_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling AlertChannelsApi->list_channel_deliveries_api_v1_alert_channels_channel_id_deliveries_get: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **channel_id** | **int**|  | 
 **limit** | **int**|  | [optional] [default to 50]

### Return type

[**List[NotificationDeliveryRead]**](NotificationDeliveryRead.md)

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

# **retry_notification_delivery_api_v1_alert_channels_deliveries_delivery_id_retry_post**
> NotificationDeliveryRead retry_notification_delivery_api_v1_alert_channels_deliveries_delivery_id_retry_post(delivery_id)

Retry Notification Delivery

Manually replay a terminal (``failed``/``dead``) notification (V14.2).

Re-sends the stored sanitized payload as a fresh attempt
(``attempt = max attempt in group + 1``, same ``group_id``; webhook
URLs / the Telegram token are re-read from the channel's current
config). Only
terminal rows may be replayed — 409 for ``retry_scheduled`` (the
sweep will fire it) and for already-``delivered`` rows; foreign
deliveries are 404. Issue #168: a row superseded by a higher
attempt in its group is a 409 too — only the group's *latest*
attempt may be replayed, mirroring the worker sweep's superseded
guard (:func:`app.worker.retry_due_notifications`), so an
already-delivered notification is never re-sent through an old
``failed`` row. When the channel no longer exists, is
inactive, or its config became invalid, the replay dead-letters
immediately (a fresh ``dead`` attempt row, no send), mirroring
the worker sweep.

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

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
    api_instance = pulsegrid_sdk.AlertChannelsApi(api_client)
    delivery_id = 56 # int | 

    try:
        # Retry Notification Delivery
        api_response = api_instance.retry_notification_delivery_api_v1_alert_channels_deliveries_delivery_id_retry_post(delivery_id)
        print("The response of AlertChannelsApi->retry_notification_delivery_api_v1_alert_channels_deliveries_delivery_id_retry_post:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling AlertChannelsApi->retry_notification_delivery_api_v1_alert_channels_deliveries_delivery_id_retry_post: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **delivery_id** | **int**|  | 

### Return type

[**NotificationDeliveryRead**](NotificationDeliveryRead.md)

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

# **test_alert_channel_api_v1_alert_channels_channel_id_test_post**
> AlertChannelTestResult test_alert_channel_api_v1_alert_channels_channel_id_test_post(channel_id)

Test Alert Channel

Fire one real test trigger at a channel (PagerDuty / Opsgenie / SMS / Web Push).

Single attempt, no retry scheduling and no active-hours gating —
the synchronous result is the truth of the attempt (webhook-test
precedent). ``incident_id=None`` forces a unique dedup key per call,
so every test fires a fresh real incident in the vendor system.
Native channels only: other types get a 422, matching the
dashboard, which only surfaces the Test button for them. An SMS
test fires one real SMS to *every* configured recipient (the
payload carries no recipient index, so the sender fans out); a
Web Push test fires one real push to *every* subscription in the
organization. ``is_active`` is deliberately not gated here —
testing a paused channel is exactly when a writer wants the truth
of an attempt.

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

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
    api_instance = pulsegrid_sdk.AlertChannelsApi(api_client)
    channel_id = 56 # int | 

    try:
        # Test Alert Channel
        api_response = api_instance.test_alert_channel_api_v1_alert_channels_channel_id_test_post(channel_id)
        print("The response of AlertChannelsApi->test_alert_channel_api_v1_alert_channels_channel_id_test_post:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling AlertChannelsApi->test_alert_channel_api_v1_alert_channels_channel_id_test_post: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **channel_id** | **int**|  | 

### Return type

[**AlertChannelTestResult**](AlertChannelTestResult.md)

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

# **update_alert_channel_api_v1_alert_channels_channel_id_patch**
> AlertChannelRead update_alert_channel_api_v1_alert_channels_channel_id_patch(channel_id, alert_channel_patch_request)

Update Alert Channel

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.alert_channel_patch_request import AlertChannelPatchRequest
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

# Configure API key authorization: APIKeyHeader
configuration.api_key['APIKeyHeader'] = os.environ["API_KEY"]

# Uncomment below to setup prefix (e.g. Bearer) for API key, if needed
# configuration.api_key_prefix['APIKeyHeader'] = 'Bearer'

configuration.access_token = os.environ["ACCESS_TOKEN"]

# Enter a context with an instance of the API client
with pulsegrid_sdk.ApiClient(configuration) as api_client:
    # Create an instance of the API class
    api_instance = pulsegrid_sdk.AlertChannelsApi(api_client)
    channel_id = 56 # int | 
    alert_channel_patch_request = pulsegrid_sdk.AlertChannelPatchRequest() # AlertChannelPatchRequest | 

    try:
        # Update Alert Channel
        api_response = api_instance.update_alert_channel_api_v1_alert_channels_channel_id_patch(channel_id, alert_channel_patch_request)
        print("The response of AlertChannelsApi->update_alert_channel_api_v1_alert_channels_channel_id_patch:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling AlertChannelsApi->update_alert_channel_api_v1_alert_channels_channel_id_patch: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **channel_id** | **int**|  | 
 **alert_channel_patch_request** | [**AlertChannelPatchRequest**](AlertChannelPatchRequest.md)|  | 

### Return type

[**AlertChannelRead**](AlertChannelRead.md)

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

