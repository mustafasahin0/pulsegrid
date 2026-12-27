# ProbeAgentCreated


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**assigned_monitors** | **int** |  | 
**auth_mode** | **str** |  | 
**created_at** | **datetime** |  | 
**created_by_user_id** | **int** |  | [optional] 
**enrollment_expires_at** | **datetime** |  | [optional] 
**id** | **int** |  | 
**is_active** | **bool** |  | 
**is_online** | **bool** |  | 
**key_id** | **str** |  | [optional] 
**last_seen_at** | **datetime** |  | [optional] 
**name** | **str** |  | 
**org_id** | **int** |  | 
**signing_secret_prefix** | **str** |  | [optional] 
**token_prefix** | **str** |  | 
**token** | **str** | Raw &#x60;pg_agent_...&#x60; token — shown exactly once, on creation. | 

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


