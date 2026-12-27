# pulsegrid_sdk.CrateApiPushSubscriptionsApi

All URIs are relative to *http://localhost*

Method | HTTP request | Description
------------- | ------------- | -------------
[**create_push_subscription**](CrateApiPushSubscriptionsApi.md#create_push_subscription) | **POST** /api/v1/push-subscriptions | 
[**delete_push_subscription**](CrateApiPushSubscriptionsApi.md#delete_push_subscription) | **DELETE** /api/v1/push-subscriptions/{subscription_id} | 
[**list_push_subscriptions**](CrateApiPushSubscriptionsApi.md#list_push_subscriptions) | **GET** /api/v1/push-subscriptions | 
[**vapid_public_key**](CrateApiPushSubscriptionsApi.md#vapid_public_key) | **GET** /api/v1/push-subscriptions/vapid-public-key | 


# **create_push_subscription**
> PushSubscriptionRead create_push_subscription(body)

### Example


```python
import pulsegrid_sdk
from pulsegrid_sdk.models.push_subscription_read import PushSubscriptionRead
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
    api_instance = pulsegrid_sdk.CrateApiPushSubscriptionsApi(api_client)
    body = None # object | PushSubscriptionCreate

    try:
        api_response = api_instance.create_push_subscription(body)
        print("The response of CrateApiPushSubscriptionsApi->create_push_subscription:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CrateApiPushSubscriptionsApi->create_push_subscription: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **body** | **object**| PushSubscriptionCreate | 

### Return type

[**PushSubscriptionRead**](PushSubscriptionRead.md)

### Authorization

No authorization required

### HTTP request headers

 - **Content-Type**: application/json
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**200** | Refreshed existing subscription |  -  |
**201** | Created subscription |  -  |
**401** | Unauthorized |  -  |
**403** | API keys cannot access this endpoint |  -  |
**409** | subscription already registered |  -  |
**422** | Validation error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **delete_push_subscription**
> delete_push_subscription(subscription_id)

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
    api_instance = pulsegrid_sdk.CrateApiPushSubscriptionsApi(api_client)
    subscription_id = 56 # int | Subscription id

    try:
        api_instance.delete_push_subscription(subscription_id)
    except Exception as e:
        print("Exception when calling CrateApiPushSubscriptionsApi->delete_push_subscription: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **subscription_id** | **int**| Subscription id | 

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
**200** | Push subscription deleted |  -  |
**401** | Unauthorized |  -  |
**403** | API keys cannot access this endpoint |  -  |
**404** | Push subscription not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **list_push_subscriptions**
> List[PushSubscriptionRead] list_push_subscriptions()

### Example

* Api Key Authentication (ApiKeyHeader):
* Bearer (JWT) Authentication (bearer_auth):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.push_subscription_read import PushSubscriptionRead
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
    api_instance = pulsegrid_sdk.CrateApiPushSubscriptionsApi(api_client)

    try:
        api_response = api_instance.list_push_subscriptions()
        print("The response of CrateApiPushSubscriptionsApi->list_push_subscriptions:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CrateApiPushSubscriptionsApi->list_push_subscriptions: %s\n" % e)
```



### Parameters

This endpoint does not need any parameter.

### Return type

[**List[PushSubscriptionRead]**](PushSubscriptionRead.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

 - **Content-Type**: Not defined
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**200** | The caller&#39;s own subscriptions |  -  |
**401** | Unauthorized |  -  |
**403** | API keys cannot access this endpoint |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **vapid_public_key**
> VapidPublicKey vapid_public_key()

### Example

* Api Key Authentication (ApiKeyHeader):
* Bearer (JWT) Authentication (bearer_auth):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.vapid_public_key import VapidPublicKey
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
    api_instance = pulsegrid_sdk.CrateApiPushSubscriptionsApi(api_client)

    try:
        api_response = api_instance.vapid_public_key()
        print("The response of CrateApiPushSubscriptionsApi->vapid_public_key:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CrateApiPushSubscriptionsApi->vapid_public_key: %s\n" % e)
```



### Parameters

This endpoint does not need any parameter.

### Return type

[**VapidPublicKey**](VapidPublicKey.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

 - **Content-Type**: Not defined
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**200** | VAPID public key |  -  |
**401** | Unauthorized |  -  |
**503** | Web Push is not configured on this deployment |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

