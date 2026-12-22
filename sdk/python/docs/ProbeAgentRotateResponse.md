# ProbeAgentRotateResponse

Key-rotation response — the new signing secret exactly once.  The previous key verifies until ``previous_key_expires_at``.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**agent_id** | **int** |  | 
**key_id** | **str** |  | 
**previous_key_expires_at** | **datetime** |  | 
**signing_secret** | **str** |  | 
**signing_secret_prefix** | **str** |  | 

## Example

```python
from pulsegrid_sdk.models.probe_agent_rotate_response import ProbeAgentRotateResponse

# TODO update the JSON string below
json = "{}"
# create an instance of ProbeAgentRotateResponse from a JSON string
probe_agent_rotate_response_instance = ProbeAgentRotateResponse.from_json(json)
# print the JSON string representation of the object
print(ProbeAgentRotateResponse.to_json())

# convert the object into a dict
probe_agent_rotate_response_dict = probe_agent_rotate_response_instance.to_dict()
# create an instance of ProbeAgentRotateResponse from a dict
probe_agent_rotate_response_from_dict = ProbeAgentRotateResponse.from_dict(probe_agent_rotate_response_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


