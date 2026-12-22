# pulsegrid_sdk.IncidentsApi

All URIs are relative to *http://localhost*

Method | HTTP request | Description
------------- | ------------- | -------------
[**acknowledge_incident_api_v1_incidents_incident_id_acknowledge_post**](IncidentsApi.md#acknowledge_incident_api_v1_incidents_incident_id_acknowledge_post) | **POST** /api/v1/incidents/{incident_id}/acknowledge | Acknowledge Incident
[**add_incident_update_api_v1_incidents_incident_id_updates_post**](IncidentsApi.md#add_incident_update_api_v1_incidents_incident_id_updates_post) | **POST** /api/v1/incidents/{incident_id}/updates | Add Incident Update
[**assign_incident_role_api_v1_incidents_incident_id_roles_post**](IncidentsApi.md#assign_incident_role_api_v1_incidents_incident_id_roles_post) | **POST** /api/v1/incidents/{incident_id}/roles | Assign Incident Role
[**create_incident_api_v1_incidents_post**](IncidentsApi.md#create_incident_api_v1_incidents_post) | **POST** /api/v1/incidents | Create Incident
[**create_incident_comment_api_v1_incidents_incident_id_comments_post**](IncidentsApi.md#create_incident_comment_api_v1_incidents_incident_id_comments_post) | **POST** /api/v1/incidents/{incident_id}/comments | Create Incident Comment
[**delete_incident_comment_api_v1_incidents_incident_id_comments_comment_id_delete**](IncidentsApi.md#delete_incident_comment_api_v1_incidents_incident_id_comments_comment_id_delete) | **DELETE** /api/v1/incidents/{incident_id}/comments/{comment_id} | Delete Incident Comment
[**get_incident_api_v1_incidents_incident_id_get**](IncidentsApi.md#get_incident_api_v1_incidents_incident_id_get) | **GET** /api/v1/incidents/{incident_id} | Get Incident
[**get_incident_metrics_api_v1_incidents_metrics_get**](IncidentsApi.md#get_incident_metrics_api_v1_incidents_metrics_get) | **GET** /api/v1/incidents/metrics | Get Incident Metrics
[**get_postmortem_api_v1_incidents_incident_id_postmortem_get**](IncidentsApi.md#get_postmortem_api_v1_incidents_incident_id_postmortem_get) | **GET** /api/v1/incidents/{incident_id}/postmortem | Get Postmortem
[**list_incident_comments_api_v1_incidents_incident_id_comments_get**](IncidentsApi.md#list_incident_comments_api_v1_incidents_incident_id_comments_get) | **GET** /api/v1/incidents/{incident_id}/comments | List Incident Comments
[**list_incident_roles_api_v1_incidents_incident_id_roles_get**](IncidentsApi.md#list_incident_roles_api_v1_incidents_incident_id_roles_get) | **GET** /api/v1/incidents/{incident_id}/roles | List Incident Roles
[**list_incident_updates_api_v1_incidents_incident_id_updates_get**](IncidentsApi.md#list_incident_updates_api_v1_incidents_incident_id_updates_get) | **GET** /api/v1/incidents/{incident_id}/updates | List Incident Updates
[**list_incidents_api_v1_incidents_get**](IncidentsApi.md#list_incidents_api_v1_incidents_get) | **GET** /api/v1/incidents | List Incidents
[**list_similar_incidents_api_v1_incidents_incident_id_similar_get**](IncidentsApi.md#list_similar_incidents_api_v1_incidents_incident_id_similar_get) | **GET** /api/v1/incidents/{incident_id}/similar | List Similar Incidents
[**patch_incident_api_v1_incidents_incident_id_patch**](IncidentsApi.md#patch_incident_api_v1_incidents_incident_id_patch) | **PATCH** /api/v1/incidents/{incident_id} | Patch Incident
[**patch_incident_comment_api_v1_incidents_incident_id_comments_comment_id_patch**](IncidentsApi.md#patch_incident_comment_api_v1_incidents_incident_id_comments_comment_id_patch) | **PATCH** /api/v1/incidents/{incident_id}/comments/{comment_id} | Patch Incident Comment
[**put_postmortem_api_v1_incidents_incident_id_postmortem_put**](IncidentsApi.md#put_postmortem_api_v1_incidents_incident_id_postmortem_put) | **PUT** /api/v1/incidents/{incident_id}/postmortem | Put Postmortem
[**remove_incident_role_api_v1_incidents_incident_id_roles_role_id_delete**](IncidentsApi.md#remove_incident_role_api_v1_incidents_incident_id_roles_role_id_delete) | **DELETE** /api/v1/incidents/{incident_id}/roles/{role_id} | Remove Incident Role


# **acknowledge_incident_api_v1_incidents_incident_id_acknowledge_post**
> IncidentRead acknowledge_incident_api_v1_incidents_incident_id_acknowledge_post(incident_id)

Acknowledge Incident

Acknowledge an incident (V3.2).

Stamps acknowledged_at / acknowledged_by (MTTA input for the dashboard
stats), appends a timeline note, and publishes ``incident.updated`` on
the org's realtime stream. Any org member may acknowledge.

Issue #172: the repeat guard is an atomic claim, not a read-check-write.
Two members acknowledging at the same moment used to both pass the
``acknowledged_at is None`` check and both commit — two timeline notes,
and the second stamp overwriting the first (corrupting the MTTA
attribution the stamp exists for). The acknowledgement is now claimed
with a single conditional UPDATE that only matches while
``acknowledged_at IS NULL``; the rowcount-0 loser gets the 409 this
endpoint always promised, and only the winner appends the timeline note
and publishes the event. The in-memory pre-check below is a fast path
for the sequential case, not the guard — a stale read passes it and
still loses the claim.

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.incident_read import IncidentRead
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
    api_instance = pulsegrid_sdk.IncidentsApi(api_client)
    incident_id = 56 # int | 

    try:
        # Acknowledge Incident
        api_response = api_instance.acknowledge_incident_api_v1_incidents_incident_id_acknowledge_post(incident_id)
        print("The response of IncidentsApi->acknowledge_incident_api_v1_incidents_incident_id_acknowledge_post:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling IncidentsApi->acknowledge_incident_api_v1_incidents_incident_id_acknowledge_post: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **incident_id** | **int**|  | 

### Return type

[**IncidentRead**](IncidentRead.md)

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

# **add_incident_update_api_v1_incidents_incident_id_updates_post**
> IncidentUpdateRead add_incident_update_api_v1_incidents_incident_id_updates_post(incident_id, incident_update_request)

Add Incident Update

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.incident_update_read import IncidentUpdateRead
from pulsegrid_sdk.models.incident_update_request import IncidentUpdateRequest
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
    api_instance = pulsegrid_sdk.IncidentsApi(api_client)
    incident_id = 56 # int | 
    incident_update_request = pulsegrid_sdk.IncidentUpdateRequest() # IncidentUpdateRequest | 

    try:
        # Add Incident Update
        api_response = api_instance.add_incident_update_api_v1_incidents_incident_id_updates_post(incident_id, incident_update_request)
        print("The response of IncidentsApi->add_incident_update_api_v1_incidents_incident_id_updates_post:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling IncidentsApi->add_incident_update_api_v1_incidents_incident_id_updates_post: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **incident_id** | **int**|  | 
 **incident_update_request** | [**IncidentUpdateRequest**](IncidentUpdateRequest.md)|  | 

### Return type

[**IncidentUpdateRead**](IncidentUpdateRead.md)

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

# **assign_incident_role_api_v1_incidents_incident_id_roles_post**
> IncidentRoleRead assign_incident_role_api_v1_incidents_incident_id_roles_post(incident_id, incident_role_assign_request)

Assign Incident Role

Assign one role on an incident (409 if the role is already taken).

Concurrent duplicate assignments are race-safe (#154): the probe below is
check-then-act, so the INSERT runs inside a SAVEPOINT (mirroring #153's
link fix) and collides on ``uq_incident_roles_pair`` (migration 0061) —
the loser rolls back only its own insert, re-reads the pair, and returns
the same 409 a sequential duplicate assignment gets.

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.incident_role_assign_request import IncidentRoleAssignRequest
from pulsegrid_sdk.models.incident_role_read import IncidentRoleRead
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
    api_instance = pulsegrid_sdk.IncidentsApi(api_client)
    incident_id = 56 # int | 
    incident_role_assign_request = pulsegrid_sdk.IncidentRoleAssignRequest() # IncidentRoleAssignRequest | 

    try:
        # Assign Incident Role
        api_response = api_instance.assign_incident_role_api_v1_incidents_incident_id_roles_post(incident_id, incident_role_assign_request)
        print("The response of IncidentsApi->assign_incident_role_api_v1_incidents_incident_id_roles_post:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling IncidentsApi->assign_incident_role_api_v1_incidents_incident_id_roles_post: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **incident_id** | **int**|  | 
 **incident_role_assign_request** | [**IncidentRoleAssignRequest**](IncidentRoleAssignRequest.md)|  | 

### Return type

[**IncidentRoleRead**](IncidentRoleRead.md)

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

# **create_incident_api_v1_incidents_post**
> IncidentRead create_incident_api_v1_incidents_post(incident_create_request)

Create Incident

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.incident_create_request import IncidentCreateRequest
from pulsegrid_sdk.models.incident_read import IncidentRead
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
    api_instance = pulsegrid_sdk.IncidentsApi(api_client)
    incident_create_request = pulsegrid_sdk.IncidentCreateRequest() # IncidentCreateRequest | 

    try:
        # Create Incident
        api_response = api_instance.create_incident_api_v1_incidents_post(incident_create_request)
        print("The response of IncidentsApi->create_incident_api_v1_incidents_post:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling IncidentsApi->create_incident_api_v1_incidents_post: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **incident_create_request** | [**IncidentCreateRequest**](IncidentCreateRequest.md)|  | 

### Return type

[**IncidentRead**](IncidentRead.md)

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

# **create_incident_comment_api_v1_incidents_incident_id_comments_post**
> IncidentCommentRead create_incident_comment_api_v1_incidents_incident_id_comments_post(incident_id, incident_comment_create_request)

Create Incident Comment

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.incident_comment_create_request import IncidentCommentCreateRequest
from pulsegrid_sdk.models.incident_comment_read import IncidentCommentRead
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
    api_instance = pulsegrid_sdk.IncidentsApi(api_client)
    incident_id = 56 # int | 
    incident_comment_create_request = pulsegrid_sdk.IncidentCommentCreateRequest() # IncidentCommentCreateRequest | 

    try:
        # Create Incident Comment
        api_response = api_instance.create_incident_comment_api_v1_incidents_incident_id_comments_post(incident_id, incident_comment_create_request)
        print("The response of IncidentsApi->create_incident_comment_api_v1_incidents_incident_id_comments_post:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling IncidentsApi->create_incident_comment_api_v1_incidents_incident_id_comments_post: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **incident_id** | **int**|  | 
 **incident_comment_create_request** | [**IncidentCommentCreateRequest**](IncidentCommentCreateRequest.md)|  | 

### Return type

[**IncidentCommentRead**](IncidentCommentRead.md)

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

# **delete_incident_comment_api_v1_incidents_incident_id_comments_comment_id_delete**
> delete_incident_comment_api_v1_incidents_incident_id_comments_comment_id_delete(incident_id, comment_id)

Delete Incident Comment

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
    api_instance = pulsegrid_sdk.IncidentsApi(api_client)
    incident_id = 56 # int | 
    comment_id = 56 # int | 

    try:
        # Delete Incident Comment
        api_instance.delete_incident_comment_api_v1_incidents_incident_id_comments_comment_id_delete(incident_id, comment_id)
    except Exception as e:
        print("Exception when calling IncidentsApi->delete_incident_comment_api_v1_incidents_incident_id_comments_comment_id_delete: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **incident_id** | **int**|  | 
 **comment_id** | **int**|  | 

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

# **get_incident_api_v1_incidents_incident_id_get**
> IncidentRead get_incident_api_v1_incidents_incident_id_get(incident_id)

Get Incident

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.incident_read import IncidentRead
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
    api_instance = pulsegrid_sdk.IncidentsApi(api_client)
    incident_id = 56 # int | 

    try:
        # Get Incident
        api_response = api_instance.get_incident_api_v1_incidents_incident_id_get(incident_id)
        print("The response of IncidentsApi->get_incident_api_v1_incidents_incident_id_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling IncidentsApi->get_incident_api_v1_incidents_incident_id_get: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **incident_id** | **int**|  | 

### Return type

[**IncidentRead**](IncidentRead.md)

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

# **get_incident_metrics_api_v1_incidents_metrics_get**
> IncidentMetricsResponse get_incident_metrics_api_v1_incidents_metrics_get()

Get Incident Metrics

Org-wide incident metrics: MTTA / MTTR in minutes plus the SLA
compliance breakdown by severity (V7.3).

MTTA averages ``acknowledged_at - started_at`` over acknowledged
incidents; MTTR averages ``resolved_at - started_at`` over resolved
ones. Per severity, an incident is ack-compliant when acknowledged
within the org's target (policy row, else the 15-minute default) and
resolve-compliant when resolved within the resolve target (else the
120-minute default); unacked / unresolved incidents count toward
neither side and a rate stays None without samples.

Issue #195: every aggregate is computed in SQL — one org-wide row
(counts + ``AVG`` over per-dialect timestamp deltas) and one grouped
row per severity with the policy targets folded into the ``CASE``
predicates via ``COALESCE`` — so no query materialises the incident
history. A NULL delta (missing timestamp) is skipped by ``AVG`` and
matches no ``CASE`` branch, mirroring the pre-fix ``is not None``
guards.

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.incident_metrics_response import IncidentMetricsResponse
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
    api_instance = pulsegrid_sdk.IncidentsApi(api_client)

    try:
        # Get Incident Metrics
        api_response = api_instance.get_incident_metrics_api_v1_incidents_metrics_get()
        print("The response of IncidentsApi->get_incident_metrics_api_v1_incidents_metrics_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling IncidentsApi->get_incident_metrics_api_v1_incidents_metrics_get: %s\n" % e)
```



### Parameters

This endpoint does not need any parameter.

### Return type

[**IncidentMetricsResponse**](IncidentMetricsResponse.md)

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

# **get_postmortem_api_v1_incidents_incident_id_postmortem_get**
> PostmortemRead get_postmortem_api_v1_incidents_incident_id_postmortem_get(incident_id)

Get Postmortem

Fetch the incident's postmortem (404 when none exists yet).

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.postmortem_read import PostmortemRead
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
    api_instance = pulsegrid_sdk.IncidentsApi(api_client)
    incident_id = 56 # int | 

    try:
        # Get Postmortem
        api_response = api_instance.get_postmortem_api_v1_incidents_incident_id_postmortem_get(incident_id)
        print("The response of IncidentsApi->get_postmortem_api_v1_incidents_incident_id_postmortem_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling IncidentsApi->get_postmortem_api_v1_incidents_incident_id_postmortem_get: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **incident_id** | **int**|  | 

### Return type

[**PostmortemRead**](PostmortemRead.md)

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

# **list_incident_comments_api_v1_incidents_incident_id_comments_get**
> IncidentCommentListResponse list_incident_comments_api_v1_incidents_incident_id_comments_get(incident_id, limit=limit, offset=offset)

List Incident Comments

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.incident_comment_list_response import IncidentCommentListResponse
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
    api_instance = pulsegrid_sdk.IncidentsApi(api_client)
    incident_id = 56 # int | 
    limit = 50 # int |  (optional) (default to 50)
    offset = 0 # int |  (optional) (default to 0)

    try:
        # List Incident Comments
        api_response = api_instance.list_incident_comments_api_v1_incidents_incident_id_comments_get(incident_id, limit=limit, offset=offset)
        print("The response of IncidentsApi->list_incident_comments_api_v1_incidents_incident_id_comments_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling IncidentsApi->list_incident_comments_api_v1_incidents_incident_id_comments_get: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **incident_id** | **int**|  | 
 **limit** | **int**|  | [optional] [default to 50]
 **offset** | **int**|  | [optional] [default to 0]

### Return type

[**IncidentCommentListResponse**](IncidentCommentListResponse.md)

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

# **list_incident_roles_api_v1_incidents_incident_id_roles_get**
> List[IncidentRoleRead] list_incident_roles_api_v1_incidents_incident_id_roles_get(incident_id)

List Incident Roles

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.incident_role_read import IncidentRoleRead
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
    api_instance = pulsegrid_sdk.IncidentsApi(api_client)
    incident_id = 56 # int | 

    try:
        # List Incident Roles
        api_response = api_instance.list_incident_roles_api_v1_incidents_incident_id_roles_get(incident_id)
        print("The response of IncidentsApi->list_incident_roles_api_v1_incidents_incident_id_roles_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling IncidentsApi->list_incident_roles_api_v1_incidents_incident_id_roles_get: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **incident_id** | **int**|  | 

### Return type

[**List[IncidentRoleRead]**](IncidentRoleRead.md)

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

# **list_incident_updates_api_v1_incidents_incident_id_updates_get**
> List[IncidentUpdateRead] list_incident_updates_api_v1_incidents_incident_id_updates_get(incident_id)

List Incident Updates

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.incident_update_read import IncidentUpdateRead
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
    api_instance = pulsegrid_sdk.IncidentsApi(api_client)
    incident_id = 56 # int | 

    try:
        # List Incident Updates
        api_response = api_instance.list_incident_updates_api_v1_incidents_incident_id_updates_get(incident_id)
        print("The response of IncidentsApi->list_incident_updates_api_v1_incidents_incident_id_updates_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling IncidentsApi->list_incident_updates_api_v1_incidents_incident_id_updates_get: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **incident_id** | **int**|  | 

### Return type

[**List[IncidentUpdateRead]**](IncidentUpdateRead.md)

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

# **list_incidents_api_v1_incidents_get**
> List[IncidentRead] list_incidents_api_v1_incidents_get(status=status, monitor_id=monitor_id, limit=limit)

List Incidents

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.incident_read import IncidentRead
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
    api_instance = pulsegrid_sdk.IncidentsApi(api_client)
    status = 'status_example' # str |  (optional)
    monitor_id = 56 # int |  (optional)
    limit = 50 # int |  (optional) (default to 50)

    try:
        # List Incidents
        api_response = api_instance.list_incidents_api_v1_incidents_get(status=status, monitor_id=monitor_id, limit=limit)
        print("The response of IncidentsApi->list_incidents_api_v1_incidents_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling IncidentsApi->list_incidents_api_v1_incidents_get: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **status** | **str**|  | [optional] 
 **monitor_id** | **int**|  | [optional] 
 **limit** | **int**|  | [optional] [default to 50]

### Return type

[**List[IncidentRead]**](IncidentRead.md)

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

# **list_similar_incidents_api_v1_incidents_incident_id_similar_get**
> List[SimilarIncidentRead] list_similar_incidents_api_v1_incidents_incident_id_similar_get(incident_id)

List Similar Incidents

Top-5 incidents that look like the given one (V11.2).

Ranking: incidents sharing the exact fingerprint (same monitor /
heartbeat target *and* the same normalized title tokens) come
first, most similar first with recency breaking ties; the rest are
ranked by title-token Jaccard similarity, then recency.
Zero-similarity incidents are dropped.

Issue #197 bounded both candidate sources before scoring, so the
request's cost no longer grows with the org's total incident
history. Issue #338 corrects how the group-0 half of that bound was
justified: exact fingerprint matches are fetched directly by the
indexed ``fingerprint`` column, newest first, bounded by
``SIMILAR_FP_GROUP_CAP`` — a cost bound, not a selection rule. The
ranking and the ``[:SIMILAR_LIMIT]`` slice both happen after the
fetch, so the response holds the five most similar matches rather
than the five newest for any group up to that bound. Bounding group
0 at ``SIMILAR_LIMIT`` instead made a larger group return its
newest members: the old "the most slots group 0 can occupy in the
top-5" justification is true of the slot count and silent about
which incidents fill them, and its fallback — "for unpatched titles
a same-fingerprint pair always scores 1.0, so recency is the
documented tie-break anyway" — only holds while titles are
unpatched. The fingerprint is stamped at creation and never
recomputed, and ``patch_incident`` sets ``title`` without
recomputing it, so a PATCHed row stays in its group at a lower
similarity than its group-mates; that is exactly the case the
ranking exists to order. The residual trade-off is a group larger
than ``SIMILAR_FP_GROUP_CAP``, still truncated newest-first. The
Jaccard pool is the ``SIMILAR_CANDIDATE_CAP`` most recent other
incidents, fingerprint matches excluded in SQL. Each candidate's
similarity is computed once and reused for the returned rows (the
old code recomputed it for the five rows it returned).

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.similar_incident_read import SimilarIncidentRead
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
    api_instance = pulsegrid_sdk.IncidentsApi(api_client)
    incident_id = 56 # int | 

    try:
        # List Similar Incidents
        api_response = api_instance.list_similar_incidents_api_v1_incidents_incident_id_similar_get(incident_id)
        print("The response of IncidentsApi->list_similar_incidents_api_v1_incidents_incident_id_similar_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling IncidentsApi->list_similar_incidents_api_v1_incidents_incident_id_similar_get: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **incident_id** | **int**|  | 

### Return type

[**List[SimilarIncidentRead]**](SimilarIncidentRead.md)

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

# **patch_incident_api_v1_incidents_incident_id_patch**
> IncidentRead patch_incident_api_v1_incidents_incident_id_patch(incident_id, incident_patch_request)

Patch Incident

Patch an incident's title, severity and/or status.

Issue #141: a ``resolved`` -> non-``resolved`` transition is a *reopen* —
a fresh open lifecycle for the same incident — and it used to be silent in
every way that matters. It dispatched nothing (no alert channels, no
routing rules, no status subscribers, no outbound webhook, no remediation,
no live event), and it kept the first lifecycle's ``acknowledged_at`` /
``acknowledged_by``, which left the incident escalation-dead (the worker's
``escalate_incidents`` sweep filters on ``acknowledged_at IS NULL``) and
made ``POST /{id}/acknowledge`` answer 409 forever. No worker cycle
compensates: ``apply_check_results`` only opens an incident when none is
open, and the reopened row is no longer ``resolved``, so it is skipped —
the manual reopen was the one open transition that notified nobody.

The reopen now clears the acknowledgement and dispatches
``incident.opened`` through the same helper manual creation uses, exactly
once per resolved -> open transition. It never fires for a title/severity
edit, for a PATCH that leaves an already-open incident open, or for a
re-resolve of an already-resolved incident, so no steady state can turn it
into per-cycle or per-PATCH spam.

Issue #181: the ``"Incident status changed to ..."`` timeline note now
fires only when the status value actually changed. It used to be appended
on every PATCH — including empty, title-only and severity-only payloads,
and a status PATCH resending the current value — permanently dirtying the
public timeline (``is_public`` defaults True) with notes claiming
transitions that never happened. Real transitions keep exactly their note;
the reopen path above is unaffected (a reopen is always a real
transition).

Known interaction with #140/#280 (deliberately NOT changed here): when the
reopened incident is the worker's own down incident and the monitor is
healthy, the next up cycle's auto-resolve branch is marker-eligible and
closes it again — the notification above still went out once, but the reopen
does not hold. #280 replaced the title comparison that used to decide this
with the ``Incident.kind == "monitor_down"`` marker, which a manual reopen
neither clears nor re-stamps, so "worker-opened" and "operator-reopened" are
still indistinguishable on a reopened row. An operator-declared incident
(manual create, template declare, inbound ingest) carries no marker, so
#140's guard leaves it open — including one titled exactly
``"<monitor> is down"``, which the old title comparison DID close. Closing
the reopen gap needs a transition hook or a new column; #140 logged the same
missing discriminator and left it alone for that reason.

Issue #199: the resolve transition is now claimed atomically — a single
conditional UPDATE that only matches while the row is not resolved — so
two concurrent resolve PATCHes produce exactly one ``incident.resolved``
dispatch (one set of deliveries), one status-changed note and one stable
``resolved_at``. The rowcount-0 loser keeps this endpoint's existing
sequential contract instead of #172's 409: re-PATCHing an already-resolved
incident stays an idempotent 200 with no dispatch. See the claim block
below for the mechanics.

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.incident_patch_request import IncidentPatchRequest
from pulsegrid_sdk.models.incident_read import IncidentRead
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
    api_instance = pulsegrid_sdk.IncidentsApi(api_client)
    incident_id = 56 # int | 
    incident_patch_request = pulsegrid_sdk.IncidentPatchRequest() # IncidentPatchRequest | 

    try:
        # Patch Incident
        api_response = api_instance.patch_incident_api_v1_incidents_incident_id_patch(incident_id, incident_patch_request)
        print("The response of IncidentsApi->patch_incident_api_v1_incidents_incident_id_patch:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling IncidentsApi->patch_incident_api_v1_incidents_incident_id_patch: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **incident_id** | **int**|  | 
 **incident_patch_request** | [**IncidentPatchRequest**](IncidentPatchRequest.md)|  | 

### Return type

[**IncidentRead**](IncidentRead.md)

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

# **patch_incident_comment_api_v1_incidents_incident_id_comments_comment_id_patch**
> IncidentCommentRead patch_incident_comment_api_v1_incidents_incident_id_comments_comment_id_patch(incident_id, comment_id, incident_comment_patch_request)

Patch Incident Comment

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.incident_comment_patch_request import IncidentCommentPatchRequest
from pulsegrid_sdk.models.incident_comment_read import IncidentCommentRead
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
    api_instance = pulsegrid_sdk.IncidentsApi(api_client)
    incident_id = 56 # int | 
    comment_id = 56 # int | 
    incident_comment_patch_request = pulsegrid_sdk.IncidentCommentPatchRequest() # IncidentCommentPatchRequest | 

    try:
        # Patch Incident Comment
        api_response = api_instance.patch_incident_comment_api_v1_incidents_incident_id_comments_comment_id_patch(incident_id, comment_id, incident_comment_patch_request)
        print("The response of IncidentsApi->patch_incident_comment_api_v1_incidents_incident_id_comments_comment_id_patch:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling IncidentsApi->patch_incident_comment_api_v1_incidents_incident_id_comments_comment_id_patch: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **incident_id** | **int**|  | 
 **comment_id** | **int**|  | 
 **incident_comment_patch_request** | [**IncidentCommentPatchRequest**](IncidentCommentPatchRequest.md)|  | 

### Return type

[**IncidentCommentRead**](IncidentCommentRead.md)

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

# **put_postmortem_api_v1_incidents_incident_id_postmortem_put**
> PostmortemRead put_postmortem_api_v1_incidents_incident_id_postmortem_put(incident_id, postmortem_upsert_request)

Put Postmortem

Create or replace the incident's postmortem (upsert, V4.4).

Flipping ``is_public`` to True stamps ``published_at`` the first time;
later edits keep the original publish timestamp. The audit row is staged
on the same session so it commits (or rolls back) with the postmortem.

Concurrent first-time PUTs are race-safe (#155): the INSERT runs inside
a SAVEPOINT, so the loser of a check-then-insert race collides on the
unique ``postmortems.incident_id``, rolls back only its own insert,
re-reads the winner's row and applies this request's fields to it —
last-writer-wins — instead of surfacing an unhandled IntegrityError 500
and losing the second writer's payload.

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.postmortem_read import PostmortemRead
from pulsegrid_sdk.models.postmortem_upsert_request import PostmortemUpsertRequest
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
    api_instance = pulsegrid_sdk.IncidentsApi(api_client)
    incident_id = 56 # int | 
    postmortem_upsert_request = pulsegrid_sdk.PostmortemUpsertRequest() # PostmortemUpsertRequest | 

    try:
        # Put Postmortem
        api_response = api_instance.put_postmortem_api_v1_incidents_incident_id_postmortem_put(incident_id, postmortem_upsert_request)
        print("The response of IncidentsApi->put_postmortem_api_v1_incidents_incident_id_postmortem_put:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling IncidentsApi->put_postmortem_api_v1_incidents_incident_id_postmortem_put: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **incident_id** | **int**|  | 
 **postmortem_upsert_request** | [**PostmortemUpsertRequest**](PostmortemUpsertRequest.md)|  | 

### Return type

[**PostmortemRead**](PostmortemRead.md)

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

# **remove_incident_role_api_v1_incidents_incident_id_roles_role_id_delete**
> remove_incident_role_api_v1_incidents_incident_id_roles_role_id_delete(incident_id, role_id)

Remove Incident Role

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
    api_instance = pulsegrid_sdk.IncidentsApi(api_client)
    incident_id = 56 # int | 
    role_id = 56 # int | 

    try:
        # Remove Incident Role
        api_instance.remove_incident_role_api_v1_incidents_incident_id_roles_role_id_delete(incident_id, role_id)
    except Exception as e:
        print("Exception when calling IncidentsApi->remove_incident_role_api_v1_incidents_incident_id_roles_role_id_delete: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **incident_id** | **int**|  | 
 **role_id** | **int**|  | 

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

