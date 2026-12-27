# pulsegrid_sdk.CrateApiWebhooksApi

All URIs are relative to *http://localhost*

Method | HTTP request | Description
------------- | ------------- | -------------
[**create_webhook**](CrateApiWebhooksApi.md#create_webhook) | **POST** /api/v1/webhooks | 
[**delete_webhook**](CrateApiWebhooksApi.md#delete_webhook) | **DELETE** /api/v1/webhooks/{webhook_id} | 
[**list_webhook_deliveries**](CrateApiWebhooksApi.md#list_webhook_deliveries) | **GET** /api/v1/webhooks/{webhook_id}/deliveries | 
[**list_webhooks**](CrateApiWebhooksApi.md#list_webhooks) | **GET** /api/v1/webhooks | 
[**retry_webhook_delivery**](CrateApiWebhooksApi.md#retry_webhook_delivery) | **POST** /api/v1/webhooks/{webhook_id}/deliveries/{delivery_id}/replay | 
[**reveal_webhook_secret**](CrateApiWebhooksApi.md#reveal_webhook_secret) | **GET** /api/v1/webhooks/{webhook_id}/secret | 
[**test_webhook**](CrateApiWebhooksApi.md#test_webhook) | **POST** /api/v1/webhooks/{webhook_id}/test | 
[**update_webhook**](CrateApiWebhooksApi.md#update_webhook) | **PATCH** /api/v1/webhooks/{webhook_id} | 


# **create_webhook**
> WebhookRead create_webhook(body)

### Example


```python
import pulsegrid_sdk
from pulsegrid_sdk.models.webhook_read import WebhookRead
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
    api_instance = pulsegrid_sdk.CrateApiWebhooksApi(api_client)
    body = None # object | WebhookCreateRequest

    try:
        api_response = api_instance.create_webhook(body)
        print("The response of CrateApiWebhooksApi->create_webhook:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CrateApiWebhooksApi->create_webhook: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **body** | **object**| WebhookCreateRequest | 

### Return type

[**WebhookRead**](WebhookRead.md)

### Authorization

No authorization required

### HTTP request headers

 - **Content-Type**: application/json
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**201** | Created webhook |  -  |
**401** | Unauthorized |  -  |
**403** | Requires role: owner, admin |  -  |
**422** | Validation error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **delete_webhook**
> delete_webhook(webhook_id)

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
    api_instance = pulsegrid_sdk.CrateApiWebhooksApi(api_client)
    webhook_id = 56 # int | Webhook id

    try:
        api_instance.delete_webhook(webhook_id)
    except Exception as e:
        print("Exception when calling CrateApiWebhooksApi->delete_webhook: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **webhook_id** | **int**| Webhook id | 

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
**204** | Webhook deleted |  -  |
**401** | Unauthorized |  -  |
**403** | Requires role: owner, admin |  -  |
**404** | Webhook not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **list_webhook_deliveries**
> List[WebhookDeliveryRead] list_webhook_deliveries(webhook_id)

### Example


```python
import pulsegrid_sdk
from pulsegrid_sdk.models.webhook_delivery_read import WebhookDeliveryRead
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
    api_instance = pulsegrid_sdk.CrateApiWebhooksApi(api_client)
    webhook_id = 56 # int | Webhook id

    try:
        api_response = api_instance.list_webhook_deliveries(webhook_id)
        print("The response of CrateApiWebhooksApi->list_webhook_deliveries:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CrateApiWebhooksApi->list_webhook_deliveries: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **webhook_id** | **int**| Webhook id | 

### Return type

[**List[WebhookDeliveryRead]**](WebhookDeliveryRead.md)

### Authorization

No authorization required

### HTTP request headers

 - **Content-Type**: Not defined
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**200** | Delivery attempts for the webhook |  -  |
**401** | Unauthorized |  -  |
**404** | Webhook not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **list_webhooks**
> List[WebhookRead] list_webhooks()

### Example

* Api Key Authentication (ApiKeyHeader):
* Bearer (JWT) Authentication (bearer_auth):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.webhook_read import WebhookRead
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
    api_instance = pulsegrid_sdk.CrateApiWebhooksApi(api_client)

    try:
        api_response = api_instance.list_webhooks()
        print("The response of CrateApiWebhooksApi->list_webhooks:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CrateApiWebhooksApi->list_webhooks: %s\n" % e)
```



### Parameters

This endpoint does not need any parameter.

### Return type

[**List[WebhookRead]**](WebhookRead.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

 - **Content-Type**: Not defined
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**200** | Webhooks for the current org |  -  |
**401** | Unauthorized |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **retry_webhook_delivery**
> WebhookDeliveryRead retry_webhook_delivery(webhook_id, delivery_id)

### Example


```python
import pulsegrid_sdk
from pulsegrid_sdk.models.webhook_delivery_read import WebhookDeliveryRead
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
    api_instance = pulsegrid_sdk.CrateApiWebhooksApi(api_client)
    webhook_id = 56 # int | Webhook id
    delivery_id = 56 # int | Delivery id

    try:
        api_response = api_instance.retry_webhook_delivery(webhook_id, delivery_id)
        print("The response of CrateApiWebhooksApi->retry_webhook_delivery:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CrateApiWebhooksApi->retry_webhook_delivery: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **webhook_id** | **int**| Webhook id | 
 **delivery_id** | **int**| Delivery id | 

### Return type

[**WebhookDeliveryRead**](WebhookDeliveryRead.md)

### Authorization

No authorization required

### HTTP request headers

 - **Content-Type**: Not defined
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**200** | Replayed delivery attempt |  -  |
**401** | Unauthorized |  -  |
**403** | Requires role: owner, admin |  -  |
**404** | Webhook or delivery not found |  -  |
**409** | Delivery cannot be replayed |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **reveal_webhook_secret**
> WebhookSecret reveal_webhook_secret(webhook_id)

### Example


```python
import pulsegrid_sdk
from pulsegrid_sdk.models.webhook_secret import WebhookSecret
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
    api_instance = pulsegrid_sdk.CrateApiWebhooksApi(api_client)
    webhook_id = 56 # int | Webhook id

    try:
        api_response = api_instance.reveal_webhook_secret(webhook_id)
        print("The response of CrateApiWebhooksApi->reveal_webhook_secret:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CrateApiWebhooksApi->reveal_webhook_secret: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **webhook_id** | **int**| Webhook id | 

### Return type

[**WebhookSecret**](WebhookSecret.md)

### Authorization

No authorization required

### HTTP request headers

 - **Content-Type**: Not defined
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**200** | Full signing secret |  -  |
**401** | Unauthorized |  -  |
**403** | Requires role: owner, admin, or human principal |  -  |
**404** | Webhook not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **test_webhook**
> WebhookTestResult test_webhook(webhook_id)

### Example


```python
import pulsegrid_sdk
from pulsegrid_sdk.models.webhook_test_result import WebhookTestResult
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
    api_instance = pulsegrid_sdk.CrateApiWebhooksApi(api_client)
    webhook_id = 56 # int | Webhook id

    try:
        api_response = api_instance.test_webhook(webhook_id)
        print("The response of CrateApiWebhooksApi->test_webhook:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CrateApiWebhooksApi->test_webhook: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **webhook_id** | **int**| Webhook id | 

### Return type

[**WebhookTestResult**](WebhookTestResult.md)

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
**404** | Webhook not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **update_webhook**
> WebhookRead update_webhook(webhook_id, body)

### Example


```python
import pulsegrid_sdk
from pulsegrid_sdk.models.webhook_read import WebhookRead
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
    api_instance = pulsegrid_sdk.CrateApiWebhooksApi(api_client)
    webhook_id = 56 # int | Webhook id
    body = None # object | WebhookPatchRequest

    try:
        api_response = api_instance.update_webhook(webhook_id, body)
        print("The response of CrateApiWebhooksApi->update_webhook:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CrateApiWebhooksApi->update_webhook: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **webhook_id** | **int**| Webhook id | 
 **body** | **object**| WebhookPatchRequest | 

### Return type

[**WebhookRead**](WebhookRead.md)

### Authorization

No authorization required

### HTTP request headers

 - **Content-Type**: application/json
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**200** | Updated webhook |  -  |
**401** | Unauthorized |  -  |
**403** | Requires role: owner, admin |  -  |
**404** | Webhook not found |  -  |
**422** | Validation error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

