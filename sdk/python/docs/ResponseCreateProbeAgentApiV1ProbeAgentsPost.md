# ResponseCreateProbeAgentApiV1ProbeAgentsPost


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**assigned_monitors** | **int** |  | [optional] [default to 0]
**auth_mode** | **str** |  | [optional] [default to 'legacy']
**created_at** | **datetime** |  | 
**created_by_user_id** | **int** |  | 
**enrollment_expires_at** | **datetime** |  | 
**id** | **int** |  | 
**is_active** | **bool** |  | 
**is_online** | **bool** |  | 
**key_id** | **str** |  | [optional] 
**last_seen_at** | **datetime** |  | 
**name** | **str** |  | 
**org_id** | **int** |  | 
**signing_secret_prefix** | **str** |  | [optional] 
**token** | **str** |  | 
**token_prefix** | **str** |  | 
**enrollment_token** | **str** |  | 

## Example

```python
from pulsegrid_sdk.models.response_create_probe_agent_api_v1_probe_agents_post import ResponseCreateProbeAgentApiV1ProbeAgentsPost

# TODO update the JSON string below
json = "{}"
# create an instance of ResponseCreateProbeAgentApiV1ProbeAgentsPost from a JSON string
response_create_probe_agent_api_v1_probe_agents_post_instance = ResponseCreateProbeAgentApiV1ProbeAgentsPost.from_json(json)
# print the JSON string representation of the object
print(ResponseCreateProbeAgentApiV1ProbeAgentsPost.to_json())

# convert the object into a dict
response_create_probe_agent_api_v1_probe_agents_post_dict = response_create_probe_agent_api_v1_probe_agents_post_instance.to_dict()
# create an instance of ResponseCreateProbeAgentApiV1ProbeAgentsPost from a dict
response_create_probe_agent_api_v1_probe_agents_post_from_dict = ResponseCreateProbeAgentApiV1ProbeAgentsPost.from_dict(response_create_probe_agent_api_v1_probe_agents_post_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


