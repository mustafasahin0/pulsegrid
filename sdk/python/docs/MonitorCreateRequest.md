# MonitorCreateRequest


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**browser_steps** | [**List[ConfigMonitorExportBrowserStepsInner]**](ConfigMonitorExportBrowserStepsInner.md) |  | [optional] 
**degraded_threshold_ms** | **int** |  | [optional] 
**dns_expected_value** | **str** |  | [optional] 
**dns_record_type** | **str** |  | [optional] [default to 'A']
**escalation_policy_id** | **int** |  | [optional] 
**expected_status** | **int** |  | [optional] [default to 200]
**failure_threshold** | **int** |  | [optional] [default to 1]
**group_id** | **int** |  | [optional] 
**grpc_method** | **str** |  | [optional] 
**grpc_use_tls** | **bool** |  | [optional] 
**interval_seconds** | **int** |  | [optional] [default to 60]
**is_active** | **bool** |  | [optional] [default to True]
**json_path_assertion** | **str** |  | [optional] 
**keyword** | **str** |  | [optional] 
**method** | **str** |  | [optional] [default to 'GET']
**monitor_type** | **str** |  | [optional] [default to 'http']
**name** | **str** |  | 
**probe_agent_id** | **int** |  | [optional] 
**regions** | **List[str]** |  | [optional] 
**request_body** | **str** |  | [optional] 
**request_headers_json** | **str** |  | [optional] 
**ssl_expiry_warn_days** | **int** |  | [optional] 
**tags** | **List[str]** |  | [optional] 
**timeout_ms** | **int** |  | [optional] [default to 10000]
**udp_expected_response** | **str** |  | [optional] 
**udp_payload** | **str** |  | [optional] 
**url** | **str** |  | 

## Example

```python
from pulsegrid_sdk.models.monitor_create_request import MonitorCreateRequest

# TODO update the JSON string below
json = "{}"
# create an instance of MonitorCreateRequest from a JSON string
monitor_create_request_instance = MonitorCreateRequest.from_json(json)
# print the JSON string representation of the object
print(MonitorCreateRequest.to_json())

# convert the object into a dict
monitor_create_request_dict = monitor_create_request_instance.to_dict()
# create an instance of MonitorCreateRequest from a dict
monitor_create_request_from_dict = MonitorCreateRequest.from_dict(monitor_create_request_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


