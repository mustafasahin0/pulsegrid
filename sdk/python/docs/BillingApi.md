# pulsegrid_sdk.BillingApi

All URIs are relative to *http://localhost*

Method | HTTP request | Description
------------- | ------------- | -------------
[**create_checkout_api_v1_billing_checkout_post**](BillingApi.md#create_checkout_api_v1_billing_checkout_post) | **POST** /api/v1/billing/checkout | Create Checkout
[**create_portal_session_api_v1_billing_portal_post**](BillingApi.md#create_portal_session_api_v1_billing_portal_post) | **POST** /api/v1/billing/portal | Create Portal Session
[**get_subscription_api_v1_billing_subscription_get**](BillingApi.md#get_subscription_api_v1_billing_subscription_get) | **GET** /api/v1/billing/subscription | Get Subscription
[**list_plans_api_v1_billing_plans_get**](BillingApi.md#list_plans_api_v1_billing_plans_get) | **GET** /api/v1/billing/plans | List Plans
[**stripe_webhook_api_v1_billing_webhook_post**](BillingApi.md#stripe_webhook_api_v1_billing_webhook_post) | **POST** /api/v1/billing/webhook | Stripe Webhook


# **create_checkout_api_v1_billing_checkout_post**
> CheckoutResponse create_checkout_api_v1_billing_checkout_post(checkout_request)

Create Checkout

Start a Stripe-hosted Checkout Session for a paid plan.

Returns only the hosted-page ``url``; no plan changes happen
client-side — the webhook is the only grant path.

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.checkout_request import CheckoutRequest
from pulsegrid_sdk.models.checkout_response import CheckoutResponse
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
    api_instance = pulsegrid_sdk.BillingApi(api_client)
    checkout_request = pulsegrid_sdk.CheckoutRequest() # CheckoutRequest | 

    try:
        # Create Checkout
        api_response = api_instance.create_checkout_api_v1_billing_checkout_post(checkout_request)
        print("The response of BillingApi->create_checkout_api_v1_billing_checkout_post:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling BillingApi->create_checkout_api_v1_billing_checkout_post: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **checkout_request** | [**CheckoutRequest**](CheckoutRequest.md)|  | 

### Return type

[**CheckoutResponse**](CheckoutResponse.md)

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

# **create_portal_session_api_v1_billing_portal_post**
> PortalSessionResponse create_portal_session_api_v1_billing_portal_post()

Create Portal Session

Open the Stripe-hosted Billing Portal for the caller's org.

Returns only the hosted-page ``url``. Unconfigured Stripe fails
closed (503); an org without a Stripe customer yet is 409 (not a
misconfiguration). The customer id is resolved from the caller's
own billing row — never a client-supplied value.

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.portal_session_response import PortalSessionResponse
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
    api_instance = pulsegrid_sdk.BillingApi(api_client)

    try:
        # Create Portal Session
        api_response = api_instance.create_portal_session_api_v1_billing_portal_post()
        print("The response of BillingApi->create_portal_session_api_v1_billing_portal_post:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling BillingApi->create_portal_session_api_v1_billing_portal_post: %s\n" % e)
```



### Parameters

This endpoint does not need any parameter.

### Return type

[**PortalSessionResponse**](PortalSessionResponse.md)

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

# **get_subscription_api_v1_billing_subscription_get**
> BillingSubscriptionRead get_subscription_api_v1_billing_subscription_get()

Get Subscription

The org's billing row plus live member count; no Stripe call.

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.billing_subscription_read import BillingSubscriptionRead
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
    api_instance = pulsegrid_sdk.BillingApi(api_client)

    try:
        # Get Subscription
        api_response = api_instance.get_subscription_api_v1_billing_subscription_get()
        print("The response of BillingApi->get_subscription_api_v1_billing_subscription_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling BillingApi->get_subscription_api_v1_billing_subscription_get: %s\n" % e)
```



### Parameters

This endpoint does not need any parameter.

### Return type

[**BillingSubscriptionRead**](BillingSubscriptionRead.md)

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

# **list_plans_api_v1_billing_plans_get**
> List[BillingPlanRead] list_plans_api_v1_billing_plans_get()

List Plans

The config-defined plan catalog; no Stripe call is made.

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.billing_plan_read import BillingPlanRead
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
    api_instance = pulsegrid_sdk.BillingApi(api_client)

    try:
        # List Plans
        api_response = api_instance.list_plans_api_v1_billing_plans_get()
        print("The response of BillingApi->list_plans_api_v1_billing_plans_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling BillingApi->list_plans_api_v1_billing_plans_get: %s\n" % e)
```



### Parameters

This endpoint does not need any parameter.

### Return type

[**List[BillingPlanRead]**](BillingPlanRead.md)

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

# **stripe_webhook_api_v1_billing_webhook_post**
> Dict[str, Optional[str]] stripe_webhook_api_v1_billing_webhook_post()

Stripe Webhook

Unauthenticated, signature-verified Stripe event ingestion.

Verify-before-parse over the raw body; idempotent per event id via
the ``stripe_webhook_events`` ledger; unknown event types are
acknowledged as no-ops. Never logs the body, signature, or secrets.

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
    api_instance = pulsegrid_sdk.BillingApi(api_client)

    try:
        # Stripe Webhook
        api_response = api_instance.stripe_webhook_api_v1_billing_webhook_post()
        print("The response of BillingApi->stripe_webhook_api_v1_billing_webhook_post:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling BillingApi->stripe_webhook_api_v1_billing_webhook_post: %s\n" % e)
```



### Parameters

This endpoint does not need any parameter.

### Return type

**Dict[str, Optional[str]]**

### Authorization

No authorization required

### HTTP request headers

 - **Content-Type**: Not defined
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**200** | Successful Response |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

