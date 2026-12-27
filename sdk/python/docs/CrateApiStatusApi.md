# pulsegrid_sdk.CrateApiStatusApi

All URIs are relative to *http://localhost*

Method | HTTP request | Description
------------- | ------------- | -------------
[**confirm_subscription**](CrateApiStatusApi.md#confirm_subscription) | **GET** /api/v1/status/{slug}/subscribe/confirm | 
[**public_status_calendar**](CrateApiStatusApi.md#public_status_calendar) | **GET** /api/v1/public/status/{slug}/calendar | 
[**public_status_history**](CrateApiStatusApi.md#public_status_history) | **GET** /api/v1/public/status/{slug}/history | 
[**public_status_maintenance**](CrateApiStatusApi.md#public_status_maintenance) | **GET** /api/v1/public/status/{slug}/maintenance | 
[**public_status_maintenance_ics**](CrateApiStatusApi.md#public_status_maintenance_ics) | **GET** /api/v1/public/status/{slug}/maintenance.ics | 
[**public_status_page**](CrateApiStatusApi.md#public_status_page) | **GET** /api/v1/status/{slug} | 
[**status_badge**](CrateApiStatusApi.md#status_badge) | **GET** /api/v1/status/{slug}/badge.svg | 
[**status_feed**](CrateApiStatusApi.md#status_feed) | **GET** /api/v1/status/{slug}/feed.xml | 
[**status_history_json**](CrateApiStatusApi.md#status_history_json) | **GET** /api/v1/status/{slug}/history.json | 
[**status_subscribe**](CrateApiStatusApi.md#status_subscribe) | **POST** /api/v1/status/{slug}/subscribe | 
[**status_unsubscribe**](CrateApiStatusApi.md#status_unsubscribe) | **GET** /api/v1/status/{slug}/unsubscribe | 


# **confirm_subscription**
> SubscribeResponse confirm_subscription(slug, token)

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
    api_instance = pulsegrid_sdk.CrateApiStatusApi(api_client)
    slug = 'slug_example' # str | Tenant status page slug
    token = 'token_example' # str | Confirmation token from the email

    try:
        api_response = api_instance.confirm_subscription(slug, token)
        print("The response of CrateApiStatusApi->confirm_subscription:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CrateApiStatusApi->confirm_subscription: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **slug** | **str**| Tenant status page slug | 
 **token** | **str**| Confirmation token from the email | 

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
**200** | Subscription confirmed |  -  |
**404** | Invalid confirmation token |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **public_status_calendar**
> StatusCalendarResponse public_status_calendar(slug, days=days)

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
    api_instance = pulsegrid_sdk.CrateApiStatusApi(api_client)
    slug = 'slug_example' # str | Tenant status page slug
    days = 56 # int | Calendar window in days (1-365, default 90) (optional)

    try:
        api_response = api_instance.public_status_calendar(slug, days=days)
        print("The response of CrateApiStatusApi->public_status_calendar:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CrateApiStatusApi->public_status_calendar: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **slug** | **str**| Tenant status page slug | 
 **days** | **int**| Calendar window in days (1-365, default 90) | [optional] 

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
**200** | Per-day uptime calendar |  -  |
**404** | Status page not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **public_status_history**
> StatusHistoryResponse public_status_history(slug, months=months)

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
    api_instance = pulsegrid_sdk.CrateApiStatusApi(api_client)
    slug = 'slug_example' # str | Tenant status page slug
    months = 56 # int | Calendar months of archive (1-12, default 3) (optional)

    try:
        api_response = api_instance.public_status_history(slug, months=months)
        print("The response of CrateApiStatusApi->public_status_history:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CrateApiStatusApi->public_status_history: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **slug** | **str**| Tenant status page slug | 
 **months** | **int**| Calendar months of archive (1-12, default 3) | [optional] 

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
**200** | Incident history archive |  -  |
**404** | Status page not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **public_status_maintenance**
> List[StatusUpcomingMaintenance] public_status_maintenance(slug, days=days)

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
    api_instance = pulsegrid_sdk.CrateApiStatusApi(api_client)
    slug = 'slug_example' # str | Tenant status page slug
    days = 56 # int | Look-ahead window in days (1-90, default 30) (optional)

    try:
        api_response = api_instance.public_status_maintenance(slug, days=days)
        print("The response of CrateApiStatusApi->public_status_maintenance:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CrateApiStatusApi->public_status_maintenance: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **slug** | **str**| Tenant status page slug | 
 **days** | **int**| Look-ahead window in days (1-90, default 30) | [optional] 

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
**200** | Public maintenance windows |  -  |
**404** | Status page not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **public_status_maintenance_ics**
> str public_status_maintenance_ics(slug)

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
    api_instance = pulsegrid_sdk.CrateApiStatusApi(api_client)
    slug = 'slug_example' # str | Tenant status page slug

    try:
        api_response = api_instance.public_status_maintenance_ics(slug)
        print("The response of CrateApiStatusApi->public_status_maintenance_ics:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CrateApiStatusApi->public_status_maintenance_ics: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **slug** | **str**| Tenant status page slug | 

### Return type

**str**

### Authorization

No authorization required

### HTTP request headers

 - **Content-Type**: Not defined
 - **Accept**: text/plain

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**200** | RFC 5545 maintenance calendar feed |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **public_status_page**
> StatusPageResponse public_status_page(slug)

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
    api_instance = pulsegrid_sdk.CrateApiStatusApi(api_client)
    slug = 'slug_example' # str | Tenant status page slug

    try:
        api_response = api_instance.public_status_page(slug)
        print("The response of CrateApiStatusApi->public_status_page:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CrateApiStatusApi->public_status_page: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **slug** | **str**| Tenant status page slug | 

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
**200** | Public status page payload |  -  |
**404** | Status page not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **status_badge**
> str status_badge(slug)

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
    api_instance = pulsegrid_sdk.CrateApiStatusApi(api_client)
    slug = 'slug_example' # str | Tenant status page slug

    try:
        api_response = api_instance.status_badge(slug)
        print("The response of CrateApiStatusApi->status_badge:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CrateApiStatusApi->status_badge: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **slug** | **str**| Tenant status page slug | 

### Return type

**str**

### Authorization

No authorization required

### HTTP request headers

 - **Content-Type**: Not defined
 - **Accept**: text/plain

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**200** | SVG uptime badge |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **status_feed**
> str status_feed(slug)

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
    api_instance = pulsegrid_sdk.CrateApiStatusApi(api_client)
    slug = 'slug_example' # str | Tenant status page slug

    try:
        api_response = api_instance.status_feed(slug)
        print("The response of CrateApiStatusApi->status_feed:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CrateApiStatusApi->status_feed: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **slug** | **str**| Tenant status page slug | 

### Return type

**str**

### Authorization

No authorization required

### HTTP request headers

 - **Content-Type**: Not defined
 - **Accept**: text/plain

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**200** | RSS 2.0 feed |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **status_history_json**
> StatusHistoryResponse status_history_json(slug, months=months)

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
    api_instance = pulsegrid_sdk.CrateApiStatusApi(api_client)
    slug = 'slug_example' # str | Tenant status page slug
    months = 56 # int | Calendar months of archive (1-12, default 3) (optional)

    try:
        api_response = api_instance.status_history_json(slug, months=months)
        print("The response of CrateApiStatusApi->status_history_json:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CrateApiStatusApi->status_history_json: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **slug** | **str**| Tenant status page slug | 
 **months** | **int**| Calendar months of archive (1-12, default 3) | [optional] 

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
**200** | Incident history archive (JSON mirror) |  -  |
**404** | Status page not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **status_subscribe**
> SubscribeResponse status_subscribe(slug, body)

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
    api_instance = pulsegrid_sdk.CrateApiStatusApi(api_client)
    slug = 'slug_example' # str | Tenant status page slug
    body = None # object | SubscribeRequest

    try:
        api_response = api_instance.status_subscribe(slug, body)
        print("The response of CrateApiStatusApi->status_subscribe:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CrateApiStatusApi->status_subscribe: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **slug** | **str**| Tenant status page slug | 
 **body** | **object**| SubscribeRequest | 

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
**200** | Already subscribed |  -  |
**201** | Confirmation sent |  -  |
**404** | Status page not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **status_unsubscribe**
> UnsubscribeResponse status_unsubscribe(slug, token)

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
    api_instance = pulsegrid_sdk.CrateApiStatusApi(api_client)
    slug = 'slug_example' # str | Tenant status page slug
    token = 'token_example' # str | Unsubscribe token

    try:
        api_response = api_instance.status_unsubscribe(slug, token)
        print("The response of CrateApiStatusApi->status_unsubscribe:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CrateApiStatusApi->status_unsubscribe: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **slug** | **str**| Tenant status page slug | 
 **token** | **str**| Unsubscribe token | 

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
**404** | Invalid unsubscribe token |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

