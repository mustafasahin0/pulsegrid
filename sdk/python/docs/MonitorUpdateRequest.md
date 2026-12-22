# MonitorUpdateRequest


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**browser_steps** | [**List[ConfigMonitorExportBrowserStepsInner]**](ConfigMonitorExportBrowserStepsInner.md) |  | [optional] 
**degraded_threshold_ms** | **int** |  | [optional] 
**dns_expected_value** | **str** |  | [optional] 
**dns_record_type** | **str** |  | [optional] 
**escalation_policy_id** | **int** |  | [optional] 
**expected_status** | **int** |  | [optional] 
**failure_threshold** | **int** |  | [optional] 
**group_id** | **int** |  | [optional] 
**grpc_method** | **str** |  | [optional] 
**grpc_use_tls** | **bool** |  | [optional] 
**interval_seconds** | **int** |  | [optional] 
**is_active** | **bool** |  | [optional] 
**json_path_assertion** | **str** |  | [optional] 
**keyword** | **str** |  | [optional] 
**method** | **str** |  | [optional] 
**monitor_type** | **str** |  | [optional] 
**name** | **str** |  | [optional] 
**probe_agent_id** | **int** |  | [optional] 
**regions** | **List[str]** |  | [optional] 
**request_body** | **str** |  | [optional] 
**request_headers_json** | **str** |  | [optional] 
**ssl_expiry_warn_days** | **int** |  | [optional] 
**tags** | **List[str]** |  | [optional] 
**timeout_ms** | **int** |  | [optional] 
**udp_expected_response** | **str** |  | [optional] 
**udp_payload** | **str** |  | [optional] 
**url** | **str** |  | [optional] 

## Example

```python
from pulsegrid_sdk.models.monitor_update_request import MonitorUpdateRequest

# TODO update the JSON string below
json = "{}"
# create an instance of MonitorUpdateRequest from a JSON string
monitor_update_request_instance = MonitorUpdateRequest.from_json(json)
# print the JSON string representation of the object
print(MonitorUpdateRequest.to_json())

# convert the object into a dict
monitor_update_request_dict = monitor_update_request_instance.to_dict()
# create an instance of MonitorUpdateRequest from a dict
monitor_update_request_from_dict = MonitorUpdateRequest.from_dict(monitor_update_request_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


