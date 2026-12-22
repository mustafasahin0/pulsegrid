# ProbeAgentResultCreate

One executed check posted back by a probe agent (V16.3).  ``checked_at`` must be timezone-aware; the endpoint additionally bounds it to [now-24h, now+5min] (422 outside) and enforces a monotonicity guard (#183): a result older than the monitor's last applied one is rejected (409), and an exact retry of the last applied result is an idempotent no-op (200) — only a strictly newer result creates a row.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**assertion_error** | **str** |  | [optional] 
**checked_at** | **datetime** |  | 
**error_message** | **str** |  | [optional] 
**latency_ms** | **int** |  | [optional] 
**monitor_id** | **int** |  | 
**status** | **str** |  | 
**status_code** | **int** |  | [optional] 

## Example

```python
from pulsegrid_sdk.models.probe_agent_result_create import ProbeAgentResultCreate

# TODO update the JSON string below
json = "{}"
# create an instance of ProbeAgentResultCreate from a JSON string
probe_agent_result_create_instance = ProbeAgentResultCreate.from_json(json)
# print the JSON string representation of the object
print(ProbeAgentResultCreate.to_json())

# convert the object into a dict
probe_agent_result_create_dict = probe_agent_result_create_instance.to_dict()
# create an instance of ProbeAgentResultCreate from a dict
probe_agent_result_create_from_dict = ProbeAgentResultCreate.from_dict(probe_agent_result_create_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


