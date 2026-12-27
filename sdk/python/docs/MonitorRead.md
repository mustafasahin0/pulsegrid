# MonitorRead


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**browser_steps** | **object** |  | [optional] 
**created_at** | **datetime** |  | 
**degraded_threshold_ms** | **int** |  | [optional] 
**dns_expected_value** | **str** |  | [optional] 
**dns_record_type** | **str** |  | 
**escalation_policy_id** | **int** |  | [optional] 
**expected_status** | **int** |  | 
**failure_threshold** | **int** |  | 
**group_id** | **int** |  | [optional] 
**grpc_method** | **str** |  | [optional] 
**grpc_use_tls** | **bool** |  | [optional] 
**id** | **int** |  | 
**interval_seconds** | **int** |  | 
**is_active** | **bool** |  | 
**json_path_assertion** | **str** |  | [optional] 
**keyword** | **str** |  | [optional] 
**last_checked_at** | **datetime** |  | [optional] 
**last_latency_ms** | **int** |  | [optional] 
**last_status** | **str** |  | [optional] 
**method** | **str** |  | 
**monitor_type** | **str** |  | 
**name** | **str** |  | 
**org_id** | **int** |  | 
**probe_agent_id** | **int** |  | [optional] 
**probe_agent_name** | **str** |  | [optional] 
**regions** | **List[str]** |  | 
**request_body** | **str** |  | [optional] 
**request_headers_json** | **str** |  | [optional] 
**ssl_expiry_days** | **int** |  | [optional] 
**ssl_expiry_warn_days** | **int** |  | [optional] 
**tags** | **List[str]** |  | 
**timeout_ms** | **int** |  | 
**udp_expected_response** | **str** |  | [optional] 
**udp_payload** | **str** |  | [optional] 
**url** | **str** |  | 

## Example

```python
from pulsegrid_sdk.models.monitor_read import MonitorRead

# TODO update the JSON string below
json = "{}"
# create an instance of MonitorRead from a JSON string
monitor_read_instance = MonitorRead.from_json(json)
# print the JSON string representation of the object
print(MonitorRead.to_json())

# convert the object into a dict
monitor_read_dict = monitor_read_instance.to_dict()
# create an instance of MonitorRead from a dict
monitor_read_from_dict = MonitorRead.from_dict(monitor_read_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


