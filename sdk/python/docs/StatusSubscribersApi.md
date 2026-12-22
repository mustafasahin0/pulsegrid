# pulsegrid_sdk.StatusSubscribersApi

All URIs are relative to *http://localhost*

Method | HTTP request | Description
------------- | ------------- | -------------
[**delete_subscriber_api_v1_status_subscribers_subscriber_id_delete**](StatusSubscribersApi.md#delete_subscriber_api_v1_status_subscribers_subscriber_id_delete) | **DELETE** /api/v1/status-subscribers/{subscriber_id} | Delete Subscriber
[**list_notifications_api_v1_status_subscribers_notifications_get**](StatusSubscribersApi.md#list_notifications_api_v1_status_subscribers_notifications_get) | **GET** /api/v1/status-subscribers/notifications | List Notifications
[**list_subscribers_api_v1_status_subscribers_get**](StatusSubscribersApi.md#list_subscribers_api_v1_status_subscribers_get) | **GET** /api/v1/status-subscribers | List Subscribers
[**public_subscribe_api_v1_public_status_org_slug_subscribe_post**](StatusSubscribersApi.md#public_subscribe_api_v1_public_status_org_slug_subscribe_post) | **POST** /api/v1/public/status/{org_slug}/subscribe | Public Subscribe
[**public_unsubscribe_api_v1_public_status_org_slug_unsubscribe_token_post**](StatusSubscribersApi.md#public_unsubscribe_api_v1_public_status_org_slug_unsubscribe_token_post) | **POST** /api/v1/public/status/{org_slug}/unsubscribe/{token} | Public Unsubscribe


# **delete_subscriber_api_v1_status_subscribers_subscriber_id_delete**
> delete_subscriber_api_v1_status_subscribers_subscriber_id_delete(subscriber_id)

Delete Subscriber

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
    api_instance = pulsegrid_sdk.StatusSubscribersApi(api_client)
    subscriber_id = 56 # int | 

    try:
        # Delete Subscriber
        api_instance.delete_subscriber_api_v1_status_subscribers_subscriber_id_delete(subscriber_id)
    except Exception as e:
        print("Exception when calling StatusSubscribersApi->delete_subscriber_api_v1_status_subscribers_subscriber_id_delete: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **subscriber_id** | **int**|  | 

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

# **list_notifications_api_v1_status_subscribers_notifications_get**
> List[SubscriberNotificationRead] list_notifications_api_v1_status_subscribers_notifications_get(limit=limit)

List Notifications

Broadcast delivery log — member-facing read.

Issue #97: ``subscriber_endpoint`` carries the same third-party
contact data as the list read, so it is masked under the same policy
(human writer role only). The rest of the joined context — delivery
status, attempts, incident title, ``last_error`` (URL-stripped at
write time, #89) — stays readable for members.

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.subscriber_notification_read import SubscriberNotificationRead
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
    api_instance = pulsegrid_sdk.StatusSubscribersApi(api_client)
    limit = 50 # int |  (optional) (default to 50)

    try:
        # List Notifications
        api_response = api_instance.list_notifications_api_v1_status_subscribers_notifications_get(limit=limit)
        print("The response of StatusSubscribersApi->list_notifications_api_v1_status_subscribers_notifications_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling StatusSubscribersApi->list_notifications_api_v1_status_subscribers_notifications_get: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **limit** | **int**|  | [optional] [default to 50]

### Return type

[**List[SubscriberNotificationRead]**](SubscriberNotificationRead.md)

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

# **list_subscribers_api_v1_status_subscribers_get**
> List[StatusSubscriberRead] list_subscribers_api_v1_status_subscribers_get()

List Subscribers

The org's subscribers — member-facing read.

Issue #97: ``endpoint`` is masked for everyone but a human writer
role (a write-scoped key's synthetic admin membership is masked too).

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.status_subscriber_read import StatusSubscriberRead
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
    api_instance = pulsegrid_sdk.StatusSubscribersApi(api_client)

    try:
        # List Subscribers
        api_response = api_instance.list_subscribers_api_v1_status_subscribers_get()
        print("The response of StatusSubscribersApi->list_subscribers_api_v1_status_subscribers_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling StatusSubscribersApi->list_subscribers_api_v1_status_subscribers_get: %s\n" % e)
```



### Parameters

This endpoint does not need any parameter.

### Return type

[**List[StatusSubscriberRead]**](StatusSubscriberRead.md)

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

# **public_subscribe_api_v1_public_status_org_slug_subscribe_post**
> SubscribeResponse public_subscribe_api_v1_public_status_org_slug_subscribe_post(org_slug, status_subscriber_subscribe_request)

Public Subscribe

### Example


```python
import pulsegrid_sdk
from pulsegrid_sdk.models.status_subscriber_subscribe_request import StatusSubscriberSubscribeRequest
from pulsegrid_sdk.models.subscribe_response import SubscribeResponse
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
    api_instance = pulsegrid_sdk.StatusSubscribersApi(api_client)
    org_slug = 'org_slug_example' # str | 
    status_subscriber_subscribe_request = pulsegrid_sdk.StatusSubscriberSubscribeRequest() # StatusSubscriberSubscribeRequest | 

    try:
        # Public Subscribe
        api_response = api_instance.public_subscribe_api_v1_public_status_org_slug_subscribe_post(org_slug, status_subscriber_subscribe_request)
        print("The response of StatusSubscribersApi->public_subscribe_api_v1_public_status_org_slug_subscribe_post:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling StatusSubscribersApi->public_subscribe_api_v1_public_status_org_slug_subscribe_post: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **org_slug** | **str**|  | 
 **status_subscriber_subscribe_request** | [**StatusSubscriberSubscribeRequest**](StatusSubscriberSubscribeRequest.md)|  | 

### Return type

[**SubscribeResponse**](SubscribeResponse.md)

### Authorization

No authorization required

### HTTP request headers

 - **Content-Type**: application/json
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**201** | Successful Response |  -  |
**422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **public_unsubscribe_api_v1_public_status_org_slug_unsubscribe_token_post**
> UnsubscribeResponse public_unsubscribe_api_v1_public_status_org_slug_unsubscribe_token_post(org_slug, token)

Public Unsubscribe

### Example


```python
import pulsegrid_sdk
from pulsegrid_sdk.models.unsubscribe_response import UnsubscribeResponse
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
    api_instance = pulsegrid_sdk.StatusSubscribersApi(api_client)
    org_slug = 'org_slug_example' # str | 
    token = 'token_example' # str | 

    try:
        # Public Unsubscribe
        api_response = api_instance.public_unsubscribe_api_v1_public_status_org_slug_unsubscribe_token_post(org_slug, token)
        print("The response of StatusSubscribersApi->public_unsubscribe_api_v1_public_status_org_slug_unsubscribe_token_post:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling StatusSubscribersApi->public_unsubscribe_api_v1_public_status_org_slug_unsubscribe_token_post: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **org_slug** | **str**|  | 
 **token** | **str**|  | 

### Return type

[**UnsubscribeResponse**](UnsubscribeResponse.md)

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

