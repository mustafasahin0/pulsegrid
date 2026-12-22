# pulsegrid_sdk.ConfigApi

All URIs are relative to *http://localhost*

Method | HTTP request | Description
------------- | ------------- | -------------
[**export_config_api_v1_config_export_get**](ConfigApi.md#export_config_api_v1_config_export_get) | **GET** /api/v1/config/export | Export Config
[**import_config_api_v1_config_import_post**](ConfigApi.md#import_config_api_v1_config_import_post) | **POST** /api/v1/config/import | Import Config
[**list_config_snapshots_api_v1_config_snapshots_get**](ConfigApi.md#list_config_snapshots_api_v1_config_snapshots_get) | **GET** /api/v1/config/snapshots | List Config Snapshots


# **export_config_api_v1_config_export_get**
> ConfigExport export_config_api_v1_config_export_get()

Export Config

The org's full monitor + SLO configuration as a portable document.

Member-facing read: monitor custom-header credentials are masked for
everyone but a human writer role (#70).

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.config_export import ConfigExport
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
    api_instance = pulsegrid_sdk.ConfigApi(api_client)

    try:
        # Export Config
        api_response = api_instance.export_config_api_v1_config_export_get()
        print("The response of ConfigApi->export_config_api_v1_config_export_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling ConfigApi->export_config_api_v1_config_export_get: %s\n" % e)
```



### Parameters

This endpoint does not need any parameter.

### Return type

[**ConfigExport**](ConfigExport.md)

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

# **import_config_api_v1_config_import_post**
> ConfigImportResult import_config_api_v1_config_import_post(config_import_request)

Import Config

Upsert a config document into the org — idempotent, snapshot-recorded.

Monitors match existing rows by name; SLOs by (monitor name, SLO
name). ``dry_run`` (the default) computes the same plan without
writing anything. On a real apply the plan is persisted in one
transaction and one ``config_snapshots`` row records the payload
and the counts.

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.config_import_request import ConfigImportRequest
from pulsegrid_sdk.models.config_import_result import ConfigImportResult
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
    api_instance = pulsegrid_sdk.ConfigApi(api_client)
    config_import_request = pulsegrid_sdk.ConfigImportRequest() # ConfigImportRequest | 

    try:
        # Import Config
        api_response = api_instance.import_config_api_v1_config_import_post(config_import_request)
        print("The response of ConfigApi->import_config_api_v1_config_import_post:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling ConfigApi->import_config_api_v1_config_import_post: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **config_import_request** | [**ConfigImportRequest**](ConfigImportRequest.md)|  | 

### Return type

[**ConfigImportResult**](ConfigImportResult.md)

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

# **list_config_snapshots_api_v1_config_snapshots_get**
> ConfigSnapshotListResponse list_config_snapshots_api_v1_config_snapshots_get(limit=limit, offset=offset)

List Config Snapshots

Snapshot history, newest first (id tie-breaks same-second applies).

Member-facing read: the stored import document's monitor header
credentials are masked for everyone but a human writer role (#117),
exactly as ``/config/export`` masks them for the live monitors (#70).
The read stays open to members — only the credential *values* are
masked, so the history, its metadata and every non-credential payload
field remain readable.

Issue #208: ``limit`` / ``offset`` page the history. Snapshots are
append-only and each row stores a whole import document (every
monitor spec — headers and bodies included — plus every SLO spec),
and nothing prunes them, so an unbounded list made one GET cost the
sum of every historical import on each config page load. The bounds
mirror ``GET /audit-logs``: same parameter names, same default 50 and
maximum 200, same ``created_at`` desc + ``id`` desc ordering that
``offset`` pages through. ``payload_json`` stays on the row — the
config page's "Load into import" viewer and #117's member-read
masking both read it off this list — so the fix bounds the transfer
without dropping the field.

Issue #350: the response is now a ``ConfigSnapshotListResponse``
envelope (``items`` / ``total`` / ``limit`` / ``offset``) mirroring
``AuditLogListResponse``, so the client can report the org's true
snapshot count and paginate through the full history.

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.config_snapshot_list_response import ConfigSnapshotListResponse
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
    api_instance = pulsegrid_sdk.ConfigApi(api_client)
    limit = 50 # int |  (optional) (default to 50)
    offset = 0 # int |  (optional) (default to 0)

    try:
        # List Config Snapshots
        api_response = api_instance.list_config_snapshots_api_v1_config_snapshots_get(limit=limit, offset=offset)
        print("The response of ConfigApi->list_config_snapshots_api_v1_config_snapshots_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling ConfigApi->list_config_snapshots_api_v1_config_snapshots_get: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **limit** | **int**|  | [optional] [default to 50]
 **offset** | **int**|  | [optional] [default to 0]

### Return type

[**ConfigSnapshotListResponse**](ConfigSnapshotListResponse.md)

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

