# pulsegrid_sdk.UsageApi

All URIs are relative to *http://localhost*

Method | HTTP request | Description
------------- | ------------- | -------------
[**get_usage_summary_api_v1_usage_summary_get**](UsageApi.md#get_usage_summary_api_v1_usage_summary_get) | **GET** /api/v1/usage/summary | Get Usage Summary
[**update_quotas_api_v1_usage_quotas_patch**](UsageApi.md#update_quotas_api_v1_usage_quotas_patch) | **PATCH** /api/v1/usage/quotas | Update Quotas


# **get_usage_summary_api_v1_usage_summary_get**
> UsageSummary get_usage_summary_api_v1_usage_summary_get()

Get Usage Summary

Plan tier + every metered resource's live count vs. its limit.

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.usage_summary import UsageSummary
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
    api_instance = pulsegrid_sdk.UsageApi(api_client)

    try:
        # Get Usage Summary
        api_response = api_instance.get_usage_summary_api_v1_usage_summary_get()
        print("The response of UsageApi->get_usage_summary_api_v1_usage_summary_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling UsageApi->get_usage_summary_api_v1_usage_summary_get: %s\n" % e)
```



### Parameters

This endpoint does not need any parameter.

### Return type

[**UsageSummary**](UsageSummary.md)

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

# **update_quotas_api_v1_usage_quotas_patch**
> OrgQuotaRead update_quotas_api_v1_usage_quotas_patch(org_quota_patch_request)

Update Quotas

Adjust the org's informational metering limits (owner/admin).

Issue #93 / #61: ``plan_tier`` and ``max_monitors`` are billing-owned
and rejected by the request schema (422) — the enforced monitor limit
lives on the Organization row and is not tenant-writable here.

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.org_quota_patch_request import OrgQuotaPatchRequest
from pulsegrid_sdk.models.org_quota_read import OrgQuotaRead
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
    api_instance = pulsegrid_sdk.UsageApi(api_client)
    org_quota_patch_request = pulsegrid_sdk.OrgQuotaPatchRequest() # OrgQuotaPatchRequest | 

    try:
        # Update Quotas
        api_response = api_instance.update_quotas_api_v1_usage_quotas_patch(org_quota_patch_request)
        print("The response of UsageApi->update_quotas_api_v1_usage_quotas_patch:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling UsageApi->update_quotas_api_v1_usage_quotas_patch: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **org_quota_patch_request** | [**OrgQuotaPatchRequest**](OrgQuotaPatchRequest.md)|  | 

### Return type

[**OrgQuotaRead**](OrgQuotaRead.md)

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

