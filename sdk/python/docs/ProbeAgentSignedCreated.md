# ProbeAgentSignedCreated

Signed-mode creation response — carries the one-time enrollment token exactly once. The agent exchanges it at POST /probe-agents/enroll for a show-once HMAC signing secret; the enrollment token itself cannot sign anything.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**assigned_monitors** | **int** |  | [optional] [default to 0]
**auth_mode** | **str** |  | [optional] [default to 'legacy']
**created_at** | **datetime** |  | 
**created_by_user_id** | **int** |  | 
**enrollment_expires_at** | **datetime** |  | 
**enrollment_token** | **str** |  | 
**id** | **int** |  | 
**is_active** | **bool** |  | 
**is_online** | **bool** |  | 
**key_id** | **str** |  | [optional] 
**last_seen_at** | **datetime** |  | 
**name** | **str** |  | 
**org_id** | **int** |  | 
**signing_secret_prefix** | **str** |  | [optional] 
**token_prefix** | **str** |  | 

## Example

```python
from pulsegrid_sdk.models.probe_agent_signed_created import ProbeAgentSignedCreated

# TODO update the JSON string below
json = "{}"
# create an instance of ProbeAgentSignedCreated from a JSON string
probe_agent_signed_created_instance = ProbeAgentSignedCreated.from_json(json)
# print the JSON string representation of the object
print(ProbeAgentSignedCreated.to_json())

# convert the object into a dict
probe_agent_signed_created_dict = probe_agent_signed_created_instance.to_dict()
# create an instance of ProbeAgentSignedCreated from a dict
probe_agent_signed_created_from_dict = ProbeAgentSignedCreated.from_dict(probe_agent_signed_created_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


