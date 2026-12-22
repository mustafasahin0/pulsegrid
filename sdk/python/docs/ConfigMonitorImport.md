# ConfigMonitorImport

One monitor in an import payload — same bounds as MonitorCreateRequest.  Defaults match the regular monitor API so a hand-written payload and an exported one behave identically on import (and diff cleanly against monitors created either way).

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**browser_steps** | [**List[ConfigMonitorExportBrowserStepsInner]**](ConfigMonitorExportBrowserStepsInner.md) |  | [optional] 
**degraded_threshold_ms** | **int** |  | [optional] 
**dns_expected_value** | **str** |  | [optional] 
**dns_record_type** | **str** |  | [optional] [default to 'A']
**expected_status** | **int** |  | [optional] [default to 200]
**failure_threshold** | **int** |  | [optional] [default to 1]
**grpc_method** | **str** |  | [optional] 
**grpc_use_tls** | **bool** |  | [optional] 
**interval_seconds** | **int** |  | [optional] [default to 60]
**is_active** | **bool** |  | [optional] [default to True]
**json_path_assertion** | **str** |  | [optional] 
**keyword** | **str** |  | [optional] 
**method** | **str** |  | [optional] [default to 'GET']
**monitor_type** | **str** |  | [optional] [default to 'http']
**name** | **str** |  | 
**regions** | **List[str]** |  | [optional] 
**request_body** | **str** |  | [optional] 
**request_headers** | **Dict[str, str]** |  | [optional] 
**ssl_expiry_warn_days** | **int** |  | [optional] 
**tags** | **List[str]** |  | [optional] 
**timeout_ms** | **int** |  | [optional] [default to 10000]
**udp_expected_response** | **str** |  | [optional] 
**udp_payload** | **str** |  | [optional] 
**url** | **str** |  | 

## Example

```python
from pulsegrid_sdk.models.config_monitor_import import ConfigMonitorImport

# TODO update the JSON string below
json = "{}"
# create an instance of ConfigMonitorImport from a JSON string
config_monitor_import_instance = ConfigMonitorImport.from_json(json)
# print the JSON string representation of the object
print(ConfigMonitorImport.to_json())

# convert the object into a dict
config_monitor_import_dict = config_monitor_import_instance.to_dict()
# create an instance of ConfigMonitorImport from a dict
config_monitor_import_from_dict = ConfigMonitorImport.from_dict(config_monitor_import_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


