# pulsegrid_sdk.OncallCalendarApi

All URIs are relative to *http://localhost*

Method | HTTP request | Description
------------- | ------------- | -------------
[**mint_calendar_token_api_v1_oncall_schedules_schedule_id_calendar_token_post**](OncallCalendarApi.md#mint_calendar_token_api_v1_oncall_schedules_schedule_id_calendar_token_post) | **POST** /api/v1/oncall/schedules/{schedule_id}/calendar-token | Mint Calendar Token
[**revoke_calendar_token_api_v1_oncall_schedules_schedule_id_calendar_token_delete**](OncallCalendarApi.md#revoke_calendar_token_api_v1_oncall_schedules_schedule_id_calendar_token_delete) | **DELETE** /api/v1/oncall/schedules/{schedule_id}/calendar-token | Revoke Calendar Token


# **mint_calendar_token_api_v1_oncall_schedules_schedule_id_calendar_token_post**
> OnCallCalendarTokenRead mint_calendar_token_api_v1_oncall_schedules_schedule_id_calendar_token_post(schedule_id)

Mint Calendar Token

Mint-or-return the schedule's public feed token (owner/admin).

Stable across calls until revoked — minting again after a mint
returns the same token; rotation is DELETE (revoke) + POST
(mint). Issue #182: every call appends exactly one audit row —
``create`` on the first mint, ``reveal`` on a re-return, which hands
the live bearer token back to the caller just the same. The token is
never written to the audit log.

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.on_call_calendar_token_read import OnCallCalendarTokenRead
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
    api_instance = pulsegrid_sdk.OncallCalendarApi(api_client)
    schedule_id = 56 # int | 

    try:
        # Mint Calendar Token
        api_response = api_instance.mint_calendar_token_api_v1_oncall_schedules_schedule_id_calendar_token_post(schedule_id)
        print("The response of OncallCalendarApi->mint_calendar_token_api_v1_oncall_schedules_schedule_id_calendar_token_post:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling OncallCalendarApi->mint_calendar_token_api_v1_oncall_schedules_schedule_id_calendar_token_post: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **schedule_id** | **int**|  | 

### Return type

[**OnCallCalendarTokenRead**](OnCallCalendarTokenRead.md)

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

# **revoke_calendar_token_api_v1_oncall_schedules_schedule_id_calendar_token_delete**
> revoke_calendar_token_api_v1_oncall_schedules_schedule_id_calendar_token_delete(schedule_id)

Revoke Calendar Token

Revoke the schedule's feed token (owner/admin; idempotent).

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
    api_instance = pulsegrid_sdk.OncallCalendarApi(api_client)
    schedule_id = 56 # int | 

    try:
        # Revoke Calendar Token
        api_instance.revoke_calendar_token_api_v1_oncall_schedules_schedule_id_calendar_token_delete(schedule_id)
    except Exception as e:
        print("Exception when calling OncallCalendarApi->revoke_calendar_token_api_v1_oncall_schedules_schedule_id_calendar_token_delete: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **schedule_id** | **int**|  | 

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

