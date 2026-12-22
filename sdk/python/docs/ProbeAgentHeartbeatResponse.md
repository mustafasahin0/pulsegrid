# ProbeAgentHeartbeatResponse


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**agent_id** | **int** |  | 
**ok** | **bool** |  | 

## Example

```python
from pulsegrid_sdk.models.probe_agent_heartbeat_response import ProbeAgentHeartbeatResponse

# TODO update the JSON string below
json = "{}"
# create an instance of ProbeAgentHeartbeatResponse from a JSON string
probe_agent_heartbeat_response_instance = ProbeAgentHeartbeatResponse.from_json(json)
# print the JSON string representation of the object
print(ProbeAgentHeartbeatResponse.to_json())

# convert the object into a dict
probe_agent_heartbeat_response_dict = probe_agent_heartbeat_response_instance.to_dict()
# create an instance of ProbeAgentHeartbeatResponse from a dict
probe_agent_heartbeat_response_from_dict = ProbeAgentHeartbeatResponse.from_dict(probe_agent_heartbeat_response_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


