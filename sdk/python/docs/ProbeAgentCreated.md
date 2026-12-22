# ProbeAgentCreated

Creation response — carries the raw token exactly once.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**assigned_monitors** | **int** |  | [optional] [default to 0]
**auth_mode** | **str** |  | [optional] [default to 'legacy']
**created_at** | **datetime** |  | 
**created_by_user_id** | **int** |  | 
**enrollment_expires_at** | **datetime** |  | [optional] 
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

## Example

```python
from pulsegrid_sdk.models.probe_agent_created import ProbeAgentCreated

# TODO update the JSON string below
json = "{}"
# create an instance of ProbeAgentCreated from a JSON string
probe_agent_created_instance = ProbeAgentCreated.from_json(json)
# print the JSON string representation of the object
print(ProbeAgentCreated.to_json())

# convert the object into a dict
probe_agent_created_dict = probe_agent_created_instance.to_dict()
# create an instance of ProbeAgentCreated from a dict
probe_agent_created_from_dict = ProbeAgentCreated.from_dict(probe_agent_created_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


