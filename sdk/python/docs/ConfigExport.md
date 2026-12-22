# ConfigExport

GET /config/export — the org's full monitor + SLO configuration.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**exported_at** | **datetime** |  | 
**monitors** | [**List[ConfigMonitorExport]**](ConfigMonitorExport.md) |  | 
**slos** | [**List[ConfigSloExport]**](ConfigSloExport.md) |  | 
**version** | **int** |  | 

## Example

```python
from pulsegrid_sdk.models.config_export import ConfigExport

# TODO update the JSON string below
json = "{}"
# create an instance of ConfigExport from a JSON string
config_export_instance = ConfigExport.from_json(json)
# print the JSON string representation of the object
print(ConfigExport.to_json())

# convert the object into a dict
config_export_dict = config_export_instance.to_dict()
# create an instance of ConfigExport from a dict
config_export_from_dict = ConfigExport.from_dict(config_export_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


