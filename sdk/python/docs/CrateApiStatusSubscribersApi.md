# pulsegrid_sdk.CrateApiStatusSubscribersApi

All URIs are relative to *http://localhost*

Method | HTTP request | Description
------------- | ------------- | -------------
[**delete_subscriber**](CrateApiStatusSubscribersApi.md#delete_subscriber) | **DELETE** /api/v1/status-subscribers/{subscriber_id} | 
[**list_notifications**](CrateApiStatusSubscribersApi.md#list_notifications) | **GET** /api/v1/status-subscribers/notifications | 
[**list_subscribers**](CrateApiStatusSubscribersApi.md#list_subscribers) | **GET** /api/v1/status-subscribers | 
[**public_subscribe**](CrateApiStatusSubscribersApi.md#public_subscribe) | **POST** /api/v1/public/status/{org_slug}/subscribe | 
[**public_unsubscribe**](CrateApiStatusSubscribersApi.md#public_unsubscribe) | **POST** /api/v1/public/status/{org_slug}/unsubscribe/{token} | 


# **delete_subscriber**
> delete_subscriber(subscriber_id)

### Example

* Api Key Authentication (ApiKeyHeader):
* Bearer (JWT) Authentication (bearer_auth):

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
    api_instance = pulsegrid_sdk.CrateApiStatusSubscribersApi(api_client)
    subscriber_id = 56 # int | Subscriber id

    try:
        api_instance.delete_subscriber(subscriber_id)
    except Exception as e:
        print("Exception when calling CrateApiStatusSubscribersApi->delete_subscriber: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **subscriber_id** | **int**| Subscriber id | 

### Return type

void (empty response body)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

 - **Content-Type**: Not defined
 - **Accept**: Not defined

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**204** | Subscriber removed |  -  |
**403** | Requires role: owner, admin |  -  |
**404** | Subscriber not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **list_notifications**
> List[SubscriberNotificationRead] list_notifications(limit=limit)

### Example

* Api Key Authentication (ApiKeyHeader):
* Bearer (JWT) Authentication (bearer_auth):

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
    api_instance = pulsegrid_sdk.CrateApiStatusSubscribersApi(api_client)
    limit = 56 # int | Page size (1-200, default 50) (optional)

    try:
        api_response = api_instance.list_notifications(limit=limit)
        print("The response of CrateApiStatusSubscribersApi->list_notifications:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CrateApiStatusSubscribersApi->list_notifications: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **limit** | **int**| Page size (1-200, default 50) | [optional] 

### Return type

[**List[SubscriberNotificationRead]**](SubscriberNotificationRead.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

 - **Content-Type**: Not defined
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**200** | Broadcast delivery log |  -  |
**401** | Unauthorized |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **list_subscribers**
> List[StatusSubscriberRead] list_subscribers()

### Example

* Api Key Authentication (ApiKeyHeader):
* Bearer (JWT) Authentication (bearer_auth):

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
    api_instance = pulsegrid_sdk.CrateApiStatusSubscribersApi(api_client)

    try:
        api_response = api_instance.list_subscribers()
        print("The response of CrateApiStatusSubscribersApi->list_subscribers:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CrateApiStatusSubscribersApi->list_subscribers: %s\n" % e)
```



### Parameters

This endpoint does not need any parameter.

### Return type

[**List[StatusSubscriberRead]**](StatusSubscriberRead.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

 - **Content-Type**: Not defined
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**200** | The org&#39;s subscribers |  -  |
**401** | Unauthorized |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **public_subscribe**
> SubscribeResponse public_subscribe(org_slug, body)

### Example


```python
import pulsegrid_sdk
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
    api_instance = pulsegrid_sdk.CrateApiStatusSubscribersApi(api_client)
    org_slug = 'org_slug_example' # str | Status page slug
    body = None # object | StatusSubscriberSubscribeRequest

    try:
        api_response = api_instance.public_subscribe(org_slug, body)
        print("The response of CrateApiStatusSubscribersApi->public_subscribe:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CrateApiStatusSubscribersApi->public_subscribe: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **org_slug** | **str**| Status page slug | 
 **body** | **object**| StatusSubscriberSubscribeRequest | 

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
**200** | Already subscribed / race-loser settlement |  -  |
**201** | Subscribed or confirmation sent |  -  |
**404** | Status page not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **public_unsubscribe**
> UnsubscribeResponse public_unsubscribe(org_slug, token)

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
    api_instance = pulsegrid_sdk.CrateApiStatusSubscribersApi(api_client)
    org_slug = 'org_slug_example' # str | Status page slug
    token = 'token_example' # str | Unsubscribe token from the incident email

    try:
        api_response = api_instance.public_unsubscribe(org_slug, token)
        print("The response of CrateApiStatusSubscribersApi->public_unsubscribe:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CrateApiStatusSubscribersApi->public_unsubscribe: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **org_slug** | **str**| Status page slug | 
 **token** | **str**| Unsubscribe token from the incident email | 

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
**200** | Unsubscribed |  -  |
**404** | Status page or unsubscribe token not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

