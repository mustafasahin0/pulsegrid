# pulsegrid_sdk.PushSubscriptionsApi

All URIs are relative to *http://localhost*

Method | HTTP request | Description
------------- | ------------- | -------------
[**create_push_subscription_api_v1_push_subscriptions_post**](PushSubscriptionsApi.md#create_push_subscription_api_v1_push_subscriptions_post) | **POST** /api/v1/push-subscriptions | Create Push Subscription
[**delete_push_subscription_api_v1_push_subscriptions_subscription_id_delete**](PushSubscriptionsApi.md#delete_push_subscription_api_v1_push_subscriptions_subscription_id_delete) | **DELETE** /api/v1/push-subscriptions/{subscription_id} | Delete Push Subscription
[**list_push_subscriptions_api_v1_push_subscriptions_get**](PushSubscriptionsApi.md#list_push_subscriptions_api_v1_push_subscriptions_get) | **GET** /api/v1/push-subscriptions | List Push Subscriptions
[**vapid_public_key_api_v1_push_subscriptions_vapid_public_key_get**](PushSubscriptionsApi.md#vapid_public_key_api_v1_push_subscriptions_vapid_public_key_get) | **GET** /api/v1/push-subscriptions/vapid-public-key | Vapid Public Key


# **create_push_subscription_api_v1_push_subscriptions_post**
> PushSubscriptionRead create_push_subscription_api_v1_push_subscriptions_post(push_subscription_create)

Create Push Subscription

Subscribe this browser, upserting on the globally-unique endpoint.

A refresh of the caller's own existing endpoint answers 200; a
brand-new row answers 201 (the route's declared default).

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.push_subscription_create import PushSubscriptionCreate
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

# Configure API key authorization: APIKeyHeader
configuration.api_key['APIKeyHeader'] = os.environ["API_KEY"]

# Uncomment below to setup prefix (e.g. Bearer) for API key, if needed
# configuration.api_key_prefix['APIKeyHeader'] = 'Bearer'

configuration.access_token = os.environ["ACCESS_TOKEN"]

# Enter a context with an instance of the API client
with pulsegrid_sdk.ApiClient(configuration) as api_client:
    # Create an instance of the API class
    api_instance = pulsegrid_sdk.PushSubscriptionsApi(api_client)
    push_subscription_create = pulsegrid_sdk.PushSubscriptionCreate() # PushSubscriptionCreate | 

    try:
        # Create Push Subscription
        api_response = api_instance.create_push_subscription_api_v1_push_subscriptions_post(push_subscription_create)
        print("The response of PushSubscriptionsApi->create_push_subscription_api_v1_push_subscriptions_post:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling PushSubscriptionsApi->create_push_subscription_api_v1_push_subscriptions_post: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **push_subscription_create** | [**PushSubscriptionCreate**](PushSubscriptionCreate.md)|  | 

### Return type

[**PushSubscriptionRead**](PushSubscriptionRead.md)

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

# **delete_push_subscription_api_v1_push_subscriptions_subscription_id_delete**
> object delete_push_subscription_api_v1_push_subscriptions_subscription_id_delete(subscription_id)

Delete Push Subscription

Unsubscribe: own row only; foreign or missing ids return 404.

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
    api_instance = pulsegrid_sdk.PushSubscriptionsApi(api_client)
    subscription_id = 56 # int | 

    try:
        # Delete Push Subscription
        api_response = api_instance.delete_push_subscription_api_v1_push_subscriptions_subscription_id_delete(subscription_id)
        print("The response of PushSubscriptionsApi->delete_push_subscription_api_v1_push_subscriptions_subscription_id_delete:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling PushSubscriptionsApi->delete_push_subscription_api_v1_push_subscriptions_subscription_id_delete: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **subscription_id** | **int**|  | 

### Return type

**object**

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

# **list_push_subscriptions_api_v1_push_subscriptions_get**
> List[PushSubscriptionRead] list_push_subscriptions_api_v1_push_subscriptions_get()

List Push Subscriptions

Only the caller's own subscriptions (never key material).

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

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

# Configure API key authorization: APIKeyHeader
configuration.api_key['APIKeyHeader'] = os.environ["API_KEY"]

# Uncomment below to setup prefix (e.g. Bearer) for API key, if needed
# configuration.api_key_prefix['APIKeyHeader'] = 'Bearer'

configuration.access_token = os.environ["ACCESS_TOKEN"]

# Enter a context with an instance of the API client
with pulsegrid_sdk.ApiClient(configuration) as api_client:
    # Create an instance of the API class
    api_instance = pulsegrid_sdk.PushSubscriptionsApi(api_client)

    try:
        # List Push Subscriptions
        api_response = api_instance.list_push_subscriptions_api_v1_push_subscriptions_get()
        print("The response of PushSubscriptionsApi->list_push_subscriptions_api_v1_push_subscriptions_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling PushSubscriptionsApi->list_push_subscriptions_api_v1_push_subscriptions_get: %s\n" % e)
```



### Parameters

This endpoint does not need any parameter.

### Return type

[**List[PushSubscriptionRead]**](PushSubscriptionRead.md)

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

# **vapid_public_key_api_v1_push_subscriptions_vapid_public_key_get**
> VapidPublicKey vapid_public_key_api_v1_push_subscriptions_vapid_public_key_get()

Vapid Public Key

The deployment's VAPID public key, for ``PushManager.subscribe``.

Empty in development (local runs need no key material); 503 outside
development when unconfigured so the frontend can surface a clear
"push not configured" state instead of subscribing with an empty key.

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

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

# Configure API key authorization: APIKeyHeader
configuration.api_key['APIKeyHeader'] = os.environ["API_KEY"]

# Uncomment below to setup prefix (e.g. Bearer) for API key, if needed
# configuration.api_key_prefix['APIKeyHeader'] = 'Bearer'

configuration.access_token = os.environ["ACCESS_TOKEN"]

# Enter a context with an instance of the API client
with pulsegrid_sdk.ApiClient(configuration) as api_client:
    # Create an instance of the API class
    api_instance = pulsegrid_sdk.PushSubscriptionsApi(api_client)

    try:
        # Vapid Public Key
        api_response = api_instance.vapid_public_key_api_v1_push_subscriptions_vapid_public_key_get()
        print("The response of PushSubscriptionsApi->vapid_public_key_api_v1_push_subscriptions_vapid_public_key_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling PushSubscriptionsApi->vapid_public_key_api_v1_push_subscriptions_vapid_public_key_get: %s\n" % e)
```



### Parameters

This endpoint does not need any parameter.

### Return type

[**VapidPublicKey**](VapidPublicKey.md)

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

