# ProbeAgentResultCreated

Ingestion response — the persisted result's identity.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**checked_at** | **datetime** |  | 
**id** | **int** |  | 
**status** | **str** |  | 

## Example

```python
from pulsegrid_sdk.models.probe_agent_result_created import ProbeAgentResultCreated

# TODO update the JSON string below
json = "{}"
# create an instance of ProbeAgentResultCreated from a JSON string
probe_agent_result_created_instance = ProbeAgentResultCreated.from_json(json)
# print the JSON string representation of the object
print(ProbeAgentResultCreated.to_json())

# convert the object into a dict
probe_agent_result_created_dict = probe_agent_result_created_instance.to_dict()
# create an instance of ProbeAgentResultCreated from a dict
probe_agent_result_created_from_dict = ProbeAgentResultCreated.from_dict(probe_agent_result_created_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


