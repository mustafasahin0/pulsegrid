# ConfigMonitorExportBrowserStepsInner


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**action** | **str** |  | 
**name** | **str** |  | 
**timeout_ms** | **int** |  | [optional] [default to 10000]
**url** | **str** |  | 
**selector** | **str** |  | 
**value** | **str** |  | 
**text** | **str** |  | 
**ms** | **int** |  | [optional] 

## Example

```python
from pulsegrid_sdk.models.config_monitor_export_browser_steps_inner import ConfigMonitorExportBrowserStepsInner

# TODO update the JSON string below
json = "{}"
# create an instance of ConfigMonitorExportBrowserStepsInner from a JSON string
config_monitor_export_browser_steps_inner_instance = ConfigMonitorExportBrowserStepsInner.from_json(json)
# print the JSON string representation of the object
print(ConfigMonitorExportBrowserStepsInner.to_json())

# convert the object into a dict
config_monitor_export_browser_steps_inner_dict = config_monitor_export_browser_steps_inner_instance.to_dict()
# create an instance of ConfigMonitorExportBrowserStepsInner from a dict
config_monitor_export_browser_steps_inner_from_dict = ConfigMonitorExportBrowserStepsInner.from_dict(config_monitor_export_browser_steps_inner_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


