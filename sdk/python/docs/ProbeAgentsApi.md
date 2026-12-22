# pulsegrid_sdk.ProbeAgentsApi

All URIs are relative to *http://localhost*

Method | HTTP request | Description
------------- | ------------- | -------------
[**create_probe_agent_api_v1_probe_agents_post**](ProbeAgentsApi.md#create_probe_agent_api_v1_probe_agents_post) | **POST** /api/v1/probe-agents | Create Probe Agent
[**delete_probe_agent_api_v1_probe_agents_agent_id_delete**](ProbeAgentsApi.md#delete_probe_agent_api_v1_probe_agents_agent_id_delete) | **DELETE** /api/v1/probe-agents/{agent_id} | Delete Probe Agent
[**enroll_probe_agent_api_v1_probe_agents_enroll_post**](ProbeAgentsApi.md#enroll_probe_agent_api_v1_probe_agents_enroll_post) | **POST** /api/v1/probe-agents/enroll | Enroll Probe Agent
[**list_probe_agent_jobs_api_v1_probe_agents_me_jobs_get**](ProbeAgentsApi.md#list_probe_agent_jobs_api_v1_probe_agents_me_jobs_get) | **GET** /api/v1/probe-agents/me/jobs | List Probe Agent Jobs
[**list_probe_agents_api_v1_probe_agents_get**](ProbeAgentsApi.md#list_probe_agents_api_v1_probe_agents_get) | **GET** /api/v1/probe-agents | List Probe Agents
[**post_probe_agent_result_api_v1_probe_agents_me_results_post**](ProbeAgentsApi.md#post_probe_agent_result_api_v1_probe_agents_me_results_post) | **POST** /api/v1/probe-agents/me/results | Post Probe Agent Result
[**probe_agent_heartbeat_api_v1_probe_agents_me_heartbeat_post**](ProbeAgentsApi.md#probe_agent_heartbeat_api_v1_probe_agents_me_heartbeat_post) | **POST** /api/v1/probe-agents/me/heartbeat | Probe Agent Heartbeat
[**rotate_probe_agent_signing_key_api_v1_probe_agents_agent_id_rotate_signing_key_post**](ProbeAgentsApi.md#rotate_probe_agent_signing_key_api_v1_probe_agents_agent_id_rotate_signing_key_post) | **POST** /api/v1/probe-agents/{agent_id}/rotate-signing-key | Rotate Probe Agent Signing Key
[**update_probe_agent_api_v1_probe_agents_agent_id_patch**](ProbeAgentsApi.md#update_probe_agent_api_v1_probe_agents_agent_id_patch) | **PATCH** /api/v1/probe-agents/{agent_id} | Update Probe Agent


# **create_probe_agent_api_v1_probe_agents_post**
> ResponseCreateProbeAgentApiV1ProbeAgentsPost create_probe_agent_api_v1_probe_agents_post(probe_agent_create_request)

Create Probe Agent

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.probe_agent_create_request import ProbeAgentCreateRequest
from pulsegrid_sdk.models.response_create_probe_agent_api_v1_probe_agents_post import ResponseCreateProbeAgentApiV1ProbeAgentsPost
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
    api_instance = pulsegrid_sdk.ProbeAgentsApi(api_client)
    probe_agent_create_request = pulsegrid_sdk.ProbeAgentCreateRequest() # ProbeAgentCreateRequest | 

    try:
        # Create Probe Agent
        api_response = api_instance.create_probe_agent_api_v1_probe_agents_post(probe_agent_create_request)
        print("The response of ProbeAgentsApi->create_probe_agent_api_v1_probe_agents_post:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling ProbeAgentsApi->create_probe_agent_api_v1_probe_agents_post: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **probe_agent_create_request** | [**ProbeAgentCreateRequest**](ProbeAgentCreateRequest.md)|  | 

### Return type

[**ResponseCreateProbeAgentApiV1ProbeAgentsPost**](ResponseCreateProbeAgentApiV1ProbeAgentsPost.md)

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

# **delete_probe_agent_api_v1_probe_agents_agent_id_delete**
> delete_probe_agent_api_v1_probe_agents_agent_id_delete(agent_id)

Delete Probe Agent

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
    api_instance = pulsegrid_sdk.ProbeAgentsApi(api_client)
    agent_id = 56 # int | 

    try:
        # Delete Probe Agent
        api_instance.delete_probe_agent_api_v1_probe_agents_agent_id_delete(agent_id)
    except Exception as e:
        print("Exception when calling ProbeAgentsApi->delete_probe_agent_api_v1_probe_agents_agent_id_delete: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **agent_id** | **int**|  | 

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

# **enroll_probe_agent_api_v1_probe_agents_enroll_post**
> ProbeAgentEnrolled enroll_probe_agent_api_v1_probe_agents_enroll_post(probe_agent_enroll_request)

Enroll Probe Agent

One-time enrollment exchange: enrollment token -> signing secret.

Unauthenticated by design — the enrollment token is the credential.
The token is consumed atomically (rowcount must be 1), so a replay
or a concurrent duplicate enroll can never mint a second secret.
Unknown hash -> 401; id mismatch -> 404; used or expired -> 410.
The signing secret is returned exactly once and never again.

### Example


```python
import pulsegrid_sdk
from pulsegrid_sdk.models.probe_agent_enroll_request import ProbeAgentEnrollRequest
from pulsegrid_sdk.models.probe_agent_enrolled import ProbeAgentEnrolled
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
    api_instance = pulsegrid_sdk.ProbeAgentsApi(api_client)
    probe_agent_enroll_request = pulsegrid_sdk.ProbeAgentEnrollRequest() # ProbeAgentEnrollRequest | 

    try:
        # Enroll Probe Agent
        api_response = api_instance.enroll_probe_agent_api_v1_probe_agents_enroll_post(probe_agent_enroll_request)
        print("The response of ProbeAgentsApi->enroll_probe_agent_api_v1_probe_agents_enroll_post:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling ProbeAgentsApi->enroll_probe_agent_api_v1_probe_agents_enroll_post: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **probe_agent_enroll_request** | [**ProbeAgentEnrollRequest**](ProbeAgentEnrollRequest.md)|  | 

### Return type

[**ProbeAgentEnrolled**](ProbeAgentEnrolled.md)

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

# **list_probe_agent_jobs_api_v1_probe_agents_me_jobs_get**
> List[ProbeAgentJobRead] list_probe_agent_jobs_api_v1_probe_agents_me_jobs_get(limit=limit)

List Probe Agent Jobs

Agent-auth job polling (V16.2): due monitors assigned to this agent.

Due = assigned to this agent in its org, not paused, and either
never checked or last checked at least ``interval_seconds`` ago
(the shared ``monitor_is_due`` predicate the cloud worker uses).
Ordered oldest first (never-checked first, then ascending
``last_checked_at``, id breaks ties) and bounded by ``limit``.
Polling is read-only for monitors: it never mutates
``last_checked_at`` — only a posted result (V16.3) advances it.

Agents are trusted org runners: job payloads carry the monitor's
custom request headers so agents can execute authenticated
checks (header values must still never be logged).

### Example

* Api Key Authentication (APIKeyHeader):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.probe_agent_job_read import ProbeAgentJobRead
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

# Enter a context with an instance of the API client
with pulsegrid_sdk.ApiClient(configuration) as api_client:
    # Create an instance of the API class
    api_instance = pulsegrid_sdk.ProbeAgentsApi(api_client)
    limit = 20 # int |  (optional) (default to 20)

    try:
        # List Probe Agent Jobs
        api_response = api_instance.list_probe_agent_jobs_api_v1_probe_agents_me_jobs_get(limit=limit)
        print("The response of ProbeAgentsApi->list_probe_agent_jobs_api_v1_probe_agents_me_jobs_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling ProbeAgentsApi->list_probe_agent_jobs_api_v1_probe_agents_me_jobs_get: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **limit** | **int**|  | [optional] [default to 20]

### Return type

[**List[ProbeAgentJobRead]**](ProbeAgentJobRead.md)

### Authorization

[APIKeyHeader](../README.md#APIKeyHeader)

### HTTP request headers

 - **Content-Type**: Not defined
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**200** | Successful Response |  -  |
**422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **list_probe_agents_api_v1_probe_agents_get**
> List[ProbeAgentRead] list_probe_agents_api_v1_probe_agents_get()

List Probe Agents

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.probe_agent_read import ProbeAgentRead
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
    api_instance = pulsegrid_sdk.ProbeAgentsApi(api_client)

    try:
        # List Probe Agents
        api_response = api_instance.list_probe_agents_api_v1_probe_agents_get()
        print("The response of ProbeAgentsApi->list_probe_agents_api_v1_probe_agents_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling ProbeAgentsApi->list_probe_agents_api_v1_probe_agents_get: %s\n" % e)
```



### Parameters

This endpoint does not need any parameter.

### Return type

[**List[ProbeAgentRead]**](ProbeAgentRead.md)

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

# **post_probe_agent_result_api_v1_probe_agents_me_results_post**
> ProbeAgentResultCreated post_probe_agent_result_api_v1_probe_agents_me_results_post(probe_agent_result_create)

Post Probe Agent Result

Agent-auth result ingestion (V16.3).

The monitor must exist in the agent's org (404) and be assigned
to *this* agent (403). The result is persisted as a
``CheckResult`` with ``region = agent:<agent_id>`` and fed
through the worker's single-result apply path, so incidents,
failure thresholds, maintenance/cascade suppression, alerts,
webhooks and remediation behave identically to cloud checks;
events are then dispatched exactly like the worker's
``_process_monitor`` does. At-least-once with a monotonicity
guard (#183): a ``checked_at`` older than the monitor's last
applied result is rejected (409) and an exact retry of the last
applied result returns 200 with the original row's identity
without re-applying; only a strictly newer result creates a row.

### Example

* Api Key Authentication (APIKeyHeader):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.probe_agent_result_create import ProbeAgentResultCreate
from pulsegrid_sdk.models.probe_agent_result_created import ProbeAgentResultCreated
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

# Enter a context with an instance of the API client
with pulsegrid_sdk.ApiClient(configuration) as api_client:
    # Create an instance of the API class
    api_instance = pulsegrid_sdk.ProbeAgentsApi(api_client)
    probe_agent_result_create = pulsegrid_sdk.ProbeAgentResultCreate() # ProbeAgentResultCreate | 

    try:
        # Post Probe Agent Result
        api_response = api_instance.post_probe_agent_result_api_v1_probe_agents_me_results_post(probe_agent_result_create)
        print("The response of ProbeAgentsApi->post_probe_agent_result_api_v1_probe_agents_me_results_post:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling ProbeAgentsApi->post_probe_agent_result_api_v1_probe_agents_me_results_post: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **probe_agent_result_create** | [**ProbeAgentResultCreate**](ProbeAgentResultCreate.md)|  | 

### Return type

[**ProbeAgentResultCreated**](ProbeAgentResultCreated.md)

### Authorization

[APIKeyHeader](../README.md#APIKeyHeader)

### HTTP request headers

 - **Content-Type**: application/json
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**201** | Successful Response |  -  |
**422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **probe_agent_heartbeat_api_v1_probe_agents_me_heartbeat_post**
> ProbeAgentHeartbeatResponse probe_agent_heartbeat_api_v1_probe_agents_me_heartbeat_post()

Probe Agent Heartbeat

Agent-auth heartbeat: stamp last_seen_at (also stamped by the
agent-auth dependency on every authenticated request).

### Example

* Api Key Authentication (APIKeyHeader):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.probe_agent_heartbeat_response import ProbeAgentHeartbeatResponse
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

# Enter a context with an instance of the API client
with pulsegrid_sdk.ApiClient(configuration) as api_client:
    # Create an instance of the API class
    api_instance = pulsegrid_sdk.ProbeAgentsApi(api_client)

    try:
        # Probe Agent Heartbeat
        api_response = api_instance.probe_agent_heartbeat_api_v1_probe_agents_me_heartbeat_post()
        print("The response of ProbeAgentsApi->probe_agent_heartbeat_api_v1_probe_agents_me_heartbeat_post:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling ProbeAgentsApi->probe_agent_heartbeat_api_v1_probe_agents_me_heartbeat_post: %s\n" % e)
```



### Parameters

This endpoint does not need any parameter.

### Return type

[**ProbeAgentHeartbeatResponse**](ProbeAgentHeartbeatResponse.md)

### Authorization

[APIKeyHeader](../README.md#APIKeyHeader)

### HTTP request headers

 - **Content-Type**: Not defined
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**200** | Successful Response |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **rotate_probe_agent_signing_key_api_v1_probe_agents_agent_id_rotate_signing_key_post**
> ProbeAgentRotateResponse rotate_probe_agent_signing_key_api_v1_probe_agents_agent_id_rotate_signing_key_post(agent_id)

Rotate Probe Agent Signing Key

Rotate a signed agent's HMAC signing secret (show-once).

The previous key keeps verifying until
``previous_key_expires_at`` (grace window), then returns 401.
Legacy agents and pending (un-enrolled) signed agents -> 422.
Audit metadata carries key ids only — never secret material.

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.probe_agent_rotate_response import ProbeAgentRotateResponse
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
    api_instance = pulsegrid_sdk.ProbeAgentsApi(api_client)
    agent_id = 56 # int | 

    try:
        # Rotate Probe Agent Signing Key
        api_response = api_instance.rotate_probe_agent_signing_key_api_v1_probe_agents_agent_id_rotate_signing_key_post(agent_id)
        print("The response of ProbeAgentsApi->rotate_probe_agent_signing_key_api_v1_probe_agents_agent_id_rotate_signing_key_post:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling ProbeAgentsApi->rotate_probe_agent_signing_key_api_v1_probe_agents_agent_id_rotate_signing_key_post: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **agent_id** | **int**|  | 

### Return type

[**ProbeAgentRotateResponse**](ProbeAgentRotateResponse.md)

### Authorization

[APIKeyHeader](../README.md#APIKeyHeader), [OAuth2PasswordBearer](../README.md#OAuth2PasswordBearer)

### HTTP request headers

 - **Content-Type**: Not defined
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**201** | Successful Response |  -  |
**422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **update_probe_agent_api_v1_probe_agents_agent_id_patch**
> ProbeAgentRead update_probe_agent_api_v1_probe_agents_agent_id_patch(agent_id, probe_agent_update_request)

Update Probe Agent

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.probe_agent_read import ProbeAgentRead
from pulsegrid_sdk.models.probe_agent_update_request import ProbeAgentUpdateRequest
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
    api_instance = pulsegrid_sdk.ProbeAgentsApi(api_client)
    agent_id = 56 # int | 
    probe_agent_update_request = pulsegrid_sdk.ProbeAgentUpdateRequest() # ProbeAgentUpdateRequest | 

    try:
        # Update Probe Agent
        api_response = api_instance.update_probe_agent_api_v1_probe_agents_agent_id_patch(agent_id, probe_agent_update_request)
        print("The response of ProbeAgentsApi->update_probe_agent_api_v1_probe_agents_agent_id_patch:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling ProbeAgentsApi->update_probe_agent_api_v1_probe_agents_agent_id_patch: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **agent_id** | **int**|  | 
 **probe_agent_update_request** | [**ProbeAgentUpdateRequest**](ProbeAgentUpdateRequest.md)|  | 

### Return type

[**ProbeAgentRead**](ProbeAgentRead.md)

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

