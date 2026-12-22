# ConfigMonitorExport

One monitor in portable form — configuration only.  Org-local references (``escalation_policy_id`` / ``group_id``) and runtime state (ids, last check results, timestamps) are deliberately excluded: they cannot travel across orgs or environments, so the export round-trips every field that defines *how* the monitor checks. ``request_headers`` is the parsed ``request_headers_json`` column (null when unset).

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**browser_steps** | [**List[ConfigMonitorExportBrowserStepsInner]**](ConfigMonitorExportBrowserStepsInner.md) |  | [optional] 
**degraded_threshold_ms** | **int** |  | 
**dns_expected_value** | **str** |  | 
**dns_record_type** | **str** |  | 
**expected_status** | **int** |  | 
**failure_threshold** | **int** |  | 
**grpc_method** | **str** |  | 
**grpc_use_tls** | **bool** |  | 
**interval_seconds** | **int** |  | 
**is_active** | **bool** |  | 
**json_path_assertion** | **str** |  | 
**keyword** | **str** |  | 
**method** | **str** |  | 
**monitor_type** | **str** |  | 
**name** | **str** |  | 
**regions** | **List[str]** |  | 
**request_body** | **str** |  | 
**request_headers** | **Dict[str, str]** |  | 
**ssl_expiry_warn_days** | **int** |  | 
**tags** | **List[str]** |  | 
**timeout_ms** | **int** |  | 
**udp_expected_response** | **str** |  | 
**udp_payload** | **str** |  | 
**url** | **str** |  | 

## Example

```python
from pulsegrid_sdk.models.config_monitor_export import ConfigMonitorExport

# TODO update the JSON string below
json = "{}"
# create an instance of ConfigMonitorExport from a JSON string
config_monitor_export_instance = ConfigMonitorExport.from_json(json)
# print the JSON string representation of the object
print(ConfigMonitorExport.to_json())

# convert the object into a dict
config_monitor_export_dict = config_monitor_export_instance.to_dict()
# create an instance of ConfigMonitorExport from a dict
config_monitor_export_from_dict = ConfigMonitorExport.from_dict(config_monitor_export_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


