# ProbeAgentJobRead

One due monitor handed to a probe agent (V16.2 polling).  Carries everything the agent needs to execute the check itself. Agents are trusted org runners, so custom request headers travel with the job (their values must still never be logged). Agent- assigned monitors ignore ``regions_json``: the agent executes each job exactly once.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**degraded_threshold_ms** | **int** |  | 
**expected_status** | **int** |  | 
**interval_seconds** | **int** |  | 
**json_path_assertion** | **str** |  | 
**keyword** | **str** |  | 
**method** | **str** |  | 
**monitor_id** | **int** |  | 
**monitor_type** | **str** |  | 
**name** | **str** |  | 
**request_body** | **str** |  | 
**request_headers_json** | **str** |  | 
**timeout_ms** | **int** |  | 
**url** | **str** |  | 

## Example

```python
from pulsegrid_sdk.models.probe_agent_job_read import ProbeAgentJobRead

# TODO update the JSON string below
json = "{}"
# create an instance of ProbeAgentJobRead from a JSON string
probe_agent_job_read_instance = ProbeAgentJobRead.from_json(json)
# print the JSON string representation of the object
print(ProbeAgentJobRead.to_json())

# convert the object into a dict
probe_agent_job_read_dict = probe_agent_job_read_instance.to_dict()
# create an instance of ProbeAgentJobRead from a dict
probe_agent_job_read_from_dict = ProbeAgentJobRead.from_dict(probe_agent_job_read_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


