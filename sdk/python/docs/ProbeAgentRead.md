# ProbeAgentRead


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
**token_prefix** | **str** |  | 

## Example

```python
from pulsegrid_sdk.models.probe_agent_read import ProbeAgentRead

# TODO update the JSON string below
json = "{}"
# create an instance of ProbeAgentRead from a JSON string
probe_agent_read_instance = ProbeAgentRead.from_json(json)
# print the JSON string representation of the object
print(ProbeAgentRead.to_json())

# convert the object into a dict
probe_agent_read_dict = probe_agent_read_instance.to_dict()
# create an instance of ProbeAgentRead from a dict
probe_agent_read_from_dict = ProbeAgentRead.from_dict(probe_agent_read_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


