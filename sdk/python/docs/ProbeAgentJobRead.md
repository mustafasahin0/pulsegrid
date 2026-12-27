# ProbeAgentJobRead


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**degraded_threshold_ms** | **int** |  | [optional] 
**expected_status** | **int** |  | 
**interval_seconds** | **int** |  | 
**json_path_assertion** | **str** |  | [optional] 
**keyword** | **str** |  | [optional] 
**method** | **str** |  | 
**monitor_id** | **int** |  | 
**monitor_type** | **str** |  | 
**name** | **str** |  | 
**request_body** | **str** |  | [optional] 
**request_headers_json** | **str** |  | [optional] 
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


