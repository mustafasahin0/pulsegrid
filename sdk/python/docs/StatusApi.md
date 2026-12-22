# pulsegrid_sdk.StatusApi

All URIs are relative to *http://localhost*

Method | HTTP request | Description
------------- | ------------- | -------------
[**confirm_subscription_api_v1_status_slug_subscribe_confirm_get**](StatusApi.md#confirm_subscription_api_v1_status_slug_subscribe_confirm_get) | **GET** /api/v1/status/{slug}/subscribe/confirm | Confirm Subscription
[**public_status_calendar_api_v1_public_status_slug_calendar_get**](StatusApi.md#public_status_calendar_api_v1_public_status_slug_calendar_get) | **GET** /api/v1/public/status/{slug}/calendar | Public Status Calendar
[**public_status_history_api_v1_public_status_slug_history_get**](StatusApi.md#public_status_history_api_v1_public_status_slug_history_get) | **GET** /api/v1/public/status/{slug}/history | Public Status History
[**public_status_maintenance_api_v1_public_status_slug_maintenance_get**](StatusApi.md#public_status_maintenance_api_v1_public_status_slug_maintenance_get) | **GET** /api/v1/public/status/{slug}/maintenance | Public Status Maintenance
[**public_status_page_api_v1_status_slug_get**](StatusApi.md#public_status_page_api_v1_status_slug_get) | **GET** /api/v1/status/{slug} | Public Status Page
[**subscribe_api_v1_status_slug_subscribe_post**](StatusApi.md#subscribe_api_v1_status_slug_subscribe_post) | **POST** /api/v1/status/{slug}/subscribe | Subscribe
[**unsubscribe_api_v1_status_slug_unsubscribe_get**](StatusApi.md#unsubscribe_api_v1_status_slug_unsubscribe_get) | **GET** /api/v1/status/{slug}/unsubscribe | Unsubscribe


# **confirm_subscription_api_v1_status_slug_subscribe_confirm_get**
> SubscribeResponse confirm_subscription_api_v1_status_slug_subscribe_confirm_get(slug, token)

Confirm Subscription

Issue #98 double opt-in: activate a pending email subscription.

GET with the single-use token from the confirmation email (mirrors the
legacy GET unsubscribe so the link is clickable from any mail client,
regardless of which subscribe endpoint created the row). The token is
consumed on success — a replay 404s — and unsubscribing clears it, so
a stale link can never undo an opt-out.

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
    api_instance = pulsegrid_sdk.StatusApi(api_client)
    slug = 'slug_example' # str | 
    token = 'token_example' # str | 

    try:
        # Confirm Subscription
        api_response = api_instance.confirm_subscription_api_v1_status_slug_subscribe_confirm_get(slug, token)
        print("The response of StatusApi->confirm_subscription_api_v1_status_slug_subscribe_confirm_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling StatusApi->confirm_subscription_api_v1_status_slug_subscribe_confirm_get: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **slug** | **str**|  | 
 **token** | **str**|  | 

### Return type

[**SubscribeResponse**](SubscribeResponse.md)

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

# **public_status_calendar_api_v1_public_status_slug_calendar_get**
> StatusCalendarResponse public_status_calendar_api_v1_public_status_slug_calendar_get(slug, days=days)

Public Status Calendar

Per-day uptime percent & worst status per component (V11.4) — public.

### Example


```python
import pulsegrid_sdk
from pulsegrid_sdk.models.status_calendar_response import StatusCalendarResponse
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
    api_instance = pulsegrid_sdk.StatusApi(api_client)
    slug = 'slug_example' # str | 
    days = 90 # int |  (optional) (default to 90)

    try:
        # Public Status Calendar
        api_response = api_instance.public_status_calendar_api_v1_public_status_slug_calendar_get(slug, days=days)
        print("The response of StatusApi->public_status_calendar_api_v1_public_status_slug_calendar_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling StatusApi->public_status_calendar_api_v1_public_status_slug_calendar_get: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **slug** | **str**|  | 
 **days** | **int**|  | [optional] [default to 90]

### Return type

[**StatusCalendarResponse**](StatusCalendarResponse.md)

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

# **public_status_history_api_v1_public_status_slug_history_get**
> StatusHistoryResponse public_status_history_api_v1_public_status_slug_history_get(slug, months=months)

Public Status History

Incident archive grouped by calendar month (V11.4) — public, no auth.

Bounded per issue #188: at most ``HISTORY_INCIDENT_LIMIT`` incidents and
``HISTORY_UPDATE_LIMIT`` public updates, ``truncated=true`` when entries
were dropped. Short-cached like the mirror/feed/badge to blunt repeated
unauthenticated loads.

### Example


```python
import pulsegrid_sdk
from pulsegrid_sdk.models.status_history_response import StatusHistoryResponse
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
    api_instance = pulsegrid_sdk.StatusApi(api_client)
    slug = 'slug_example' # str | 
    months = 3 # int |  (optional) (default to 3)

    try:
        # Public Status History
        api_response = api_instance.public_status_history_api_v1_public_status_slug_history_get(slug, months=months)
        print("The response of StatusApi->public_status_history_api_v1_public_status_slug_history_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling StatusApi->public_status_history_api_v1_public_status_slug_history_get: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **slug** | **str**|  | 
 **months** | **int**|  | [optional] [default to 3]

### Return type

[**StatusHistoryResponse**](StatusHistoryResponse.md)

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

# **public_status_maintenance_api_v1_public_status_slug_maintenance_get**
> List[StatusUpcomingMaintenance] public_status_maintenance_api_v1_public_status_slug_maintenance_get(slug, days=days)

Public Status Maintenance

Public maintenance windows intersecting [now, now+days] (V13.2).

Includes windows active right now. Org derived from the slug; other
orgs' windows never appear.

### Example


```python
import pulsegrid_sdk
from pulsegrid_sdk.models.status_upcoming_maintenance import StatusUpcomingMaintenance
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
    api_instance = pulsegrid_sdk.StatusApi(api_client)
    slug = 'slug_example' # str | 
    days = 30 # int | Look-ahead window in days (1-90) (optional) (default to 30)

    try:
        # Public Status Maintenance
        api_response = api_instance.public_status_maintenance_api_v1_public_status_slug_maintenance_get(slug, days=days)
        print("The response of StatusApi->public_status_maintenance_api_v1_public_status_slug_maintenance_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling StatusApi->public_status_maintenance_api_v1_public_status_slug_maintenance_get: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **slug** | **str**|  | 
 **days** | **int**| Look-ahead window in days (1-90) | [optional] [default to 30]

### Return type

[**List[StatusUpcomingMaintenance]**](StatusUpcomingMaintenance.md)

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

# **public_status_page_api_v1_status_slug_get**
> StatusPageResponse public_status_page_api_v1_status_slug_get(slug)

Public Status Page

Public status-page payload for one tenant slug — no auth.

Bounded per issue #193: at most ``STATUS_PAGE_OPEN_INCIDENT_LIMIT`` open
and ``STATUS_PAGE_RESOLVED_INCIDENT_LIMIT`` recently-resolved incidents,
and ``STATUS_PAGE_UPDATE_LIMIT`` public timeline updates in total, with
``truncated=true`` whenever entries were dropped. Short-cached like the
badge/feed/history routes to blunt repeated unauthenticated loads.

### Example


```python
import pulsegrid_sdk
from pulsegrid_sdk.models.status_page_response import StatusPageResponse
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
    api_instance = pulsegrid_sdk.StatusApi(api_client)
    slug = 'slug_example' # str | 

    try:
        # Public Status Page
        api_response = api_instance.public_status_page_api_v1_status_slug_get(slug)
        print("The response of StatusApi->public_status_page_api_v1_status_slug_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling StatusApi->public_status_page_api_v1_status_slug_get: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **slug** | **str**|  | 

### Return type

[**StatusPageResponse**](StatusPageResponse.md)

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

# **subscribe_api_v1_status_slug_subscribe_post**
> SubscribeResponse subscribe_api_v1_status_slug_subscribe_post(slug, subscribe_request)

Subscribe

### Example


```python
import pulsegrid_sdk
from pulsegrid_sdk.models.subscribe_request import SubscribeRequest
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
    api_instance = pulsegrid_sdk.StatusApi(api_client)
    slug = 'slug_example' # str | 
    subscribe_request = pulsegrid_sdk.SubscribeRequest() # SubscribeRequest | 

    try:
        # Subscribe
        api_response = api_instance.subscribe_api_v1_status_slug_subscribe_post(slug, subscribe_request)
        print("The response of StatusApi->subscribe_api_v1_status_slug_subscribe_post:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling StatusApi->subscribe_api_v1_status_slug_subscribe_post: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **slug** | **str**|  | 
 **subscribe_request** | [**SubscribeRequest**](SubscribeRequest.md)|  | 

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

# **unsubscribe_api_v1_status_slug_unsubscribe_get**
> UnsubscribeResponse unsubscribe_api_v1_status_slug_unsubscribe_get(slug, token)

Unsubscribe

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
    api_instance = pulsegrid_sdk.StatusApi(api_client)
    slug = 'slug_example' # str | 
    token = 'token_example' # str | 

    try:
        # Unsubscribe
        api_response = api_instance.unsubscribe_api_v1_status_slug_unsubscribe_get(slug, token)
        print("The response of StatusApi->unsubscribe_api_v1_status_slug_unsubscribe_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling StatusApi->unsubscribe_api_v1_status_slug_unsubscribe_get: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **slug** | **str**|  | 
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

